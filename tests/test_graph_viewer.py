"""BQ-V.3: the reusable global graph viewer (framework/src/components/graph_viewer.js).

Runs the Node helper checks (tests/framework_graph_viewer_runtime.mjs), static checks on the
component, stylesheet and dev page, and checks the committed graph files that the viewer loads.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "framework/src/components/graph_viewer.js"
MODEL = ROOT / "framework/src/components/graph_viewer_model.js"
STYLE = ROOT / "framework/src/components/graph_viewer.css"
DEV_PAGE = ROOT / "framework/src/dev_graph.md"
RUNTIME_CHECK = ROOT / "tests" / "framework_graph_viewer_runtime.mjs"
GRAPHS = ROOT / "site/data/global/graphs"


def test_runtime_helpers_under_node() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.fail("Node.js is required for tests/framework_graph_viewer_runtime.mjs")
    result = subprocess.run(
        [node, str(RUNTIME_CHECK)], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert "62 checks passed" in result.stdout


def test_component_uses_the_shared_contract() -> None:
    text = COMPONENT.read_text(encoding="utf-8")
    assert 'import Graph from "npm:graphology@0.26.0";' in text
    assert 'import Sigma from "npm:sigma@3.0.3";' in text
    assert "npm:" not in re.sub(r'import [^\n]*"npm:[^"]+";', "", text)
    assert "export function mountGraph(root, options = {})" in text
    assert 'from "./graph_viewer_model.js"' in text
    assert "globalDataUrl(manifestPathFor(name))" in text
    assert "manifest.graphs?.[graphFileKey(name, phone)]" in text
    assert "globalDataUrl(`graphs/${entry.file}`)" in text
    assert "globalDataUrl(`graphs/${entry.layout_file}`)" in text


def test_works_graph_is_wired_into_the_viewer_and_explore() -> None:
    model = MODEL.read_text(encoding="utf-8")
    assert 'export const GRAPHS = Object.freeze(["institutions", "authors", "works"]);' in model
    assert '"graphs/works_manifest.json"' in model
    text = COMPONENT.read_text(encoding="utf-8")
    assert 'works: "Works"' in text
    assert "WORKS_SORTABLE" in text
    explore = (ROOT / "framework/src/components/explore.js").read_text(encoding="utf-8")
    labels = 'GRAPH_LABEL = {institutions: "Institutions", authors: "Authors", works: "Works"}'
    assert labels in explore
    assert '["authors", "institutions", "works"]' in explore
    assert 'globalDataUrl("graphs/works_manifest.json")' in explore
    assert "manifestNoteFor(graph, manifest)" in explore


def test_component_teardown_kills_the_renderer_and_listeners() -> None:
    text = COMPONENT.read_text(encoding="utf-8")
    assert "renderer?.kill()" in text
    assert "new MutationObserver" in text and "root.isConnected" in text
    assert "abort.abort()" in text
    assert "{signal" in text


def test_hash_prefix_and_note_options_are_wired() -> None:
    # explore mounts the viewer with hashPrefix "gv." so its scope= and view= keys survive;
    # the default
    # (no prefix) keeps the bare g/n/z/x/y keys that /dev_graph uses.
    text = COMPONENT.read_text(encoding="utf-8")
    assert 'const prefix = options.hashPrefix ?? "";' in text
    assert "hashPrefixOk(prefix)" in text
    assert "parseGraphHash(window.location.hash, prefix)" in text
    assert "formatGraphHash(stateOut, prefix, window.location.hash)" in text
    assert "options.note !== false" in text
    assert "if (ui.note) ui.note.textContent = manifestNoteFor(name, manifest);" in text
    model = MODEL.read_text(encoding="utf-8")
    assert 'export function formatGraphHash(state = {}, prefix = "", current = "")' in model
    assert "export function exportFiles(manifest, name)" in model


def test_canvas_is_focusable_and_table_fallback_exists() -> None:
    text = COMPONENT.read_text(encoding="utf-8")
    assert 'data-gv="stage" role="application" tabindex="0"' in text
    assert 'data-gv="table-toggle" aria-expanded="false"' in text
    assert "Show as table" in text and 'data-gv="table"' in text
    assert "aria-sort" in text and 'data-gv="filter"' in text
    assert "Unscreened search hits" in text


def test_motion_gate_and_wheel_rule() -> None:
    text = COMPONENT.read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in text
    assert "motionOff" in text
    assert "event.ctrlKey || event.metaKey" in text
    assert "stopImmediatePropagation" in text
    assert "{capture: true" in text
    assert "clickNode" in text


def test_selection_rules_fit_neighbourhood_and_sync_panel_hover() -> None:
    text = COMPONENT.read_text(encoding="utf-8")
    model = MODEL.read_text(encoding="utf-8")
    assert 'selectionNodeStyle(data, "distant")' in text
    assert "{forceLabel: labelledNeighbourIds.has(id)}" in text
    assert "color: CHROME.text, size: selectedEdgeSize(data.weight, activeMaxWeight)" in text
    assert "fitCameraToPoints(points, ui.stage.clientWidth, ui.stage.clientHeight)" in text
    assert 'renderer.on("enterNode"' in text and 'renderer.on("leaveNode"' in text
    assert 'button.addEventListener("pointerenter", () => highlightHover(other.id)' in text
    assert 'button.addEventListener("focus", () => highlightHover(other.id)' in text
    assert "distantOpacity: 0.06" in model and "distantSize: 0.35" in model
    assert "cameraPadding: 0.15" in model
    assert "prefers-reduced-motion: reduce" in text


def test_layout_tools_overplotting_and_author_on_map() -> None:
    text = COMPONENT.read_text(encoding="utf-8")
    layout = (ROOT / "framework/src/components/graph_layout.js").read_text(encoding="utf-8")
    style = STYLE.read_text(encoding="utf-8")
    # Sigma ignores zIndex without the setting (greyed dots covered the highlighted ones).
    assert "zIndex: true" in text
    network = (ROOT / "framework/src/components/network.js").read_text(encoding="utf-8")
    assert "zIndex: true" in network
    # Re-draw, restore and full screen: labelled buttons and the Fullscreen API on the viewer.
    for key in ("redraw", "restore", "fullscreen"):
        assert f'data-gv="{key}"' in text
    assert "root.requestFullscreen()" in text and "document.exitFullscreen()" in text
    assert 'document.addEventListener("fullscreenchange", onFullscreenChange' in text
    assert "animate: !motionOff" in text
    assert "forceAtlas2.assign(sub" in layout and "requestAnimationFrame" in layout
    assert ".gv:fullscreen" in style
    # Drag: the dot follows the pointer, neighbours follow on a rope, no click selects.
    assert 'renderer.on("downNode"' in text and '"mousemovebody"' in text and "ropeStep(" in text
    assert "if (dragMoved)" in text
    # Communities search shows the author on the map, not Focus; Focus colours by community.
    assert "showAuthorOnMap(id)" in text and 'data-gv": "open-focus-author"' in text
    assert "communityShareSentence(" in text and "authorCommunityLinks(" in text
    assert 'focus: [["community", "Collaboration community"]' in text
    assert "gv-sharebar" in style


def test_no_literal_data_paths_in_the_viewer() -> None:
    for path in (COMPONENT, MODEL):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"""["'`]/?data/""", text), path.name


