"""Regression coverage for canonical, noindex and sitemap indexability rules."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from atlas.build.assemble import patch_head
from atlas.build.seo import PAGE_PATHS, _built_aggregate_paths

ROOT = Path(__file__).resolve().parents[1]
FW = ROOT / "framework"
BASE = "https://plastiverse.live"


def _fix_html(html: str, page: str, registry: list[dict]) -> str:
    script = (
        'import {fixHtml} from "./scripts/postbuild.mjs"; '
        f"process.stdout.write(fixHtml({json.dumps(html)}, {json.dumps(page)}, "
        f"{json.dumps(registry)}));"
    )
    node = shutil.which("node")
    assert node is not None, "node is required for postbuild regression tests"
    return subprocess.run(
        [node, "--input-type=module", "-e", script],
        cwd=FW,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _robots(html: str) -> list[str]:
    return re.findall(r"<meta\b(?=[^>]*\bname=[\"']robots[\"'])[^>]*>", html, re.I)


def test_top_level_pages_get_one_self_canonical_idempotently() -> None:
    html = (
        '<html><head><link rel="canonical" href="https://old.example/"></head><body></body></html>'
    )
    for page, expected in (
        ("explore", f"{BASE}/explore"),
        ("glossary", f"{BASE}/glossary"),
        ("groups", f"{BASE}/groups"),
        ("index", f"{BASE}/"),
    ):
        fixed = _fix_html(html, page, [])
        assert f'<link rel="canonical" href="{expected}">' in fixed
        assert fixed.count('rel="canonical"') == 1
        assert _fix_html(fixed, page, []) == fixed


def test_institution_and_interactive_expert_shells_are_noindex() -> None:
    source = (FW / "src" / "[scope]" / "institution.md").read_text(encoding="utf-8")
    assert 'head: \'<meta name="robots" content="noindex">\'' in source
    expert = (ROOT / "site" / "california" / "expert.html").read_text(encoding="utf-8")
    assert re.search(r'<meta\s+name="robots"\s+content="noindex, nofollow">', expert)


def test_empty_scope_and_author_views_get_noindex_without_overwriting_robots() -> None:
    html = "<html><head></head><body>view</body></html>"
    registry = [
        {"slug": "south-sudan", "kind": "country", "works": 0, "authors": 0},
        {"slug": "seychelles", "kind": "country", "works": 4, "authors": 0},
        {"slug": "unknown-counts", "kind": "country"},
    ]
    for path in ("south-sudan/index", "south-sudan/evidence", "south-sudan/institution"):
        fixed = _fix_html(html, path, registry)
        assert len(_robots(fixed)) == 1 and "noindex" in _robots(fixed)[0]
    for path in ("seychelles/authors", "seychelles/network"):
        fixed = _fix_html(html, path, registry)
        assert len(_robots(fixed)) == 1 and "noindex" in _robots(fixed)[0]
    assert not _robots(_fix_html(html, "seychelles/evidence", registry))
    for path in ("unknown-counts/index", "unknown-counts/authors", "unknown-counts/network"):
        assert not _robots(_fix_html(html, path, registry))
    existing = '<html><head><meta name="robots" content="index, follow"></head><body></body></html>'
    fixed = _fix_html(existing, "south-sudan/index", registry)
    assert len(_robots(fixed)) == 1 and 'content="index, follow"' in _robots(fixed)[0]


def test_sitemaps_exclude_thin_and_empty_scope_views_but_keep_indexable_pages(
    tmp_path: Path,
) -> None:
    data = tmp_path / "data" / "global"
    data.mkdir(parents=True)
    (data / "regions.json").write_text(
        json.dumps(
            {
                "regions": [
                    {"slug": "world", "kind": "world"},
                    {
                        "slug": "kenya",
                        "kind": "country",
                        "works": 5,
                        "authors": 0,
                        "views": ["topics"],
                    },
                    {"slug": "south-sudan", "kind": "country", "works": 0, "authors": 0},
                    {"slug": "unknown-counts", "kind": "country"},
                ]
            }
        ),
        encoding="utf-8",
    )
    routes = (
        "index",
        "evidence",
        "authors",
        "institutions",
        "institution",
        "network",
        "topics",
        "search",
        "about",
        "glossary",
    )
    for slug in ("world", "kenya", "south-sudan", "unknown-counts"):
        folder = tmp_path / slug
        folder.mkdir()
        for route in routes:
            name = "index.html" if route == "index" else f"{route}.html"
            (folder / name).write_text("<html></html>", encoding="utf-8")

    paths = _built_aggregate_paths(tmp_path)
    assert "/world/institution" not in paths
    assert "/world/search" not in paths
    assert "/world/glossary" not in paths
    assert "/world/about" in paths
    assert "/kenya/institution" not in paths
    assert "/kenya/search" not in paths
    assert "/kenya/glossary" not in paths
    assert "/kenya/authors" not in paths
    assert "/kenya/network" not in paths
    assert "/kenya/evidence" in paths and "/kenya/about" in paths
    assert not any(path.startswith("/south-sudan/") for path in paths)
    assert "/unknown-counts/authors" in paths and "/unknown-counts/network" in paths

    assert "/glossary" in PAGE_PATHS and "/groups" in PAGE_PATHS
    assert "/california/glossary" in PAGE_PATHS


def test_assembly_replaces_instead_of_duplicating_framework_canonical(tmp_path: Path) -> None:
    page = tmp_path / "index.html"
    page.write_text(
        '<html><head><link rel="canonical" href="https://plastiverse.live/"></head></html>',
        encoding="utf-8",
    )
    patch_head(page, '<link rel="canonical" href="https://plastiverse.live/">')
    html = page.read_text(encoding="utf-8")
    assert html.count('rel="canonical"') == 1
