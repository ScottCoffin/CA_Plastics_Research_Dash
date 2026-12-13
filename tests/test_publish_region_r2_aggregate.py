from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from atlas.publish import region_r2
from atlas.publish.r2 import PublishError, PublishTarget, plan_publish, publish_many
from scripts import publish_region_r2


def _json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, separators=(",", ":")) + "\n", encoding="utf-8")


def aggregate_tree(root: Path) -> Path:
    scope = root / "world"
    scope.mkdir(parents=True, exist_ok=True)
    _json(
        scope / "membership.json",
        {
            "schema": "scope-membership-v1",
            "scope": "world",
            "membershipVersion": "a" * 64,
            "workIds": [],
            "authorBasis": "affiliation-rows",
        },
    )
    (scope / "region.json").write_text("{}\n", encoding="utf-8")
    _json(scope / "topics_timeseries.json", {"schema": "bq4-v1", "scope": "world"})
    _json(scope / "topic_bursts.json", {"schema": "bq4-v1", "scope": "world"})
    views = scope / "views"
    _json(views / "network.json", {})
    evidence = {
        "schema": "evidence-core-manifest-v1",
        "partitions": [{"file": "evidence_bundle/v/core/000000-000001.json"}],
    }
    _json(views / "evidence_manifest.json", evidence)
    _json(
        views / "evidence_core.json",
        {"manifest": "evidence_manifest.json", "bundleVersion": "v", "detailPages": 1},
    )
    _json(views / "evidence_facet_counts.json", {})
    _json(views / "evidence_detail/1.json", {})
    _json(views / "evidence_bundle/v/core/000000-000001.json", {})
    _json(
        views / "evidence_bundle/v/facets.json",
        {"partitions": [{"file": "evidence_bundle/v/facets/000000-000001.json"}]},
    )
    _json(views / "evidence_bundle/v/facets/000000-000001.json", {})
    _json(
        views / "evidence_bundle/v/titles.json",
        {"partitions": [{"file": "evidence_bundle/v/titles/000000-000001.json"}]},
    )
    _json(views / "evidence_bundle/v/titles/000000-000001.json", {})
    _json(views / "authors_summary.json", {"count": 1, "pageSize": 36, "partitions": []})
    _json(views / "authors_pages/1.json", [])
    _json(views / "authors_index.json", {"partitions": [{"file": "authors_index/aa.json"}]})
    _json(views / "authors_index/aa.json", {})
    _json(views / "authors_search.json", {"partitions": []})
    _json(views / "institutions_summary.json", {"count": 1, "pageSize": 16, "partitions": ["aa"]})
    _json(views / "institutions_pages/1.json", [])
    _json(views / "institutions_index.json", {"partitions": ["aa"]})
    _json(views / "institutions_index/aa.json", {})
    shared_body = b'{"records":{}}\n'
    shared_name = f"ab.{sha256(shared_body).hexdigest()[:16]}.json"
    shared = root / "shared/works" / shared_name
    _json(shared, {"records": {}})
    _json(
        views / "shared_works.json",
        {"schema": "shared-works-map-v1", "shards": {"ab": f"shared/works/{shared_name}"}},
    )
    return scope


def test_aggregate_validation_requires_partitions_and_rejects_strays(tmp_path: Path) -> None:
    scope = aggregate_tree(tmp_path)
    (scope / "views/evidence_bundle/v/core/000000-000001.json").unlink()
    with pytest.raises(PublishError, match="missing partition"):
        region_r2.build_aggregate_manifest(scope, "world")

    scope = aggregate_tree(tmp_path / "again")
    _json(scope / "views/stray.json", {})
    with pytest.raises(PublishError, match="stray file"):
        region_r2.build_aggregate_manifest(scope, "world")


def test_aggregate_manifest_accepts_matching_heatmap_and_rejects_stale_one(tmp_path: Path) -> None:
    scope = aggregate_tree(tmp_path)
    manifest_path = scope / "views/evidence_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.update({"generation": "g1", "count": 0})
    _json(manifest_path, manifest)
    heatmap_path = scope / "views/evidence_heatmap.json"
    _json(heatmap_path, {"schema": "evidence-heatmap-v1", "generation": "g1", "count": 0})
    published = region_r2.build_aggregate_manifest(scope, "world")
    assert "views/evidence_heatmap.json" in published.objects
    _json(heatmap_path, {"schema": "evidence-heatmap-v1", "generation": "old", "count": 0})
    with pytest.raises(PublishError, match="invalid evidence heatmap summary"):
        region_r2.build_aggregate_manifest(scope, "world")


