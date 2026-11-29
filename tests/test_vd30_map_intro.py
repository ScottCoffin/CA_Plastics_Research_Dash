"""SITE-HARMONIZE slice 6: California's linked task map stays useful without the old entrance."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "framework" / "src" / "california" / "index.md"
CSS = ROOT / "framework" / "src" / "components" / "overview.css"
PLANES = {
    "people": "./authors",
    "water": "./monitoring",
    "money": "./funding",
    "evidence": "./evidence",
}


def _markup(page: str) -> str:
    start = page.index('<div class="atlas-overview">')
    return page[start : page.index("\n```js", start)]


def _js(page: str) -> str:
    return " ".join(re.findall(r"```js\s+(.*?)```", page, re.DOTALL))


def test_map_is_a_reusable_linked_task_navigation_component() -> None:
    page = INDEX.read_text(encoding="utf-8")
    markup = _markup(page)
    doors = re.findall(r'<a class="overview-door" data-plane="(\w+)" href="([^"]+)"', markup)

    assert doors == list(PLANES.items())
    assert (
        '<nav class="overview-doors" aria-label="Start with a California research topic">' in markup
    )
    assert '<figure class="overview-figure" id="overview-figure"' in markup
    assert markup.count('<g clip-path="url(#overview-ca)">') == 4
    assert 'aria-hidden="true"' in markup
    assert all(f'href="{href}"' in markup for href in PLANES.values())


def test_map_uses_plastiverse_tokens_and_has_no_entrance_or_decorative_bands() -> None:
    page = INDEX.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")

    for token in ("--pv-slate", "--pv-slate-2", "--pv-gold", "--pv-ink"):
        assert token in css
    for retired in ("overview-band", "overview-settle", "overview-plane-g", "is-map-intro"):
        assert retired not in css, retired
        assert retired not in page, retired
    assert "piece.animate" not in page
    assert "sessionStorage" not in page
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)


def test_task_map_lights_by_pointer_and_keyboard_without_layout_writes() -> None:
    js = _js(INDEX.read_text(encoding="utf-8"))

    assert 'figure.classList.toggle("has-lit"' in js
    assert 'classList.toggle("is-lit"' in js
    for event in ("mouseenter", "mouseleave", "focus", "blur"):
        assert f'addEventListener("{event}"' in js
    assert "plane.dataset.plane === key" in js
    assert "door.dataset.plane === key" in js


def test_counts_search_legacy_section_anchors_and_methods_remain() -> None:
    page = INDEX.read_text(encoding="utf-8")
    markup = _markup(page)

    for key in (
        "authors",
        "monitoring_samples",
        "awards",
        "plastic_works",
        "network_experts",
        "network_links",
    ):
        assert f'data-count="{key}"' in markup
    for anchor in ("people", "water", "money", "evidence", "overview-chart", "overview-refresh"):
        assert f'id="{anchor}"' in page
    assert 'action="./search" method="get" role="search"' in page
    assert 'href="./about#how-works-are-screened"' in page
    assert 'href="./about">Read the methods</a>' in page
    assert 'href="./glossary">glossary</a>' in page
    assert 'data-stat-note="Authors"' in page
    assert "Scheduled jobs between 09:30 and 12:00 UTC" in page
