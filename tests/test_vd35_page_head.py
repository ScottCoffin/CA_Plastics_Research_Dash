"""SITE-HARMONIZE slice 2: one shared, light page head across scopes."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "framework" / "src"
COMPONENTS = SRC / "design" / "components.css"
REGION_SHELL = ROOT / "site" / "assets" / "region_shell.css"


def _block(css: str, selector: str) -> str:
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css, flags=re.DOTALL)
    assert match is not None, f"missing CSS rule for {selector}"
    return match.group(1)


def test_shared_non_drawer_head_uses_the_light_pv_style() -> None:
    css = COMPONENTS.read_text(encoding="utf-8")
    head = _block(css, "#observablehq-main .atlas-page-head:not(.drawer-header)")
    assert "padding: 0 0 var(--atlas-space-5);" in head
    assert "border-bottom: 1px solid var(--pv-line);" in head
    assert "background: transparent;" in head
    assert "box-shadow: none;" in head

    title = _block(css, "#observablehq-main .atlas-page-head:not(.drawer-header) h1")
    assert "color: var(--pv-ink);" in title
    assert "font-family: var(--pv-sans);" in title
    assert "font-weight: 400;" in title
    assert "font-stretch" not in title

    eyebrow = _block(
        css, "#observablehq-main .atlas-page-head:not(.drawer-header) .atlas-page-head__eyebrow"
    )
    assert "display: none;" in eyebrow

    lead = _block(css, ".atlas-page-head__lead")
    assert "color: var(--pv-ink-2);" in lead
    assert "font-size: var(--atlas-type-body-size);" in lead


def test_shared_page_head_has_no_plane_band_and_preserves_drawer_variant() -> None:
    css = COMPONENTS.read_text(encoding="utf-8")
    assert "--atlas-plane-w" not in css
    assert ".atlas-page-head:not(.drawer-header)::before" not in css
    assert ".atlas-page-head:not(.drawer-header)::after" not in css
    drawer = _block(css, ".atlas-page-head")
    assert "background: var(--atlas-surface);" in drawer
    assert "box-shadow: var(--atlas-shadow-raised);" in drawer


def test_region_shell_does_not_duplicate_page_head_presentation() -> None:
    css = REGION_SHELL.read_text(encoding="utf-8")
    assert ".atlas-page-head" not in css


def test_california_and_parameterised_region_pages_keep_head_content_contract() -> None:
    paths = (
        SRC / "california" / "authors.md",
        ROOT / "framework" / "src" / "[scope]" / "authors.md",
        SRC / "california" / "institutions.md",
        ROOT / "framework" / "src" / "[scope]" / "institutions.md",
    )
    for path in paths:
        source = path.read_text(encoding="utf-8")
        assert source.count("<h1") == 1, f"{path}: expected one page heading"
        assert 'class="atlas-page-head__lead"' in source, f"{path}: missing lead"
        assert 'class="atlas-page-head__meta"' in source, f"{path}: missing scope or pills"
    for path in paths[:2]:
        source = path.read_text(encoding="utf-8")
        assert 'id="drawer-issue-link"' in source
        assert 'class="atlas-page-head drawer-header"' in source
