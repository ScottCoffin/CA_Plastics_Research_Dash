"""Raw store migration checks using an in-memory private bucket."""

from __future__ import annotations

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("raw_store", ROOT / "scripts/raw_store.py")
assert SPEC and SPEC.loader
raw_store = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(raw_store)


class FakeClient:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.puts = 0
        self.deleted: list[str] = []
        self.fail_put = False

    def get(self, key: str) -> bytes | None:
        return self.objects.get(key)

    def put(self, key: str, body: bytes, before_put, *, metadata=None) -> None:
        self.puts += 1
        if self.fail_put:
            raise ValueError("upload failed")
        self.objects[key] = body

    def list_keys(self, prefix: str, before_request) -> list[tuple[str, datetime]]:
        now = datetime.now(UTC)
        return [(key, now + timedelta(seconds=index)) for index, key in enumerate(self.objects)]

    def delete(self, key: str, before_request) -> None:
        self.deleted.append(key)
        del self.objects[key]


def _raw(path: Path, rows: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"openalex_id": [f"W{i}" for i in range(rows)]}), path)


@pytest.fixture
def store(tmp_path: Path, monkeypatch):
    raw = tmp_path / "works_raw.parquet"
    pointer = tmp_path / "works_raw.pointer.json"
    _raw(raw, 100)
    raw_store._write_pointer(raw_store._measure(raw), pointer)
    client = FakeClient()
    client.objects[raw_store._pointer(pointer)["key"]] = raw.read_bytes()
    monkeypatch.setattr(raw_store, "_upload", lambda c, k, b: _fake_upload(c, k, b))
    return raw, pointer, client


def _fake_upload(client: FakeClient, key: str, body: bytes) -> None:
    if client.get(key) is None:
        client.put(key, body, lambda: None)
    if client.get(key) != body:
        raise ValueError("read-back failed")


def test_round_trip_and_unchanged_save(store) -> None:
    raw, pointer, client = store
    original = pointer.read_bytes()
    raw_store.save(raw=raw, pointer_path=pointer, client=client)
    assert pointer.read_bytes() == original
    assert client.puts == 0
    _raw(raw, 101)
    raw_store.save(raw=raw, pointer_path=pointer, client=client)
    assert client.puts == 1
    expected = raw.read_bytes()
    raw.unlink()
    raw_store.restore(raw=raw, pointer_path=pointer, client=client)
    assert raw.read_bytes() == expected
    raw_store.check(raw=raw, pointer_path=pointer)


def test_missing_corrupt_and_differing_local(store) -> None:
    raw, pointer, client = store
    raw.unlink()
    key = raw_store._pointer(pointer)["key"]
    del client.objects[key]
    with pytest.raises(ValueError, match="missing"):
        raw_store.restore(raw=raw, pointer_path=pointer, client=client)
    assert not raw.exists()
    client.objects[key] = b"corrupt"
    with pytest.raises(ValueError, match="digest or size"):
        raw_store.restore(raw=raw, pointer_path=pointer, client=client)
    assert not raw.exists()
    _raw(raw, 102)
    with pytest.raises(ValueError, match="differs"):
        raw_store.restore(raw=raw, pointer_path=pointer, client=client)
    with pytest.raises(ValueError, match="differs"):
        raw_store.check(raw=raw, pointer_path=pointer)
    pointer.unlink()
    with pytest.raises(ValueError, match="missing raw store pointer"):
        raw_store.restore(raw=raw, pointer_path=pointer, client=client)


def test_restore_replaces_only_a_saved_local_copy(store) -> None:
    raw, pointer, client = store
    old = raw.read_bytes()
    _raw(raw, 101)
    raw_store.save(raw=raw, pointer_path=pointer, client=client)
    newest = raw.read_bytes()
    raw.write_bytes(old)
    raw_store.restore(raw=raw, pointer_path=pointer, client=client)
    assert raw.read_bytes() == newest
    _raw(raw, 150)
    with pytest.raises(ValueError, match="not saved"):
        raw_store.restore(raw=raw, pointer_path=pointer, client=client)
    raw_store.restore(raw=raw, pointer_path=pointer, client=client, force=True)
    assert raw.read_bytes() == newest


def test_unchanged_save_writes_a_lost_object_again(store) -> None:
    raw, pointer, client = store
    original = pointer.read_bytes()
    key = raw_store._pointer(pointer)["key"]
    del client.objects[key]
    raw_store.save(raw=raw, pointer_path=pointer, client=client, dry_run=True)
    assert client.puts == 0
    raw_store.save(raw=raw, pointer_path=pointer, client=client)
    assert client.objects[key] == raw.read_bytes()
    assert pointer.read_bytes() == original


def test_failed_upload_and_shrink(store) -> None:
    raw, pointer, client = store
    original = pointer.read_bytes()
    _raw(raw, 97)
    with pytest.raises(ValueError, match="98%"):
        raw_store.save(raw=raw, pointer_path=pointer, client=client)
    assert client.puts == 0
    _raw(raw, 101)
    client.fail_put = True
    with pytest.raises(ValueError, match="upload failed"):
        raw_store.save(raw=raw, pointer_path=pointer, client=client)
    assert pointer.read_bytes() == original
    raw_store.save(raw=raw, pointer_path=pointer, client=client, dry_run=True)
    assert pointer.read_bytes() == original


def test_prune_safety(store) -> None:
    _, pointer, client = store
    for index in range(32):
        client.objects[f"interim/works_raw/{index:064x}.parquet"] = b"old"
    client.objects["interim/works_raw/unrelated.parquet"] = b"keep"
    planned = raw_store.prune(pointer_path=pointer, client=client)
    assert len(planned) == 2
    assert not client.deleted
    assert raw_store.prune(apply=True, pointer_path=pointer, client=client) == planned
    assert client.deleted == planned
    assert "interim/works_raw/unrelated.parquet" in client.objects
    del client.objects[raw_store._pointer(pointer)["key"]]
    with pytest.raises(ValueError, match="absent"):
        raw_store.prune(apply=True, pointer_path=pointer, client=client)


def test_workflow_order_and_staged_paths() -> None:
    workflow = (ROOT / ".github/workflows/ingest_works.yml").read_text()
    positions = [
        workflow.index("name: Restore raw works"),
        workflow.index("name: Refresh OpenAlex works"),
        workflow.index("name: Save raw works"),
        workflow.index("name: Commit generated outputs"),
    ]
    assert positions == sorted(positions)
    assert "git add data/interim/works_raw.pointer.json" in workflow
    assert "data/interim/works_raw.parquet \\" not in workflow
    assert "steps.restore_raw.outcome == 'failure'" in workflow
    assert "steps.save_raw.outcome == 'failure'" in workflow
    assert "name: Notify new California plastics papers (ntfy)" in workflow
    assert "name: Prune old raw works objects" in workflow


def test_pointer_schema_is_strict(store) -> None:
    _, pointer, _ = store
    value = json.loads(pointer.read_text())
    value["key"] = "interim/works_raw/other.parquet"
    pointer.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="invalid"):
        raw_store.check(pointer_path=pointer)
