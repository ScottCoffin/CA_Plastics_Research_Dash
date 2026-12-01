"""Header regions menus are filled from regions.json, never a hard-coded count."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "framework" / "src"
RUNTIME_CHECK = ROOT / "tests" / "framework_regions_pop_runtime.mjs"
PAGES = {
    SRC / "explore.md": 'getElementById("regions-pop")',
    SRC / "groups.md": 'getElementById("groups-regions-pop")',
    SRC / "components" / "landing_story.js": "fillRegionsPops(root.querySelectorAll(",
    SRC / "components" / "updates.js": "fillRegionsPops([pop], {root: M.siteRootUrl(",
}


@pytest.mark.parametrize("path", sorted(PAGES), ids=lambda p: p.name)
def test_menus_use_the_live_region_list(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert "fillRegionsPops" in text
    assert PAGES[path] in text
    assert "2 regions" not in text


def test_no_global_page_hard_codes_a_region_count() -> None:
    for path in [SRC / "updates.md", *sorted((SRC / "updates").glob("*.md"))]:
        assert "2 regions" not in path.read_text(encoding="utf-8"), path


def test_runtime_check_passes() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    result = subprocess.run(
        [node, str(RUNTIME_CHECK)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "ok regions pop" in result.stdout
