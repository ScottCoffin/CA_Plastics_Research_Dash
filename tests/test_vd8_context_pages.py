"""VD-8: page-specific presentation for Policy, Resources, About, and Glossary."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "framework" / "src"
COMPONENTS = SRC / "components"


def test_policy_timeline_keeps_caveat_and_fits_narrow_viewports() -> None:
    page = (SRC / "california" / "policy.md").read_text(encoding="utf-8")
    styles = (COMPONENTS / "policy.css").read_text(encoding="utf-8")
    runtime = (COMPONENTS / "policy.js").read_text(encoding="utf-8")

    assert 'id="policy-timeline"' in page
    assert "Listing does not by itself create requirements" in runtime
    assert ".pol-item::before" in styles
    assert 'grid-template-areas: "date event" "date meta"' in styles
    assert "@media (max-width: 400px)" in styles
    assert ".pol-kind::before" in styles
    assert 'a[target="_blank"]::after' in styles
    assert ".pol-caveat" in styles


def test_resources_style_steward_and_reuse_as_badges() -> None:
    page = (SRC / "california" / "resources.md").read_text(encoding="utf-8")
    styles = (COMPONENTS / "resources.css").read_text(encoding="utf-8")
    runtime = (COMPONENTS / "resources.js").read_text(encoding="utf-8")

    assert 'id="resources-root"' in page
    assert 'labelled("Steward", stewardNode(entry))' in runtime
    assert '"Reuse terms not recorded"' in runtime
    field_rule = re.search(r"#resources-root \.rs-field \{([^}]*)\}", styles)
    assert field_rule and "color: var(--pv-ink);" in field_rule.group(1)
    assert "#resources-root .rs-relation + .rs-field" not in styles
    assert "#resources-root .rs-badge" in styles


def test_about_citation_doi_is_monospace_and_limitations_remain_visible() -> None:
    page = (SRC / "california" / "about.md").read_text(encoding="utf-8")
    styles = (COMPONENTS / "about.css").read_text(encoding="utf-8")

    assert 'href="../components/about.css"' in page
    assert 'class="about-card about-citation-card"' in page
    assert "10.5281/zenodo.24124016" in page
    assert 'class="about-card about-limitations-card"' in page
    assert "no validated precision or recall is available yet" in page
    assert "font-family: ui-monospace" in styles
    assert "#observablehq-main p a" in styles
    assert "min-height: 24px" in styles


def test_glossary_terms_link_to_preserved_hash_targets_and_highlight() -> None:
    pages = {
        "California": SRC / "california" / "glossary.md",
        "Global": SRC / "glossary.md",
    }
    styles = (COMPONENTS / "glossary.css").read_text(encoding="utf-8")

    for scope, page_path in pages.items():
        page = page_path.read_text(encoding="utf-8")
        ids = re.findall(r'<dt id="([^"]+)">', page)
        links = re.findall(r'<a class="glossary-term-link" href="#([^"]+)">', page)
        definition_list = re.search(r'<dl class="glossary">.*?</dl>', page, re.DOTALL)
        assert definition_list, scope
        internal_links = re.findall(r'<a\b[^>]*href="#([^"]+)"', definition_list.group(0))
        author = re.search(r'<dt id="author">.*?</dt>\s*<dd>(.*?)</dd>', page, re.DOTALL)

        assert "components/glossary.css" in page, scope
        assert ids and len(ids) == len(set(ids)), scope
        assert links == ids, scope
        assert set(internal_links) <= set(ids), scope
        assert author and "A person listed on one or more works in the corpus" in author.group(1), (
            scope
        )

        if scope == "Global":
            frontmatter = page.split("---", 2)[1]
            for setting in ("sidebar", "header", "footer", "toc", "pager"):
                assert f"{setting}: false" in frontmatter
            assert "title: Glossary · Plastiverse Live" in frontmatter
            assert '<div class="gx gx-reference">' in page
            assert '<header class="top">' in page
            assert '<footer class="foot" id="updates">' in page
            assert '<article class="global-reference">' in page
            assert "atlas-header" not in page
            assert "atlas-page-head" not in page

        context_paths = list(page_path.parent.glob("*.md"))
        for context_path in context_paths:
            context = context_path.read_text(encoding="utf-8")
            contextual_targets = re.findall(r'href="\./glossary#([^\"]+)"', context)
            assert set(contextual_targets) <= set(ids), f"{scope}: {context_path.name}"

    assert ".glossary-term-link" in styles
    assert ".glossary dd a" in styles
    assert "min-height: 24px" in styles
    for state in (":link", ":visited", ":hover", ":focus", ":active"):
        assert f".atlas-skip-link{state}" in styles
    assert ".glossary dt:target" in styles
    assert "var(--pv-ground)" in styles
    assert "scroll-margin-top: 5rem" in styles
    assert "grid-template-columns: minmax(12rem, 0.34fr) minmax(0, 1fr)" in styles
    assert "grid-template-columns: minmax(0, 1fr)" in styles
    assert "var(--atlas-radius-control)" not in styles
    assert "var(--atlas-font-display)" not in styles
    # Glossary terms use the shared Plastiverse sans face without a compressed display style.
    assert "Barlow Semi Condensed" not in styles
    assert "var(--pv-sans)" in styles
