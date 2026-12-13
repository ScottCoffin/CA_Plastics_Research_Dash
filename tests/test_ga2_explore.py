"""GA-2b: /explore static contract checks (no browser, no build).

The page is the GA-1 prototype ported to Observable Framework (docs/GA_2_BUILD_SPEC.md section 3).
These tests keep the wiring honest in CI: the Framework front matter and the single .gx wrapper,
the module's data URL and exports, the stylesheet's .gx scoping and token-only colours, the honest
preview copy, and the GLOBAL_PAGES registration that scripts/check_at5.py uses.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "framework" / "src"
PAGE = SRC / "explore.md"
INDEX = SRC / "index.md"
MODULE = SRC / "components" / "explore.js"
STYLE = SRC / "components" / "explore.css"
TOKENS = SRC / "design" / "tokens.css"
HEX_COLOUR = re.compile(
    r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![0-9A-Za-z_-])"
)


def _load_check_at5():
    spec = importlib.util.spec_from_file_location("check_at5", ROOT / "scripts" / "check_at5.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


CHECK_AT5 = _load_check_at5()


def _front_matter(text: str) -> list[str]:
    assert text.startswith("---\n"), "page needs Framework front matter"
    end = text.index("\n---\n", 4)
    return text[4:end].split("\n")


def _js_block(text: str) -> str:
    match = re.search(r"^```js\n(.*?)^```\s*$", text, re.M | re.S)
    assert match, "explore.md must end with a ```js block that mounts the page"
    return match.group(1)


def _strip_css_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _split_selectors(prelude: str) -> list[str]:
    """Split a selector list on commas that sit outside parentheses (:where(h1, h2) stays whole)."""
    parts: list[str] = []
    depth = 0
    current = ""
    for char in prelude:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            parts.append(current.strip())
            current = ""
        else:
            current += char
    parts.append(current.strip())
    return [part for part in parts if part]


def _style_selectors(css: str) -> list[str]:
    """Selectors of style rules. At-rule preludes such as @media are skipped; their rules stay."""
    selectors: list[str] = []
    for prelude in re.findall(r"([^{}]+)\{", _strip_css_comments(css)):
        prelude = prelude.strip()
        if not prelude.startswith("@"):
            selectors.extend(_split_selectors(prelude))
    return selectors


def test_page_front_matter_is_the_landing_shell_with_an_explore_title():
    page = _front_matter(PAGE.read_text(encoding="utf-8"))
    landing = _front_matter(INDEX.read_text(encoding="utf-8"))
    flags = {"sidebar: false", "header: false", "footer: false", "toc: false", "pager: false"}
    assert flags <= set(page)
    assert "title: Explore the data · Plastiverse Live" in page
    # The head (font faces, favicon, theme colour) is copied from index.md; only the title differs.
    assert [line for line in page if not line.startswith("title:")] == [
        line for line in landing if not line.startswith("title:")
    ]


def test_page_links_the_stylesheet_and_mounts_the_module():
    text = PAGE.read_text(encoding="utf-8")
    assert '<link rel="stylesheet" href="./components/explore.css">' in text
    js = _js_block(text)
    assert 'import {mountExplore} from "./components/explore.js";' in js
    assert 'mountExplore(document.querySelector(".gx"))' in js
    assert not re.search(r"^(?:const|let|var|function|class)\s+view\b", js, re.M)


def test_static_markup_is_one_gx_block_safe_for_framework_markdown():
    text = PAGE.read_text(encoding="utf-8")
    markup = text[text.index('<div class="gx">') : text.index("```js")].strip("\n")
    assert text.count('<div class="gx">') == 1
    assert markup.endswith("</div>")
    # A blank line would end the HTML block, and ${...} is read as an expression in markdown.
    assert "\n\n" not in markup
    assert "${" not in text
    assert "<script" not in text.lower()


def test_page_links_stay_site_relative_and_point_at_the_built_pages():
    page = PAGE.read_text(encoding="utf-8")
    module = MODULE.read_text(encoding="utf-8")
    assert "https://plastiverse.live" not in page + module
    for target in (
        "./methods",
        "./about",
        "./feed.xml",
        "./assets/landing/logo_564.webp",
        "./ambassadors",
    ):
        assert target in page, target
    assert "const ATLAS" not in module
    assert 'REGION_BY_ISO.get("US-CA")' in module


def test_module_fetches_explore_json_through_site_root_and_exports_mount():
    js = MODULE.read_text(encoding="utf-8")
    assert 'import {globalDataUrl, siteRoot} from "./atlas.js";' in js
    assert 'fetch(globalDataUrl("explore.json"), {cache: "no-cache"})' in js
    assert re.search(r"^export async function mountExplore\(root\)", js, re.M)
    assert "window.__explore = {go, setTab" in js
    assert "window.GA" not in js
    assert "norway_outline" not in js
    # Popovers and the drawer are appended inside root, so the .gx rules still apply to them.
    assert "document.body" not in js


def test_live_scope_copy_does_not_claim_profiles_arrive_later():
    js = MODULE.read_text(encoding="utf-8")
    assert "arrive with the global build" not in js
    assert "This preview carries full profiles" not in js
    assert "global build keeps only institutions" not in js
    assert "the global build adds a relevance check" not in js
    assert "Illustrative counts" in js


def test_stylesheet_is_scoped_under_gx_with_framework_resets():
    css = STYLE.read_text(encoding="utf-8")
    assert ":root" not in css
    assert "@font-face" not in css
    selectors = _style_selectors(css)
    assert selectors, "stylesheet has no rules"
    for selector in selectors:
        assert ".gx" in selector, selector
    for reset in (
        "body:has(.gx) #observablehq-center",
        "body:has(.gx) #observablehq-main",
        "body:has(.gx) #observablehq-footer",
        "html:has(.gx)",
        "#observablehq-main .gx :where(h1, h2, h3, p, ol, ul, table)",
    ):
        assert reset in css, reset


def test_stylesheet_has_no_hex_colour_outside_a_url():
    css = _strip_css_comments(STYLE.read_text(encoding="utf-8"))
    css = re.sub(r"url\([^)]*\)", "url()", css)
    assert HEX_COLOUR.findall(css) == []


def test_stylesheet_uses_only_defined_pv_tokens_and_keeps_local_custom_properties():
    css = STYLE.read_text(encoding="utf-8")
    defined = set(re.findall(r"(--pv-[a-z0-9-]+)\s*:", TOKENS.read_text(encoding="utf-8")))
    used = set(re.findall(r"var\((--pv-[a-z0-9-]+)", css))
    assert used, "stylesheet should use the --pv-* tokens"
    assert used - defined == set(), sorted(used - defined)
    assert re.search(r"\.gx\s*\{[^}]*--ga-bar:\s*52px", css)
    assert re.search(r"\.gx\s*\{[^}]*--ga-ease:", css)


def test_check_at5_registers_explore_as_a_global_page():
    assert "explore.md" in CHECK_AT5.GLOBAL_PAGES
    assert PAGE.is_file()


def test_js_block_is_separated_from_the_html_block() -> None:
    """A fence glued to closing HTML stays inside the HTML block and never runs (GA-2 lesson)."""

    text = (ROOT / "framework" / "src" / "explore.md").read_text(encoding="utf-8")
    assert "\n\n```js" in text.replace("\r\n", "\n")


def _media_bodies(css: str, query: str) -> list[str]:
    """Bodies of every @media block whose query matches exactly (brace-matched)."""
    bodies = []
    for match in re.finditer(r"@media\s*" + re.escape(query) + r"\s*\{", css):
        depth, index = 1, match.end()
        while depth and index < len(css):
            if css[index] == "{":
                depth += 1
            elif css[index] == "}":
                depth -= 1
            index += 1
        bodies.append(css[match.end() : index - 1])
    return bodies


def test_phone_menu_drawer_has_views_then_scope_then_atlases():
    page = PAGE.read_text(encoding="utf-8")
    js = MODULE.read_text(encoding="utf-8")
    assert ">Menu</span>" in page
    assert 'role="group" aria-labelledby="menu-views"' in page
    order = [
        page.index(">Views</p>"),
        page.index(">Scope</p>"),
        page.index('id="find-mob"'),
        page.index('id="vlad"'),
    ]
    assert order == sorted(order)
    assert 'data-view="${id}"' in js
    assert 'aria-current="page"' in js
    assert "chooseView(b.dataset.view)" in js
    assert "panel.focus({preventScroll: true})" in js
    assert js.index('row("world"') < js.index("site header's Regions menu")
    assert 'class="lab">Region pages' not in js


def test_tab_row_is_hidden_on_phones_and_kept_on_desktop():
    css = _strip_css_comments(STYLE.read_text(encoding="utf-8"))
    phone = "".join(_media_bodies(css, "(max-width: 860px)"))
    assert re.search(r"\.gx \.tabs\s*\{\s*display:\s*none", phone)
    desktop = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
    assert ".gx .tabs" in desktop
    assert not re.search(r"\.gx \.tabs\s*\{[^}]*display:\s*none", desktop)


def test_narrow_world_map_is_two_stacked_panes_with_captions():
    js = MODULE.read_text(encoding="utf-8")
    css = STYLE.read_text(encoding="utf-8")
    assert '"Americas"' in js
    assert '"Europe, Africa, Asia and Oceania"' in js
    assert "78 * G.u" in js and "76 * G.u" in js and "108 * G.u" in js
    assert "PORTRAIT = 3 / 5" in js
    assert 'class="mcap"' in js and 'class="mp-box"' in js
    assert ".gx .mapcard.pair #map { display: none; }" in css
    assert ".gx .mapcard.portrait .mapbox { aspect-ratio: 3 / 5; }" in css
    assert "function targetBox(aspect = ASPECT)" in js


# PLAT-4 slice 4: country scope reads countries.json (lazily, via globalDataUrl) for Trend.
COUNTRIES_JSON = ROOT / "site" / "data" / "global" / "countries.json"
COUNTRIES_RUNTIME = """
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {countrySeries, tierNote, topTopics} from "MODULE_URL";

