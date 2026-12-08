"""GP-SCALE and EM-SCOPE-3 route registry and receipt generation checks."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from atlas.regions.atlas import (
    AtlasRegion,
    atlas_regions,
    region_routes,
    templated_slugs,
    valid_region_name,
)
from atlas.regions.hosting import HOSTING_SIZES, PAGES_LIMIT

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_region_routes", ROOT / "scripts" / "build_region_routes.py"
)
assert SPEC and SPEC.loader
BRR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRR)

REGISTRY = """\
schema_version: 1
regions:
  - slug: global
    name: Global
    tier: root
    parent: null
    status: active
    predicate: null
  - slug: california
    name: California
    tier: A
    parent: null
    status: active
    site_data_dir: site/data/california
    predicate:
      country_codes: ["US"]
  - slug: norway
    name: Norway
    tier: A
    parent: null
    status: planned
    site_data_dir: site/data/norway
    predicate:
      country_codes: ["NO"]
  - slug: ghost
    name: Ghost
    tier: A
    parent: null
    status: planned
    site_data_dir: site/data/ghost
    predicate:
      country_codes: ["GX"]
  - slug: oldland
    name: Oldland
    tier: A
    parent: null
    status: retired
    site_data_dir: site/data/oldland
    predicate:
      country_codes: ["OL"]
  - slug: nodata
    name: Nodata
    tier: A
    parent: null
    status: planned
    predicate:
      country_codes: ["ND"]
"""
ROUTES = [["Authors", "authors"], ["About", "about"]]


def make_tree(root: Path, *, with_index: tuple[str, ...] = ("california", "norway")) -> Path:
    (root / "regions").mkdir(parents=True)
    (root / "regions" / "_registry.yml").write_text(REGISTRY, encoding="utf-8")
    for slug in ("california", "norway", "ghost", "oldland"):
        folder = root / "site" / "data" / slug
        folder.mkdir(parents=True)
        if slug in with_index:
            (folder / "index.json").write_text("{}", encoding="utf-8")
    routes = root / "framework" / "region_templates"
    routes.mkdir(parents=True)
    (routes / "routes.json").write_text(json.dumps(ROUTES), encoding="utf-8")
    shared = root / "framework" / "src" / "[scope]"
    shared.mkdir(parents=True)
    (shared / "index.md").write_text("parameterised", encoding="utf-8")
    (root / "framework" / "src" / "components").mkdir(parents=True)
    return root


def test_atlas_regions_keeps_registry_order_and_filters(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert atlas_regions(root) == (
        AtlasRegion("california", "California", templated=False),
        AtlasRegion("norway", "Norway", templated=True),
    )
    assert templated_slugs(root) == ("norway",)


def test_region_without_index_json_or_retired_is_excluded(tmp_path: Path) -> None:
    root = make_tree(tmp_path, with_index=("california",))
    assert [r.slug for r in atlas_regions(root)] == ["california"]


def test_r2_pages_still_resolve_after_large_index_is_removed_from_git(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    folder = root / "site/data/norway"
    index = folder / "index.json"
    with index.open("wb") as output:
        output.truncate(PAGES_LIMIT + 1)
    (folder / "region.json").write_text("{}", encoding="utf-8")
    assert BRR.main(["--root", str(root)]) == 0
    assert json.loads((root / HOSTING_SIZES).read_bytes())["norway"] == [
        PAGES_LIMIT + 3,
        PAGES_LIMIT + 1,
    ]
    assert 'hostingTier: "r2"' in (root / BRR.REGISTRY_JS).read_text(encoding="utf-8")
    index.unlink()
    assert BRR.main(["--root", str(root), "--check"]) == 0
    assert atlas_regions(root)[1].hosting_tier == "r2"

    index.write_text("{}", encoding="utf-8")
    (folder / "work_text").mkdir()
    (folder / "work_text/abstracts.json").write_text("{}", encoding="utf-8")
    assert BRR.main(["--root", str(root)]) == 0
    assert atlas_regions(root)[1].hosting_tier == "pages"
    assert json.loads((root / HOSTING_SIZES).read_bytes()) == {}


def test_templated_region_name_must_be_letters_and_safe_punctuation(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    registry = root / "regions" / "_registry.yml"
    registry.write_text(REGISTRY.replace("name: Norway", "name: Nor<way>"), encoding="utf-8")
    with pytest.raises(ValueError, match="letters"):
        atlas_regions(root)


@pytest.mark.parametrize(
    "name", ["Norway", "Côte d'Ivoire", "St. Kitts (Nevis)", "Bosnia-Herzegovina"]
)
def test_safe_region_names_are_accepted(name: str) -> None:
    assert valid_region_name(name)


@pytest.mark.parametrize("name", ["Norway2", "A&B", "<b>x</b>", "a/b", 'say "hi"', "Norway;"])
def test_unsafe_region_names_are_rejected(name: str) -> None:
    assert not valid_region_name(name)


def test_region_routes_reads_routes_json(tmp_path: Path) -> None:
    assert region_routes(make_tree(tmp_path)) == (("Authors", "authors"), ("About", "about"))


def test_shared_scope_pages_and_concrete_route_inventory() -> None:
    pages = ROOT / "framework" / "src" / "[scope]"
    expected = {
        "about",
        "authors",
        "evidence",
        "glossary",
        "index",
        "institution",
        "institutions",
        "network",
        "search",
        "topics",
    }
    assert {path.stem for path in pages.glob("*.md")} == expected
    for path in pages.glob("*.md"):
        source = path.read_text(encoding="utf-8")
        assert "const scope = observable.params.scope;" in source, path.name
        assert "region.slug === scope && region.templated" in source, path.name
    config = (ROOT / "framework" / "observablehq.config.js").read_text(encoding="utf-8")
    assert "dynamicPaths: ATLAS_REGIONS.filter(({templated}) => templated)" in config
    assert '"index", ...REGION_ROUTES.map(([, route]) => route), "institution", "topics"' in config
    topics = (pages / "topics.md").read_text(encoding="utf-8")
    assert "__ATLAS_SCOPE_NAME__" not in topics
    assert "ATLAS-SCOPE-NAME-TOKEN" in topics


def test_postbuild_preserves_framework_titles_and_replaces_all_scope_tokens() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    script = r"""
import assert from "node:assert/strict";
import {fixHtml} from "./scripts/postbuild.mjs";
const authorsHtml = '<html><head><title>Authors | Plastiverse Live</title></head>' +
  '<body>ATLAS-SCOPE-NAME-TOKEN</body></html>';
