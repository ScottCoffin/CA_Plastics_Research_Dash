"""EM-SCOPE-3 phase 2 (part A): region pages stop showing California-only wording and tile layout.

Static checks on the framework sources; the browser behaviour is covered by the runtime tests.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "framework" / "src" / "components"


def _read(name: str) -> str:
    return (COMPONENTS / name).read_text(encoding="utf-8")


def test_authors_row_receives_scope_flag_from_the_page() -> None:
    experts = _read("experts.js")
    call = "expertRowHtml(author, start + offset, state.rowHeight, state.filters.sort, "
    assert call + '{isCalifornia: state.currentScope === "california"})' in experts


def test_region_rows_omit_california_only_facts() -> None:
    model = _read("experts_model.js")
    start = model.index("export function expertRowHtml(")
    body = model[start : model.index("// Mail link for a profile correction", start)]
    assert "isCalifornia = true" in body, "default keeps the California row unchanged"
    assert 'isCalifornia ? caFallback : ""' in body, "the No-California fallback is California-only"
    assert 'isCalifornia ? author.basis : ""' in body, "the CA basis is California-only"
    assert "isCalifornia ? currentAffiliationHtml(author)" in body, "the badge is California-only"


def test_region_overview_pubmed_note_is_a_small_caption() -> None:
    css = _read("region_page.css")
    rule = re.search(r"\.rg-stat \.rg-sub \{([^}]*)\}", css)
    assert rule, "the caption needs a rule scoped under .rg-stat so it beats `.rg-stat dd`"
    declarations = rule.group(1)
    assert "13px" in declarations
    assert "var(--pv-mono)" not in declarations
    assert "overflow-wrap: anywhere" in declarations
    js = _read("region_page.js")
    assert 'class="rg-sub">${escapeHtml(formatCount(model.worksWithPmid))} also in PubMed' in js
