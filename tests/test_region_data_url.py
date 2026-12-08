"""GP-5 step 1: region-aware data URLs in framework/src/components/atlas.js.

The Node runtime checks live in tests/framework_region_data_url_runtime.mjs. This runner finds node
with shutil.which (skips when it is absent) and checks that the generated ATLAS_REGIONS in
region_registry.js (which atlas.js derives REGION_SLUGS from) matches the tier A slugs in
regions/_registry.yml, the single source of truth for region slugs.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ATLAS = ROOT / "framework" / "src" / "components" / "atlas.js"
REGISTRY_JS = ROOT / "framework" / "src" / "components" / "region_registry.js"
RUNTIME = ROOT / "tests" / "framework_region_data_url_runtime.mjs"


def _registry_region_slugs() -> list[str]:
    # Atlas regions: registry regions with a data folder holding index.json (GP-SCALE-2 adds
    # tier B and C countries). The root tier (global) has no data folder and is not a region slug.
    from atlas.regions.atlas import atlas_regions

    return sorted(region.slug for region in atlas_regions())


def test_region_slugs_match_registry() -> None:
    source = ATLAS.read_text(encoding="utf-8")
    assert 'from "./region_registry.js"' in source, (
        "atlas.js must derive REGION_SLUGS from region_registry.js"
    )
    assert "export const REGION_SLUGS = Object.freeze(ATLAS_REGIONS.map(" in source
    registry = REGISTRY_JS.read_text(encoding="utf-8")
    block = re.search(r"export const ATLAS_REGIONS = Object\.freeze\(\[(.*?)\]\);", registry, re.S)
    assert block, "region_registry.js must export ATLAS_REGIONS as Object.freeze([...])"
    rows = re.findall(r"Object\.freeze\(\{([^}]*)\}\)", block.group(1))
    slugs = sorted(
        re.search(r'slug: "([a-z0-9_-]+)"', row).group(1)
        for row in rows
        if not re.search(r'kind: "(?:world|continent)"', row)
    )
    assert slugs == _registry_region_slugs()
    assert 'DEFAULT_REGION_SLUG = "california"' in source


def test_node_runtime_region_data_urls() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH (source ~/.bashrc puts it there)")
    result = subprocess.run(
        [node, str(RUNTIME), str(ATLAS), json.dumps(_registry_region_slugs())],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert "region data URL runtime checks passed" in result.stdout
