from __future__ import annotations

import gzip
import hashlib
import io
import json
import tarfile
import urllib.error
from datetime import date
from decimal import Decimal

import pytest

from atlas.ingest.global_delta import active_work, content_hash, load_tombstones
from atlas.query import load_query_config
from scripts import global_delta_fetch as delta


class FakeOpenAlex:
    def __init__(self, responses):
        self.responses = iter(responses)

    def get_json(self, _url, _key):
        response = next(self.responses)
        if isinstance(response, BaseException):
            raise response
        return response


def _work(work_id):
    return {"id": f"https://openalex.org/{work_id}", "title": work_id}


def test_credit_grant_obeys_weekly_and_daily_caps():
    rate = {"credits_used": 1000, "credits_remaining": 10000, "daily_remaining_usd": 100}
    assert delta._credit_allowance(rate, Decimal(1200)) == Decimal(1200)
    rate["credits_used"] = 9000
    assert delta._credit_allowance(rate, Decimal(1200)) == Decimal(0)


def test_run_delta_requires_seed_latest_when_prior_state_is_absent(monkeypatch, tmp_path):
    class EmptyR2:
        def get(self, _key):
            return None

    monkeypatch.setenv("OPENALEX_API_KEY", "test-key")
    with pytest.raises(delta.DeltaError, match="seed/LATEST is missing"):
        delta.run_delta(
            max_credits=10,
            openalex=FakeOpenAlex([]),
            r2=EmptyR2(),
            usage_log=tmp_path / "usage.json",
            now=delta.datetime(2026, 12, 14, tzinfo=delta.UTC),
        )


def test_alt_key_is_checked_only_after_primary_429():
    class Rates:
        calls = []

        def rate_limit(self, key):
            self.calls.append(key)
            if key == "primary":
                raise urllib.error.HTTPError("url", 429, "rate", {}, None)
            return {"credits_remaining": 5}

    client = Rates()
    assert delta._rate_calls(client, "primary", "alt") == ({"credits_remaining": 5}, "alt")
    assert client.calls == ["primary", "alt"]


def test_expired_cursor_replays_date_chunks_and_deduplicates():
    config = load_query_config(delta.DEFAULT_CONFIG)
    api = FakeOpenAlex(
        [
            {"results": [_work("W1")], "meta": {"next_cursor": "expired"}},
            RuntimeError("cursor expired"),
            {"results": [_work("W1"), _work("W2")], "meta": {}},
            {"results": [_work("W2"), _work("W3")], "meta": {}},
        ]
    )
    found, pages, spent = delta._collect_window(
        api, config, date(2026, 1, 1), date(2026, 1, 14), "key", Decimal(100), dry_run=False
    )
    assert sorted(found) == ["W1", "W2", "W3"]
    assert len(pages) == 2
    assert spent == Decimal(30)


def test_partial_page_fails_before_any_revision_can_be_advanced():
    api = FakeOpenAlex([{"meta": {"next_cursor": None}}])
    with pytest.raises(delta.DeltaError, match="partial page"):
        delta._collect_window(
            api,
            load_query_config(delta.DEFAULT_CONFIG),
            date(2026, 1, 1),
            date(2026, 1, 1),
            "key",
            Decimal(100),
            dry_run=False,
        )


def test_cursor_count_mismatch_is_treated_as_a_partial_page():
    api = FakeOpenAlex([{"results": [_work("W1")], "meta": {"count": 2}}])
    with pytest.raises(delta.DeltaError, match="incomplete"):
        delta._collect_window(
            api,
            load_query_config(delta.DEFAULT_CONFIG),
            date(2026, 1, 1),
            date(2026, 1, 1),
            "key",
            Decimal(100),
            dry_run=False,
        )


def test_hash_ignores_updated_date_but_tracks_content():
    first = {"id": "W1", "title": "same", "updated_date": "2026-01-01"}
    second = {**first, "updated_date": "2026-01-02"}
    assert content_hash(first) == content_hash(second)
    assert content_hash(first) != content_hash({**second, "title": "changed"})


def test_tombstone_merge_resolves_alias_and_deleted_ids(tmp_path):
    path = tmp_path / "tombstones.json"
    path.write_text(
        '{"schema":"global-tombstones.v1","revision_id":"r1",'
        '"removed":{"W1":{"reason":"merged","alias_of":"W2"},'
        '"W3":{"reason":"deleted","alias_of":null}}}',
        encoding="utf-8",
    )
    removed = load_tombstones(path)
    assert active_work(_work("W1"), removed)["id"] == "https://openalex.org/W2"
    assert active_work(_work("W3"), removed) is None


