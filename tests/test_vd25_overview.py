"""Slice 6 California overview copy and task-link contract."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "framework" / "src" / "california" / "index.md"
CSS = ROOT / "framework" / "src" / "components" / "overview.css"
DOORS = [
    ("people", "./authors", "Find authors"),
    ("water", "./monitoring", "Check monitoring data"),
    ("money", "./funding", "See funding"),
    ("evidence", "./evidence", "Explore the evidence"),
]


def test_overview_keeps_one_page_heading_and_search() -> None:
    page = INDEX.read_text(encoding="utf-8")

    assert page.count("<h1 ") == 1
    assert "California plastics research, in four parts." in page
    assert '<form class="overview-search" action="./search" method="get" role="search"' in page
    assert 'placeholder="Authors, topics, places"' in page
    assert "data-atlas-site-search" in page


def test_task_links_and_all_task_context_are_present() -> None:
    page = INDEX.read_text(encoding="utf-8")
    doors = re.findall(
        r'<a class="overview-door" data-plane="(\w+)" href="([^"]+)"[^>]*>'
        r'.*?<span class="overview-door__task">([^<]+)</span>',
        page,
    )

    assert doors == DOORS
    for text in (
        "Samples describe individual sites; they do not establish statewide coverage.",
        "plastic-related grants and awards connected to California",
        "Topic tags come from keyword rules and are provisional.",
        "California-affiliated authors",
        "No server or database. Data ship as versioned JSON and Parquet files beside the pages.",
    ):
        assert text in page
    for href in (
        "./authors",
        "./network",
        "./institutions",
        "./monitoring",
        "./funding",
        "./evidence",
        "./policy",
        "./resources",
    ):
        assert f'href="{href}"' in page


def test_styles_are_shared_tokens_with_responsive_task_rows() -> None:
    css = CSS.read_text(encoding="utf-8")

    assert "--pv-sans" in css and "--pv-mono" in css
    assert "--atlas-" not in css
    assert "min-height: 1.5em;" in css
    assert "aspect-ratio: 1000 / 260;" in css
    assert "overview-plane { transition: none; }" in css
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    assert "@media (max-width: 42rem)" in css
    assert "prefers-reduced-motion: reduce" in css


def test_every_section_is_labelled_by_an_existing_heading() -> None:
    page = INDEX.read_text(encoding="utf-8")
    sections = re.findall(r"<section\b([^>]*)>", page)
    ids = set(re.findall(r'\bid="([^"]+)"', page))

    assert sections
    for attributes in sections:
        label = re.search(r'\baria-labelledby="([^"]+)"', attributes)
        assert label, attributes
        assert label.group(1) in ids, label.group(1)


def test_plane_links_are_hidden_from_assistive_tech_and_the_tab_order() -> None:
    page = INDEX.read_text(encoding="utf-8")
    markup = page[page.index('<div class="atlas-overview">') : page.index("\n```js")]
    planes = re.findall(
        r'<a href="([^"]+)" tabindex="-1" aria-hidden="true"><polygon class="overview-plane" '
        r'data-plane="(\w+)"',
        markup,
    )

    assert sorted(planes) == sorted((href, plane) for plane, href, _ in DOORS)
    assert '<title id="overview-fig-title">' in markup
