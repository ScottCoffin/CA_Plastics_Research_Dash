from __future__ import annotations

import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pyarrow.parquet as pq

from atlas.ingest.global_delta import content_hash
from atlas.ingest.global_partition import build_partition
from atlas.ingest.global_raw import _write_page, query_hash
from atlas.query import load_query_config
from scripts import global_delta_fetch as delta
from scripts import global_store_r2 as store


class MemoryR2:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.metadata: dict[str, dict[str, str]] = {}
        self.writes: list[str] = []
        self.gets: list[str] = []

    def get(self, key: str) -> bytes | None:
        self.gets.append(key)
        return self.objects.get(key)

    def head(self, key: str) -> dict[str, str] | None:
        return self.metadata.get(key)

    def list(self, prefix: str) -> list[str]:
        return sorted(key for key in self.objects if key.startswith(prefix))

    def put(self, key: str, body: bytes, before_put, *, metadata=None) -> None:
        before_put()
        self.objects[key] = body
        self.metadata[key] = {
            "content-length": str(len(body)),
            **{f"x-amz-meta-{name}": value for name, value in (metadata or {}).items()},
        }
        self.writes.append(key)


class FakeOpenAlex:
    def __init__(self, works_by_id: dict[str, dict], *, first: bool):
        self.works_by_id = works_by_id
        self.first = first
        self.calls: list[str] = []

    def rate_limit(self, _key: str) -> dict:
        return {
            "credits_used": 0,
            "credits_remaining": 10_000,
            "daily_remaining_usd": 1,
        }

    def get_json(self, url: str, _key: str) -> dict:
        self.calls.append(url)
        parsed = urlsplit(url)
        if parsed.path.endswith("/works/W1"):
            raise RuntimeError("OpenAlex returned HTTP 404")
        if parsed.path.endswith("/works/W3"):
            return self.works_by_id["W2"]
        filters = parse_qs(parsed.query).get("filter", [""])[0]
        if "ids.openalex:" in filters:
            ids = filters.rsplit("ids.openalex:", 1)[-1].split("|")
            if self.first:
                return {"results": [self.works_by_id["W2"]], "meta": {"count": 1}}
            rows = [self.works_by_id[item] for item in ids if item in self.works_by_id]
            return {"results": rows, "meta": {"count": len(rows)}}
        if "from_publication_date:" in filters:
            rows = [self.works_by_id["W2"], self.works_by_id["W4"]]
            return {"results": rows, "meta": {"count": len(rows), "next_cursor": None}}
        raise AssertionError(f"unexpected OpenAlex URL: {url}")


class SweepOpenAlex:
    def __init__(self, works=None, *, two_pages=False):
        self.works = works or []
        self.two_pages = two_pages
        self.calls = []

    def rate_limit(self, _key):
        return {"credits_used": 0, "credits_remaining": 10_000, "daily_remaining_usd": 1}

    def get_json(self, url, _key):
        self.calls.append(url)
        cursor = parse_qs(urlsplit(url).query).get("cursor", ["*"])[0]
        if self.two_pages:
            if cursor == "*":
                return {"results": self.works[:1], "meta": {"count": 2, "next_cursor": "next"}}
            return {"results": self.works[1:], "meta": {"count": 2}}
        return {"results": self.works, "meta": {"count": len(self.works)}}


def _set_sweep_date(r2, qhash, next_date):
    key = f"shadow/{qhash}/revisions/r20261213T0000Z-seed0001/index.json"
    revision = json.loads(r2.get(key))
    revision["state"]["sweep"] = {
        "cycle_started_at": "2026-12-13T00:00:00+00:00",
        "next_date": next_date,
        "completed_at": None,
    }
    revision["state"]["recheck_cursor"] = "W2"
    revision["state"]["persist_rule"] = "changed"
    r2.objects[key] = (json.dumps(revision) + "\n").encode()


def _work(work_id: str, title: str, *, updated_date: str = "2026-12-13") -> dict:
    return {
        "id": f"https://openalex.org/{work_id}",
        "title": title,
        "publication_year": 2025,
        "publication_date": "2025-04-01",
        "type": "article",
        "language": "en",
        "ids": {"openalex": f"https://openalex.org/{work_id}"},
        "primary_topic": {"id": "https://openalex.org/T1", "display_name": "Plastics"},
        "authorships": [],
        "updated_date": updated_date,
        "is_retracted": False,
        "cited_by_count": 2,
    }


def _inventory() -> list[dict]:
    return [
        {
            "path": "data/raw/openalex_global/pages",
            "kind": "raw",
            "required": True,
            "archive": "raw",
            "why": "synthetic seed pages",
        }
    ]


