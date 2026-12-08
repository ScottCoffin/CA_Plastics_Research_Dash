from __future__ import annotations

import hashlib
import json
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
    assert (
        json.loads((dest / "data/interim/global_refresh/changes.json").read_text(encoding="utf-8"))
        == changes
    )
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