def test_aggregate_validation_rejects_map_with_missing_shared_shard(tmp_path: Path) -> None:
    scope = aggregate_tree(tmp_path)
    _json(
        scope / "views/shared_works.json",
        {
            "schema": "shared-works-map-v1",
            "shards": {"ab": "shared/works/ab." + "f" * 16 + ".json"},
        },
    )
    with pytest.raises(PublishError, match="missing shared shard"):
        region_r2.build_aggregate_manifest(scope, "world")


def test_aggregate_content_manifest_replay_has_zero_puts(tmp_path: Path) -> None:
    scope = aggregate_tree(tmp_path)
    first = region_r2.build_aggregate_manifest(scope, "world")
    second = region_r2.build_aggregate_manifest(scope, "world")
    assert first.body == second.body
    assert plan_publish(second, first).write_count == 0


def test_shared_upload_and_scope_catalog_promote_last(tmp_path: Path) -> None:
    events: list[str] = []

    class FakeClient:
        target_id = "fake"

        def get_manifest(self):
            return None

        def put(self, key, body, charge, **kwargs):
            events.append(key)
            charge()

    scope = aggregate_tree(tmp_path)
    shared = region_r2.build_aggregate_shared_manifest(tmp_path / "shared")
    scope_manifest = region_r2.build_aggregate_manifest(scope, "world")
    targets = [
        PublishTarget(
            tmp_path / "shared", shared, lambda _raw: shared, FakeClient(), aggregate=True
        ),
        PublishTarget(
            scope, scope_manifest, lambda _raw: scope_manifest, FakeClient(), aggregate=True
        ),
    ]
    publish_many(targets, tmp_path / "counter.json", apply=True, ceiling=30)
    assert events.index("manifest.json") < events.index("views/evidence_core.json")
    assert events.index("views/evidence_bundle/v/core/000000-000001.json") < events.index(
        "views/evidence_manifest.json"
    )
    assert events.index("views/authors_index/aa.json") < events.index("views/authors_index.json")
    assert events[-1] == "manifest.json"
    assert events.count("manifest.json") == 2


def test_aggregate_write_ceiling_refuses_before_any_put(tmp_path: Path) -> None:
    scope = aggregate_tree(tmp_path)
    manifest = region_r2.build_aggregate_manifest(scope, "world")
    client = SimpleNamespace(
        target_id="fake",
        get_manifest=lambda: None,
        put=lambda *_args, **_kwargs: pytest.fail("PUT called"),
    )
    target = PublishTarget(scope, manifest, lambda _raw: manifest, client)
    with pytest.raises(PublishError, match="write ceiling"):
        publish_many([target], tmp_path / "counter.json", apply=True, ceiling=0)