const payload = JSON.parse(readFileSync(process.argv[2], "utf8"));

// A tier B country: complete years in order, partial year split out, first year kept.
const br = countrySeries(payload, "BR");
assert.equal(br.entry.name, "Brazil");
assert.equal(br.from, 1970);
assert.equal(br.last, 2025);
assert.equal(br.partial[0], 2026);
assert.ok(Number.isInteger(br.partial[1]) && br.partial[1] >= 578);
assert.equal(br.rows.at(-1)[0], 2025);
assert.ok(br.rows.every((row, i, all) => i === 0 || row[0] > all[i - 1][0]));
assert.equal(br.rows.length, 2025 - 1970 + 1);
assert.equal(tierNote(br.entry), null);

// A tier C country: the counts stay, with the indicative note.
const af = countrySeries(payload, "AF");
assert.equal(af.entry.tier, "C");
assert.equal(tierNote(af.entry), "Few works (under 50); treat as indicative.");

// Absent countries, wrong schema, or no payload give null, so the caller keeps its fallback.
assert.equal(countrySeries(payload, "ZZ"), null);
assert.equal(countrySeries({...payload, schema_version: "plat4b-v0"}, "BR"), null);
assert.equal(countrySeries(null, "BR"), null);

// Top topics keep the file's order and default to three.
const ids = (list) => list.map((t) => t.id);
assert.deepEqual(ids(topTopics(br.entry)), ids(br.entry.top_primary_topics.slice(0, 3)));
assert.equal(topTopics(br.entry).length, 3);
assert.deepEqual(topTopics(null), []);

