from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from test_scope_aggregate_views import _global_data

from atlas.build.scope_aggregate_views import build_scope_views

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "tests" / "framework_evidence_aggregate_runtime.mjs"


def test_aggregate_evidence_reader_against_builder_fixture(tmp_path: Path) -> None:
    data = _global_data(tmp_path)
    built = build_scope_views(data, "world", partition_size=2)
    files = {path.as_posix(): content.decode("utf-8") for path, content in built.items()}
    manifest = json.loads(files["views/evidence_manifest.json"])
    core = json.loads(files["views/evidence_core.json"])
    facet_counts = json.loads(files["views/evidence_facet_counts.json"])
    detail = json.loads(files["views/evidence_detail/1.json"])
    files["views/evidence_detail/2.json"] = json.dumps(
        {
            "schema": "evidence-detail-v1",
            "page": 2,
            "rows": [{"work_id": "W101", "title": "Page two"}],
        },
        separators=(",", ":"),
    )
    shard_paths = sorted(path for path in files if path.startswith("shared/works/"))
    files["views/shared_works.json"] = json.dumps(
        {
            "schema": "shared-works-map-v1",
            "shards": {Path(path).name[:2]: path for path in shard_paths},
        },
        separators=(",", ":"),
    )
    work_id = detail["rows"][0]["work_id"]
    prefix = hashlib.sha256(work_id.encode("utf-8")).hexdigest()[:2]
    shard_path = next(path for path in shard_paths if Path(path).name.startswith(prefix + "."))
    shard = json.loads(files[shard_path])
    fixture = {
        "files": files,
        "manifest": manifest,
        "core": core,
        "facetCounts": facet_counts,
        "detail": detail,
        "sharedRecords": shard["records"],
    }
    fixture_path = tmp_path / "aggregate_evidence_fixture.json"
    fixture_path.write_text(json.dumps(fixture), encoding="utf-8")

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    result = subprocess.run(
        [node, str(RUNTIME), str(fixture_path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-4000:]
    assert "framework_evidence_aggregate_runtime: all checks passed" in result.stdout


def test_country_evidence_branch_still_uses_country_bundle_format() -> None:
    source = (ROOT / "framework/src/components/evidence.js").read_text(encoding="utf-8")
    assert 'BitmaskIndex.load(evidenceUrl("bundle/"))' in source
    assert "if (isRegion())" in source and "mountEvidence(scope = regionSlug())" in source


def test_aggregate_paints_before_materializing_and_keeps_country_branch() -> None:
    source = (ROOT / "framework/src/components/evidence.js").read_text(encoding="utf-8")
    aggregate = source.index("if (isAggregateScope()) {")
    paint = source.index("paintAggregateOpening(opened);", aggregate)
    ready = source.index("await app.table.ready;", paint)
    materialize = source.index("app.materializationPromise = reader.materialize()", paint)
    country_branch = source.index("} else if (isRegion()) {", aggregate)
    country_load = source.index('BitmaskIndex.load(evidenceUrl("bundle/"))', country_branch)
    assert aggregate < paint < ready < materialize < country_branch < country_load
    assert "setAggregateFiltersLoading(true)" in source[aggregate:paint]
    assert "app.aggregateReader.loadAllTitles()" in source
