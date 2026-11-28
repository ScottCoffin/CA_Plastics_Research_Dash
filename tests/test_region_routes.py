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


def test_render_rejects_unknown_placeholder() -> None:
    region = AtlasRegion("norway", "Norway", templated=True)
    with pytest.raises(ValueError, match="unknown placeholder"):
        BRR.render_page("{{nope}}", region, (region,))


def test_registry_js_lists_every_region_and_route() -> None:
    regions = (
        AtlasRegion("california", "California", templated=False),
        AtlasRegion("norway", "Norway", templated=True),
    )
    js = BRR.render_registry_js(regions, (("Authors", "authors"),))
    assert '  Object.freeze({slug: "norway", name: "Norway", templated: true}),\n' in js
    assert '  Object.freeze(["Authors", "authors"]),\n' in js
    assert js.endswith("]);\n")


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
