from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "framework" / "src" / "components"
RUNTIME_CHECK = ROOT / "tests" / "framework_ev_table_runtime.mjs"
DOM_RUNTIME_CHECK = ROOT / "tests" / "framework_ev_table_dom_runtime.mjs"
JSDOM_API = ROOT / "framework" / "node_modules" / "jsdom" / "lib" / "api.js"
MODEL = COMPONENTS / "ev_table_model.js"
VIEW = COMPONENTS / "ev_table.js"
CSS = COMPONENTS / "ev_table.css"


def _strip_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def test_framework_ev_table_runtime_helpers() -> None:
    node = shutil.which("node")
    if node is None:
        raise AssertionError(
            "Node.js is required for tests/framework_ev_table_runtime.mjs; "
            "install Node.js 20 or newer and ensure `node` is on PATH."
        )
    subprocess.run([node, str(RUNTIME_CHECK)], cwd=ROOT, check=True)


def test_framework_ev_table_dom_runtime_helpers() -> None:
    if not JSDOM_API.is_file():
        pytest.skip(
            "jsdom is not installed at framework/node_modules/jsdom; DOM runtime checks skipped"
        )
    node = shutil.which("node")
    if node is None:
        raise AssertionError(
            "Node.js is required for tests/framework_ev_table_dom_runtime.mjs; "
            "install Node.js 20 or newer and ensure `node` is on PATH."
        )
    subprocess.run([node, str(DOM_RUNTIME_CHECK)], cwd=ROOT, check=True)


def test_model_has_no_dom_access_or_imports() -> None:
    text = MODEL.read_text(encoding="utf-8")
    assert "document." not in text
    assert "window." not in text
    assert not re.search(r"^import\s", text, re.MULTILINE)


def test_view_exports_mount_and_recent_callout() -> None:
    text = VIEW.read_text(encoding="utf-8")
    mount = (
        r"export\s+function\s+mountWorksTable\s*\(\s*container,"
        r"\s*\{\s*today\s*=\s*new Date\(\),\s*hint\s*=\s*DEFAULT_HINT,"
        r"\s*initialRows,\s*metricsColumn\s*=\s*false,\s*newOnly\s*=\s*false,"
        r"\s*onNewChange\s*=\s*null,\s*onFilter\s*=\s*null,\s*isFilterOn\s*=\s*\(\)\s*=>\s*false,"
        r"\s*detail\s*=\s*null,\s*abstractLoader\s*=\s*null,"
        r"\s*authorHref:\s*authorHrefOption\s*=\s*authorHref,\s*profileMode\s*=\s*false,\s*topic\s*=\s*null"
        r"\s*\}\s*=\s*\{\}\s*\)"
    )
    assert re.search(mount, text)
    assert "renderRecentCallout" not in text
    assert "setNewOnly(on)" in text
    assert "update(workIds)" in text


def test_view_reuses_supplied_normalized_rows_and_keeps_fetch_fallback() -> None:
    model = MODEL.read_text(encoding="utf-8")
    view = VIEW.read_text(encoding="utf-8")
    assert re.search(
        r"export\s+async\s+function\s+resolveWorksRows\s*\(\s*initialRows,\s*loader\s*\)",
        model,
    )
    assert "return initialRows.slice();" in model
    assert 'const payload = await loader("works_detail.json");' in model
    assert re.search(
        r"return normaliseRows\(payload\)\.filter\(\(row\) => row\.plastic_related === true\)",
        model,
    )
    assert "resolveWorksRows," in view
    # California reads author ids from index.json; region scopes get them inside the detail shards.
    assert re.search(
        r"Promise\.all\(\[resolveWorksRows\(initialRows, loadJson\),\s*"
        r"profileMode \? Promise\.resolve\(new Map\(\)\) : detail \? detail\.authorIds : "
        r"authorIdsReady\(\)\]\)",
        view,
    )


def test_view_loads_payloads_lazily_and_imports_shared_helpers() -> None:
    text = VIEW.read_text(encoding="utf-8")
    assert 'import "./shared/topics.js";' in text
    assert "works_detail.json" in text
    assert "work_text/abstracts.json" in text
    # The abstracts file is fetched from the abstract toggle, not at mount time.
    assert text.index("function fillAbstract") < text.index("const load = typeof abstractLoader")
    assert text.count('loadJson("work_text/abstracts.json")') == 1
    assert "noAbstractText(regionSlug())" in text
    assert "No works match these filters." in text
    assert "No abstract available" in MODEL.read_text(encoding="utf-8")


def test_view_imports_only_local_modules() -> None:
    text = VIEW.read_text(encoding="utf-8")
    imports = re.findall(r"^import .* from \"([^\"]+)\";", text, re.MULTILINE)
    assert imports
    assert all(path.startswith("./") for path in imports)