const authors = fixHtml(
  authorsHtml,
  "kenya/authors"
);
assert.ok(authors.includes("<title>Authors | Plastiverse Live</title>"));
assert.ok(authors.includes("Kenya</body>"));
const overviewHtml = '<html><head><title>Kenya \u00b7 Plastiverse Live | ' +
  'Plastiverse Live</title></head><body>Kenya</body></html>';
const overview = fixHtml(
  overviewHtml,
  "kenya/index"
);
assert.ok(overview.includes(
  "<title>Kenya \u00b7 Plastiverse Live | Plastiverse Live</title>"
));
const coteHtml = '<html><head><title>ATLAS-SCOPE-NAME-TOKEN \u00b7 Plastiverse Live | ' +
  'Plastiverse Live</title></head><body></body></html>';
const cote = fixHtml(
  coteHtml,
  "cote-d-ivoire/index"
);
assert.ok(cote.includes(
  "<title>C\u00f4te d&#x27;Ivoire \u00b7 Plastiverse Live | Plastiverse Live</title>"
));
assert.throws(
  () => fixHtml(
    "<html><head></head><body>" + "ATLAS-SCOPE-NAME-TOKEN</body></html>",
    "unknown/page"
  ),
  /Unreplaced scope placeholder/
);
"""
    result = subprocess.run(
        [node, "--input-type=module", "-e", script],
        cwd=ROOT / "framework",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]


def test_framework_dynamic_paths_exclude_california_and_unregistered_scopes() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    script = (
        'import config from "./observablehq.config.js";'
        "process.stdout.write(JSON.stringify(config.dynamicPaths));"
    )
    result = subprocess.run(
        [node, "--input-type=module", "-e", script],
        cwd=ROOT / "framework",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    paths = json.loads(result.stdout)
    scope_routes = {path.split("/")[1] for path in paths}
    assert "california" not in scope_routes
    assert "china" in scope_routes
    assert "/china/index" in paths and "/china/institution" in paths
    assert len(paths) == len(scope_routes) * 10


def test_registry_js_lists_regions_and_routes() -> None:
    js = BRR.render_registry_js(
        (
            AtlasRegion("california", "California", templated=False),
            AtlasRegion("norway", "Norway", templated=True),
        ),
        (("Authors", "authors"),),
    )
    assert (
        'Object.freeze({slug: "norway", name: "Norway", templated: true, hostingTier: "pages"})'
        in js
    )
    assert '  Object.freeze(["Authors", "authors"]),\n' in js
    assert "framework/src/[scope]" in js
    assert js.endswith("]);\n")


def _allowlist(root: Path, slug: str) -> None:
    folder = root / "site" / "data" / slug
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ambassador_institutions.json").write_text('{"institutions": []}', encoding="utf-8")


def test_worker_regions_ts_tracks_only_allowlist_files(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    _allowlist(root, "california")
    assert BRR.main(["--root", str(root)]) == 0
    ts = (root / "worker" / "src" / "regions.generated.ts").read_text(encoding="utf-8")
    assert 'export const REGIONS = ["california"] as const;\n' in ts
    assert ts.count('import r_california from "../../site/data/california/') == 1

    _allowlist(root, "norway")
    assert BRR.main(["--root", str(root)]) == 0
    ts = (root / "worker" / "src" / "regions.generated.ts").read_text(encoding="utf-8")
    assert 'export const REGIONS = ["california", "norway"] as const;\n' in ts
    assert BRR.main(["--check", "--root", str(root)]) == 0


def test_worker_regions_ts_maps_hyphenated_slug_to_identifier() -> None:
    ts = BRR.render_worker_regions_ts(("south-sudan",))
    assert (
        'import r_south_sudan from "../../site/data/south-sudan/ambassador_institutions.json";'
        in ts
    )
    assert '  "south-sudan": r_south_sudan,\n' in ts


def test_worker_regions_ts_rejects_unsafe_slug() -> None:
    with pytest.raises(ValueError, match="not lowercase"):
        BRR.render_worker_regions_ts(('x"; evil',))


def test_registry_check_ignores_per_country_markdown(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert BRR.main(["--root", str(root)]) == 0
    stray = root / "framework" / "src" / "norway" / "extra.md"
    stray.parent.mkdir()
    stray.write_text("old generated page", encoding="utf-8")
    shared_page = root / "framework" / "src" / "[scope]" / "index.md"
    shared_page.write_text("changed shared page", encoding="utf-8")
    assert BRR.main(["--check", "--root", str(root)]) == 0
    assert shared_page.read_text(encoding="utf-8") == "changed shared page"


def test_registry_check_detects_stale_generated_outputs(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert BRR.main(["--root", str(root)]) == 0
    (root / BRR.REGISTRY_JS).write_text("drifted\n", encoding="utf-8")
    assert BRR.main(["--check", "--root", str(root)]) == 1
