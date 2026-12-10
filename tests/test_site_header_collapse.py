"""Shared Framework site header collapses before its navigation overflows."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK_SRC = ROOT / "framework" / "src"
EXPLORE_CSS = FRAMEWORK_SRC / "components" / "explore.css"
UPDATES_CSS = FRAMEWORK_SRC / "components" / "updates.css"
GROUPS_CSS = FRAMEWORK_SRC / "components" / "groups_scope_map.css"
REQUIRED_LINKS = (
    "./explore",
    "./groups",
    "./ambassadors",
    "./#regions",
    "./methods",
    "./about",
    "./updates",
)


def _site_markdown_pages() -> list[Path]:
    pages = list(FRAMEWORK_SRC.glob("*.md"))
    pages.extend((FRAMEWORK_SRC / "updates").glob("*.md"))
    return sorted(pages)


def test_every_shared_header_page_has_the_complete_mobile_menu() -> None:
    for page in _site_markdown_pages():
        text = page.read_text(encoding="utf-8")
        if '<nav class="nav"' not in text:
            continue

        assert '<details class="gm-mobile-menu">' in text, page
        menu = re.search(r'<details class="gm-mobile-menu">(.*?)</details>', text, flags=re.DOTALL)
        assert menu is not None, page
        prefix = "../" if page.parent.name == "updates" else "./"
        for href in REQUIRED_LINKS:
            expected_href = href.replace("./", prefix, 1)
            assert f'href="{expected_href}"' in menu.group(1), (page, href)


def test_shared_header_collapses_at_1024_pixels() -> None:
    css = EXPLORE_CSS.read_text(encoding="utf-8")
    rule = re.search(r"@media\s*\(max-width:\s*1024px\)\s*\{((?:[^{}]|\{[^{}]*\})*)\}", css)

    assert rule is not None
    body = rule.group(1)
    # Links move into the menu; only a Regions picker button stays in the header nav.
    assert re.search(r"\.gx\s+\.nav\s*>\s*:not\(button\.keep\)\s*\{[^}]*display:\s*none", body)
    assert re.search(r"\.gx\s+\.nav:not\(:has\(>\s*button\.keep\)\)\s*\{[^}]*display:\s*none", body)
    assert re.search(r"\.gx\s+\.gm-mobile-menu\s*\{[^}]*display:\s*block", body)
    # Phones show the Menu alone (it links Regions).
    phone_rule = r"@media\s*\(max-width:\s*480px\)\s*\{\s*\.gx\s+\.nav\s*\{\s*display:\s*none"
    assert re.search(phone_rule, css)


def test_mobile_menu_links_are_a_navigation_landmark() -> None:
    for page in _site_markdown_pages():
        text = page.read_text(encoding="utf-8")
        if '<details class="gm-mobile-menu">' not in text:
            continue
        assert '<nav class="gm-mobile-links" aria-label="Site">' in text, page
        assert '<div class="gm-mobile-links"' not in text, page


def test_page_specific_stylesheets_do_not_duplicate_mobile_menu_rules() -> None:
    assert "gm-mobile-menu" not in UPDATES_CSS.read_text(encoding="utf-8")
    assert "gm-mobile-menu" not in GROUPS_CSS.read_text(encoding="utf-8")


def test_every_mobile_menu_page_binds_site_menu_behavior() -> None:
    pages = [
        *(
            FRAMEWORK_SRC / name
            for name in (
                "about.md",
                "explore.md",
                "funding.md",
                "glossary.md",
                "groups.md",
                "methods.md",
                "updates.md",
            )
        ),
        *(
            FRAMEWORK_SRC / "updates" / name
            for name in ("confirm.md", "manage.md", "unsubscribe.md")
        ),
    ]

    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert '<details class="gm-mobile-menu">' in text, page
        component_path = (
            "../components/site_menu.js"
            if page.parent.name == "updates"
            else "./components/site_menu.js"
        )
        assert f'import {{bindSiteMenus}} from "{component_path}";' in text, page
        assert "bindSiteMenus();" in text, page
