"""Page titles name the brand once (SEO: no "X · Plastiverse Live | Plastiverse Live")."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

FRAMEWORK = Path(__file__).resolve().parents[1] / "framework"
POSTBUILD = FRAMEWORK / "scripts" / "postbuild.mjs"
BUILD_OUT = os.environ.get("ATLAS_FW_OUT")


def test_postbuild_drops_the_config_suffix_when_the_title_names_the_brand() -> None:
    source = POSTBUILD.read_text(encoding="utf-8")
    # The config title is "Plastiverse Live"; the old name stays for older builds.
    assert r"\| (?:CA Plastics Research Atlas|Plastiverse Live)<\/title>" in source


@pytest.mark.skipif(
    not BUILD_OUT or not (FRAMEWORK / BUILD_OUT / "about.html").is_file(),
    reason="set ATLAS_FW_OUT to a folder built by `npm run build` in framework/",
)
def test_built_pages_name_the_brand_once() -> None:
    doubled = []
    for page in (FRAMEWORK / BUILD_OUT).rglob("*.html"):
        match = re.search(r"<title>([^<]*)</title>", page.read_text(encoding="utf-8"))
        if match and match.group(1).count("Plastiverse Live") > 1:
            doubled.append(str(page.relative_to(FRAMEWORK / BUILD_OUT)))
    assert not doubled, doubled[:10]


@pytest.mark.skipif(
    not BUILD_OUT or not (FRAMEWORK / BUILD_OUT / "asia" / "evidence.html").is_file(),
    reason="set ATLAS_FW_OUT to a folder built by `npm run build` in framework/",
)
def test_indexable_scope_pages_have_unique_scope_titles_and_descriptions() -> None:
    root = FRAMEWORK / BUILD_OUT
    rows = []
    for page in root.glob("*/*.html"):
        html = page.read_text(encoding="utf-8")
        robots = re.search(r'<meta\b(?=[^>]*\bname=["\']robots["\'])[^>]*>', html, re.I)
        if robots and "noindex" in robots.group(0).lower():
            continue
        canonical = re.search(
            r'<link rel="canonical" href="https://plastiverse\.live/([^"#]+)">', html
        )
        if not canonical or canonical.group(1).startswith("california/"):
            continue
        title = re.search(r"<title>([^<]+)</title>", html)
        description = re.search(r'<meta name="description" content="([^"]*)"', html)
        assert title and description, page
        rows.append((page, title.group(1), description.group(1)))
    assert len(rows) >= 500, f"expected country and aggregate scope pages, found {len(rows)}"
    titles = [row[1] for row in rows]
    descriptions = [row[2] for row in rows]
    assert len(titles) == len(set(titles)), [row for row in rows if titles.count(row[1]) > 1][:10]
    duplicate_descriptions = [row for row in rows if descriptions.count(row[2]) > 1][:10]
    assert len(descriptions) == len(set(descriptions)), duplicate_descriptions
