"""Offline tests for staging the EM-SCOPE-3 local owner preview."""

from __future__ import annotations

import json
from pathlib import Path

from scripts import build_scope_preview
from scripts.build_scope_preview import FRAMEWORK, REPO, _add_noindex, stage_preview


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def test_stages_selected_country_and_aggregate_payloads(tmp_path: Path, monkeypatch) -> None:
    # The script only writes under scratch/ or the OS temp folder; a custom --basetemp (the clean
    # worktree gate) is neither, so allow exactly this test's folder.
    monkeypatch.setattr(build_scope_preview, "_allow_out", lambda out: tmp_path in out.parents)
    data = tmp_path / "site-data"
    overviews = tmp_path / "overviews"
    out = tmp_path / "run"
    write_json(
        data / "global" / "regions.json",
        {
            "schema_version": "regions-v1",
            "regions": [
                {"slug": "kenya", "name": "Kenya", "continent": "Africa", "works": 266},
                {"slug": "grenada", "name": "Grenada", "continent": "North America", "works": 3},
            ],
        },
    )
    write_json(
        data / "kenya" / "region.json",
        {"schema": "region-v1", "name": "Kenya", "stats": {"works_total": 266}},
    )
    write_json(data / "kenya" / "extra.json", {"copied": True})
    write_json(
        data / "grenada" / "region.json",
        {"schema": "region-v1", "name": "Grenada", "stats": {"works_total": 3}},
    )
    for scope, works in (("africa", 1000), ("world", 5000)):
        write_json(
            overviews / scope / "region.json",
            {
                "schema": "region-v1",
                "name": scope.title(),
                "stats": {"works_total": works},
            },
        )

    stage_preview(data, overviews, out, ("kenya", "grenada", "africa", "world"))
    staged = json.loads(
        (out / "src" / "data" / "global" / "regions.json").read_text(encoding="utf-8")
    )
    entries = {entry["slug"]: entry for entry in staged["regions"]}
    assert entries["kenya"]["hostingTier"] == "pages"
    assert entries["kenya"]["kind"] == "country"
    assert entries["kenya"]["views"] == ["index", "evidence"]
    registry_module = (out / "src" / "components" / "region_registry.js").read_text(
        encoding="utf-8"
    )
    kenya_row = next(
        line for line in registry_module.splitlines() if 'Object.freeze({slug: "kenya",' in line
    )
    assert 'hostingTier: "pages"' in kenya_row
    assert entries["grenada"]["works"] == 3
    assert entries["africa"]["parent"] == "world"
    assert entries["africa"]["views"] == ["index"]
    assert entries["world"]["kind"] == "world"
    assert entries["world"]["works"] == 5000
    africa_region = json.loads((out / "src" / "data" / "africa" / "region.json").read_text())
    world_region = json.loads((out / "src" / "data" / "world" / "region.json").read_text())
    assert (africa_region["kind"], africa_region["parent"]) == ("continent", "world")
    assert (world_region["kind"], world_region["parent"]) == ("world", None)
    assert (out / "src" / "data" / "kenya" / "extra.json").is_file()
    assert sorted(path.name for path in (out / "src" / "data" / "africa").iterdir()) == [
        "region.json"
    ]
    assert sorted(path.name for path in (out / "src" / "data" / "world").iterdir()) == [
        "region.json"
    ]
    assert (out / "src" / "[scope]" / "index.md").is_file()
    assert (out / "src" / "style.css").is_file()
    assert (out / "src" / "design" / "tokens.css").is_file()
    # The Framework data-loader cache is gitignored: copied only when this checkout has one.
    cache = FRAMEWORK / "src" / ".observablehq" / "cache"
    assert (out / "src" / ".observablehq" / "cache").is_dir() == cache.is_dir()


def test_refuses_output_outside_repository_scratch(tmp_path: Path) -> None:
    import pytest

    with pytest.raises(ValueError, match="--out must be a child"):
        stage_preview(tmp_path, tmp_path, REPO.parent / "outside-scope-preview", ("kenya",))


def test_adds_noindex_to_every_page_idempotently(tmp_path: Path) -> None:
    (tmp_path / "nested").mkdir()
    (tmp_path / "index.html").write_text("<html><head></head></html>", encoding="utf-8")
    (tmp_path / "nested" / "evidence.html").write_text(
        '<html><head><meta name="robots" content="noindex"></head></html>', encoding="utf-8"
    )
    assert _add_noindex(tmp_path) == 1
    assert _add_noindex(tmp_path) == 0
    assert 'name="robots" content="noindex"' in (tmp_path / "index.html").read_text(
        encoding="utf-8"
    )