def test_view_has_no_top_level_view_variable_or_cdn() -> None:
    text = VIEW.read_text(encoding="utf-8")
    assert not re.search(r"^\s*(const|let|var|function)\s+view\b", text, re.MULTILINE)
    for host in ("cdn.", "unpkg.", "jsdelivr", "cdnjs"):
        assert host not in text


def test_public_text_avoids_internal_vocabulary() -> None:
    for path in (MODEL, VIEW, CSS):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\bEM-\d+\b", text), path
        assert not re.search(r"fixture|todo", text, re.IGNORECASE), path


def test_css_is_scoped_to_ev_table() -> None:
    text = _strip_comments(CSS.read_text(encoding="utf-8"))
    selectors = [
        selector.strip()
        for block in re.findall(r"([^{}]+)\{", text)
        for selector in block.split(",")
        if selector.strip()
    ]
    assert selectors
    assert all(
        selector.startswith((".ev-table-root", ".ev-profile-works")) for selector in selectors
    )


def test_css_has_no_media_queries_or_external_urls() -> None:
    text = CSS.read_text(encoding="utf-8")
    assert "@media" not in text
    assert "url(" not in text
    assert "@import" not in text


def test_toolbar_inputs_do_not_rerender_the_sort_select() -> None:
    # EV-TABLE sort bug: a toolbar-wide "input" listener fired for the sort <select> before
    # its change handler ran, so the select snapped back to the old sort. Each control has
    # its own listener.
    text = VIEW.read_text(encoding="utf-8")
    assert 'tools.addEventListener("input"' not in text
    assert 'tools.addEventListener("change"' not in text
    assert 'el.q.addEventListener("input", filterChanged);' in text
    assert 'el.min.addEventListener("input", filterChanged);' in text
    assert 'el.oa.addEventListener("change", filterChanged);' in text
    assert 'el.sort.addEventListener("change"' in text
    assert 'data-role="sort" autocomplete="off"' in text


def test_default_sort_is_published_descending() -> None:
    text = VIEW.read_text(encoding="utf-8")
    model = MODEL.read_text(encoding="utf-8")
    assert 'sortKey: "pub_date",' in text
    assert "sortDir: DEFAULT_DIRS.pub_date," in text
    assert 'pub_date: "desc"' in model


def test_css_keeps_links_on_one_line_and_gives_title_the_most_room() -> None:
    text = _strip_comments(CSS.read_text(encoding="utf-8"))
    assert re.search(r"td:last-child\s*\{\s*white-space:\s*nowrap;", text)
    assert re.search(r"\.ev-links a\s*\{\s*white-space:\s*nowrap;", text)
    assert re.search(r"nth-child\(2\)\s*\{\s*width:\s*42%;", text)
    assert re.search(r"td:nth-child\(3\)\s*\{\s*min-width:\s*10rem;", text)
    assert re.search(r"th\.num\s*\{\s*white-space:\s*normal;", text)


def test_works_table_is_not_capped_by_the_framework_default_sheet() -> None:
    # Framework's default sheet caps tables at 640px, which left the table narrower than its panel
    # (owner 2026-12-01, Mexico evidence page).
    css = (ROOT / "framework" / "src" / "components" / "ev_table.css").read_text(encoding="utf-8")
    assert "table.ev-works { width: 100%; max-width: none;" in css


def test_title_sort_does_not_reenter_itself() -> None:
    # The detail loader calls applySort; calling setSort again recursed forever on the Title header.
    text = VIEW.read_text(encoding="utf-8")
    assert "ensureAllDetails(() => applySort(key))" in text
    assert "ensureAllDetails(() => setSort(" not in text


def test_detail_merge_keeps_core_fields_and_settles_lookups() -> None:
    # A detail file from another build may only supply title, authors, doi and oa_url.
    text = VIEW.read_text(encoding="utf-8")
    assert 'const DETAIL_FIELDS = ["title", "authors", "doi", "oa_url"];' in text
    assert "for (const key of DETAIL_FIELDS)" in text
    assert "items.some((row) => !detail.isSettled(row.work_id))" in text


def test_profile_adapter_and_controls_are_exposed() -> None:
    model = MODEL.read_text(encoding="utf-8")
    view = VIEW.read_text(encoding="utf-8")
    assert "export function profileRowsFromWorks(works)" in model
    assert "setTopic(key)" in view
    assert "abstractLoader = null" in view
    assert "authorHref: authorHrefOption = authorHref" in view
    assert 'data-role="from"' in view and 'data-role="to"' in view
    assert 'data-role="clear"' in view
    assert "aria-sort" in view
    assert 'onFilter({key: "topic", label: state.topic})' in view
    assert "https:" in model


def test_profile_row_skin_uses_tokens_and_ruled_rows() -> None:
    text = _strip_comments(CSS.read_text(encoding="utf-8"))
    assert ".ev-table-root .ev-profile-work td" in text
    assert "border-bottom: 1px solid var(--pv-line)" in text
    assert ".ev-table-root .ev-profile-title" in text
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", text)
