from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from atlas.publish import r2
from scripts import publish_r2

NOW = datetime(2026, 11, 28, 12, tzinfo=UTC)
FIRST = "authors/00/000.json"
SECOND = "authors/00/001.json"
SEARCH = "search/an.json"
MANIFEST = "manifest.json"
VALUES = ("example-account", "test-access-key", "test-secret-value", "example-bucket")


def _manifest(folder, objects, *, timestamp="2026-11-28T12:00:00Z"):
    manifest = {
        "schema": r2.MANIFEST_SCHEMA,
        "generated_at": timestamp,
        "shard_count": 2,
        "author_count": 2,
        "objects": {},
    }
    for key, data in objects.items():
        file = folder / key
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        manifest["objects"][key] = {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
    body = json.dumps(manifest).encode()
    (folder / MANIFEST).write_bytes(body)
    return body


def _transport(monkeypatch, responses):
    requests = []
    responses = iter(responses)

    def open_request(request, *, timeout):
        requests.append(request)
        result = next(responses)
        if isinstance(result, BaseException):
            raise result
        if isinstance(result, int):
            raise HTTPError(request.full_url, result, VALUES[2], {}, io.BytesIO(VALUES[2].encode()))
        if hasattr(result, "headers"):
            return result
        return io.BytesIO(result)

    monkeypatch.setattr(r2, "build_opener", lambda *args: SimpleNamespace(open=open_request))
    return requests


def _head_response(**headers):
    response = io.BytesIO(b"")
    response.headers = headers
    return response


def test_dropped_connection_is_retried_then_succeeds(tmp_path, monkeypatch):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    sleeps = []
    requests = _transport(monkeypatch, [404, ConnectionResetError(), b"", b"", b""])
    plan = r2.publish(
        folder, tmp_path / "counter.json", client=_client(sleeps), apply=True, clock=lambda: NOW
    )
    assert plan.shards == (FIRST, SECOND)
    assert [(request.method, _key(request)) for request in requests] == [
        ("GET", MANIFEST),
        ("PUT", FIRST),
        ("PUT", FIRST),
        ("PUT", SECOND),
        ("PUT", MANIFEST),
    ]
    assert sleeps == [1]


def test_transport_failure_stops_after_four_attempts(tmp_path, monkeypatch):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    requests = _transport(monkeypatch, [404, *[ConnectionResetError()] * 4])
    with pytest.raises(r2.PublishError, match="failed during transport"):
        r2.publish(
            folder, tmp_path / "counter.json", client=_client(), apply=True, clock=lambda: NOW
        )
    assert [request.method for request in requests] == ["GET", "PUT", "PUT", "PUT", "PUT"]


def test_get_by_key_returns_object_or_none(monkeypatch):
    requests = _transport(monkeypatch, [b"archive", 404])
    client = _client()
    assert client.get("seed/day/archive.tar.gz") == b"archive"
    assert client.get("seed/day/missing.tar.gz") is None
    assert [(request.method, _key(request)) for request in requests] == [
        ("GET", "seed/day/archive.tar.gz"),
        ("GET", "seed/day/missing.tar.gz"),
    ]


def test_head_by_key_returns_metadata_or_none(monkeypatch):
    class Response(io.BytesIO):
        headers = {"Content-Length": "7", "X-Amz-Meta-Sha256": "digest"}

    requests = _transport(monkeypatch, [Response(b""), 404])
    client = _client()
    assert client.head("seed/day/archive.tar.gz") == {
        "content-length": "7",
        "x-amz-meta-sha256": "digest",
    }
    assert client.head("seed/day/missing.tar.gz") is None
    assert [(request.method, _key(request)) for request in requests] == [
        ("HEAD", "seed/day/archive.tar.gz"),
        ("HEAD", "seed/day/missing.tar.gz"),
    ]


def _client(sleeps=None):
    if sleeps is None:
        sleeps = []
    return r2.R2Client(r2.Credentials(*VALUES), "gx3/", clock=lambda: NOW, sleep=sleeps.append)


def _key(request):
    return request.full_url.split("/gx3/")[1]


def test_aws_documented_s3_get_object_signature():
    signed = r2.sign_headers(
        "GET",
        "https://examplebucket.s3.amazonaws.com/test.txt",
        b"",
        "AKIAIOSFODNN7EXAMPLE",
        "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        datetime(2013, 5, 24, tzinfo=UTC),
        headers={"Range": "bytes=0-9"},
        region="us-east-1",
    )
    assert signed["authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
        "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date, "
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"
    )


def test_plans_only_changed_shards_and_ignores_timestamp(tmp_path):
    old = _manifest(tmp_path / "old", {FIRST: b"{}", SECOND: b'{"v":1}', SEARCH: b"[]"})
    new = _manifest(tmp_path / "new", {FIRST: b"{}", SECOND: b'{"v":2}', SEARCH: b"[1]"})
    previous, local = map(r2.parse_manifest, (old, new))
    assert r2.plan_publish(local, previous) == r2.PublishPlan(
        (SECOND, SEARCH), 3, len(new) + len(b'{"v":2}') + len(b"[1]")
    )
    timestamp_only = _manifest(
        tmp_path / "new",
        {FIRST: b"{}", SECOND: b'{"v":2}', SEARCH: b"[1]"},
        timestamp="2026-11-29T00:00:00Z",
    )
    assert r2.plan_publish(r2.parse_manifest(timestamp_only), local) == r2.PublishPlan((), 0, 0)
    removed_search = _manifest(tmp_path / "new", {FIRST: b"{}", SECOND: b'{"v":2}'})
    assert r2.plan_publish(r2.parse_manifest(removed_search), local) == r2.PublishPlan(
        (), 1, len(removed_search)
    )


def test_aggregate_pointer_classification_preserves_country_rules():
    assert r2._is_pointer("views/authors_index.json", aggregate=True)
    assert r2._is_pointer("views/evidence_manifest.json", aggregate=True)
    assert r2._is_pointer("views/shared_works.json", aggregate=True)
    assert r2._is_pointer("region.json", aggregate=True)
    assert not r2._is_pointer("views/authors_index.json")
    assert not r2._is_pointer("region.json")
    assert r2._is_pointer("views/evidence_core.json")


def test_manifest_last_with_signed_content_and_cache_headers(tmp_path, monkeypatch):
    folder = tmp_path / "shards"
    old = _manifest(tmp_path / "old", {FIRST: b"{}", SECOND: b"[]"})
    current = _manifest(folder, {FIRST: b"{}", SECOND: b"[]", SEARCH: b"[1]"})
    requests = _transport(monkeypatch, [old, b"", b""])
    counter = tmp_path / "counter.json"
    plan = r2.publish(folder, counter, client=_client(), apply=True, clock=lambda: NOW)
    assert plan.shards == (SEARCH,)
    assert [(request.method, _key(request)) for request in requests] == [
        ("GET", MANIFEST),
        ("PUT", SEARCH),
        ("PUT", MANIFEST),
    ]
    assert requests[-1].data == current
    for request, ttl in zip(requests[1:], (3600, 300), strict=True):
        assert request.get_header("Content-type") == "application/json"
        assert request.get_header("Cache-control") == f"public, max-age={ttl}"
        assert request.get_header("X-amz-content-sha256") == sha256(request.data).hexdigest()
        assert "/auto/s3/aws4_request" in request.get_header("Authorization")
        assert request.full_url.startswith(
            f"https://{VALUES[0]}.r2.cloudflarestorage.com/{VALUES[3]}/gx3/"
        )
    assert json.loads(counter.read_bytes()) == {"2026-11": 2}


@pytest.mark.parametrize(
    ("limits", "message"),
    [({"ceiling": 4}, "Monthly R2 write ceiling"), ({"max_writes": 2}, "Per-run R2 write limit")],
)
def test_refuses_over_budget_plan_before_first_put(tmp_path, monkeypatch, limits, message):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    counter = tmp_path / "counter.json"
    counter.write_text('{"2026-11": 2}', encoding="utf-8")
    requests = _transport(monkeypatch, [404])
    with pytest.raises(r2.PublishError, match=message):
        r2.publish(folder, counter, client=_client(), apply=True, clock=lambda: NOW, **limits)
    assert [request.method for request in requests] == ["GET"]
    assert json.loads(counter.read_bytes()) == {"2026-11": 2}


@pytest.mark.parametrize("limits", [{"ceiling": 4}, {"max_writes": 4}])
def test_retry_budget_stops_mid_run_without_advancing_manifest(tmp_path, monkeypatch, limits):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    counter = tmp_path / "counter.json"
    requests = _transport(monkeypatch, [404, 503, 429, b"", b""])
    sleeps = []
    with pytest.raises(r2.PublishError, match="would be exceeded"):
        r2.publish(folder, counter, client=_client(sleeps), apply=True, clock=lambda: NOW, **limits)
    assert [_key(request) for request in requests if request.method == "PUT"] == [
        FIRST,
        FIRST,
        FIRST,
        SECOND,
    ]
    assert sleeps == [1, 2]
    assert json.loads(counter.read_bytes()) == {"2026-11": 4}


def test_cli_dry_run_with_local_manifest_needs_no_credentials(tmp_path, monkeypatch, capsys):
    old = tmp_path / "old"
    folder = tmp_path / "shards"
    _manifest(old, {FIRST: b"{}", SECOND: b"[]"})
    _manifest(folder, {FIRST: b"{}", SECOND: b"[1]"})
    counter = tmp_path / "counter.json"

    def unexpected(*args):
        pytest.fail("dry run with a local manifest loaded credentials")

    monkeypatch.setattr(publish_r2, "load_credentials", unexpected)
    assert (
        publish_r2.main(
            [
                "--shards",
                str(folder),
                "--previous-manifest",
                str(old / MANIFEST),
                "--counter",
                str(counter),
            ]
        )
        == 0
    )
    assert "Dry run: 2 PUTs (1 shards)" in capsys.readouterr().out


def test_cli_accepts_fallback_author_layout_and_r2_prefix(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "author_fallback_shards"
    _manifest(folder, {FIRST: b'{"schema":"gx3-author-shard-v1","authors":{}}'})
    manifest_path = folder / MANIFEST
    manifest = json.loads(manifest_path.read_bytes())
    manifest["shard_count"] = 1
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    counter = tmp_path / "counter"
    prefixes = []

    class FakeClient:
        target_id = "fallback-test"

        def __init__(self, _credentials, prefix):
            prefixes.append(prefix)

        def get_manifest(self):
            return None

    monkeypatch.setattr(publish_r2, "load_credentials", lambda _path: object())
    monkeypatch.setattr(publish_r2, "R2Client", FakeClient)
    assert (
        publish_r2.main(
            [
                "--shards",
                str(folder),
                "--prefix",
                "gx3/fallback/",
                "--counter",
                str(counter),
            ]
        )
        == 0
    )
    assert prefixes == ["gx3/fallback/"]
    assert "Dry run:" in capsys.readouterr().out
    assert not counter.exists()


def test_nonretryable_error_and_runtime_secrets_stay_private(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    counter = tmp_path / "counter.json"
    for var in r2.ENV_KEYS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", VALUES[2])
    monkeypatch.setattr(publish_r2, "ROOT", tmp_path)
    (tmp_path / ".env").write_text(
        "\n".join(f'{name}="{value}"' for name, value in zip(r2.ENV_KEYS, VALUES, strict=True))
        + '\nexport R2_SECRET_ACCESS_KEY="ignored-dotenv-secret"\n',
        encoding="utf-8",
    )
    requests = _transport(monkeypatch, [404, 403])
    assert publish_r2.main(["--apply", "--shards", str(folder), "--counter", str(counter)]) == 1
    assert [request.method for request in requests] == ["GET", "PUT"]
    captured = capsys.readouterr()
    assert "HTTP 403" in captured.err
    assert set(json.loads(counter.read_bytes()).values()) == {1}
    for value in (*VALUES, "ignored-dotenv-secret"):
        assert value not in captured.out + captured.err + counter.read_text(encoding="utf-8")


def test_interrupted_publish_pins_build_until_a_full_rewrite(tmp_path, monkeypatch):
    folder = tmp_path / "shards"
    counter = tmp_path / "counter.json"
    old = _manifest(tmp_path / "old", {FIRST: b"{}", SECOND: b"[]"})
    _manifest(folder, {FIRST: b'{"v":1}', SECOND: b"[2]"})
    _transport(monkeypatch, [old, b"", 403])
    with pytest.raises(r2.PublishError, match="HTTP 403"):
        r2.publish(folder, counter, client=_client(), apply=True, clock=lambda: NOW)

    _manifest(folder, {FIRST: b"{}", SECOND: b"[3]"})
    requests = _transport(monkeypatch, [])
    with pytest.raises(r2.PublishError, match="incomplete publish"):
        r2.publish(folder, counter, client=_client(), apply=True, clock=lambda: NOW)
    assert requests == []

    _transport(monkeypatch, [old, 403])
    with pytest.raises(r2.PublishError, match="HTTP 403"):
        r2.publish(
            folder, counter, client=_client(), apply=True, full_rewrite=True, clock=lambda: NOW
        )
    requests = _transport(monkeypatch, [old, b"", b"", b""])
    r2.publish(folder, counter, client=_client(), apply=True, clock=lambda: NOW)
    assert [_key(request) for request in requests if request.method == "PUT"] == [
        FIRST,
        SECOND,
        MANIFEST,
    ]


def test_interrupted_publish_journal_resumes_and_is_removed_after_promotion(tmp_path, monkeypatch):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    counter = tmp_path / "counter.json"
    requests = _transport(monkeypatch, [404, b"", 403])
    client = _client()
    with pytest.raises(r2.PublishError, match="HTTP 403"):
        r2.publish(folder, counter, client=client, apply=True, clock=lambda: NOW)

    journal = r2._journal_path(counter, client.target_id)
    saved = json.loads(journal.read_bytes())
    assert saved["fingerprint"] == r2.parse_manifest((folder / MANIFEST).read_bytes()).fingerprint
    assert saved["objects"] == {FIRST: sha256(b"{}").hexdigest()}

    requests = _transport(
        monkeypatch,
        [
            404,
            _head_response(
                **{"Content-Length": "2", "X-Amz-Meta-Sha256": sha256(b"{}").hexdigest()}
            ),
            b"",
            b"",
        ],
    )
    client = _client()
    reports = []
    plan = r2.publish(
        folder,
        counter,
        client=client,
        apply=True,
        clock=lambda: NOW,
        report=reports.append,
    )
    assert plan.already_uploaded == 1
    assert reports[0].already_uploaded == 1
    assert plan.shards == (SECOND,)
    assert [(request.method, _key(request)) for request in requests] == [
        ("GET", MANIFEST),
        ("HEAD", FIRST),
        ("PUT", SECOND),
        ("PUT", MANIFEST),
    ]
    assert not journal.exists()


def test_new_target_digest_discards_old_journal_on_full_rewrite(tmp_path, monkeypatch):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    counter = tmp_path / "counter.json"
    requests = _transport(monkeypatch, [404, b"", 403])
    client = _client()
    with pytest.raises(r2.PublishError, match="HTTP 403"):
        r2.publish(folder, counter, client=client, apply=True, clock=lambda: NOW)
    journal = r2._journal_path(counter, client.target_id)
    assert journal.exists()

    _manifest(folder, {FIRST: b'{"v":2}', SECOND: b"[]"})
    requests = _transport(monkeypatch, [404, b"", 403])
    client = _client()
    with pytest.raises(r2.PublishError, match="HTTP 403"):
        r2.publish(
            folder,
            counter,
            client=client,
            apply=True,
            full_rewrite=True,
            clock=lambda: NOW,
        )
    replaced = json.loads(journal.read_bytes())
    current = r2.parse_manifest((folder / MANIFEST).read_bytes())
    assert replaced["fingerprint"] == current.fingerprint
    assert replaced["objects"] == {FIRST: current.objects[FIRST].sha256}

    requests = _transport(
        monkeypatch,
        [
            404,
            _head_response(
                **{"Content-Length": "7", "X-Amz-Meta-Sha256": sha256(b'{"v":2}').hexdigest()}
            ),
            b"",
            b"",
        ],
    )
    client = _client()
    plan = r2.publish(
        folder, counter, client=client, apply=True, full_rewrite=True, clock=lambda: NOW
    )
    assert plan.already_uploaded == 1
    assert plan.shards == (SECOND,)
    assert [_key(request) for request in requests if request.method == "PUT"] == [
        SECOND,
        MANIFEST,
    ]
    assert not journal.exists()


@pytest.mark.parametrize(
    "head_result",
    [404, _head_response(**{"Content-Length": "2", "X-Amz-Meta-Sha256": "0" * 64})],
)
def test_interrupted_publish_reuploads_missing_or_overwritten_journal_object(
    tmp_path, monkeypatch, head_result
):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    counter = tmp_path / "counter.json"
    client = _client()
    journal = r2._journal_path(counter, client.target_id)
    journal.parent.mkdir(parents=True)
    fingerprint = r2.parse_manifest((folder / MANIFEST).read_bytes()).fingerprint
    r2._write_journal(journal, fingerprint, {FIRST: sha256(b"{}").hexdigest()})

    requests = _transport(monkeypatch, [404, head_result, b"", b"", b""])
    plan = r2.publish(folder, counter, client=_client(), apply=True, clock=lambda: NOW)
    assert plan.already_uploaded == 0
    assert plan.shards == (FIRST, SECOND)
    assert [(request.method, _key(request)) for request in requests] == [
        ("GET", MANIFEST),
        ("HEAD", FIRST),
        ("PUT", FIRST),
        ("PUT", SECOND),
        ("PUT", MANIFEST),
    ]
    assert json.loads(counter.read_bytes())["2026-11"] == 3


@pytest.mark.parametrize("journal_bytes", [b'{"fingerprint":', b'{"objects": []}'])
def test_invalid_interrupted_publish_journal_falls_back_to_full_upload(
    tmp_path, monkeypatch, journal_bytes
):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    counter = tmp_path / "counter.json"
    client = _client()
    journal = r2._journal_path(counter, client.target_id)
    journal.parent.mkdir(parents=True)
    journal.write_bytes(journal_bytes)

    requests = _transport(monkeypatch, [404, b"", b"", b""])
    plan = r2.publish(folder, counter, client=_client(), apply=True, clock=lambda: NOW)
    assert plan.shards == (FIRST, SECOND)
    assert [(request.method, _key(request)) for request in requests] == [
        ("GET", MANIFEST),
        ("PUT", FIRST),
        ("PUT", SECOND),
        ("PUT", MANIFEST),
    ]
    assert not journal.exists()


def test_gx3_publish_cli_resumes_interrupted_upload(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})

    class Store:
        target_id = "gx3-test-prefix"

        def __init__(self):
            self.objects = {}
            self.fail = True
            self.puts = []

        def get_manifest(self):
            return self.objects.get(MANIFEST)

        def head(self, key):
            body = self.objects.get(key)
            if body is None:
                return None
            return {
                "content-length": str(len(body)),
                "x-amz-meta-sha256": sha256(body).hexdigest(),
            }

        def put(self, key, body, charge, **kwargs):
            charge()
            self.puts.append(key)
            if key == SECOND and self.fail:
                self.fail = False
                raise r2.PublishError("injected failure")
            self.objects[key] = body

    store = Store()
    monkeypatch.setattr(publish_r2, "load_credentials", lambda *_args: object())
    monkeypatch.setattr(publish_r2, "R2Client", lambda *_args: store)
    args = ["--shards", str(folder), "--counter", str(tmp_path / "counter.json")]
    assert publish_r2.main(["--apply", *args]) == 1
    assert store.puts == [FIRST, SECOND]

    store.puts.clear()
    assert publish_r2.main(args) == 0
    assert "1 interrupted objects resumable (unverified; dry run)" in capsys.readouterr().out
    assert publish_r2.main(["--apply", *args]) == 0
    assert store.puts == [SECOND, MANIFEST]


def test_apply_stops_if_local_shard_differs_from_manifest(tmp_path, monkeypatch):
    folder = tmp_path / "shards"
    _manifest(folder, {FIRST: b"{}", SECOND: b"[]"})
    (folder / FIRST).write_bytes(b"[]")
    requests = _transport(monkeypatch, [404])
    counter = tmp_path / "counter.json"
    with pytest.raises(r2.PublishError, match="differs from the manifest"):
        r2.publish(folder, counter, client=_client(), apply=True, clock=lambda: NOW)
    assert [request.method for request in requests] == ["GET"]
    assert not counter.exists()
