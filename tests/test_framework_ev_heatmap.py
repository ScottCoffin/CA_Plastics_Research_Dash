from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "framework" / "src" / "components"
RUNTIME_CHECK = ROOT / "tests" / "framework_ev_heatmap_runtime.mjs"
MODEL = COMPONENTS / "ev_heatmap_model.js"
VIEW = COMPONENTS / "ev_heatmap.js"
CSS = COMPONENTS / "ev_heatmap.css"


def _strip_js_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return re.sub(r"(?m)^\s*//.*$", "", text)


def test_framework_ev_heatmap_runtime_helpers() -> None:
    node = shutil.which("node")
    if node is None:
        raise AssertionError(
            "Node.js is required for tests/framework_ev_heatmap_runtime.mjs; "
            "install Node.js 20 or newer and ensure `node` is on PATH."
        )
    subprocess.run([node, str(RUNTIME_CHECK)], cwd=ROOT, check=True)


def test_model_has_no_dom_access() -> None:
    text = MODEL.read_text(encoding="utf-8")
    assert "document." not in text
    assert "window." not in text


def test_model_exports_public_api() -> None:
    text = MODEL.read_text(encoding="utf-8")
    for name in ("heatmapCells", "colorFor", "textInk", "escapeHtml"):
        assert re.search(rf"export\s+function\s+{name}\s*\(", text), name
    assert re.search(r"export\s+function\s+heatmapCells\s*\(rows,\s*mode\)", text)
    assert re.search(r"export\s+function\s+colorFor\s*\(count,\s*max\)", text)
    assert re.search(r"export\s+function\s+textInk\s*\(fill\)", text)
    assert 'from "./shared/palette.js"' in text
    assert '"No matrix tag"' in text


def test_view_exports_mount_and_imports_shared_helpers() -> None:
    text = VIEW.read_text(encoding="utf-8")
    assert re.search(
        r"export\s+function\s+mountHeatmap\s*\(\s*container,\s*\{onSelect\s*=\s*\(\)\s*=>\s*\{\}\}\s*=\s*\{\}\s*\)",
        text,
    )
    assert "onCell" not in text
    assert "openWorksDrawer" not in text
    # Selection markup: pressed state on cells and headers, a clear button, a polite status line.
    assert 'aria-pressed="${pressed}"' in text
    assert 'class="ev-heatmap-rowbtn"' in text
    assert "Clear selection" in text
    assert "Table limited to" in text
    assert 'role="status" aria-live="polite"' in text
    assert 'import "./shared/topics.js";' in text
    assert "window.AtlasTopics" in text
    assert "Topic × matrix" in text
    assert "Topic × time" in text
    assert 'aria-pressed="${key === mode}"' in text
    assert "No works match the current filters." in text
    assert "Works can carry several tags, so cells overlap and do not sum to the total." in text
    assert "Tags come from keyword rules and are provisional." in text


def test_view_selection_is_visible_without_focus_or_colour() -> None:
    text = VIEW.read_text(encoding="utf-8")
    # Pressed state comes with a text check mark, so it does not rely on colour or focus.
    assert 'class="ev-heatmap-check" aria-hidden="true"' in text
    assert '"✓ "' in text
    # Column headers are toggle buttons, like the row headers.
    assert 'class="ev-heatmap-colbtn"' in text
    assert "toggleCol" in text and "colSelected" in text
    # Public surface: clear(), describe(), and "Show in table" jumping to the publication heading.
    assert "clear()" in text
    assert "describe()" in text
    assert "Show in table" in text
    assert "getElementById(TABLE_HEADING_ID)" in text
    assert 'TABLE_HEADING_ID = "ev-table-heading"' in text
    assert "heading.focus(" in text


def test_css_softens_only_unselected_cell_fills_and_rings_selected_ones() -> None:
    text = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.DOTALL)
    assert "background: var(--ev-heatmap-fill); color: var(--ev-heatmap-ink);" in text
    assert ".ev-heatmap-table button.ev-heatmap-cell:not(.ev-sort):not(.ev-tag)" in text
    assert (
        ":is(#ev-heatmap, .ev-heatmap).ev-heatmap-selecting .ev-heatmap-table "
        'button.ev-heatmap-cell:not(:disabled):not([aria-pressed="true"])'
    ) in text
    assert "background: var(--ev-heatmap-soft-fill); color: var(--pv-ink);" in text
    assert "opacity: 0.45" not in text
    assert "inset 0 0 0 2px var(--pv-ink)" in text
    assert ".ev-heatmap-colbtn" in text


def test_css_table_rules_outrank_components_button_rules() -> None:
    # components.css paints #observablehq-main #evidence-root button at (2,2,1) and its hover and
    # :disabled at (2,3,1). Every table-button rule must carry two ids (the doubled :is() pair).
    text = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.DOTALL)
    prefix = ":is(#ev-heatmap, .ev-heatmap):is(#ev-heatmap, .ev-heatmap)"
    table_selectors = re.findall(r"([^{}]*button[^{}]*)\{", text)
    assert table_selectors
    for block in table_selectors:
        for selector in block.split(",\n"):
            selector = selector.strip()
            if "ev-heatmap-table" in selector:
                assert selector.startswith(prefix), selector


def test_css_has_no_hex_literals_and_compact_headers() -> None:
    text = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.DOTALL)
    assert not re.search(r"#[0-9a-fA-F]{3,6}(?![\w-])", text)
    assert "min-width: 5.5rem" not in text
    assert "min-width: 4.5rem" not in text


def test_view_imports_are_local_only() -> None:
    for path in (VIEW, MODEL):
        text = path.read_text(encoding="utf-8")
        imports = re.findall(r"^import .* from \"([^\"]+)\";", text, re.MULTILINE)
        assert all(item.startswith("./") for item in imports), path.name
        assert "https://" not in text and "http://" not in text, path.name


def test_no_top_level_view_variable() -> None:
    for path in (VIEW, MODEL):
        text = _strip_js_comments(path.read_text(encoding="utf-8"))
        assert not re.search(r"(?m)^\s*(const|let|var|function|class)\s+view\b", text), path.name


def test_public_text_has_no_internal_vocabulary() -> None:
    for path in (VIEW, MODEL):
        text = _strip_js_comments(path.read_text(encoding="utf-8"))
        assert not re.search(r"EM-\d|fixture|TODO", text, re.IGNORECASE), path.name


def test_css_is_scoped_to_ev_heatmap() -> None:
    text = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.DOTALL)
    selectors = [
        selector.strip()
        for block in re.findall(r"([^{}]+)\{", text)
        for selector in block.split(",")
        if selector.strip()
    ]
    assert selectors
    assert all(selector.startswith((".ev-heatmap", ":is(#ev-heatmap")) for selector in selectors)