def _seed_store(tmp_path: Path, config: dict, qhash: str):
    root = tmp_path / "seed-root"
    pages = root / "data/raw/openalex_global/pages"
    pages.mkdir(parents=True)
    header = {
        "record_type": "page_header",
        "schema_version": 1,
        "query_version": config["version"],
        "query_hash": qhash,
        "fetched_utc": "2026-12-02T00:00:00Z",
        "requested_url": "https://api.openalex.org/works?seed",
    }
    _write_page(
        pages / "2025_00001.jsonl.gz",
        header=header,
        works=[_work("W1", "old W1"), _work("W2", "old W2")],
    )
    _write_page(pages / "2025_00002.jsonl.gz", header=header, works=[_work("W3", "old W3")])
    packed = tmp_path / "seed-packed"
    store.pack(root, packed, _inventory(), created_at="2026-12-02T00:00:00Z")
    client = MemoryR2()
    store.upload(
        packed,
        "seed/2026-12-02",
        client,
        apply=True,
        counter_path=tmp_path / "writes.json",
    )
    prior_works = {
        "W1": _work("W1", "old W1"),
        "W2": _work("W2", "old W2"),
        "W3": _work("W3", "old W3"),
    }
    seed_revision = {
        "schema": "global-revision.v1",
        "revision_id": "r20261213T0000Z-seed0001",
        "parent_revision": None,
        "seed_prefix": "seed/2026-12-02",
        "query_hash": qhash,
        "sealed_through": "2026-12-12",
        "completed_cutoff": "2026-12-12",
        "batches": [],
        "credits": {"spent": 0, "reserved": 0},
        "state": {
            "cursors": {},
            "sweep": {},
            "id_hashes": {key: content_hash(value) for key, value in prior_works.items()},
            "updated_dates": {key: value["updated_date"] for key, value in prior_works.items()},
        },
    }
    revision_prefix = f"shadow/{qhash}/revisions/{seed_revision['revision_id']}"
    client.objects[f"{revision_prefix}/index.json"] = (
        json.dumps(seed_revision, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    seed_changes = {
        "schema": "global-changes.v1",
        "revision_id": seed_revision["revision_id"],
        "parent_revision": None,
        "full_rebuild_required": False,
        "reason": None,
        "added": [],
        "updated": [],
        "removed": [],
        "counts": {"added": 0, "updated": 0, "removed": 0},
    }
    changes_body = json.dumps(seed_changes).encode()
    changes_key = f"{revision_prefix}/changes.json"
    client.objects[changes_key] = changes_body
    client.metadata[changes_key] = {
        "content-length": str(len(changes_body)),
        "x-amz-meta-sha256": hashlib.sha256(changes_body).hexdigest(),
    }
    client.objects[f"shadow/{qhash}/CURRENT"] = (seed_revision["revision_id"] + "\n").encode()
    client.objects["shadow/ACTIVE_QUERY"] = (qhash + "\n").encode()
    return client


def _bootstrap_seed(tmp_path: Path, config: dict, state_hash: str):
    root = tmp_path / "bootstrap-seed"
    raw = root / "data/raw/openalex_global"
    pages = raw / "pages"
    pages.mkdir(parents=True)
    _write_page(
        pages / "2025_00001.jsonl.gz",
        header={"record_type": "page_header", "query_hash": state_hash},
        works=[_work("W1", "same"), _work("W2", "seed W2")],
    )
    (raw / "state.json").write_text(
        json.dumps(
            {
                "query_hash": state_hash,
                "slices": {
                    "2025": {
                        "done": True,
                        "high_water_publication_date": "2026-11-24",
                    },
                    "2026": {
                        "done": False,
                        "high_water_publication_date": "2026-12-01",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    packed = tmp_path / "bootstrap-packed"
    entries = [
        {
            "path": "data/raw/openalex_global/pages",
            "kind": "raw",
            "required": True,
            "archive": "openalex-raw",
            "why": "test",
        },
        {
            "path": "data/raw/openalex_global/state.json",
            "kind": "state",
            "required": True,
            "archive": "openalex-state",
            "why": "test",
        },
    ]
    store.pack(root, packed, entries, created_at="2026-12-02T00:00:00Z")
    client = MemoryR2()
    store.upload(
        packed,
        "seed/2026-12-02",
        client,
        apply=True,
        counter_path=tmp_path / "bootstrap-writes.json",
    )
    client.gets.clear()
    return client


class BootstrapOpenAlex:
    def __init__(self):
        self.calls: list[str] = []
        self.works = {
            "W1": _work("W1", "same"),
            "W2": _work("W2", "current W2"),
            "W4": _work("W4", "new W4"),
        }

    def rate_limit(self, _key: str) -> dict:
        return {"credits_used": 0, "credits_remaining": 10_000, "daily_remaining_usd": 10}

    def get_json(self, url: str, _key: str) -> dict:
        self.calls.append(url)
        filters = parse_qs(urlsplit(url).query).get("filter", [""])[0]
        if "ids.openalex:" in filters:
            ids = filters.rsplit("ids.openalex:", 1)[-1].split("|")
            rows = [self.works[item] for item in ids if item in self.works]
            return {"results": rows, "meta": {"count": len(rows)}}
        if "from_publication_date:" in filters:
            return {"results": list(self.works.values()), "meta": {"count": 3}}
        raise AssertionError(f"unexpected OpenAlex URL: {url}")


class RotatingRecheckOpenAlex:
    def __init__(self):
        self.calls: list[list[str]] = []

    def rate_limit(self, _key: str) -> dict:
        return {"credits_used": 0, "credits_remaining": 10_000, "daily_remaining_usd": 10}

    def get_json(self, url: str, _key: str) -> dict:
        filters = parse_qs(urlsplit(url).query).get("filter", [""])[0]
        ids = filters.rsplit("ids.openalex:", 1)[-1].split("|")
        self.calls.append(ids)
        rows = [_work(work_id, f"prior {work_id}") for work_id in ids]
        return {"results": rows, "meta": {"count": len(rows)}}


class PersistRecheckOpenAlex:
    def __init__(self, rows: dict[str, dict], *, singleton_rows=None):
        self.rows = rows
        self.singleton_rows = singleton_rows or {}
        self.calls: list[str] = []

    def rate_limit(self, _key: str) -> dict:
        return {"credits_used": 0, "credits_remaining": 10_000, "daily_remaining_usd": 10}

    def get_json(self, url: str, _key: str) -> dict:
        self.calls.append(url)
        parsed = urlsplit(url)
        if parsed.path.startswith("/works/") and parsed.path != "/works":
            work_id = parsed.path.rsplit("/", 1)[-1]
            row = self.singleton_rows.get(work_id)
            if row is None:
                raise RuntimeError("OpenAlex returned HTTP 404")
            return row
        ids = (
            parse_qs(parsed.query).get("filter", [""])[0].rsplit("ids.openalex:", 1)[-1].split("|")
        )
        rows = [self.rows[work_id] for work_id in ids if work_id in self.rows]
        return {"results": rows, "meta": {"count": len(rows)}}


def test_seed_bootstrap_window_classifies_changes_and_second_run_uses_current(
    tmp_path, monkeypatch
):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _bootstrap_seed(tmp_path, config, qhash)
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    monkeypatch.delenv("OPENALEX_API_KEY_ALT", raising=False)
    now = delta.datetime(2026, 12, 8, 3, 0, tzinfo=delta.UTC)
    dry = delta.run_delta(
        max_credits=100,
        dry_run=True,
        openalex=BootstrapOpenAlex(),
        r2=r2,
        now=now,
    )
    assert dry["from"] == "2026-10-25"
    assert dry["through"] == "2026-12-07"
    assert dry["full_rebuild_required"] is False
    assert dry["bootstrap"] == "seed"
    # A dry run reads LATEST, the seed index and only the state archive (no raw pages).
    assert len([key for key in r2.gets if key.startswith("seed/")]) == 3
    archives = [key for key in r2.gets if key.startswith("seed/2026-12-02/archives/")]
    assert len(archives) == 1 and "openalex-state-" in archives[0]

    r2.gets.clear()
    result = delta.run_delta(
        max_credits=100,
        openalex=BootstrapOpenAlex(),
        r2=r2,
        now=now,
        usage_log=tmp_path / "bootstrap-usage.jsonl",
    )
    assert len(r2.gets) == 27
    assert result["changes"]["parent_revision"] is None
    assert result["changes"]["added"] == ["W4"]
    assert result["changes"]["updated"] == ["W2"]
    assert result["changes"]["removed"] == []
    revision = store.revision_index(r2, qhash)
    # The seed is consistent with its own hashes, so a bootstrap persists only changed works.
    assert revision["state"]["persist_rule"] == "changed"
    assert revision["seed_prefix"] == "seed/2026-12-02"
    assert revision["completed_cutoff"] == "2026-12-07"

    r2.gets.clear()
    next_dry = delta.run_delta(
        max_credits=100,
        dry_run=True,
        openalex=BootstrapOpenAlex(),
        r2=r2,
        now=delta.datetime(2026, 12, 9, 3, 0, tzinfo=delta.UTC),
    )
    assert next_dry["from"] == "2026-11-07"
    assert next_dry["bootstrap"] is None
    assert next_dry["full_rebuild_required"] is False
    assert not any(key.startswith("seed/2026-12-02/") for key in r2.gets)


def test_seed_query_hash_mismatch_and_missing_seed_dry_run_reasons(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    mismatch = _bootstrap_seed(tmp_path, config, "different-query")
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    now = delta.datetime(2026, 12, 8, 3, 0, tzinfo=delta.UTC)
    changed = delta.run_delta(
        max_credits=100,
        dry_run=True,
        openalex=BootstrapOpenAlex(),
        r2=mismatch,
        now=now,
    )
    assert changed["from"] == "2026-12-07"
    assert changed["full_rebuild_required"] is True
    assert changed["bootstrap"] is None

    class NoSeed(MemoryR2):
        pass

    missing = delta.run_delta(
        max_credits=100,
        dry_run=True,
        openalex=BootstrapOpenAlex(),
        r2=NoSeed(),
        now=now,
    )
    assert missing["from"] == "2026-12-07"
    assert missing["full_rebuild_required"] is True
    assert missing["bootstrap"] is None


def _install_recheck_ids(r2, qhash: str, ids: list[str], cursor: str | None = None):
    revision_key = f"shadow/{qhash}/revisions/r20261213T0000Z-seed0001/index.json"
    revision = json.loads(r2.get(revision_key))
    state = revision["state"]
    state["id_hashes"] = {
        work_id: content_hash(_work(work_id, f"prior {work_id}")) for work_id in ids
    }
    state["updated_dates"] = {work_id: "2026-12-13" for work_id in ids}
    if cursor is not None:
        state["recheck_cursor"] = cursor
    r2.objects[revision_key] = (
        json.dumps(revision, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _run_recheck(r2, monkeypatch, tmp_path, now, *, max_credits=1):
    client = RotatingRecheckOpenAlex()
    result = delta.run_delta(
        max_credits=max_credits,
        openalex=client,
        r2=r2,
        now=now,
        usage_log=tmp_path / f"usage-{now.strftime('%H%M%S')}.jsonl",
    )
    revision = store.revision_index(r2, query_hash(load_query_config(delta.DEFAULT_CONFIG)))
    return client, result, revision


def _batch_works(r2, revision):
    assert len(revision["batches"]) == 1
    body = r2.get(revision["batches"][0]["key"])
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
        pages = []
        for name in archive.getnames():
            member = archive.extractfile(name)
            assert member is not None
            lines = gzip.decompress(member.read()).splitlines()
            pages.append((json.loads(lines[0]), [json.loads(line) for line in lines[1:]]))
    return pages


def test_legacy_recheck_heals_unchanged_rows_and_partition_uses_new_content(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    monkeypatch.delenv("OPENALEX_API_KEY_ALT", raising=False)
    monkeypatch.setattr(delta, "_date_chunks", lambda *_args: [])
    rows = {
        "W1": _work("W1", "old W1"),
        "W2": _work("W2", "new W2"),
        "W3": _work("W3", "old W3"),
    }
    client = PersistRecheckOpenAlex(rows)
    result = delta.run_delta(
        max_credits=1,
        openalex=client,
        r2=r2,
        now=delta.datetime(2026, 12, 14, 3, tzinfo=delta.UTC),
        usage_log=tmp_path / "usage-legacy.jsonl",
    )
    prefix = f"shadow/{qhash}"
    revision = store.revision_index(r2, qhash)
    pages = _batch_works(r2, revision)
    all_rows = [work for _, works in pages for work in works]
    assert [work["id"].rsplit("/", 1)[-1] for work in all_rows] == ["W1", "W2", "W3"]
    assert len({work["id"] for work in all_rows}) == len(all_rows)
    assert all(
        parse_qs(urlsplit(header["requested_url"]).query)["filter"][0].startswith("ids.openalex:")
        for header, _ in pages
    )
    assert result["changes"]["updated"] == ["W2"]
    assert revision["state"]["persist_rule"] == "heal-legacy"

    dest = tmp_path / "legacy-restored"
    store._restore_revision(dest, qhash, "CURRENT", r2, _inventory())
    partition = build_partition(dest / "data/raw/openalex_global", dest / "data/processed/global")
    works = {row["work_id"]: row for row in pq.read_table(partition.works_path).to_pylist()}
    assert works["W2"]["title"] == "new W2"
    assert prefix in revision["batches"][0]["key"]


def test_post_fix_recheck_persists_only_changed_rows_and_merge_target(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    revision_key = f"shadow/{qhash}/revisions/r20261213T0000Z-seed0001/index.json"
    seed_revision = json.loads(r2.get(revision_key))
    seed_revision["state"]["recheck_cursor"] = "W1"
    r2.objects[revision_key] = (
        json.dumps(seed_revision, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    monkeypatch.delenv("OPENALEX_API_KEY_ALT", raising=False)
    monkeypatch.setattr(delta, "_date_chunks", lambda *_args: [])
    rows = {
        "W1": _work("W1", "new W1"),
        "W2": _work("W2", "old W2"),
    }
    client = PersistRecheckOpenAlex(rows, singleton_rows={"W3": _work("W4", "merged target W4")})
    result = delta.run_delta(
        max_credits=1,
        openalex=client,
        r2=r2,
        now=delta.datetime(2026, 12, 14, 3, tzinfo=delta.UTC),
        usage_log=tmp_path / "usage-postfix.jsonl",
    )
    revision = store.revision_index(r2, qhash)
    pages = _batch_works(r2, revision)
    all_rows = [work for _, works in pages for work in works]
    assert sorted(work["id"].rsplit("/", 1)[-1] for work in all_rows) == ["W1", "W4"]
    assert len({work["id"] for work in all_rows}) == len(all_rows)
    assert result["changes"]["updated"] == ["W1"]
    assert result["changes"]["added"] == ["W4"]
    assert result["changes"]["removed"] == [{"id": "W3", "reason": "merged", "alias_of": "W4"}]
    assert revision["state"]["persist_rule"] == "changed"
    assert any(header["requested_url"].endswith("/works/W3") for header, _ in pages)


def test_capped_prior_id_rechecks_rotate_and_persist_cursor(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    ids = [f"W{number:03d}" for number in range(250)]
    _install_recheck_ids(r2, qhash, ids)
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    monkeypatch.delenv("OPENALEX_API_KEY_ALT", raising=False)
    monkeypatch.setattr(delta, "_date_chunks", lambda *_args: [])

    first_client, first, first_revision = _run_recheck(
        r2, monkeypatch, tmp_path, delta.datetime(2026, 12, 14, 3, tzinfo=delta.UTC)
    )
    second_client, second, second_revision = _run_recheck(
        r2, monkeypatch, tmp_path, delta.datetime(2026, 12, 15, 3, tzinfo=delta.UTC)
    )

    assert first_client.calls == [ids[:100]]
    assert second_client.calls == [ids[100:200]]
    assert first["recheck"] == {
        "checked": 100,
        "total": 250,
        "start": ids[0],
        "wrapped": False,
    }
    assert first["status"] == second["status"] == "committed"
    assert len(first_revision["batches"]) == 1
    assert second_revision["batches"] == []
    first_pages = _batch_works(r2, first_revision)
    first_rows = [work for _, works in first_pages for work in works]
    assert len(first_rows) == 100
    assert (
        first["changes"]["counts"]
        == second["changes"]["counts"]
        == {
            "added": 0,
            "updated": 0,
            "removed": 0,
        }
    )
    assert second["recheck"] == {
        "checked": 100,
        "total": 250,
        "start": ids[100],
        "wrapped": False,
    }
    assert first_revision["state"]["recheck_cursor"] == ids[100]
    assert second_revision["state"]["recheck_cursor"] == ids[200]


def test_prior_id_recheck_wraps_and_full_coverage_returns_to_start(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    ids = [f"W{number:03d}" for number in range(250)]
    _install_recheck_ids(r2, qhash, ids, cursor=ids[200])
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    monkeypatch.delenv("OPENALEX_API_KEY_ALT", raising=False)
    monkeypatch.setattr(delta, "_date_chunks", lambda *_args: [])

    client, result, revision = _run_recheck(
        r2,
        monkeypatch,
        tmp_path,
        delta.datetime(2026, 12, 14, 3, tzinfo=delta.UTC),
        max_credits=3,
    )
    assert client.calls == [ids[200:] + ids[:50], ids[50:150], ids[150:200]]
    assert result["recheck"] == {
        "checked": 250,
        "total": 250,
        "start": ids[200],
        "wrapped": True,
    }
    assert revision["state"]["recheck_cursor"] == ids[200]


def test_bootstrap_recheck_cursor_defaults_to_first_prior_id(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    ids = [f"W{number:03d}" for number in range(250)]
    _install_recheck_ids(r2, qhash, ids)
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    monkeypatch.delenv("OPENALEX_API_KEY_ALT", raising=False)
    monkeypatch.setattr(delta, "_date_chunks", lambda *_args: [])

    client, result, _revision = _run_recheck(
        r2, monkeypatch, tmp_path, delta.datetime(2026, 12, 14, 3, tzinfo=delta.UTC), max_credits=3
    )
    assert client.calls == [ids[:100], ids[100:200], ids[200:]]
    assert result["recheck"] == {
        "checked": 250,
        "total": 250,
        "start": ids[0],
        "wrapped": False,
    }


def test_delta_produces_revision_restores_partitions_and_replays_safely(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    monkeypatch.delenv("OPENALEX_API_KEY_ALT", raising=False)
    now = delta.datetime(2026, 12, 14, 3, 0, tzinfo=delta.UTC)
    changed = {
        "W1": _work("W1", "old W1"),
        "W2": _work("W2", "new W2"),
        "W3": _work("W3", "old W3"),
        "W4": _work("W4", "new W4"),
    }
    first_client = FakeOpenAlex(changed, first=True)
    writes_before_delta = len(r2.writes)
    result = delta.run_delta(
        max_credits=100,
        openalex=first_client,
        r2=r2,
        now=now,
        usage_log=tmp_path / "usage.jsonl",
    )
    prefix = f"shadow/{qhash}"
    revision_id = result["revision_id"]
    revision_bytes = r2.get(f"{prefix}/revisions/{revision_id}/index.json")
    changes_bytes = r2.get(f"{prefix}/revisions/{revision_id}/changes.json")
    revision = json.loads(revision_bytes)
    assert revision["seed_prefix"] == "seed/2026-12-02"
    changes = json.loads(changes_bytes)
    assert set(revision) == {
        "schema",
        "revision_id",
        "parent_revision",
        "seed_prefix",
        "query_hash",
        "sealed_through",
        "completed_cutoff",
        "batches",
        "credits",
        "state",
    }
    assert revision["schema"] == "global-revision.v1"
    assert revision["revision_id"] == revision_id
    assert delta._revision_id("r", revision, now) == revision_id
    assert revision["parent_revision"] == "r20261213T0000Z-seed0001"
    assert revision["query_hash"] == qhash
    assert revision["sealed_through"] == "2026-12-13"
    assert revision["completed_cutoff"] == "2026-12-13"
    assert len(revision["batches"]) == 1
    assert revision["credits"]["spent"] <= revision["credits"]["reserved"] <= 100
    assert set(revision["state"]) >= {"cursors", "sweep", "id_hashes"}
    assert changes == {
        "schema": "global-changes.v1",
        "revision_id": revision_id,
        "parent_revision": "r20261213T0000Z-seed0001",
        "full_rebuild_required": False,
        "reason": None,
        "added": ["W4"],
        "updated": ["W2"],
        "removed": [
            {"id": "W1", "reason": "deleted", "alias_of": None},
            {"id": "W3", "reason": "merged", "alias_of": "W2"},
        ],
        "counts": {"added": 1, "updated": 1, "removed": 2},
    }
    assert r2.get(f"{prefix}/PENDING") == (revision_id + "\n").encode()
    assert r2.get(f"{prefix}/CURRENT") == (revision_id + "\n").encode()
    assert r2.get("shadow/ACTIVE_QUERY") == (qhash + "\n").encode()
    batch_key = revision["batches"][0]["key"]
    assert batch_key in r2.list(f"{prefix}/batches/")
    assert len(r2.list(f"{prefix}/batches/")) == 1
    pointer_writes = [
        key
        for key in r2.writes[writes_before_delta:]
        if key in {f"{prefix}/PENDING", f"{prefix}/CURRENT", "shadow/ACTIVE_QUERY"}
    ]
    assert pointer_writes == [
        f"{prefix}/PENDING",
        f"{prefix}/CURRENT",
        "shadow/ACTIVE_QUERY",
    ]

    dest = tmp_path / "restored"
    store._restore_revision(dest, qhash, "CURRENT", r2, _inventory())
    pages = dest / "data/raw/openalex_global/pages"
    page_names = sorted(path.name for path in pages.glob("*.jsonl.gz"))
    assert page_names[:2] == ["2025_00001.jsonl.gz", "2025_00002.jsonl.gz"]
    assert page_names[2:] and all(name.startswith("zdelta_") for name in page_names[2:])
    tombstones = json.loads(
        (dest / "data/interim/global_refresh/tombstones.json").read_text(encoding="utf-8")
    )
    assert tombstones["removed"] == {
        "W1": {"reason": "deleted", "alias_of": None},
        "W3": {"reason": "merged", "alias_of": "W2"},
    }
    assert json.loads(
        (dest / "data/interim/global_refresh/changes.json").read_text(encoding="utf-8")
    ) == {**changes, "base_revision": None}
    partition = build_partition(dest / "data/raw/openalex_global", dest / "data/processed/global")
    works = {row["work_id"]: row for row in pq.read_table(partition.works_path).to_pylist()}
    assert sorted(works) == ["W2", "W4"]
    assert works["W2"]["title"] == "new W2"
    assert works["W4"]["title"] == "new W4"

    replay_client = FakeOpenAlex(changed, first=False)
    replay = delta.run_delta(
        max_credits=100,
        openalex=replay_client,
        r2=r2,
        now=now,
        usage_log=tmp_path / "usage.jsonl",
    )
    # A content-identical run closes its credit row without publishing another revision/batch.
    assert replay["status"] == "no_changes"
    assert replay["revision_id"] == revision_id
    replay_changes = replay["changes"]
    assert replay_changes["full_rebuild_required"] is False
    assert replay_changes["added"] == replay_changes["updated"] == replay_changes["removed"] == []
    assert replay_changes["counts"] == {"added": 0, "updated": 0, "removed": 0}
    assert r2.get(f"{prefix}/CURRENT") == (revision_id + "\n").encode()
    assert len(r2.list(f"{prefix}/batches/")) == 1
    store._restore_revision(dest, qhash, "CURRENT", r2, _inventory())
    assert sorted(path.name for path in pages.glob("*.jsonl.gz")) == page_names
    assert len(r2.list(f"{prefix}/batches/")) == 1


class RepeatedWindowRowOpenAlex(BootstrapOpenAlex):
    """Cursor paging returned W4 twice with differing payloads (an update mid-run)."""

    def get_json(self, url: str, _key: str) -> dict:
        filters = parse_qs(urlsplit(url).query).get("filter", [""])[0]
        if "from_publication_date:" in filters:
            self.calls.append(url)
            rows = [self.works["W1"], self.works["W2"], _work("W4", "first W4"), self.works["W4"]]
            return {"results": rows, "meta": {"count": len(rows)}}
        return super().get_json(url, _key)


def test_repeated_window_row_with_new_payload_is_persisted_once(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _bootstrap_seed(tmp_path, config, qhash)
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    monkeypatch.delenv("OPENALEX_API_KEY_ALT", raising=False)
    result = delta.run_delta(
        max_credits=100,
        openalex=RepeatedWindowRowOpenAlex(),
        r2=r2,
        now=delta.datetime(2026, 12, 8, 3, 0, tzinfo=delta.UTC),
        usage_log=tmp_path / "repeat-usage.jsonl",
    )
    assert result["changes"]["added"] == ["W4"]
    revision = store.revision_index(r2, qhash)
    rows = [
        work
        for _header, works in _batch_works(r2, revision)
        for work in works
        if work["id"].endswith("/W4")
    ]
    assert len(rows) == 1
    assert rows[0]["title"] == "new W4"


def test_sweep_resumes_completes_and_waits_90_days(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    _set_sweep_date(r2, qhash, "1901-01-10")
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    first = delta.run_sweep(
        max_credits=10,
        openalex=SweepOpenAlex([_work("W4", "new W4")]),
        r2=r2,
        now=delta.datetime(2026, 12, 13, tzinfo=delta.UTC),
        usage_log=tmp_path / "sweep-usage.jsonl",
    )
    first_revision = store.revision_index(r2, qhash)
    assert first["status"] == "sweep_progress"
    assert first["changes"]["added"] == ["W4"]
    assert first_revision["completed_cutoff"] == "2026-12-12"
    assert first_revision["state"]["sweep"]["next_date"] == "1900-01-10"
    assert first_revision["state"]["recheck_cursor"] == "W2"
    assert first_revision["state"]["persist_rule"] == "changed"
    assert _batch_works(r2, first_revision)[0][1] == [_work("W4", "new W4")]
    second_client = SweepOpenAlex([_work("W2", "old W2")])
    second = delta.run_sweep(
        max_credits=10,
        openalex=second_client,
        r2=r2,
        now=delta.datetime(2026, 12, 14, tzinfo=delta.UTC),
        usage_log=tmp_path / "sweep-usage.jsonl",
    )
    second_revision = store.revision_index(r2, qhash)
    assert second["status"] == "sweep_complete"
    assert second["changes"]["removed"] == []
    assert second_revision["batches"] == []
    assert second_revision["state"]["sweep"]["completed_at"]
    assert second_revision["state"]["id_hashes"]["W1"]
    assert second_revision["state"]["id_hashes"]["W3"]
    assert "1900-01-01" in second_client.calls[0]
    restored = tmp_path / "sweep-restored"
    store._restore_revision(restored, qhash, "CURRENT", r2, _inventory())
    partition = build_partition(
        restored / "data/raw/openalex_global", restored / "data/processed/global"
    )
    restored_ids = {row["work_id"] for row in pq.read_table(partition.works_path).to_pylist()}
    assert restored_ids == {"W1", "W2", "W3", "W4"}
    restored_changes = json.loads(
        (restored / "data/interim/global_refresh/changes.json").read_text()
    )
    assert restored_changes["added"] == ["W4"]
    assert restored_changes["removed"] == []
    no_request = SweepOpenAlex()
    paused = delta.run_sweep(
        max_credits=10,
        openalex=no_request,
        r2=r2,
        now=delta.datetime(2027, 3, 13, tzinfo=delta.UTC),
    )
    assert paused["status"] == "sweep_complete"
    assert no_request.calls == []
    new_cycle = delta.run_sweep(
        max_credits=10,
        openalex=SweepOpenAlex(),
        r2=r2,
        now=delta.datetime(2027, 3, 14, tzinfo=delta.UTC),
    )
    assert new_cycle["status"] == "sweep_progress"
    assert store.revision_index(r2, qhash)["state"]["sweep"]["next_date"] == "2026-10-13"


def test_sweep_discards_partial_range_and_preserves_weekly_allowance(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    _set_sweep_date(r2, qhash, "1900-01-03")
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    old_parent = store.revision_index(r2, qhash)["revision_id"]
    first = SweepOpenAlex([_work("W4", "new W4"), _work("W5", "new W5")], two_pages=True)
    capped = delta.run_sweep(
        max_credits=10,
        openalex=first,
        r2=r2,
        now=delta.datetime(2026, 12, 13, tzinfo=delta.UTC),
        usage_log=tmp_path / "sweep-usage.jsonl",
    )
    assert capped["status"] == "sweep_capped"
    assert capped["credits"] == 10
    assert len(first.calls) == 1
    assert store.revision_index(r2, qhash)["revision_id"] == old_parent
    second = delta.run_sweep(
        max_credits=20,
        openalex=SweepOpenAlex(first.works, two_pages=True),
        r2=r2,
        now=delta.datetime(2026, 12, 14, tzinfo=delta.UTC),
        usage_log=tmp_path / "sweep-usage.jsonl",
    )
    assert second["credits"] == 20
    assert second["status"] == "sweep_complete"
    assert second["changes"]["added"] == ["W4", "W5"]
    week = delta.datetime(2026, 12, 14, tzinfo=delta.UTC).date().isocalendar()
    ledger_key = f"shadow/{qhash}/credits/{week.year}-W{week.week:02d}.json"
    rows = json.loads(r2.get(ledger_key))["reservations"]
    assert rows[-1]["label"] == "sweep"
    assert delta._reconcile_ledger({"reservations": rows}, "next", tmp_path / "none")[1] == 0


def test_normal_after_sweep_keeps_progress_and_real_cutoff(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    _set_sweep_date(r2, qhash, "1901-01-10")
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    delta.run_sweep(
        max_credits=10,
        openalex=SweepOpenAlex(),
        r2=r2,
        now=delta.datetime(2026, 12, 13, tzinfo=delta.UTC),
    )
    sweep_state = store.revision_index(r2, qhash)["state"]["sweep"]
    normal_client = FakeOpenAlex(
        {"W2": _work("W2", "old W2"), "W4": _work("W4", "new W4")}, first=False
    )
    delta.run_delta(
        max_credits=100,
        openalex=normal_client,
        r2=r2,
        now=delta.datetime(2026, 12, 15, tzinfo=delta.UTC),
        usage_log=tmp_path / "normal-usage.jsonl",
    )
    revision = store.revision_index(r2, qhash)
    assert revision["state"]["sweep"] == sweep_state
    assert revision["completed_cutoff"] == "2026-12-14"
    assert any("2026-11-12" in url for url in normal_client.calls)
    cursor_after_normal = revision["state"]["recheck_cursor"]
    delta.run_sweep(
        max_credits=10,
        openalex=SweepOpenAlex(),
        r2=r2,
        now=delta.datetime(2026, 12, 16, tzinfo=delta.UTC),
    )
    assert store.revision_index(r2, qhash)["state"]["recheck_cursor"] == cursor_after_normal


def test_sweep_not_ready_makes_no_paid_request(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    r2.objects["shadow/ACTIVE_QUERY"] = b"different\n"
    client = SweepOpenAlex()
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    result = delta.run_sweep(max_credits=10, openalex=client, r2=r2)
    assert result == {"status": "sweep_not_ready", "reason": "query_hash_changed"}
    assert client.calls == []
    r2.objects["shadow/ACTIVE_QUERY"] = (qhash + "\n").encode()
    r2.objects.pop(f"shadow/{qhash}/CURRENT")
    missing = delta.run_sweep(max_credits=10, openalex=client, r2=r2)
    assert missing == {"status": "sweep_not_ready", "reason": "missing_prior_revision"}
    assert client.calls == []


def test_sweep_interruption_keeps_reservation(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    _set_sweep_date(r2, qhash, "1900-01-03")
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")

    class Interrupted(SweepOpenAlex):
        def get_json(self, url, key):
            if self.calls:
                raise RuntimeError("interrupted")
            return super().get_json(url, key)

    client = Interrupted([_work("W4", "new W4"), _work("W5", "new W5")], two_pages=True)
    import pytest

    with pytest.raises(RuntimeError, match="interrupted"):
        delta.run_sweep(
            max_credits=20,
            openalex=client,
            r2=r2,
            now=delta.datetime(2026, 12, 14, tzinfo=delta.UTC),
            usage_log=tmp_path / "missing-usage.jsonl",
        )
    week = delta.datetime(2026, 12, 14, tzinfo=delta.UTC).date().isocalendar()
    ledger_key = f"shadow/{qhash}/credits/{week.year}-W{week.week:02d}.json"
    row = json.loads(r2.get(ledger_key))["reservations"][-1]
    assert row["status"] == "open"
    assert row["reserved"] == 20
    assert row["label"] == "sweep"


def test_sweep_initial_partial_range_saves_cycle_start(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")
    client = SweepOpenAlex([_work("W4", "new W4"), _work("W5", "new W5")], two_pages=True)
    result = delta.run_sweep(
        max_credits=10,
        openalex=client,
        r2=r2,
        now=delta.datetime(2026, 12, 13, tzinfo=delta.UTC),
    )
    revision = store.revision_index(r2, qhash)
    assert result["status"] == "sweep_capped"
    assert revision["batches"] == []
    assert revision["state"]["sweep"] == {
        "cycle_started_at": "2026-12-13T00:00:00+00:00",
        "next_date": "2026-11-12",
        "completed_at": None,
    }
    assert "W4" not in revision["state"]["id_hashes"]
    no_capacity = SweepOpenAlex()
    assert delta.run_sweep(max_credits=9, openalex=no_capacity, r2=r2)["status"] == (
        "sweep_no_capacity"
    )
    assert no_capacity.calls == []


def test_sweep_saves_finished_ranges_before_a_failed_request(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    _set_sweep_date(r2, qhash, "1902-01-10")
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")

    class FailsSecond(SweepOpenAlex):
        def get_json(self, url, key):
            if self.calls:
                raise RuntimeError("HTTP 503")
            return super().get_json(url, key)

    result = delta.run_sweep(
        max_credits=100,
        openalex=FailsSecond([_work("W4", "new W4")]),
        r2=r2,
        now=delta.datetime(2026, 12, 14, tzinfo=delta.UTC),
        usage_log=tmp_path / "sweep-usage.jsonl",
    )
    assert (result["status"], result["stopped"]) == ("sweep_progress", "HTTP 503")
    assert result["changes"]["added"] == ["W4"]
    revision = store.revision_index(r2, qhash)
    assert revision["state"]["sweep"]["next_date"] == "1901-01-10"


def test_sweep_does_not_buy_the_empty_page_after_the_last_work(tmp_path, monkeypatch):
    config = load_query_config(delta.DEFAULT_CONFIG)
    qhash = query_hash(config)
    r2 = _seed_store(tmp_path, config, qhash)
    _set_sweep_date(r2, qhash, "1900-01-03")
    monkeypatch.setenv("OPENALEX_API_KEY", "fake-primary")

    class AlwaysCursor(SweepOpenAlex):
        def get_json(self, url, key):
            body = super().get_json(url, key)
            body["meta"]["next_cursor"] = "more"
            return body

    client = AlwaysCursor([_work("W4", "new W4")])
    result = delta.run_sweep(
        max_credits=100,
        openalex=client,
        r2=r2,
        now=delta.datetime(2026, 12, 14, tzinfo=delta.UTC),
        usage_log=tmp_path / "sweep-usage.jsonl",
    )
    assert result["status"] == "sweep_complete"
    assert len(client.calls) == 1
