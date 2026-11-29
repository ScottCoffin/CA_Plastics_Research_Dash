"""GP-SCALE-1: every templated regional atlas page comes from one template set and the registry."""

from __future__ import annotations

import importlib.util
import json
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
TEMPLATE_INDEX = "title: {{name}}\nmount({{slug}})\nlink: {{name_url}}%20atlas\n{{regions_menu}}\n"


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
    (routes / "authors.md").write_text(TEMPLATE_INDEX, encoding="utf-8", newline="\n")
    (root / "framework" / "src" / "components").mkdir(parents=True)
    return root


def test_atlas_regions_keeps_registry_order_and_filters(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    regions = atlas_regions(root)
    assert regions == (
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
    receipts = json.loads((root / HOSTING_SIZES).read_bytes())
    assert receipts["norway"] == [PAGES_LIMIT + 3, PAGES_LIMIT + 1]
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
    root = make_tree(tmp_path)
    assert region_routes(root) == (("Authors", "authors"), ("About", "about"))


def test_render_marks_current_region_and_encodes_name() -> None:
    regions = (
        AtlasRegion("california", "California", templated=False),
        AtlasRegion("cote", "Côte d'Ivoire", templated=True),
    )
    page = BRR.render_page(TEMPLATE_INDEX, regions[1], regions)
    assert "{{" not in page and "}}" not in page
    assert "title: Côte d'Ivoire" in page
    assert "mount(cote)" in page
    assert "link: C%C3%B4te%20d%27Ivoire%20atlas" in page
    assert '        <li><a href="../california/">California</a></li>' in page
    assert '        <li><a href="../cote/" aria-current="page">Côte d\'Ivoire</a></li>' in page
    assert page.count("aria-current") == 1


def test_regions_menu_unchanged_at_or_below_threshold() -> None:
    regions = tuple(AtlasRegion(f"r{i}", f"Region {i}", templated=True) for i in range(3))
    menu = BRR.regions_menu(regions, "r1", search_at=3)
    assert "rg-regions" not in menu
    assert menu == "\n".join(
        [
            '        <li><a href="../r0/">Region 0</a></li>',
            '        <li><a href="../r1/" aria-current="page">Region 1</a></li>',
            '        <li><a href="../r2/">Region 2</a></li>',
        ]
    )


def test_regions_menu_adds_search_above_threshold() -> None:
    regions = tuple(AtlasRegion(f"r{i}", f"Region {i}", templated=True) for i in range(4))
    lines = BRR.regions_menu(regions, "r2", search_at=3).split("\n")
    assert lines[0] == BRR.MENU_FIND_ROW
    assert lines[0].startswith('        <li class="rg-regions-find">')
    assert "data-region-filter" in lines[0]
    assert lines[-2:] == [
        '        <li class="rg-regions-none" hidden>No region matches.</li>',
        '        <li class="rg-regions-all"><a href="../explore">All countries on the map</a></li>',
    ]
    items = lines[1:-2]
    assert [line.split('href="../')[1].split("/")[0] for line in items] == ["r0", "r1", "r2", "r3"]
    assert sum("aria-current" in line for line in items) == 1
    assert 'href="../r2/" aria-current="page"' in items[2]


def test_regions_menu_default_threshold_is_twenty() -> None:
    assert BRR.MENU_SEARCH_AT == 20
    regions = tuple(AtlasRegion(f"r{i}", f"Region {i}", templated=True) for i in range(20))
    assert "rg-regions" not in BRR.regions_menu(regions, "r0")
    more = regions + (AtlasRegion("r20", "Region 20", templated=True),)
    assert BRR.regions_menu(more, "r0").startswith(BRR.MENU_FIND_ROW)


def test_render_rejects_unknown_placeholder() -> None:
    region = AtlasRegion("norway", "Norway", templated=True)
    with pytest.raises(ValueError, match="unknown placeholder"):
        BRR.render_page("{{nope}}", region, (region,))


def test_render_page_selects_california_and_region_blocks() -> None:
    template = "{{#if california}}\nCalifornia\n{{/if}}\n{{#if region}}\n{{name}}\n{{/if}}\n"
    california = AtlasRegion("california", "California", templated=False)
    norway = AtlasRegion("norway", "Norway", templated=True)
    assert BRR.render_page(template, california, (california, norway)) == "California\n"
    assert BRR.render_page(template, norway, (california, norway)) == "Norway\n"


def test_california_template_opt_in_is_per_page(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    templates = root / "framework" / "region_templates"
    (templates / "authors.md").write_text(
        "<!-- california-template: true -->\n"
        "{{#if california}}\nCA\n{{/if}}\n"
        "{{#if region}}\n{{name}}\n{{/if}}\n",
        encoding="utf-8",
    )
    (templates / "about.md").write_text("{{name}} about\n", encoding="utf-8")

    outputs = BRR.expected_outputs(root)
    california_authors = root / "framework" / "src" / "california" / "authors.md"
    norway_authors = root / "framework" / "src" / "norway" / "authors.md"
    california_about = root / "framework" / "src" / "california" / "about.md"
    assert outputs[california_authors].replace("\r\n", "\n") == "CA\n"
    assert outputs[norway_authors].replace("\r\n", "\n") == "Norway\n"
    assert california_about not in outputs


def test_registry_js_lists_every_region_and_route() -> None:
    regions = (
        AtlasRegion("california", "California", templated=False),
        AtlasRegion("norway", "Norway", templated=True),
    )
    js = BRR.render_registry_js(regions, (("Authors", "authors"),))
    assert (
        'Object.freeze({slug: "norway", name: "Norway", templated: true, hostingTier: "pages"})'
        in js
    )
    assert '  Object.freeze(["Authors", "authors"]),\n' in js
    assert js.endswith("]);\n")


def _allowlist(root: Path, slug: str) -> None:
    folder = root / "site" / "data" / slug
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ambassador_institutions.json").write_text('{"institutions": []}', encoding="utf-8")


def test_worker_regions_ts_skips_region_without_allowlist(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    _allowlist(root, "california")  # norway is an atlas region but has no allowlist file
    ts = BRR.expected_outputs(root)[root / BRR.WORKER_REGIONS_TS]
    assert 'export const REGIONS = ["california"] as const;\n' in ts
    assert "norway" not in ts
    assert '  "california": r_california,\n' in ts


def test_worker_regions_ts_has_every_region_with_an_allowlist(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    _allowlist(root, "california")
    _allowlist(root, "norway")
    assert BRR.main(["--root", str(root)]) == 0
    ts = (root / "worker" / "src" / "regions.generated.ts").read_text(encoding="utf-8")
    assert ts.startswith("// Generated by scripts/build_region_routes.py")
    assert ts.count('import r_california from "../../site/data/california/') == 1
    assert ts.count('import r_norway from "../../site/data/norway/') == 1
    assert 'export const REGIONS = ["california", "norway"] as const;\n' in ts
    assert ts.count('  "norway": r_norway,\n') == 1
    assert BRR.main(["--check", "--root", str(root)]) == 0


def test_worker_regions_ts_maps_hyphenated_slug_to_identifier() -> None:
    ts = BRR.render_worker_regions_ts(("south-sudan",))
    south = '"../../site/data/south-sudan/ambassador_institutions.json"'
    assert f"import r_south_sudan from {south};\n" in ts
    assert '  "south-sudan": r_south_sudan,\n' in ts


def test_worker_regions_ts_rejects_unsafe_slug() -> None:
    with pytest.raises(ValueError, match="not lowercase"):
        BRR.render_worker_regions_ts(('x"; evil',))


def test_check_detects_drift_and_stray_files(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert BRR.main(["--root", str(root)]) == 0
    assert BRR.main(["--check", "--root", str(root)]) == 0

    page = root / "framework" / "src" / "norway" / "authors.md"
    page.write_text("drifted\n", encoding="utf-8")
    assert BRR.main(["--check", "--root", str(root)]) == 1
    assert page.read_text(encoding="utf-8") == "drifted\n"

    assert BRR.main(["--root", str(root)]) == 0
    assert BRR.main(["--check", "--root", str(root)]) == 0
    stray = root / "framework" / "src" / "norway" / "extra.md"
    stray.write_text("x\n", encoding="utf-8")
    assert BRR.main(["--check", "--root", str(root)]) == 1
    assert stray.exists()


def test_check_detects_missing_registry_js(tmp_path: Path) -> None:
    root = make_tree(tmp_path)
    assert BRR.main(["--root", str(root)]) == 0
    (root / "framework" / "src" / "components" / "region_registry.js").unlink()
    assert BRR.main(["--check", "--root", str(root)]) == 1


def test_committed_region_routes_are_current() -> None:
    assert BRR.main(["--check"]) == 0
