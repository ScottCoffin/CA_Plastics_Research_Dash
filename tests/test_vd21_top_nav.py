"""VD-21: desktop top navigation in the Framework header, and no sidebar above 52rem."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "framework"
REGION_SHELL_CSS = ROOT / "site" / "assets" / "region_shell.css"
GROUPS = ("Explore", "Data", "Context", "Reference")
BUTTON = re.compile(r"<button\b([^>]*)>([^<]*)</button>")
ATTRIBUTE = re.compile(r'([\w-]+)="([^"]*)"')


def _header(path: str) -> str:
    config_uri = (FRAMEWORK / "observablehq.config.js").resolve().as_uri()
    script = (
        f"import({json.dumps(config_uri)}).then(m => {{"
        f"process.stdout.write(m.default.header({{title:'Test',path:{json.dumps(path)}}}));"
        "})"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=FRAMEWORK,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def _attributes(tag_attributes: str) -> dict[str, str]:
    return dict(ATTRIBUTE.findall(tag_attributes))


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_header_has_global_brand_and_california_menu() -> None:
    header = _header("/california/authors")

    assert 'class="pv-region-brand" href="./"' in header
    assert 'aria-label="California header pages"' in header
    assert 'href="./california/authors" aria-current="page">Authors</a>' in header
    assert 'aria-label="Site"' in header
    for label in ("Home", "Evidence map", "Authors", "Groups", "Methods", "About", "Get updates"):
        assert f">{label}</a>" in header


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
@pytest.mark.parametrize(
    ("path", "group", "label"),
    [
        ("/california/authors", "Explore", "Authors"),
        ("/california/evidence", "Data", "Evidence map"),
        ("/california/policy", "Context", "Policy"),
        ("/california/about", "Reference", "About"),
    ],
)
def test_region_menu_marks_current_page(path: str, group: str, label: str) -> None:
    header = _header(path)
    assert f'aria-current="page">{label}</a>' in header
    assert 'href="./california/">California home</a>' in header


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_california_uses_native_disclosure_menu() -> None:
    header = _header("/california/authors")
    assert '<details class="pv-region-menu">' in header
    assert "<summary>Menu</summary>" in header


def test_region_shell_preserves_keyboard_focus_and_mobile_menu_search() -> None:
    css = REGION_SHELL_CSS.read_text(encoding="utf-8")

    assert ".pv-region-header :focus-visible" in css
    assert ".pv-region-menu summary:focus-visible" in css
    assert "@media (max-width: 760px)" in css
    assert ".pv-region-search { min-width: 100%" in css
    assert ".pv-region-menu summary" in css


BUILD_OUT = os.environ.get("ATLAS_FW_OUT")


@pytest.mark.skipif(
    not BUILD_OUT or not (FRAMEWORK / BUILD_OUT / "california" / "authors.html").is_file(),
    reason="set ATLAS_FW_OUT to a folder built by `npm run build` in framework/",
)
def test_built_pages_carry_regional_shell() -> None:
    html = (FRAMEWORK / BUILD_OUT / "california" / "authors.html").read_text(encoding="utf-8")
    assert "pv-region-header" in html
    assert "PLASTIVERSE" in html
    assert "region_shell.css" in html