def test_active_query_pointer_classifies_query_change_and_missing_current():
    assert delta._full_rebuild_reason("old-hash", "new-hash", True) == "query_hash_changed"
    assert delta._full_rebuild_reason("same-hash", "same-hash", False) == "missing_prior_state"
    assert delta._full_rebuild_reason(None, "same-hash", True) == "missing_prior_state"
    assert delta._full_rebuild_reason("same-hash", "same-hash", True) is None


def test_batch_id_names_pages_and_headers_without_revision_id():
    pages = [{"requested_url": "https://example.test/works", "works": [_work("W1")], "meta": {}}]
    clock = delta.datetime(2026, 12, 14, 3, 0, tzinfo=delta.UTC)
    batch_id = delta._batch_id(pages, clock)
    page_payload = json.dumps(_work("W1"), sort_keys=True, separators=(",", ":")).encode()
    batch_hash = hashlib.sha256()
    batch_hash.update(pages[0]["requested_url"].encode())
    batch_hash.update(b"\n{}\n\x00page\x00")
    batch_hash.update(page_payload + b"\n")
    digest = batch_hash.hexdigest()[:8]
    assert batch_id == f"b20261214T0300Z-{digest}"
    body = delta._page_tar(batch_id, pages, "q1", "a" * 64, clock.isoformat())
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
        name = archive.getnames()[0]
        member = archive.extractfile(name)
        assert member is not None
        header = json.loads(gzip.decompress(member.read()).splitlines()[0])
    assert name == "00001.jsonl.gz"
    assert header["batch_id"] == batch_id
    assert "revision_id" not in header


def test_revision_id_hashes_the_final_index_body_with_empty_id():
    index = {"schema": "global-revision.v1", "revision_id": "", "batches": []}
    at = delta.datetime(2026, 12, 14, 3, 0, tzinfo=delta.UTC)
    expected_digest = hashlib.sha256(
        (json.dumps(index, sort_keys=True, separators=(",", ":")) + "\n").encode()
    ).hexdigest()[:8]
    assert delta._revision_id("r", index, at) == f"r20261214T0300Z-{expected_digest}"


def test_open_credit_reservations_reconcile_from_cost_log_or_full_reserve(tmp_path):
    log = tmp_path / "usage.jsonl"
    log.write_text(
        json.dumps(
            {
                "record_type": "request",
                "run_id": "logged-run",
                "credits_known": True,
                "credits": 12,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    ledger = {
        "reservations": [
            {
                "run_id": "logged-run",
                "reserved": 20,
                "spent": 0,
                "status": "open",
                "started_at": "2026-12-01T00:00:00Z",
            },
            {
                "run_id": "missing-log",
                "reserved": 7,
                "spent": 0,
                "status": "open",
                "started_at": "2026-12-01T00:00:00Z",
            },
        ]
    }
    rows, spent = delta._reconcile_ledger(ledger, "current-run", log)
    assert [row["status"] for row in rows] == ["closed", "closed"]
    assert [row["spent"] for row in rows] == [12, 7]
    assert set(rows[0]) == {"run_id", "reserved", "spent", "status", "started_at"}
    assert spent == Decimal(19)


def test_region_export_and_works_graph_use_shared_tombstone_reader(tmp_path):
    from atlas.build import global_works_graph, region_export
    from atlas.build.global_graphs import _iter_works

    raw = tmp_path / "repo/data/raw/openalex_global"
    pages = raw / "pages"
    pages.mkdir(parents=True)
    works = [_work("W1"), _work("W3")]
    page_path = pages / "zdelta_b1-abcdef12_00001.jsonl.gz"
    page_path.write_bytes(
        gzip.compress(
            (
                json.dumps({"record_type": "page_header", "batch_id": "b1-abcdef12"})
                + "\n"
                + "\n".join(json.dumps(work) for work in works)
                + "\n"
            ).encode(),
            mtime=0,
        )
    )
    tombstone_path = raw.parent.parent / "interim/global_refresh/tombstones.json"
    tombstone_path.parent.mkdir(parents=True)
    tombstone_path.write_text(
        '{"schema":"global-tombstones.v1","revision_id":"r1","removed":'
        '{"W1":{"reason":"merged","alias_of":"W2"},'
        '"W3":{"reason":"deleted","alias_of":null}}}',
        encoding="utf-8",
    )
    assert region_export._iter_works is _iter_works
    assert global_works_graph._iter_works is _iter_works
    for reader in (region_export._iter_works, global_works_graph._iter_works):
        assert [work["id"] for work in reader(page_path)] == ["https://openalex.org/W2"]


def test_active_work_passes_through_without_tombstones_or_canonical_id():
    work = {"id": "https://openalex.org/w12", "ids": {"openalex": "https://openalex.org/w12"}}
    assert active_work(work, {}) == work
    odd = {"id": "I10-0", "title": "fixture"}
    removed = {"W1": {"reason": "deleted", "alias_of": None}}
    assert active_work(odd, removed) == odd
