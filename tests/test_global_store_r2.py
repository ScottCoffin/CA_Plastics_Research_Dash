from __future__ import annotations

import gzip
import hashlib
import io
import json
import tarfile
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml

from atlas.publish import r2
from scripts import global_store_r2 as store


class FakeR2:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.metadata: dict[str, dict[str, str]] = {}
        self.writes = 0

    def get(self, key: str) -> bytes | None:
        return self.objects.get(key)

    def head(self, key: str) -> dict[str, str] | None:
        return self.metadata.get(key)

    def put(self, key: str, body: bytes, before_put, *, metadata=None) -> None:
        before_put()
        self.objects[key] = body
        self.metadata[key] = {
            "content-length": str(len(body)),
            **{f"x-amz-meta-{name}": value for name, value in (metadata or {}).items()},
        }
        self.writes += 1

    def list_keys(self, prefix: str, before_request):
        before_request()
        return [(key, None) for key in sorted(self.objects) if key.startswith(prefix)]

    def delete(self, key: str, before_request) -> None:
        before_request()
        self.objects.pop(key, None)
        self.metadata.pop(key, None)


@pytest.fixture
def fixture_tree(tmp_path):
    root = tmp_path / "repo"
    raw = root / "data/raw/openalex_global/pages"
    raw.mkdir(parents=True)
    (raw / "page-0001.jsonl.gz").write_bytes(gzip.compress(b'{"id":"W1"}\n', mtime=0))
    (root / "data/interim/ambassador_domains").mkdir(parents=True)
    (root / "data/interim/ambassador_domains/ror.json").write_text("{}\n", encoding="utf-8")
    entries = [
        {
            "path": "data/raw/openalex_global/pages",
            "kind": "raw",
            "required": True,
            "archive": "raw",
            "why": "fixture",
        },
        {
            "path": "data/interim/ambassador_domains",
            "kind": "cache",
            "required": True,
            "archive": "cache",
            "why": "fixture",
        },
    ]
    return root, entries


def test_pack_upload_restore_verify_round_trip_and_resumable(fixture_tree, tmp_path):
    root, entries = fixture_tree
    one, two = tmp_path / "one", tmp_path / "two"
    index1 = store.pack(root, one, entries, created_at="2026-12-01T00:00:00Z")
    index2 = store.pack(root, two, entries, created_at="2026-12-01T00:00:00Z")
    assert index1 == index2
    assert {p.name: p.read_bytes() for p in one.glob("*.tar.gz")} == {
        p.name: p.read_bytes() for p in two.glob("*.tar.gz")
    }

    client = FakeR2()
    plan = store.upload(one, "seed/2026-12-01", None)
    assert plan[0] == 4 and plan[1] > 0 and plan[2] == 0
    assert client.writes == 0
    plan, size, writes = store.upload(
        one, "seed/2026-12-01", client, apply=True, counter_path=tmp_path / "counter.json"
    )
    assert plan == writes == 4  # Two archives, index, and LATEST.
    assert size > 0
    assert client.writes == 4
    second = store.upload(
        one, "seed/2026-12-01", client, apply=True, counter_path=tmp_path / "counter.json"
    )
    assert second == (0, 0, 0)
    dest = tmp_path / "restored"
    downloaded, _ = store.restore(dest, "latest", client, entries)
    assert downloaded > 0
    assert (
        store.verify(dest, json.loads((dest / ".global_store/index.json").read_text()), entries)
        == 2
    )
    for name, *_ in store._member_digests(root, entries):
        assert (dest / name).read_bytes() == (root / name).read_bytes()


def test_archive_tampering_is_detected(fixture_tree, tmp_path):
    root, entries = fixture_tree
    packed = tmp_path / "packed"
    store.pack(root, packed, entries)
    client = FakeR2()
    store.upload(packed, "seed/test", client, apply=True, counter_path=tmp_path / "counter")
    key = next(key for key in client.objects if "/archives/" in key)
    client.objects[key] += b"tampered"
    with pytest.raises(ValueError, match="Archive checksum mismatch"):
        store.restore(tmp_path / "dest", "seed/test", client, entries)