// A synthetic payload: a missing partial year yields partial null, and rows sort by year.
const synthetic = {schema_version: "plat4b-v1", years: {first: 1970, last_complete: 2001},
  countries: [{iso: "XX", name: "X", tier: "B", works_total: 5, first_year: 2000,
    top_primary_topics: [],
    works_by_year: [{year: 2001, count: 3}, {year: 2000, count: 2}]}]};
const xx = countrySeries(synthetic, "XX");
assert.equal(xx.partial, null);
assert.deepEqual(xx.rows, [[2000, 2], [2001, 3]]);
console.log("ok", br.rows.at(-1)[0], br.partial[1]);
"""


def test_node_runtime_helpers_for_country_scope(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.fail("Node.js is required for the PLAT-4 runtime test; install Node.js 20 or newer.")
    script = tmp_path / "plat4_countries_runtime.mjs"
    script.write_text(COUNTRIES_RUNTIME.replace("MODULE_URL", MODULE.as_uri()), encoding="utf-8")
    result = subprocess.run(
        [node, str(script), str(COUNTRIES_JSON)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("ok 2025 ")


def test_module_reads_countries_json_lazily_through_site_root() -> None:
    js = MODULE.read_text(encoding="utf-8")
    assert 'fetch(globalDataUrl("countries.json"), {cache: "no-cache"})' in js
    assert js.count('globalDataUrl("countries.json")') == 1
    # The file loads once, from the country scope only; the world view never waits for it.
    assert "function loadCountryFile()" in js and "if (!countryLoad)" in js
    assert 'scope.kind === "country" && countryFile === undefined' in js
    # Every data URL goes through the helpers; no literal data/ path in the module.
    assert not re.search(r"[\"'`]data/", js)


def test_country_trend_is_unscreened_and_has_no_retraction_share() -> None:
    js = MODULE.read_text(encoding="utf-8")
    assert "unscreened query hits" in js
    assert "What this is not." in js
    assert "countryTrend(el, series)" in js
    assert "retract" not in js.lower()
    # The partial year is hatched through the same column chart as the world view.
    assert "const part = partial === undefined ? lastYear : partial;" in js


def test_overview_and_trend_share_the_countries_json_series() -> None:
    js = MODULE.read_text(encoding="utf-8")
    # Both views build their yearly counts from the same helper and file, so they cannot disagree.
    assert js.count("countrySeries(countryFile, scope.iso)") == 2
    assert "const ovSeries = series ? [...series.rows" in js
    assert 'if (ovSeries?.length) columns($("#ov-chart"), ovSeries' in js
    # The sample is the fallback for absent countries only, and is labelled as a sample.
    assert "Sample counts for" in js


# BQ-V.4: the Network tab at world scope mounts the global graph viewer lazily under gv.
def test_network_tab_loads_the_graph_viewer_lazily_under_the_gv_namespace():
    js = MODULE.read_text(encoding="utf-8")
    assert not re.search(r"^import [^\n]*graph_viewer\.js", js, re.M)
    assert not re.search(r"^import [^\n]*graph_viewer_model\.js", js, re.M)
    assert 'import("./graph_viewer.js")' in js
    assert 'import("./graph_viewer_model.js")' in js
    assert 'const GRAPH_PREFIX = "gv.";' in js
    assert "hashPrefix: GRAPH_PREFIX, note: false" in js
    assert 'phone: "auto"' in js
    # Default graph is institutions; the toggle offers Authors, Institutions and Works.
    assert "new URLSearchParams(location.hash.slice(1)).get(`${GRAPH_PREFIX}graph`)" in js
    assert 'GRAPH_LABEL[graphChoice] ? graphChoice : "institutions"' in js
    assert '["authors", "institutions", "works"]' in js
    # Only the world scope mounts the viewer; country and continent scopes keep the country network.
    assert (
        'if (scope.kind !== "world") return countryNetworkPanel(el, '
        'scope.kind === "cont" ? sampleForScope() : null);' in js
    )
    assert "function countryNetworkPanel(el, aggregate = null)" in js


def test_network_download_links_point_at_the_exports_manifest_files():
    js = MODULE.read_text(encoding="utf-8")
    assert 'globalDataUrl("graphs/exports/manifest.json")' in js
    assert 'globalDataUrl("graphs/graphs_manifest.json")' in js
    assert "model.exportFiles(exportsManifest, graph)" in js
    assert "globalDataUrl(`graphs/exports/${f.file}`)" in js
    assert " download>" in js


def test_network_viewer_is_torn_down_on_tab_or_scope_change():
    js = MODULE.read_text(encoding="utf-8")
    assert 'if (tab !== "network") closeNetwork();' in js
    assert "netViewer?.teardown()" in js
    assert "netToken += 1" in js
    # A late import from a closed panel is ignored.
    assert js.count("if (token !== netToken || !host.isConnected) return;") >= 2


def test_explore_hash_keeps_scope_and_view_beside_the_viewer_keys():
    js = MODULE.read_text(encoding="utf-8")
    assert "function hashFor()" in js
    assert 'p.set("scope", scopeKey(scope));' in js
    assert 'p.set("view", tab)' in js and 'p.delete("view")' in js
    assert "#scope=${encodeURIComponent" not in js
    assert js.count("hashFor()") >= 3


def test_explore_page_links_the_viewer_stylesheet():
    page = PAGE.read_text(encoding="utf-8")
    assert (
        '<link rel="stylesheet" id="graph-viewer-css-resource" '
        'href="./components/graph_viewer.css" disabled>' in page
    )
    js = MODULE.read_text(encoding="utf-8")
    assert 'document.getElementById("graph-viewer-css-resource")' in js
    assert "link.href = resource.href" in js
    assert "loadGraphStyles()" in js
    style = STYLE.read_text(encoding="utf-8")
    network_css = _strip_css_comments(style).split(".gx .gg", 1)[1]
    assert ".gx .gg-files" in style and not HEX_COLOUR.search(network_css)


def test_inset_markers_are_hidden_and_not_focusable_while_main_markers_stay_interactive():
    js = MODULE.read_text(encoding="utf-8")
    assert "function markerSvg({inset = false} = {})" in js
    assert 'inset ? \'tabindex="-1" aria-hidden="true"\'' in js
    assert 'else svg.insertAdjacentHTML("beforeend", markerSvg({inset: true}));' in js
    assert "svg.innerHTML = mapBody + markerSvg({inset: true});" in js
    assert 'beforebegin", markerSvg());' in js
    assert 'role="button" aria-label="${esc(name)}' in js
    assert 'svg.addEventListener("click", (e) => {' in js
    assert "else selectPlace(p.dataset.iso, PLACE_GEO[p.dataset.iso] || null);" in js


def test_country_name_buttons_have_a_24px_minimum_target():
    style = _strip_css_comments(STYLE.read_text(encoding="utf-8"))
    match = re.search(r"\.gx \.namebtn\s*\{([^}]*)\}", style)
    assert match, "country table name buttons must have a style rule"
    rule = match.group(1)
    assert re.search(r"min-width\s*:\s*24px", rule)
    assert re.search(r"min-height\s*:\s*24px", rule)
    assert re.search(r"display\s*:\s*inline-flex", rule)
    assert re.search(r"align-items\s*:\s*center", rule)
