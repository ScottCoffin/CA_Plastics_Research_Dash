"""Offline tests for the alert week upload client (ALERTS-GLOBAL slice 3). No network."""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from atlas.alerts import feed, upload

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "upload_alert_week.py"
SECRET = "s3cret-upload-token-xyz"
BASE = "https://api.example.test"


def _load_script():
    spec = importlib.util.spec_from_file_location("upload_alert_week", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


script = _load_script()


def _payload(works: int = 0, sources: int = 0, status: str = "complete") -> dict[str, Any]:
    work_rows = [{"id": f"W{index:05d}", "title": f"Work {index}"} for index in range(works)]
    source_rows = [
        {"id": f"S{index:05d}", "display_name": f"Source {index}"} for index in range(sources)
    ]
    return feed.build_payload(
        week_start=date(2026, 11, 23),
        week_end=date(2026, 11, 29),
        query_version="q1",
        query_hash="hash-1",
        taxonomy_version="t1",
        status=status,
        works=work_rows,
        sources=source_rows,
        sources_missing=[],
        generated_at="2026-11-30T00:00:00Z",
    )


class FakePost:
    """Records calls; ``replies`` is a list of statuses or exceptions consumed in order."""

    def __init__(self, replies: list[Any] | None = None) -> None:
        self.replies = list(replies or [])
        self.calls: list[tuple[str, dict[str, Any], dict[str, str]]] = []

    def __call__(self, url: str, body: Any, headers: Any) -> tuple[int, str]:
        self.calls.append((url, dict(body), dict(headers)))
        reply = self.replies.pop(0) if self.replies else 200
        if isinstance(reply, BaseException):
            raise reply
        return reply, ""

    def urls(self) -> list[str]:
        return [url.rsplit("/", 1)[-1] for url, _, _ in self.calls]


def _sleeps() -> tuple[list[float], Any]:
    recorded: list[float] = []
    return recorded, recorded.append


@pytest.mark.parametrize(
    ("count", "expected_chunks", "expected_sizes"),
    [
        (0, 0, []),
        (1, 1, [1]),
        (200, 1, [200]),
        (201, 2, [200, 1]),
        (401, 3, [200, 200, 1]),
    ],
)
def test_plan_chunks_works_sizes(count, expected_chunks, expected_sizes):
    chunks = upload.plan_chunks(_payload(works=count))
    assert [chunk["kind"] for chunk in chunks] == ["works"] * expected_chunks
    assert [len(chunk["items"]) for chunk in chunks] == expected_sizes
    assert [chunk["chunk"] for chunk in chunks] == list(range(expected_chunks))
    assert all(chunk["total_chunks"] == expected_chunks for chunk in chunks)
    assert all(chunk["build_id"] == _payload(works=count)["checksum"] for chunk in chunks)


def test_plan_chunks_sources_follow_works_in_order():
    chunks = upload.plan_chunks(_payload(works=201, sources=3))
    assert [(chunk["kind"], chunk["chunk"], len(chunk["items"])) for chunk in chunks] == [
        ("works", 0, 200),
        ("works", 1, 1),
        ("sources", 0, 3),
    ]
    assert chunks[2]["total_chunks"] == 1
    assert chunks[2]["items"][0]["id"] == "S00000"


def test_plan_chunks_is_deterministic_and_rejects_bad_size():
    payload = _payload(works=5, sources=2)
    assert upload.plan_chunks(payload) == upload.plan_chunks(payload)
    with pytest.raises(ValueError):
        upload.plan_chunks(payload, size=0)


def test_checksum_mismatch_is_refused_before_any_request():
    payload = _payload(works=2)
    payload["works"][0]["title"] = "tampered"
    post = FakePost()
    with pytest.raises(upload.UploadError, match="checksum mismatch"):
        upload.upload(payload, BASE, SECRET, post=post, sleep=lambda _: None)
    assert post.calls == []


def test_count_and_schema_are_validated():
    payload = _payload(works=1)
    bad_count = dict(payload, count=5)
    with pytest.raises(upload.UploadError, match="count"):
        upload.validate_payload(bad_count)
    bad_schema = dict(payload, schema_version="alerts-week-v0")
    with pytest.raises(upload.UploadError, match="schema_version"):
        upload.validate_payload(bad_schema)


def test_upload_posts_chunks_then_publish_with_bearer_header():
    payload = _payload(works=201, sources=1)
    post = FakePost()
    sent = upload.upload(payload, BASE + "/", SECRET, post=post, sleep=lambda _: None)
    assert post.urls() == ["chunk", "chunk", "chunk", "publish"]
    url, body, headers = post.calls[0]
    assert url == f"{BASE}/alerts/feed/chunk"
    assert headers["Authorization"] == f"Bearer {SECRET}"
    assert headers["User-Agent"] == "plastiverse-alerts-upload"
    assert body["build_id"] == payload["checksum"]
    publish = post.calls[-1][1]
    assert publish == {
        "week_start": "2026-11-23",
        "build_id": payload["checksum"],
        "status": "complete",
        "count": 201,
        "sources_count": 1,
        "query_version": "q1",
        "taxonomy_version": "t1",
    }
    assert sent == {"chunks": 3, "works": 201, "sources": 1}


def test_retry_then_success_uses_backoff():
    post = FakePost([429, 503, 200, 200])
    slept, sleep = _sleeps()
    upload.upload(_payload(works=1), BASE, SECRET, post=post, sleep=sleep)
    assert slept == [2, 4]
    assert post.urls() == ["chunk", "chunk", "chunk", "publish"]


def test_connection_error_is_retried():
    post = FakePost([ConnectionError("reset"), 200, 200])
    slept, sleep = _sleeps()
    upload.upload(_payload(works=1), BASE, SECRET, post=post, sleep=sleep)
    assert slept == [2]
    assert post.urls() == ["chunk", "chunk", "publish"]


def test_retries_give_up_after_three_attempts():
    post = FakePost([500, 500, 500])
    slept, sleep = _sleeps()
    with pytest.raises(upload.UploadError, match="HTTP 500 after retries"):
        upload.upload(_payload(works=1), BASE, SECRET, post=post, sleep=sleep)
    assert len(post.calls) == 3
    assert slept == [2, 4]


def test_409_surfaces_without_retry():
    post = FakePost([200, 409])
    slept, sleep = _sleeps()
    with pytest.raises(upload.UploadError, match="different build is already ready"):
        upload.upload(_payload(works=1), BASE, SECRET, post=post, sleep=sleep)
    assert slept == []
    assert post.urls()[-1] == "publish"
    assert len(post.calls) == 2


def test_a_week_that_is_already_published_is_not_a_failure(tmp_path, monkeypatch):
    week = tmp_path / "week.json"
    status = tmp_path / "status.json"
    week.write_text(json.dumps(_payload(works=1)), encoding="utf-8")
    monkeypatch.setenv("ALERTS_UPLOAD_SECRET", SECRET)
    args = ["--file", str(week), "--status-out", str(status)]
    frozen = '{"ok":false,"error":"week_frozen"}'
    monkeypatch.setattr(script, "http_post", lambda *_: (409, frozen))
    assert script.main(args) == 0
    assert _read_status(status)["reason"] == "already_published"
    assert _read_status(status)["uploaded"] is True
    monkeypatch.setattr(script, "http_post", lambda *_: (409, '{"error":"chunk_conflict"}'))
    assert script.main(args) == 1
    assert _read_status(status)["reason"] == "upload_failed"


def test_401_stops_at_once_and_never_prints_the_secret(capsys):
    post = FakePost([401])
    slept, sleep = _sleeps()
    with pytest.raises(upload.UploadError) as raised:
        upload.upload(_payload(works=1), BASE, SECRET, post=post, sleep=sleep)
    assert len(post.calls) == 1
    assert slept == []
    assert "HTTP 401" in str(raised.value)
    assert SECRET not in str(raised.value)
    captured = capsys.readouterr()
    assert SECRET not in captured.out + captured.err


def test_connection_error_message_never_includes_the_secret():
    post = FakePost([OSError(f"bad {SECRET}")] * 3)
    with pytest.raises(upload.UploadError) as raised:
        upload.upload(_payload(works=1), BASE, SECRET, post=post, sleep=lambda _: None)
    assert SECRET not in str(raised.value)


def test_zero_work_week_publishes_without_chunks():
    payload = _payload(works=0, status="empty")
    post = FakePost()
    assert upload.plan_chunks(payload) == []
    sent = upload.upload(payload, BASE, SECRET, post=post, sleep=lambda _: None)
    assert post.urls() == ["publish"]
    assert post.calls[0][1]["count"] == 0
    assert sent == {"chunks": 0, "works": 0, "sources": 0}


def test_partial_week_is_still_published():
    payload = _payload(works=0, status="partial")
    post = FakePost()
    upload.upload(payload, BASE, SECRET, post=post, sleep=lambda _: None)
    assert post.calls[0][1]["status"] == "partial"


def test_dry_run_prints_plan_without_network(tmp_path, monkeypatch, capsys):
    path = tmp_path / "week.json"
    path.write_text(json.dumps(_payload(works=201, sources=2)), encoding="utf-8")

    def no_network(*_args, **_kwargs):
        raise AssertionError("dry run must not open a connection")

    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    monkeypatch.delenv("ALERTS_UPLOAD_SECRET", raising=False)
    assert script.main(["--file", str(path), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "works: 201 in 2 chunk(s)" in out
    assert "sources: 2 in 1 chunk(s)" in out
    assert "requests: 3 chunk(s) + 1 publish" in out


def test_missing_secret_prints_notice_and_exits_zero(tmp_path, monkeypatch, capsys):
    path = tmp_path / "week.json"
    path.write_text(json.dumps(_payload(works=1)), encoding="utf-8")
    monkeypatch.delenv("ALERTS_UPLOAD_SECRET", raising=False)
    assert script.main(["--file", str(path)]) == 0
    assert "::notice::ALERTS_UPLOAD_SECRET is not set" in capsys.readouterr().out


def test_invalid_file_exits_one(tmp_path, capsys):
    path = tmp_path / "week.json"
    payload = _payload(works=1)
    payload["works"][0]["title"] = "tampered"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert script.main(["--file", str(path), "--dry-run"]) == 1
    assert "checksum mismatch" in capsys.readouterr().err


def test_http_post_uses_timeout_and_user_agent(monkeypatch):
    seen: dict[str, Any] = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b"{}"

    def fake_urlopen(request, timeout):
        seen["timeout"] = timeout
        seen["headers"] = {key.lower(): value for key, value in request.header_items()}
        seen["method"] = request.get_method()
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    status, _ = script.http_post(
        f"{BASE}/alerts/feed/publish",
        {"week_start": "2026-11-23"},
        {"Authorization": f"Bearer {SECRET}", "User-Agent": "plastiverse-alerts-upload"},
    )
    assert status == 200
    assert seen["timeout"] == 30
    assert seen["method"] == "POST"
    assert seen["headers"]["user-agent"] == "plastiverse-alerts-upload"
    assert seen["headers"]["content-type"] == "application/json"


def test_http_post_returns_error_status_instead_of_raising(monkeypatch):
    import urllib.error

    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 409, "Conflict", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert script.http_post(f"{BASE}/alerts/feed/publish", {}, {}) == (409, "")


def _read_status(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_status_out_records_dry_run(tmp_path, monkeypatch):
    week = tmp_path / "week.json"
    status = tmp_path / "status.json"
    week.write_text(json.dumps(_payload(works=2)), encoding="utf-8")
    assert script.main(["--file", str(week), "--dry-run", "--status-out", str(status)]) == 0
    assert _read_status(status) == {
        "schema": "alerts-feed-status.v1",
        "uploaded": False,
        "week_start": "2026-11-23",
        "works": 2,
        "reason": "dry_run",
    }


def test_status_out_records_missing_secret(tmp_path, monkeypatch):
    week = tmp_path / "week.json"
    status = tmp_path / "status.json"
    week.write_text(json.dumps(_payload(works=1)), encoding="utf-8")
    monkeypatch.delenv("ALERTS_UPLOAD_SECRET", raising=False)
    assert script.main(["--file", str(week), "--status-out", str(status)]) == 0
    assert _read_status(status)["reason"] == "no_upload_secret"
    assert _read_status(status)["uploaded"] is False


def test_status_out_records_successful_upload(tmp_path, monkeypatch):
    week = tmp_path / "week.json"
    status = tmp_path / "status.json"
    week.write_text(json.dumps(_payload(works=4)), encoding="utf-8")
    monkeypatch.setenv("ALERTS_UPLOAD_SECRET", SECRET)
    monkeypatch.setattr(
        script.upload, "upload", lambda *_args, **_kwargs: {"chunks": 1, "works": 4, "sources": 0}
    )
    assert script.main(["--file", str(week), "--status-out", str(status)]) == 0
    assert _read_status(status) == {
        "schema": "alerts-feed-status.v1",
        "uploaded": True,
        "week_start": "2026-11-23",
        "works": 4,
        "reason": "uploaded",
    }


def test_frozen_week_is_successful_and_records_already_published(tmp_path, monkeypatch):
    week = tmp_path / "week.json"
    status = tmp_path / "status.json"
    week.write_text(json.dumps(_payload(works=4)), encoding="utf-8")
    monkeypatch.setenv("ALERTS_UPLOAD_SECRET", SECRET)

    def frozen(*_args, **_kwargs):
        raise upload.WeekReadyError("publish: HTTP 409, already published")

    monkeypatch.setattr(script.upload, "upload", frozen)
    assert script.main(["--file", str(week), "--status-out", str(status)]) == 0
    assert _read_status(status) == {
        "schema": "alerts-feed-status.v1",
        "uploaded": True,
        "week_start": "2026-11-23",
        "works": 4,
        "reason": "already_published",
    }


def test_status_out_records_invalid_file(tmp_path):
    week = tmp_path / "week.json"
    status = tmp_path / "status.json"
    week.write_text("{}", encoding="utf-8")
    assert script.main(["--file", str(week), "--status-out", str(status)]) == 1
    assert _read_status(status) == {
        "schema": "alerts-feed-status.v1",
        "uploaded": False,
        "week_start": None,
        "works": None,
        "reason": "invalid_file",
    }


def test_status_out_records_failed_upload(tmp_path, monkeypatch):
    week = tmp_path / "week.json"
    status = tmp_path / "status.json"
    week.write_text(json.dumps(_payload(works=1)), encoding="utf-8")
    monkeypatch.setenv("ALERTS_UPLOAD_SECRET", SECRET)

    def fail_upload(*_args, **_kwargs):
        raise upload.UploadError("HTTP 503 after retries")

    monkeypatch.setattr(script.upload, "upload", fail_upload)
    assert script.main(["--file", str(week), "--status-out", str(status)]) == 1
    assert _read_status(status) == {
        "schema": "alerts-feed-status.v1",
        "uploaded": False,
        "week_start": "2026-11-23",
        "works": 1,
        "reason": "upload_failed",
    }
