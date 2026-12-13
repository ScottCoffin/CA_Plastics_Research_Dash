from __future__ import annotations

import hashlib
import inspect
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from atlas.publish import region_release as release
from atlas.publish.r2 import ObjectInfo, PublishError, PublishTarget, R2Client, publish_many
from atlas.publish.region_r2 import (
    _manifest,
    build_aggregate_manifest,
    build_aggregate_shared_manifest,
    parse_manifest,
)
from tests.test_publish_region_r2_aggregate import aggregate_tree


class MemoryR2:
    def __init__(self):
        self.values = {}
        self.etags = {}
        self.writes = []
        self.target_id = "fake-region-release"
        self.fail_after = None
        self.reads = []
        self.lists = []

    def get(self, key):
        self.reads.append(key)
        return self.values.get(key)

    def put(
        self,
        key: str,
        body: bytes,
        before_put: Callable[[], None],
        *,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        before_put()
        if self.fail_after is not None and len(self.writes) >= self.fail_after:
            self.fail_after = None
            raise OSError("deliberate interruption")
        self.values[key] = body
        self.writes.append(key)

    def list_keys(
        self, prefix: str, before_request: Callable[[], None]
    ) -> list[tuple[str, datetime]]:
        self.lists.append(prefix)
        before_request()
        return [(k, datetime.now(UTC)) for k in sorted(self.values) if k.startswith(prefix)]

    def delete(self, key: str, before_request: Callable[[], None]) -> None:
        before_request()
        self.values.pop(key, None)


class Counter:
    def __init__(self, values):
        self.values = values


class RegionClient:
    def __init__(self, client, slug):
        self.client = client
        self.slug = slug
        self.target_id = "fake-publisher-" + slug

    def get_manifest(self):
        return self.client.get(f"regions/{self.slug}/manifest.json")

    def get(self, key):
        return self.client.get(f"regions/{self.slug}/{key}")

    def put(self, key, body, before_put, *, metadata=None):
        self.client.put(f"regions/{self.slug}/{key}", body, before_put, metadata=metadata)


def _info(body):
    return ObjectInfo(hashlib.sha256(body).hexdigest(), len(body))


def _seed(client, slug, content):
    objects = {"a.json": _info(content), "index.json": _info(b'{"pointer":1}\n')}
    client.values[f"regions/{slug}/a.json"] = content
    client.values[f"regions/{slug}/index.json"] = b'{"pointer":1}\n'
    client.values[f"regions/{slug}/manifest.json"] = _manifest(slug, objects).body


def _fake_local(monkeypatch, slug, manifest):
    monkeypatch.setattr(
        release,
        "load_registry",
        lambda root: SimpleNamespace(
            get=lambda wanted: (
                SimpleNamespace(site_data_dir=f"site/data/{slug}") if wanted == slug else None
            )
        ),
    )
    monkeypatch.setattr(release, "build_manifest", lambda folder, wanted: manifest)


def test_backup_publish_restore_roundtrip_and_order(tmp_path, monkeypatch):
    slug, old, new = "france", b"old object", b"new object"
    client = MemoryR2()
    _seed(client, slug, old)
    old_manifest = parse_manifest(client.get(f"regions/{slug}/manifest.json"), slug)
    _fake_local(
        monkeypatch,
        slug,
        _manifest(slug, {"a.json": _info(new), "index.json": _info(b'{"pointer":2}\n')}),
    )
    counter = tmp_path / "counter.json"
    backup = release.backup(
        client=client,
        release_id="r1",
        regions=[slug],
        root=tmp_path,
        apply=True,
        counter=counter,
        workers=2,
    )
    assert backup["regions"][slug]["old_manifest_sha256"]
    verify = release.verify(client=client, release_id="r1")
    assert verify["regions"][slug]["status"] == "backed_up"
    target_folder = tmp_path / slug
    target_folder.mkdir()
    candidate = _manifest(slug, {"a.json": _info(new), "index.json": _info(b'{"pointer":2}\n')})
    (target_folder / "a.json").write_bytes(new)
    (target_folder / "index.json").write_bytes(b'{"pointer":2}\n')
    publish_many(
        [
            PublishTarget(
                target_folder,
                candidate,
                lambda b: parse_manifest(b, slug),
                RegionClient(client, slug),
            )
        ],
        counter,
        apply=True,
    )
    client.writes.clear()
    release.restore(client=client, release_id="r1", apply=True, counter=counter, workers=2)
    assert client.get(f"regions/{slug}/a.json") == old
    assert client.get(f"regions/{slug}/manifest.json") == old_manifest.body
    assert client.writes[-1] == f"regions/{slug}/manifest.json"


def test_corrupt_backup_refuses_restore_before_writes(tmp_path, monkeypatch):
    client = MemoryR2()
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    release.backup(
        client=client,
        release_id="r2",
        regions=["france"],
        root=tmp_path,
        apply=True,
        counter=tmp_path / "counter",
    )
    client.values["region-backups/r2/regions/france/a.json"] = b"corrupt"
    client.writes.clear()
    with pytest.raises(PublishError, match="corrupted"):
        release.restore(client=client, release_id="r2", apply=True, counter=tmp_path / "counter")
    assert not client.writes


def test_dry_run_and_region_containment(tmp_path, monkeypatch, capsys):
    client = MemoryR2()
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    before = dict(client.values)
    release.backup(client=client, release_id="dry", regions=["france"], root=tmp_path)
    assert client.values == before
    with pytest.raises(PublishError, match="outside"):
        release.contained("regions/elsewhere/a.json", "regions/france")
    assert "PUTs" in capsys.readouterr().out


def test_new_region_is_refused_on_restore(tmp_path, monkeypatch):
    client = MemoryR2()
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    release.backup(
        client=client,
        release_id="fresh",
        regions=["france"],
        root=tmp_path,
        apply=True,
        counter=tmp_path / "counter",
    )
    with pytest.raises(PublishError, match="new at backup time"):
        release.restore(
            client=client,
            release_id="fresh",
            regions=["france"],
            apply=True,
            counter=tmp_path / "counter",
        )
    result = release.restore(
        client=client, release_id="fresh", apply=True, counter=tmp_path / "counter"
    )
    assert result["skipped"] == ["france"]


def test_budget_stops_before_backup_put(tmp_path, monkeypatch):
    client = MemoryR2()
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    client.writes.clear()
    with pytest.raises(PublishError, match="Per-run"):
        release.backup(
            client=client,
            release_id="budget",
            regions=["france"],
            root=tmp_path,
            apply=True,
            counter=tmp_path / "counter",
            max_writes=0,
        )
    assert not client.writes


def test_interrupted_backup_and_restore_resume(tmp_path, monkeypatch):
    slug = "france"
    client = MemoryR2()
    _seed(client, slug, b"old")
    _fake_local(monkeypatch, slug, _manifest(slug, {"a.json": _info(b"new")}))
    counter = tmp_path / "counter"
    client.fail_after = 1
    with pytest.raises(OSError, match="interruption"):
        release.backup(
            client=client,
            release_id="resume",
            regions=[slug],
            root=tmp_path,
            apply=True,
            counter=counter,
            workers=1,
        )
    release.backup(
        client=client,
        release_id="resume",
        regions=[slug],
        root=tmp_path,
        apply=True,
        counter=counter,
        workers=1,
    )
    target_folder = tmp_path / "candidate"
    target_folder.mkdir()
    (target_folder / "a.json").write_bytes(b"new")
    candidate = _manifest(slug, {"a.json": _info(b"new")})
    publish_many(
        [
            PublishTarget(
                target_folder,
                candidate,
                lambda raw: parse_manifest(raw, slug),
                RegionClient(client, slug),
            )
        ],
        counter,
        apply=True,
    )
    client.fail_after = len(client.writes) + 1
    with pytest.raises(OSError, match="interruption"):
        release.restore(
            client=client,
            release_id="resume",
            apply=True,
            counter=counter,
            workers=1,
        )
    release.restore(
        client=client,
        release_id="resume",
        apply=True,
        counter=counter,
        workers=1,
    )
    assert client.get(f"regions/{slug}/a.json") == b"old"


def test_expire_keeps_newest_two_and_refuses_under_fourteen_days():
    client = MemoryR2()
    now = datetime(2026, 12, 12, tzinfo=UTC)
    for index, age in enumerate((50, 40, 20)):
        rid = f"r{index}"
        body = json.dumps(
            {
                "schema": "region-backup.v1",
                "release_id": rid,
                "created_at": (now - timedelta(days=age)).isoformat(),
                "regions": {},
            }
        ).encode()
        client.values[f"region-backups/{rid}/index.json"] = body
        client.values[f"region-backups/{rid}/regions/france/x"] = b"x"
    with pytest.raises(PublishError, match="14d"):
        release.expire(client=client, older_than="13d", clock=lambda: now)
    planned = release.expire(client=client, older_than="14d", clock=lambda: now)
    assert "region-backups/r0/index.json" in planned["deletes"]
    assert "region-backups/r1/index.json" not in planned["deletes"]


def test_fake_signatures_match_r2_client():
    for name in ("list_keys", "put", "delete"):
        assert inspect.signature(getattr(MemoryR2, name)) == inspect.signature(
            getattr(R2Client, name)
        )


def test_backup_plan_reads_only_manifests_and_one_listing(tmp_path, monkeypatch):
    client = MemoryR2()
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    client.reads.clear()
    release.backup(client=client, release_id="plan", regions=["france"], root=tmp_path)
    assert client.lists == ["region-backups/plan/"]
    assert set(client.reads) == {
        "region-backups/plan/index.json",
        "regions/france/manifest.json",
    }


def test_complete_index_is_immutable_after_live_changes(tmp_path, monkeypatch, capsys):
    client = MemoryR2()
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    args = dict(
        client=client,
        release_id="immutable",
        regions=["france"],
        root=tmp_path,
        apply=True,
        counter=tmp_path / "counter",
    )
    release.backup(**args)
    index_key = "region-backups/immutable/index.json"
    original = client.values[index_key]
    client.values["regions/france/a.json"] = b"new"
    client.values["regions/france/manifest.json"] = _manifest(
        "france", {"a.json": _info(b"new")}
    ).body
    client.writes.clear()
    result = release.backup(**args)
    assert result["status"] == "already complete"
    assert client.values[index_key] == original
    assert not client.writes
    assert "0 PUTs" in capsys.readouterr().out
    with pytest.raises(PublishError, match="different region set"):
        release.backup(**{**args, "regions": ["france", "spain"]})


def test_resume_rejects_changed_live_manifest(tmp_path, monkeypatch):
    client = MemoryR2()
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    args = dict(
        client=client,
        release_id="mixed",
        regions=["france"],
        root=tmp_path,
        apply=True,
        counter=tmp_path / "counter",
    )
    client.fail_after = 1
    with pytest.raises(OSError):
        release.backup(**args)
    assert "region-backups/mixed/regions/france/manifest.json" in client.values
    client.values["regions/france/manifest.json"] = _manifest(
        "france", {"a.json": _info(b"published")}
    ).body
    client.writes.clear()
    with pytest.raises(PublishError, match="Existing backup differs"):
        release.backup(**args)
    assert not client.writes
    assert "region-backups/mixed/index.json" not in client.values


def test_worker_failure_stops_before_index_and_restore_pointer(tmp_path, monkeypatch):
    client = MemoryR2()
    _seed(client, "france", b"old")
    local = _manifest("france", {"a.json": _info(b"new"), "index.json": _info(b'{"pointer":2}\n')})
    _fake_local(monkeypatch, "france", local)
    args = dict(
        client=client,
        release_id="worker",
        regions=["france"],
        root=tmp_path,
        apply=True,
        counter=tmp_path / "counter",
        workers=3,
    )
    client.values["regions/france/a.json"] = b"corrupt"
    with pytest.raises(PublishError, match="Live object"):
        release.backup(**args)
    assert "region-backups/worker/index.json" not in client.values
    client.values["regions/france/a.json"] = b"old"
    release.backup(**args)
    client.values["regions/france/a.json"] = b"published"
    client.writes.clear()
    client.fail_after = 0
    with pytest.raises(OSError):
        release.restore(
            client=client, release_id="worker", apply=True, counter=tmp_path / "counter", workers=3
        )
    assert "regions/france/index.json" not in client.writes
    assert "regions/france/manifest.json" not in client.writes


def test_restore_checks_only_restored_bytes_and_lists_other_old_keys(tmp_path, monkeypatch):
    client = MemoryR2()
    _seed(client, "france", b"old")
    client.values["regions/france/unchanged.json"] = b"same"
    client.values["regions/france/manifest.json"] = _manifest(
        "france",
        {
            "a.json": _info(b"old"),
            "index.json": _info(b'{"pointer":1}\n'),
            "unchanged.json": _info(b"same"),
        },
    ).body
    _fake_local(
        monkeypatch,
        "france",
        _manifest(
            "france",
            {
                "a.json": _info(b"new"),
                "index.json": _info(b'{"pointer":2}\n'),
                "unchanged.json": _info(b"same"),
            },
        ),
    )
    release.backup(
        client=client,
        release_id="selective",
        regions=["france"],
        root=tmp_path,
        apply=True,
        counter=tmp_path / "counter",
    )
    client.reads.clear()
    client.lists.clear()
    release.restore(
        client=client, release_id="selective", apply=True, counter=tmp_path / "counter", workers=2
    )
    assert "regions/france/unchanged.json" not in client.reads
    assert client.lists == ["regions/france/"]


def test_expire_keep_and_unreadable_index(tmp_path, capsys):
    client = MemoryR2()
    now = datetime(2026, 12, 12, tzinfo=UTC)
    for age, rid in ((60, "old"), (50, "middle"), (40, "recent")):
        client.values[f"region-backups/{rid}/index.json"] = json.dumps(
            {
                "schema": "region-backup.v1",
                "release_id": rid,
                "created_at": (now - timedelta(days=age)).isoformat(),
                "regions": {},
            }
        ).encode()
    client.values["region-backups/broken/index.json"] = b"bad"
    result = release.expire(client=client, older_than="14d", keep=["old"], clock=lambda: now)
    assert result["deletes"] == []
    assert result["unreadable"] == ["broken"]
    assert "broken" in capsys.readouterr().out


def test_backup_parses_live_manifest_once_and_locks_before_live_read(tmp_path, monkeypatch):
    from contextlib import contextmanager

    client = MemoryR2()
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    state = {"locked": False, "parsed": 0}
    original_parse = release.parse_manifest
    original_get = client.get

    @contextmanager
    def tracked_lock(counter):
        assert counter == tmp_path / "counter"
        state["locked"] = True
        try:
            yield
        finally:
            state["locked"] = False

    def tracked_get(key):
        if key == "regions/france/manifest.json":
            assert state["locked"]
        return original_get(key)

    def tracked_parse(raw, slug):
        state["parsed"] += 1
        return original_parse(raw, slug)

    monkeypatch.setattr(release, "_publish_lock", tracked_lock)
    monkeypatch.setattr(release, "parse_manifest", tracked_parse)
    monkeypatch.setattr(client, "get", tracked_get)
    release.backup(
        client=client,
        release_id="once",
        regions=["france"],
        root=tmp_path,
        apply=True,
        counter=tmp_path / "counter",
        workers=3,
    )
    assert state == {"locked": False, "parsed": 1}


def test_restore_skips_new_region_but_restores_existing(tmp_path, monkeypatch, capsys):
    client = MemoryR2()
    _seed(client, "france", b"old")
    monkeypatch.setattr(
        release,
        "load_registry",
        lambda root: SimpleNamespace(get=lambda slug: SimpleNamespace(site_data_dir=slug)),
    )
    monkeypatch.setattr(
        release,
        "build_manifest",
        lambda folder, slug: _manifest(slug, {"a.json": _info(b"new")}),
    )
    release.backup(
        client=client,
        release_id="mixed-regions",
        regions=["france", "spain"],
        root=tmp_path,
        apply=True,
        counter=tmp_path / "counter",
    )
    client.values["regions/france/a.json"] = b"published"
    result = release.restore(
        client=client, release_id="mixed-regions", apply=True, counter=tmp_path / "counter"
    )
    assert client.values["regions/france/a.json"] == b"old"
    assert result["skipped"] == ["spain"]
    assert "Skipped new regions: spain" in capsys.readouterr().out


def test_aggregate_region_roundtrip_order_and_selection(tmp_path, monkeypatch, capsys):
    client = MemoryR2()
    old_root = tmp_path / "old"
    new_root = tmp_path / "new"
    aggregate_tree(old_root)
    aggregate_tree(new_root)
    (new_root / "world/region.json").write_bytes(b'{"version":2}\n')
    (new_root / "world/views/network.json").write_bytes(b'{"version":2}\n')
    (new_root / "world/views/authors_summary.json").write_bytes(
        b'{"count":2,"pageSize":36,"partitions":[]}\n'
    )
    old_manifests = {}
    for slug, folder, builder in (
        ("_shared", old_root / "shared", build_aggregate_shared_manifest),
        ("world", old_root / "world", lambda path: build_aggregate_manifest(path, "world")),
    ):
        manifest = builder(folder)
        old_manifests[slug] = manifest.body
        for key in manifest.objects:
            client.values[f"regions/{slug}/{key}"] = (folder / key).read_bytes()
        client.values[f"regions/{slug}/manifest.json"] = manifest.body
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    counter = tmp_path / "counter"
    index = release.backup(
        client=client,
        release_id="aggregate",
        root=tmp_path,
        regions=["france"],
        aggregates=["world"],
        aggregate_root=new_root,
        apply=True,
        counter=counter,
    )
    assert {slug: row["kind"] for slug, row in index["regions"].items()} == {
        "france": "region",
        "_shared": "shared",
        "world": "aggregate",
    }
    targets = []
    for slug, folder, builder in (
        ("_shared", new_root / "shared", build_aggregate_shared_manifest),
        ("world", new_root / "world", lambda path: build_aggregate_manifest(path, "world")),
    ):
        targets.append(
            PublishTarget(
                folder,
                builder(folder),
                lambda raw, slug=slug: parse_manifest(raw, slug),
                RegionClient(client, slug),
                aggregate=True,
            )
        )
    region_folder = tmp_path / "region"
    region_folder.mkdir()
    (region_folder / "a.json").write_bytes(b"new")
    targets.append(
        PublishTarget(
            region_folder,
            _manifest("france", {"a.json": _info(b"new")}),
            lambda raw: parse_manifest(raw, "france"),
            RegionClient(client, "france"),
        )
    )
    publish_many(targets, counter, apply=True)
    client.writes.clear()
    release.restore(client=client, release_id="aggregate", apply=True, counter=counter, workers=1)
    writes = client.writes
    assert writes.index("regions/world/views/network.json") < writes.index(
        "regions/world/region.json"
    )
    assert writes.index("regions/france/a.json") < writes.index("regions/world/region.json")
    assert all(
        writes.index(key) > writes.index("regions/world/region.json")
        for key in writes
        if key.endswith("/manifest.json")
    )
    assert client.values["regions/world/manifest.json"] == old_manifests["world"]
    assert client.values["regions/_shared/manifest.json"] == old_manifests["_shared"]
    assert client.values["regions/france/a.json"] == b"old"
    client.writes.clear()
    release.restore(client=client, release_id="aggregate", regions=["world"], counter=counter)
    assert "without _shared" in capsys.readouterr().out
    client.writes.clear()
    release.restore(
        client=client, release_id="aggregate", regions=["_shared"], apply=True, counter=counter
    )
    assert client.writes == ["regions/_shared/manifest.json"]


def test_index_rejects_unknown_kind_and_shared_slug_for_region(tmp_path, monkeypatch):
    client = MemoryR2()
    _seed(client, "france", b"old")
    _fake_local(monkeypatch, "france", _manifest("france", {"a.json": _info(b"new")}))
    release.backup(
        client=client,
        release_id="kinds",
        root=tmp_path,
        regions=["france"],
        apply=True,
        counter=tmp_path / "counter",
    )
    key = "region-backups/kinds/index.json"
    index = json.loads(client.values[key])
    index["regions"]["france"]["kind"] = "other"
    client.values[key] = json.dumps(index).encode()
    with pytest.raises(PublishError, match="Invalid backup index"):
        release.verify(client=client, release_id="kinds")
    index["regions"]["_shared"] = index["regions"].pop("france")
    index["regions"]["_shared"]["kind"] = "region"
    client.values[key] = json.dumps(index).encode()
    with pytest.raises(PublishError, match="Invalid backup index"):
        release.verify(client=client, release_id="kinds")
