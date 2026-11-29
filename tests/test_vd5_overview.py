"""Slice 6 Overview contracts for live counts, search, layout and shared chrome."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "framework" / "src" / "california" / "index.md"
CSS = ROOT / "framework" / "src" / "components" / "overview.css"
COUNT_KEYS = {
    "authors",
    "california_institutions",
    "type_summary",
    "awards",
    "monitoring_samples",
    "monitoring_sources",
    "network_experts",
    "network_links",
    "plastic_works",
}


def _markup(page: str) -> str:
    start = page.index('<div class="atlas-overview">')
    return page[start : page.index("\n```js", start)]


def test_overview_stylesheet_uses_global_style_and_site_wide_search() -> None:
    page = INDEX.read_text(encoding="utf-8")
    _, frontmatter, body = page.split("---", maxsplit=2)

    assert not re.search(r"(?m)^style:\s*", frontmatter)
    assert '<link rel="stylesheet" href="../components/overview.css">' in body
    form = re.search(r'<form class="overview-search"(.*?)</form>', page, re.DOTALL)
    assert form
    assert "data-atlas-site-search" in form.group(1)
    assert 'action="./search" method="get"' in form.group(1)
    assert 'type="search" name="q"' in form.group(1)
    assert '<label class="visually-hidden" for="overview-q">' in form.group(1)


def test_overview_copy_and_static_clock_notes_remain() -> None:
    page = INDEX.read_text(encoding="utf-8")

    assert page.count("<h1 ") == 1
    assert "California plastics research, in four parts." in page
    assert "Loading snapshot refresh time" in page
    assert "<time datetime=${snapshot.refreshIso}>${snapshot.refreshDisplay}</time>" in page
    assert 'href="./about">Read the methods</a>' in page
    assert 'href="./glossary">glossary</a>' in page
    assert 'aria-live="polite">Loading snapshot refresh time' in page


def test_raw_html_blocks_start_at_column_zero_and_have_no_blank_lines() -> None:
    page = INDEX.read_text(encoding="utf-8")
    markup = _markup(page)

    assert "\n\n" not in markup
    for start in (
        '<section class="overview-hero" aria-labelledby="overview-title">',
        '<section class="overview-task" id="people" aria-labelledby="people-h">',
        '<section class="overview-engine" aria-labelledby="overview-engine-title">',
        '<section class="overview-clock" aria-labelledby="overview-clock-title">',
    ):
        assert re.search(rf"(?m)^{re.escape(start)}", page), start


def test_live_count_keys_and_missing_value_handling_are_preserved() -> None:
    page = INDEX.read_text(encoding="utf-8")
    markup = _markup(page)
    js = " ".join(re.findall(r"```js\s+(.*?)```", page, re.DOTALL))

    assert set(re.findall(r'data-count="([^"]+)"', markup)) == COUNT_KEYS
    assert 'await loadJson("build_metadata.json")' in js
    assert "aboutViewModel(metadata, null)" in js
    assert 'querySelectorAll("[data-count-group]")' in js
    assert "group.hidden = !ready" in js
    assert 'data-stat-note="Authors"' in page
    assert 'data-stat-note="California institutions"' in page


def test_live_values_and_chart_reserve_space_to_avoid_layout_shift() -> None:
    css = CSS.read_text(encoding="utf-8")

    assert "min-height: 1.5em;" in css
    assert "aspect-ratio: 1000 / 260;" in css
    assert "min-width: 620px;" in css


def test_mobile_task_navigation_stacks_without_removing_map_or_search() -> None:
    page = INDEX.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")
    phone = css.split("@media (max-width: 42rem)", maxsplit=1)[1]

    assert (
        ".overview-hero__grid, .overview-task { grid-template-columns: minmax(0, 1fr); }" in phone
    )
    assert '<figure class="overview-figure"' in page
    assert 'action="./search"' in page
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css + page)