def test_required_path_without_index_member_is_rejected(fixture_tree, tmp_path):
    _, entries = fixture_tree
    with pytest.raises(ValueError, match="Required inventory path is absent from the index"):
        store.verify(
            tmp_path,
            {"schema": store.SCHEMA, "members": {}},
            entries,
        )


def test_traversal_member_rejected(fixture_tree, tmp_path):
    _, entries = fixture_tree
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        info = tarfile.TarInfo("../escape.txt")
        info.size = 4
        archive.addfile(info, io.BytesIO(b"oops"))
    body = output.getvalue()
    archive_name = "raw-001.tar.gz"
    index = {
        "schema": store.SCHEMA,
        "archives": {
            archive_name: {"sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
        },
        "members": {"../escape.txt": {"sha256": hashlib.sha256(b"oops").hexdigest(), "bytes": 4}},
    }
    client = FakeR2()
    client.objects["seed/test/index.json"] = json.dumps(index).encode()
    client.objects[f"seed/test/archives/{archive_name}"] = body
    with pytest.raises(ValueError, match="Unsafe inventory member"):
        store.restore(tmp_path / "dest", "seed/test", client, entries)
    assert not (tmp_path / "escape.txt").exists()


def test_inventory_check_fails_for_missing_required_input(tmp_path, capsys):
    root = tmp_path / "empty"
    root.mkdir()
    inventory_path = tmp_path / "inventory.yml"
    inventory_path.write_text(
        yaml.safe_dump(
            {
                "schema": "global-store-inventory.v1",
                "entries": [
                    {
                        "path": "data/raw/openalex_global/pages",
                        "kind": "raw",
                        "required": True,
                        "archive": "raw",
                        "why": "fixture",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    assert (
        store.main(
            ["--inventory-file", str(inventory_path), "inventory", "--check", "--root", str(root)]
        )
        == 1
    )
    assert "required paths missing: 1" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("path", "floor_value"),
    [
        ("data/interim/region_author_metrics.json", 70000),
        ("data/interim/global_author_metrics.json", 50000),
    ],
)
def test_metric_author_floors_at_pack_and_verify(tmp_path, path, floor_value):
    entry = {
        "path": path,
        "kind": "metrics",
        "required": True,
        "archive": "metrics",
        "why": "test",
        "min_records": floor_value,
    }
    root = tmp_path / "repo"
    target = root / path
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps({"authors": {str(i): {} for i in range(floor_value - 1)}}))
    with pytest.raises(
        ValueError, match=f"{path}.*found {floor_value - 1} authors.*floor {floor_value} authors"
    ):
        store.pack(root, tmp_path / "bad", [entry])
    target.write_text(json.dumps({"authors": {str(i): {} for i in range(floor_value)}}))
    index = store.pack(root, tmp_path / "good", [entry])
    expected_member = index["members"][path]
    dest = tmp_path / "dest"
    (dest / Path(path).parent).mkdir(parents=True)
    (dest / path).write_text(json.dumps({"authors": {str(i): {} for i in range(floor_value - 1)}}))
    name = Path(path).as_posix()
    raw = (dest / path).read_bytes()
    index["members"][name] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    with pytest.raises(
        ValueError, match=f"{path}.*found {floor_value - 1} authors.*floor {floor_value} authors"
    ):
        store.verify(dest, index, [entry])
    (dest / path).write_text(target.read_text())
    index["members"][name] = expected_member
    assert store.verify(dest, index, [entry]) == 1


def test_enrichment_byte_floor_at_pack_and_verify(tmp_path):
    path = "data/interim/global_enrichment"
    entry = {
        "path": path,
        "kind": "cache",
        "required": True,
        "archive": "enrichment",
        "why": "test",
        "min_bytes": 8,
    }
    root = tmp_path / "repo"
    authors = root / path / "authors.json"
    authors.parent.mkdir(parents=True)
    authors.write_bytes(b"1234567")
    with pytest.raises(ValueError, match="global_enrichment.*found 7 bytes.*floor 8 bytes"):
        store.pack(root, tmp_path / "bad", [entry])
    authors.write_bytes(b"12345678")
    index = store.pack(root, tmp_path / "good", [entry])
    expected_member = index["members"][f"{path}/authors.json"]
    dest = tmp_path / "dest"
    restored = dest / path / "authors.json"
    restored.parent.mkdir(parents=True)
    restored.write_bytes(b"1234567")
    index["members"][f"{path}/authors.json"] = {
        "bytes": 7,
        "sha256": hashlib.sha256(b"1234567").hexdigest(),
    }
    with pytest.raises(ValueError, match="global_enrichment.*found 7 bytes.*floor 8 bytes"):
        store.verify(dest, index, [entry])
    restored.write_bytes(b"12345678")
    index["members"][f"{path}/authors.json"] = expected_member
    assert store.verify(dest, index, [entry]) == 1


def test_upload_budget_is_locked_and_charges_each_put_attempt(fixture_tree, tmp_path, monkeypatch):
    root, entries = fixture_tree
    packed = tmp_path / "packed"
    store.pack(root, packed, entries)
    state = {"locked": False}

    @contextmanager
    def lock(_counter):
        assert not state["locked"]
        state["locked"] = True
        try:
            yield
        finally:
            state["locked"] = False

    monkeypatch.setattr(r2, "_publish_lock", lock)

    class RetryingR2(FakeR2):
        def put(self, key, body, before_put, *, metadata=None):
            assert state["locked"]
            before_put()  # First attempt fails after charge.
            before_put()  # Retry is charged too.
            super().put(key, body, lambda: None, metadata=metadata)

    counter = tmp_path / "counter.json"
    client = RetryingR2()
    planned, _, written = store.upload(
        packed, "seed/retry", client, apply=True, counter_path=counter
    )
    assert written == planned == 4
    assert sum(json.loads(counter.read_text(encoding="utf-8")).values()) == 8
    assert not state["locked"]


def test_revision_restore_writes_sorted_zdelta_pages_and_contract_documents(fixture_tree, tmp_path):
    root, entries = fixture_tree
    packed = tmp_path / "packed"
    store.pack(root, packed, entries)
    client = FakeR2()
    store.upload(packed, "seed/2026-12-02", client, apply=True, counter_path=tmp_path / "counter")

    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as archive:
        for name in ("page_00002.jsonl.gz", "page_00001.jsonl.gz"):
            page = gzip.compress(
                (
                    json.dumps(
                        {"record_type": "page_header", "batch_id": "b20261214T0300Z-12345678"}
                    )
                    + "\n"
                ).encode()
            )
            info = tarfile.TarInfo(name)
            info.size = len(page)
            archive.addfile(info, io.BytesIO(page))
    batch = payload.getvalue()
    revision_id = "r20261214T0300Z-1a2b3c4d"
    query_hash = "abc123"
    batch_key = f"shadow/{query_hash}/batches/b20261214T0300Z-12345678.tar.gz"
    client.objects[batch_key] = batch
    client.objects[f"shadow/{query_hash}/revisions/{revision_id}/index.json"] = json.dumps(
        {
            "schema": "global-revision.v1",
            "revision_id": revision_id,
            "parent_revision": None,
            "seed_prefix": "seed/2026-12-02",
            "query_hash": query_hash,
            "sealed_through": "2026-12-13",
            "completed_cutoff": "2026-12-13",
            "batches": [
                {
                    "key": batch_key,
                    "sha256": hashlib.sha256(batch).hexdigest(),
                    "bytes": len(batch),
                    "pages": 2,
                    "works": 0,
                }
            ],
            "credits": {"spent": 0, "reserved": 10},
            "state": {"cursors": {}, "sweep": {}},
        }
    ).encode()
    changes = {
        "schema": "global-changes.v1",
        "revision_id": revision_id,
        "parent_revision": None,
        "full_rebuild_required": False,
        "reason": None,
        "added": [],
        "updated": [],
        "removed": [],
        "counts": {"added": 0, "updated": 0, "removed": 0},
    }
    changes_key = f"shadow/{query_hash}/revisions/{revision_id}/changes.json"
    changes_body = json.dumps(changes).encode()
    client.objects[changes_key] = changes_body
    client.metadata[changes_key] = {
        "content-length": str(len(changes_body)),
        "x-amz-meta-sha256": hashlib.sha256(changes_body).hexdigest(),
    }
    store._restore_revision(tmp_path / "dest", query_hash, revision_id, client, entries)
    restored = tmp_path / "dest/data/raw/openalex_global/pages"
    assert [path.name for path in sorted(restored.glob("zdelta_*.jsonl.gz"))] == [
        "zdelta_b20261214T0300Z-12345678_00001.jsonl.gz",
        "zdelta_b20261214T0300Z-12345678_00002.jsonl.gz",
    ]
    assert (
        json.loads((tmp_path / "dest/data/interim/global_refresh/revision.json").read_text())[
            "schema"
        ]
        == "global-revision.v1"
    )
    assert (
        json.loads((tmp_path / "dest/data/interim/global_refresh/changes.json").read_text())[
            "schema"
        ]
        == "global-changes.v1"
    )


def _install_revision(client, query_hash, revision_id, parent, batch_id, work_id, removed):
    page = gzip.compress(
        (
            json.dumps({"record_type": "page_header", "batch_id": batch_id}, sort_keys=True)
            + "\n"
            + json.dumps({"id": f"https://openalex.org/{work_id}"}, sort_keys=True)
            + "\n"
        ).encode(),
        mtime=0,
    )
    archive_bytes = io.BytesIO()
    with tarfile.open(fileobj=archive_bytes, mode="w:gz") as archive:
        info = tarfile.TarInfo("00001.jsonl.gz")
        info.size = len(page)
        info.mtime = 0
        archive.addfile(info, io.BytesIO(page))
    batch = archive_bytes.getvalue()
    batch_key = f"shadow/{query_hash}/batches/{batch_id}.tar.gz"
    client.objects[batch_key] = batch
    index = {
        "schema": "global-revision.v1",
        "revision_id": revision_id,
        "parent_revision": parent,
        "seed_prefix": "seed/2026-12-02",
        "query_hash": query_hash,
        "sealed_through": "2026-12-13",
        "completed_cutoff": "2026-12-13",
        "batches": [
            {
                "key": batch_key,
                "sha256": hashlib.sha256(batch).hexdigest(),
                "bytes": len(batch),
                "pages": 1,
                "works": 1,
            }
        ],
        "credits": {"spent": 1, "reserved": 10},
        "state": {"cursors": {}, "sweep": {}},
    }
    client.objects[f"shadow/{query_hash}/revisions/{revision_id}/index.json"] = json.dumps(
        index
    ).encode()
    changes = {
        "schema": "global-changes.v1",
        "revision_id": revision_id,
        "parent_revision": parent,
        "full_rebuild_required": False,
        "reason": None,
        "added": [work_id],
        "updated": [],
        "removed": removed,
        "counts": {"added": 1, "updated": 0, "removed": len(removed)},
    }
    changes_key = f"shadow/{query_hash}/revisions/{revision_id}/changes.json"
    changes_body = json.dumps(changes).encode()
    client.objects[changes_key] = changes_body
    client.metadata[changes_key] = {
        "content-length": str(len(changes_body)),
        "x-amz-meta-sha256": hashlib.sha256(changes_body).hexdigest(),
    }


def _revision_store_fixture(root, entries, tmp_path):
    packed = tmp_path / "revision-seed"
    store.pack(root, packed, entries)
    client = FakeR2()
    store.upload(
        packed,
        "seed/2026-12-02",
        client,
        apply=True,
        counter_path=tmp_path / "counter.json",
    )
    return client


def test_parent_restore_with_null_parent_is_seed_only(fixture_tree, tmp_path):
    root, entries = fixture_tree
    client = _revision_store_fixture(root, entries, tmp_path)
    query_hash = "parent-null"
    _install_revision(client, query_hash, "r-current", None, "b-current", "W10", [])
    client.objects[f"shadow/{query_hash}/CURRENT"] = b"r-current\n"
    dest = tmp_path / "parent-seed"
    store._restore_revision(dest, query_hash, "PARENT", client, entries)
    assert not list((dest / "data/raw/openalex_global/pages").glob("zdelta_*.jsonl.gz"))
    refresh = dest / "data/interim/global_refresh"
    assert not (refresh / "revision.json").exists()
    assert not (refresh / "changes.json").exists()
    assert not (refresh / "tombstones.json").exists()


def test_parent_restore_with_revision_parent_has_cumulative_tombstones(fixture_tree, tmp_path):
    root, entries = fixture_tree
    client = _revision_store_fixture(root, entries, tmp_path)
    query_hash = "parent-chain"
    _install_revision(
        client,
        query_hash,
        "r-parent",
        None,
        "b-parent",
        "W10",
        [{"id": "W1", "reason": "deleted", "alias_of": None}],
    )
    _install_revision(client, query_hash, "r-current", "r-parent", "b-current", "W11", [])
    current_index_key = f"shadow/{query_hash}/revisions/r-current/index.json"
    current_index = json.loads(client.objects[current_index_key])
    current_index["seed_prefix"] = "seed/must-not-be-used"
    client.objects[current_index_key] = json.dumps(current_index).encode()
    client.objects[f"shadow/{query_hash}/CURRENT"] = b"r-current\n"
    dest = tmp_path / "parent-real"
    store._restore_revision(dest, query_hash, "PARENT", client, entries)
    refresh = dest / "data/interim/global_refresh"
    revision = json.loads((refresh / "revision.json").read_text(encoding="utf-8"))
    tombstones = json.loads((refresh / "tombstones.json").read_text(encoding="utf-8"))
    assert revision["revision_id"] == "r-parent"
    assert tombstones["removed"] == {"W1": {"reason": "deleted", "alias_of": None}}
    assert [
        path.name for path in (dest / "data/raw/openalex_global/pages").glob("zdelta_*.jsonl.gz")
    ] == ["zdelta_b-parent_00001.jsonl.gz"]


def test_parent_then_current_restore_matches_direct_current_idempotently(fixture_tree, tmp_path):
    root, entries = fixture_tree
    query_hash = "parent-current"
    staged_client = _revision_store_fixture(root, entries, tmp_path / "staged")
    direct_client = _revision_store_fixture(root, entries, tmp_path / "direct")
    for client in (staged_client, direct_client):
        _install_revision(
            client,
            query_hash,
            "r-parent",
            None,
            "b-parent",
            "W10",
            [{"id": "W1", "reason": "deleted", "alias_of": None}],
        )
        _install_revision(
            client,
            query_hash,
            "r-current",
            "r-parent",
            "b-current",
            "W11",
            [{"id": "W2", "reason": "merged", "alias_of": "W11"}],
        )
        client.objects[f"shadow/{query_hash}/CURRENT"] = b"r-current\n"
    staged = tmp_path / "staged-dest"
    direct = tmp_path / "direct-dest"
    stale_pages = staged / "data/raw/openalex_global/pages"
    stale_pages.mkdir(parents=True)
    (stale_pages / "zdelta_b-foreign_00001.jsonl.gz").write_bytes(b"foreign lineage")
    store._restore_revision(staged, query_hash, "PARENT", staged_client, entries)
    store._restore_revision(staged, query_hash, "CURRENT", staged_client, entries)
    store._restore_revision(direct, query_hash, "CURRENT", direct_client, entries)
    staged_pages = staged / "data/raw/openalex_global/pages"
    direct_pages = direct / "data/raw/openalex_global/pages"
    staged_delta = {path.name: path.read_bytes() for path in staged_pages.glob("zdelta_*.jsonl.gz")}
    direct_delta = {path.name: path.read_bytes() for path in direct_pages.glob("zdelta_*.jsonl.gz")}
    assert staged_delta == direct_delta
    assert len(staged_delta) == 2
    assert not (staged_pages / "zdelta_b-foreign_00001.jsonl.gz").exists()
    for name in ("revision.json", "changes.json", "tombstones.json"):
        assert (staged / "data/interim/global_refresh" / name).read_bytes() == (
            direct / "data/interim/global_refresh" / name
        ).read_bytes()


def test_current_pointer_rolls_back_when_candidate_verification_fails(tmp_path, monkeypatch):
    client = FakeR2()
    client.objects["shadow/qh/CURRENT"] = b"r-old\n"
    index = {
        "schema": "global-revision.v1",
        "revision_id": "r-new",
        "parent_revision": "r-old",
        "query_hash": "qh",
        "sealed_through": "2026-12-13",
    }
    changes = {"schema": "global-changes.v1", "revision_id": "r-new"}

    def bad_verify(_client, _query_hash, _pointer):
        raise ValueError("candidate failed")

    monkeypatch.setattr(store, "revision_index", bad_verify)
    with pytest.raises(ValueError, match="candidate failed"):
        store.set_revision_pointers(
            client,
            "qh",
            index,
            changes,
            prior_revision="r-old",
            counter_path=tmp_path / "counter.json",
        )
    assert client.get("shadow/qh/CURRENT") == b"r-old\n"


def test_active_query_updates_after_verified_current_and_rolls_back_on_failure(
    tmp_path, monkeypatch
):
    client = FakeR2()
    client.objects["shadow/qh/CURRENT"] = b"r-old\n"
    client.objects["shadow/ACTIVE_QUERY"] = b"old-qh\n"
    index = {
        "schema": "global-revision.v1",
        "revision_id": "r-new",
        "parent_revision": "r-old",
        "query_hash": "qh",
        "sealed_through": "2026-12-13",
    }
    changes = {"schema": "global-changes.v1", "revision_id": "r-new"}
    real_put_pointer = store._put_pointer

    def fail_active(client_arg, key, value, counter_path):
        real_put_pointer(client_arg, key, value, counter_path)
        if key == "shadow/ACTIVE_QUERY":
            raise ValueError("ACTIVE_QUERY verification failed")

    monkeypatch.setattr(store, "_put_pointer", fail_active)
    with pytest.raises(ValueError, match="ACTIVE_QUERY verification failed"):
        store.set_revision_pointers(
            client,
            "qh",
            index,
            changes,
            prior_revision="r-old",
            counter_path=tmp_path / "counter.json",
        )
    assert client.get("shadow/qh/CURRENT") == b"r-old\n"
    assert client.get("shadow/ACTIVE_QUERY") == b"old-qh\n"


def test_active_query_pointer_advances_after_current_verifies(tmp_path):
    client = FakeR2()
    client.objects["shadow/qh/CURRENT"] = b"r-old\n"
    index = {
        "schema": "global-revision.v1",
        "revision_id": "r-new",
        "parent_revision": "r-old",
        "query_hash": "qh",
        "sealed_through": "2026-12-13",
    }
    changes = {"schema": "global-changes.v1", "revision_id": "r-new"}
    assert (
        store.set_revision_pointers(
            client,
            "qh",
            index,
            changes,
            prior_revision="r-old",
            counter_path=tmp_path / "counter.json",
        )
        == "r-new"
    )
    assert client.get("shadow/qh/CURRENT") == b"r-new\n"
    assert client.get("shadow/ACTIVE_QUERY") == b"qh\n"


def test_revision_pointer_advance_rejects_missing_or_corrupt_batch(tmp_path):
    for body in (None, b"wrong bytes"):
        client = FakeR2()
        if body is not None:
            client.objects["shadow/qh/batches/b1.tar.gz"] = body
        index = {
            "schema": "global-revision.v1",
            "revision_id": "r-new",
            "query_hash": "qh",
            "batches": [
                {
                    "key": "shadow/qh/batches/b1.tar.gz",
                    "bytes": 4,
                    "sha256": hashlib.sha256(b"good").hexdigest(),
                }
            ],
        }
        with pytest.raises(ValueError, match="Delta batch checksum mismatch"):
            store.set_revision_pointers(
                client,
                "qh",
                index,
                {"schema": "global-changes.v1", "revision_id": "r-new"},
                prior_revision=None,
                counter_path=tmp_path
                / ("counter-missing.json" if body is None else "counter-bad.json"),
            )
        assert "shadow/qh/PENDING" not in client.objects
        assert "shadow/qh/CURRENT" not in client.objects


def test_pointer_rollback_has_reserved_write_capacity(tmp_path, monkeypatch):
    monkeypatch.setattr(r2, "DEFAULT_CEILING", 7)
    client = FakeR2()
    client.objects["shadow/qh/CURRENT"] = b"r-old\n"
    client.objects["shadow/ACTIVE_QUERY"] = b"old-qh\n"
    index = {
        "schema": "global-revision.v1",
        "revision_id": "r-new",
        "parent_revision": "r-old",
        "query_hash": "qh",
        "sealed_through": "2026-12-13",
    }
    real_put = store._put_pointer

    def fail_after_active_write(client_arg, key, value, counter_path):
        real_put(client_arg, key, value, counter_path)
        if key == "shadow/ACTIVE_QUERY" and value == "qh":
            raise ValueError("injected active pointer failure")

    monkeypatch.setattr(store, "_put_pointer", fail_after_active_write)
    with pytest.raises(ValueError, match="injected active pointer failure"):
        store.set_revision_pointers(
            client,
            "qh",
            index,
            {"schema": "global-changes.v1", "revision_id": "r-new"},
            prior_revision="r-old",
            counter_path=tmp_path / "counter.json",
        )
    assert client.get("shadow/qh/CURRENT") == b"r-old\n"
    assert client.get("shadow/ACTIVE_QUERY") == b"old-qh\n"
    assert sum(json.loads((tmp_path / "counter.json").read_text()).values()) == 7


def test_restore_verifies_all_changes_before_writing_delta_pages(fixture_tree, tmp_path):
    root, entries = fixture_tree
    client = _revision_store_fixture(root, entries, tmp_path)
    query_hash = "verify-before-write"
    _install_revision(client, query_hash, "r-parent", None, "b-parent", "W10", [])
    _install_revision(client, query_hash, "r-current", "r-parent", "b-current", "W11", [])
    client.objects[f"shadow/{query_hash}/CURRENT"] = b"r-current\n"
    current_changes = f"shadow/{query_hash}/revisions/r-current/changes.json"
    client.metadata[current_changes]["x-amz-meta-sha256"] = "0" * 64
    dest = tmp_path / "verify-first"
    with pytest.raises(ValueError, match="Revision changes checksum mismatch"):
        store._restore_revision(dest, query_hash, "CURRENT", client, entries)
    assert not list((dest / "data/raw/openalex_global/pages").glob("zdelta_*.jsonl.gz"))
    assert not (dest / "data/interim/global_refresh/revision.json").exists()


def test_cache_overlay_replaces_stale_seed_and_unchanged_upload_is_free(tmp_path):
    root = tmp_path / "repo"
    raw = root / "data/raw/openalex_global/pages"
    raw.mkdir(parents=True)
    (raw / "old.jsonl.gz").write_bytes(b"raw-old")
    metric = root / "data/interim/region_author_metrics.json"
    metric.parent.mkdir(parents=True)
    metric.write_text('{"authors":{"A1":{}}}')
    entries = [
        {
            "path": "data/raw/openalex_global/pages",
            "kind": "raw",
            "required": True,
            "archive": "raw",
            "why": "test",
        },
        {
            "path": "data/interim/region_author_metrics.json",
            "kind": "metrics",
            "snapshot": "caches",
            "required": True,
            "archive": "metrics",
            "why": "test",
        },
    ]
    client = FakeR2()
    old = tmp_path / "old"
    store.pack(root, old, entries)
    store.upload(old, "seed/old", client, apply=True, counter_path=tmp_path / "counter")
    (raw / "old.jsonl.gz").write_bytes(b"raw-new")
    metric.write_text('{"authors":{"A1":{},"A2":{}}}')
    fresh = tmp_path / "fresh"
    store.pack(root, fresh, entries)
    store.upload(fresh, "seed/new", client, apply=True, counter_path=tmp_path / "counter")
    cache_pack = tmp_path / "cache-pack"
    store.pack(root, cache_pack, store._cache_entries(entries))
    assert (
        store.upload_caches(cache_pack, client, apply=True, counter_path=tmp_path / "counter")[2]
        == 3
    )
    writes = client.writes
    assert store.upload_caches(
        cache_pack, client, apply=True, counter_path=tmp_path / "counter"
    ) == (0, 0, 0)
    assert client.writes == writes
    entries[1]["min_records"] = 2
    dest = tmp_path / "dest"
    store.restore_with_caches(dest, "seed/old", client, entries)
    assert (dest / "data/raw/openalex_global/pages/old.jsonl.gz").read_bytes() == b"raw-old"
    assert json.loads((dest / "data/interim/region_author_metrics.json").read_text())[
        "authors"
    ] == {"A1": {}, "A2": {}}
    assert (
        store.verify(dest, json.loads((dest / ".global_store/index.json").read_text()), entries)
        == 2
    )
    client.objects.pop("caches/LATEST")
    fallback = tmp_path / "fallback"
    store.restore_with_caches(fallback, "seed/old", client, entries)
    assert (fallback / "data/raw/openalex_global/pages/old.jsonl.gz").read_bytes() == b"raw-old"
    assert json.loads((fallback / "data/interim/region_author_metrics.json").read_text())[
        "authors"
    ] == {"A1": {}, "A2": {}}


def test_union_changes():
    steps = [
        {"added": ["A"], "removed": [{"id": "B", "reason": "deleted", "alias_of": None}]},
        {"added": ["B"], "removed": [{"id": "A", "reason": "merged", "alias_of": "B"}]},
    ]
    result = store.union_changes(steps, "r2", "r0")
    assert result["added"] == []
    assert result["updated"] == ["B"]
    assert result["removed"] == [{"id": "A", "reason": "merged", "alias_of": "B"}]
    assert result["base_revision"] == "r0"


def test_missing_released_restores_seed_and_unrelated_released_fails(fixture_tree, tmp_path):
    root, entries = fixture_tree
    client = _revision_store_fixture(root, entries, tmp_path)
    query_hash = "release-base"
    _install_revision(client, query_hash, "r-current", None, "b-current", "W10", [])
    _install_revision(client, query_hash, "r-unrelated", None, "b-unrelated", "W11", [])
    client.objects[f"shadow/{query_hash}/CURRENT"] = b"r-current\n"
    seed_dest = tmp_path / "released-seed"
    store._restore_revision(seed_dest, query_hash, "RELEASED", client, entries)
    assert not list((seed_dest / "data/raw/openalex_global/pages").glob("zdelta_*.jsonl.gz"))
    client.objects[f"shadow/{query_hash}/RELEASED"] = json.dumps(
        {"schema": "global-released.v1", "revision_id": "r-unrelated", "caches": "caches/example"}
    ).encode()
    with pytest.raises(ValueError, match="not an ancestor"):
        store._restore_revision(tmp_path / "bad", query_hash, "CURRENT", client, entries)


def test_interrupted_cache_upload_preserves_latest(tmp_path):
    root = tmp_path / "root"
    metric = root / "data/interim/region_author_metrics.json"
    metric.parent.mkdir(parents=True)
    entry = {
        "path": "data/interim/region_author_metrics.json",
        "kind": "metrics",
        "snapshot": "caches",
        "required": True,
        "archive": "metrics",
        "why": "test",
    }
    metric.write_text('{"authors":{"A1":{}}}')
    first = tmp_path / "first"
    store.pack(root, first, [entry])
    client = FakeR2()
    store.upload_caches(first, client, apply=True, counter_path=tmp_path / "counter")
    latest = client.get("caches/LATEST")
    metric.write_text('{"authors":{"A1":{},"A2":{}}}')
    second = tmp_path / "second"
    store.pack(root, second, [entry])
    original_put = client.put

    def interrupt(key, body, before_put, *, metadata=None):
        if key.endswith("/index.json"):
            raise OSError("upload interrupted")
        original_put(key, body, before_put, metadata=metadata)

    client.put = interrupt
    with pytest.raises(OSError, match="interrupted"):
        store.upload_caches(second, client, apply=True, counter_path=tmp_path / "counter")
    assert client.get("caches/LATEST") == latest


def test_restore_keeps_newer_local_caches_aside(tmp_path):
    entry = {"path": "data/interim/region_author_metrics.json", "snapshot": "caches"}
    target = tmp_path / entry["path"]
    target.parent.mkdir(parents=True)
    target.write_text("newer local work")
    store._clear_cache(tmp_path, entry)
    assert not target.exists()
    kept = list((tmp_path / ".global_store/replaced").rglob("region_author_metrics.json"))
    assert [path.read_text() for path in kept] == ["newer local work"]

    target.write_text("restored")
    digest = hashlib.sha256(b"restored").hexdigest()
    (tmp_path / ".global_store/index.json").write_text(
        json.dumps({"members": {entry["path"]: {"bytes": 8, "sha256": digest}}})
    )
    store._clear_cache(tmp_path, entry)
    assert not target.exists()
    assert len(list((tmp_path / ".global_store/replaced").rglob("*.json"))) == 1
