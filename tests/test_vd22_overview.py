"""Slice 6 layout contract: the California overview shares the Plastiverse light system."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "framework" / "src" / "california" / "index.md"
CSS = ROOT / "framework" / "src" / "components" / "overview.css"


def _rules(css: str, selector: str) -> str:
    bodies = [
        match.group(2)
        for match in re.finditer(r"(?m)^([^{}@/]+?)\s*\{([^{}]*)\}", css)
        if selector in [part.strip() for part in match.group(1).split(",")]
    ]
    assert bodies, f"missing rule {selector}"
    return "\n".join(bodies)


def test_overview_uses_full_bleed_shell_and_shared_pv_tokens() -> None:
    css = CSS.read_text(encoding="utf-8")

    assert ".overview-hero, .overview-tasks, .overview-engine, .overview-clock" in css
    assert "var(--pv-ground)" in css and "var(--pv-paper)" in css
    assert "var(--atlas-" not in css
    assert "100vw" not in css
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)


def test_task_rows_are_not_plane_bands_and_keep_their_fragment_targets() -> None:
    page = INDEX.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")

    for anchor in ("people", "water", "money", "evidence"):
        assert f'<section class="overview-task" id="{anchor}"' in page
    assert "overview-band" not in page + css
    assert ".overview-task { display: grid;" in css
    assert "overview-band__swatch" not in css


def test_mobile_layout_stacks_task_navigation_and_clock_notes() -> None:
    css = CSS.read_text(encoding="utf-8")
    phone = css.split("@media (max-width: 42rem)", maxsplit=1)[1]

    assert (
        ".overview-hero__grid, .overview-task { grid-template-columns: minmax(0, 1fr); }" in phone
    )
    assert ".overview-notes { grid-template-columns: minmax(0, 1fr);" in phone


def test_notes_links_have_a_24px_hit_area() -> None:
    css = CSS.read_text(encoding="utf-8")
    page = INDEX.read_text(encoding="utf-8")

    assert "min-height: 1.5rem;" in _rules(css, "#observablehq-main .overview-notes a")
    assert '<a href="./about">Read the methods</a>' in page