def test_stylesheet_has_no_colour_literals() -> None:
    text = STYLE.read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", text)
    assert "url(" not in text
    assert "prefers-reduced-motion" in text


def test_dev_page_is_unlisted_and_noindex() -> None:
    page = DEV_PAGE.read_text(encoding="utf-8")
    assert page.startswith("---\n")
    assert "sidebar: false" in page
    assert '<meta name="robots" content="noindex, nofollow">' in page
    config = (ROOT / "framework/observablehq.config.js").read_text(encoding="utf-8")
    assert "dev_graph" not in config
    llms = (ROOT / "site/llms.txt").read_text(encoding="utf-8")
    assert "dev_graph" not in llms


def _manifest() -> dict:
    return json.loads((GRAPHS / "graphs_manifest.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("key", ["institutions", "institutions_phone", "authors", "authors_phone"])
def test_committed_graph_files_match_the_manifest(key: str) -> None:
    entry = _manifest()["graphs"][key]
    graph = json.loads((GRAPHS / entry["file"]).read_text(encoding="utf-8"))
    nodes = graph["nodes"]["rows"]
    fields = graph["nodes"]["fields"]
    assert graph["graph"] == key
    assert len(nodes) == entry["nodes"]
    assert all(len(row) == len(fields) for row in nodes)
    layout = (GRAPHS / entry["layout_file"]).read_bytes()
    assert len(layout) >= 8 * len(nodes)
    count = len(nodes)
    for source, target, weight in graph["edges"]["rows"]:
        assert 0 <= source < count and 0 <= target < count and source != target
        assert weight >= 1


def test_phone_layout_is_the_prefix_of_the_desktop_layout() -> None:
    manifest = _manifest()["graphs"]
    for name in ("institutions", "authors"):
        desktop = (GRAPHS / manifest[name]["layout_file"]).read_bytes()
        phone_entry = manifest[f"{name}_phone"]
        phone = (GRAPHS / phone_entry["layout_file"]).read_bytes()
        assert phone_entry["layout_file"] == manifest[name]["layout_file"]
        assert desktop[: 8 * phone_entry["nodes"]] == phone[: 8 * phone_entry["nodes"]]


def test_author_graph_carries_no_person_level_contact_fields() -> None:
    graph = json.loads((GRAPHS / "authors.json").read_text(encoding="utf-8"))
    assert graph["nodes"]["fields"] == ["id", "display_name", "country_code", "works", "community"]
    assert "email" not in json.dumps(graph).lower()


def test_works_graph_names_its_communities_by_topic() -> None:
    viewer = (ROOT / "framework" / "src" / "components" / "graph_viewer.js").read_text(
        encoding="utf-8"
    )
    # A works graph links similar texts, not collaborators.
    assert 'name === "works" ? "Topic community" : "Collaboration community"' in viewer


def test_works_view_controls_exist_only_for_works() -> None:
    text = COMPONENT.read_text(encoding="utf-8")
    # The Show controls (slider, year fields, reset) are rendered and bound for works only.
    assert 'name === "works" ? showMarkup(id) : ""' in text
    assert 'if (name === "works") bindShowControls();' in text
    assert 'if (name === "works") initWorksFilter();' in text
    assert "Most cited works shown" in text
    assert "From year" in text and "To year" in text
    # Hidden works go through the sigma reducers; the graph is not rebuilt for a filter change.
    assert "if (hiddenIds.has(id)) return {...data, hidden: true};" in text
    assert "if (hiddenIds.has(a) || hiddenIds.has(b)) return {...data, hidden: true};" in text
    assert "filterTimer = window.setTimeout(flushWorks, 150);" in text
    # The status line announces the count; the summary line is visual only (no double announcement).
    assert 'data-gv="show-summary"></p>' in text
    assert "formatWorksFilter(worksState, prefix, hash, worksDefaults)" in text
    style = STYLE.read_text(encoding="utf-8")
    assert ".gv-range {" in style and "min-height: 2.75rem" in style
