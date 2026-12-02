from __future__ import annotations

import gzip
import hashlib
import io
import json
import tarfile
from contextlib import contextmanager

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