def test_aggregate_apply_requires_explicit_gate(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        publish_region_r2.main(
            ["--aggregate", "world", "--aggregate-root", str(tmp_path), "--apply"]
        )


class _R2Store:
    """Small remote object store that charges attempts before applying PUTs."""

    target_id = "aggregate-test"

    def __init__(self, objects: dict[str, bytes] | None = None, *, fail_key: str | None = None):
        self.objects = dict(objects or {})
        self.fail_key = fail_key
        self.failed = False
        self.events: list[str] = []

    def get_manifest(self):
        return self.objects.get("manifest.json")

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
        self.events.append(key)
        if key == self.fail_key and not self.failed:
            self.failed = True
            raise PublishError("injected PUT failure")
        self.objects[key] = body


def _aggregate_target(scope: Path, store: _R2Store) -> PublishTarget:
    manifest = region_r2.build_aggregate_manifest(scope, "world")
    return PublishTarget(
        scope, manifest, lambda raw: region_r2.parse_manifest(raw, "world"), store, aggregate=True
    )


def test_aggregate_interruption_keeps_manifest_and_retry_only_puts_missing_objects(
    tmp_path: Path,
) -> None:
    scope = aggregate_tree(tmp_path / "stage")
    # Give the previous release a distinct object and manifest; new objects are absent remotely.
    previous_body = b'{"previous":true}\n'
    previous_info = region_r2.ObjectInfo(sha256(previous_body).hexdigest(), len(previous_body))
    previous = region_r2._manifest("world", {"previous.json": previous_info})
    store = _R2Store(
        {"previous.json": previous_body, "manifest.json": previous.body},
        fail_key="views/network.json",
    )
    target = _aggregate_target(scope, store)
    counter = tmp_path / "counter.json"

    def fixed_clock():
        return datetime(2026, 12, 1, tzinfo=UTC)

    with pytest.raises(PublishError, match="injected PUT failure"):
        publish_many([target], counter, apply=True, ceiling=30, clock=fixed_clock)

    assert store.get_manifest() == previous.body
    attempted = list(store.events)
    assert "manifest.json" not in attempted
    assert json.loads(counter.read_bytes()) == {"2026-12": len(attempted)}
    already_written = {key for key in attempted if key != "views/network.json"}
    journal = counter.parent / "r2_journal" / f"{sha256(store.target_id.encode()).hexdigest()}.json"
    assert json.loads(journal.read_bytes())["objects"] == {
        key: target.manifest.objects[key].sha256 for key in already_written
    }

    store.fail_key = None
    store.events.clear()
    publish_many(
        [_aggregate_target(scope, store)], counter, apply=True, ceiling=100, clock=fixed_clock
    )

    assert not already_written.intersection(store.events)
    assert store.get_manifest() == target.manifest.body
    assert not journal.exists()
    assert json.loads(counter.read_bytes()) == {"2026-12": len(attempted) + len(store.events)}


def test_shared_shard_interruption_does_not_promote_scope_manifest(tmp_path: Path) -> None:
    scope = aggregate_tree(tmp_path / "stage")
    shared = region_r2.build_aggregate_shared_manifest(tmp_path / "stage/shared")
    scope_manifest = region_r2.build_aggregate_manifest(scope, "world")
    shared_store = _R2Store(fail_key=next(iter(shared.objects)))
    scope_store = _R2Store()
    targets = [
        PublishTarget(
            tmp_path / "stage/shared",
            shared,
            lambda raw: region_r2.parse_manifest(raw, "_shared"),
            shared_store,
            aggregate=True,
        ),
        PublishTarget(
            scope,
            scope_manifest,
            lambda raw: region_r2.parse_manifest(raw, "world"),
            scope_store,
            aggregate=True,
        ),
    ]

    with pytest.raises(PublishError, match="injected PUT failure"):
        publish_many(targets, tmp_path / "counter.json", apply=True, ceiling=30)

    assert scope_store.events == []
    assert scope_store.get_manifest() is None


def test_aggregate_rollback_keeps_previous_objects_and_repromotes_manifest(tmp_path: Path) -> None:
    scope = aggregate_tree(tmp_path / "stage")
    old_body = b'{"release":"old"}\n'
    old_info = region_r2.ObjectInfo(sha256(old_body).hexdigest(), len(old_body))
    old = region_r2._manifest("world", {"views/old.json": old_info})
    store = _R2Store({"views/old.json": old_body, "manifest.json": old.body})
    counter = tmp_path / "counter.json"

    publish_many([_aggregate_target(scope, store)], counter, apply=True, ceiling=30)
    assert store.objects["views/old.json"] == old_body

    store.put("manifest.json", old.body, lambda: None)
    assert store.get_manifest() == old.body
    assert store.objects["views/old.json"] == old_body


def test_aggregate_monthly_ledger_ceiling_stops_before_first_put(tmp_path: Path) -> None:
    scope = aggregate_tree(tmp_path)
    manifest = region_r2.build_aggregate_manifest(scope, "world")
    store = _R2Store()
    counter = tmp_path / "counter.json"
    month = "2026-12"
    counter.write_text(json.dumps({month: 2}), encoding="utf-8")
    target = PublishTarget(
        scope, manifest, lambda raw: region_r2.parse_manifest(raw, "world"), store, aggregate=True
    )

    with pytest.raises(PublishError, match="Monthly R2 write ceiling"):
        publish_many(
            [target],
            counter,
            apply=True,
            ceiling=2,
            clock=lambda: datetime(2026, 12, 1, tzinfo=UTC),
        )

    assert store.events == []
    assert json.loads(counter.read_bytes()) == {month: 2}


def test_remote_aggregate_plan_uses_content_manifests_without_network(
    tmp_path: Path, monkeypatch
) -> None:
    aggregate_tree(tmp_path / "stage")

    class FakeClient:
        target_id = "offline"

        def get_manifest(self):
            return None

    monkeypatch.setattr(publish_region_r2, "load_credentials", lambda *_args: object())
    monkeypatch.setattr(publish_region_r2, "load_registry", lambda *_args: object())
    monkeypatch.setattr(publish_region_r2, "atlas_regions", lambda *_args: ())
    monkeypatch.setattr(publish_region_r2, "R2Client", lambda *_args: FakeClient())
    report_path = tmp_path / "plan.json"
    assert (
        publish_region_r2.main(
            [
                "--aggregate",
                "world",
                "--aggregate-root",
                str(tmp_path / "stage"),
                "--remote",
                "--root",
                str(tmp_path),
                "--counter",
                str(tmp_path / "counter.json"),
                "--report-json",
                str(report_path),
            ]
        )
        == 0
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["complete"] is True
    assert report["totals"]["puts"] > 0
    assert {"_shared", "world"} <= report["regions"].keys()
