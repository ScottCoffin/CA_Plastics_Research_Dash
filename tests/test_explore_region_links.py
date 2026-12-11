"""Explore country panels link to region pages listed in regions.json (EXPLORE-REGION-LINKS)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "framework" / "src" / "components" / "explore.js"
STYLE = ROOT / "framework" / "src" / "components" / "explore.css"
RUNTIME_CHECK = ROOT / "tests" / "framework_explore_region_links_runtime.mjs"


def test_module_reads_regions_json_optionally_through_global_data_url() -> None:
    js = MODULE.read_text(encoding="utf-8")
    assert 'fetch(globalDataUrl("regions.json"), {cache: "no-cache"})' in js
    assert "const [response, worldResponse] = await Promise.all([" in js
    assert "regionsByIso(regions?.ok ? await regions.json().catch(() => null) : null)" in js
    assert "for (const [iso, region] of loaded) REGION_BY_ISO.set(iso, region)" in js


def test_listed_countries_get_a_plain_region_page_link() -> None:
    js = MODULE.read_text(encoding="utf-8")
    assert 'href="${regionPageUrl(region.slug)}"' in js
    assert "Open the ${name} region page" in js
    assert 'REGION_BY_ISO.get("US-CA")' in js
    assert "California region page" in js
    assert "Open the ${esc(region.name)} region page" in js
    assert 'class="country-region-link"' in js
    assert "regionProfile(region, california)" in js
    assert "arrive with the global build" not in js


def test_region_links_are_built_from_the_site_root_helper_only() -> None:
    js = MODULE.read_text(encoding="utf-8")
    assert "new URL(route ? `${folder}/${route}` : `${folder}/`, root).href" in js
    assert "root = siteRoot()" in js
    assert (
        "https://"
        not in js.split("export function regionsByIso", 1)[1].split(
            "export async function mountExplore", 1
        )[0]
    )


def test_region_link_style_is_scoped_and_uses_no_hex_colour() -> None:
    css = STYLE.read_text(encoding="utf-8")
    assert ".gx .notice .row2 a.btn" in css
    assert "#" not in css.split(".gx .notice .row2 a.btn", 1)[1].split("}", 1)[0]


def test_node_runtime_region_index_and_urls() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.fail(
            "Node.js is required for the region links runtime check; install Node.js 20 or newer."
        )
    result = subprocess.run(
        [node, str(RUNTIME_CHECK)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "ok explore region links" in result.stdout
