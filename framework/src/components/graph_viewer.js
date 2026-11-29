// Global graph viewer (BQ-V.3): one reusable component for the institution and author graphs
// (site/data/global/graphs/, docs/NETWORK_BUILD.md §16 and §16b). mountGraph(root, {graph, phone})
// draws a precomputed layout with sigma.js (WebGL) and offers the same information as a DOM details
// panel and a sortable table. The canvas is aria-hidden; the table and details carry the content.
// Pure helpers live in graph_viewer_model.js. Teardown runs when root leaves the document.
// Options: graph ("institutions" | "authors"), phone ("auto" | true | false), hashPrefix (default "":
// a host page that keeps its own hash keys passes e.g. "gv." so the viewer uses gv.g, gv.n, gv.z,
// gv.x, gv.y), note (default true: the manifest's plain-language note; false when the host shows its own).
import Graph from "npm:graphology@0.26.0";
import Sigma from "npm:sigma@3.0.3";
import forceAtlas2 from "npm:graphology-layout-forceatlas2@0.10.1";
import {formatCount, globalDataUrl} from "./atlas.js";
import {CHROME} from "./shared/palette.js";
import {
  buildAdjacency,
  colourGroups,
  colourOf,
  defaultMode,
  edgesFromRows,
  egoSelection,
  expandSelection,
  FOCUS,
  focusEdges,
  modeSupported,
  mostConnected,
  startPositions,
  formatGraphHash,
  formatWorks,
  formatWorksFilter,
  graphFileKey,
  graphName,
  hashPrefixOk,
  labelIndices,
  LABEL_COUNT,
  manifestNoteFor,
  manifestPathFor,
  maxWorks,
  matchNodes,
  decodeLayout,
  fitCameraToPoints,
  stretchToAspect,
  nodeSize,
  nodesFromRows,
  normaliseWorksFilter,
  openAlexUrl,
  parseGraphHash,
  parseWorksFilter,
  sizeValue,
  sortNodes,
  selectedEdgeSize,
  selectionNodeStyle,
  strongestNeighbourIds,
  SEARCH_LIMIT,
  TABLE_LIMIT,
  topNeighbours,
  topSteps,
  usePhone,
  visibleWorks,
  worksFilterDefaults,
} from "./graph_viewer_model.js";

const HOME_VIEW = Object.freeze({x: 0.5, y: 0.5, ratio: 1, angle: 0});
const WHEEL_HINT = "Hold Ctrl (or Cmd) and scroll to zoom, or click the graph first.";
const TOUCH_HINT = "Use two fingers to move the graph. One finger scrolls the page.";
const GRAPH_TITLES = {institutions: "Institutions", authors: "Authors", works: "Works"};
const SORTABLE = {name: "Name", country: "Country or type", works: "Works", links: "Links", community: "Community"};
// Works rows: the title, the year, the citation count (display and sort) instead of the author or institution fields.
const WORKS_SORTABLE = {name: "Title", year: "Year", cited: "Times cited", links: "Links", community: "Community"};
const PAN_STEP = 0.15;  // share of the visible width or height that one arrow key press moves the view

const reduceMotion = () => Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);

// Small DOM helper: text is always set with textContent, so names from the data are never parsed as HTML.
function el(tag, attrs = {}, text = null) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  if (text !== null && text !== undefined) node.textContent = text;
  return node;
}

// Works only: the "Show" controls. Their values are set once the data has loaded (see syncShowControls).
function showMarkup(id) {
  return `
<fieldset class="gv-show">
  <legend class="gv-show__legend">Show</legend>
  <div class="gv-show__row">
    <div class="gv-show__top">
      <label class="gv-label" for="${id}-top" data-gv="top-label">Most cited works shown</label>
      <input class="gv-range" id="${id}-top" data-gv="top-range" type="range" min="0" max="0" step="1" value="0" disabled>
    </div>
    <div class="gv-show__years">
      <label class="gv-label" for="${id}-from">From year</label>
      <input class="gv-input gv-year" id="${id}-from" data-gv="year-from" type="number" step="1" disabled>
      <label class="gv-label" for="${id}-to">To year</label>
      <input class="gv-input gv-year" id="${id}-to" data-gv="year-to" type="number" step="1" disabled>
    </div>
    <button class="gv-button" type="button" data-gv="show-reset" disabled>Reset</button>
  </div>
  <p class="gv-show__summary" data-gv="show-summary"></p>
</fieldset>`;
}

function shell(name, phone, withNote) {
  const id = `gv-${name}-${phone ? "phone" : "desktop"}`;
  const caption = name === "works"
    ? "Works in the graph, sorted by the buttons in the column headers. Strongest links name the most similar works."
    : `${GRAPH_TITLES[name]} in the graph, sorted by the buttons in the column headers. Strongest links name the neighbours that share the most works.`;
  const colourOptions = name === "authors"
    ? '<option value="community">Collaboration community</option><option value="country">Primary country</option>'
    : `<option value="community">${name === "works" ? "Topic community" : "Collaboration community"}</option>`;
  return `
${withNote ? `<div class="gv-head">
  <p class="gv-note"><span class="gv-badge">Unscreened search hits</span> <span data-gv="note"></span></p>
</div>` : ""}
<div class="gv-toolbar">
  <div class="gv-search">
    <label class="gv-label" for="${id}-search">Find a name</label>
    <input class="gv-input" id="${id}-search" data-gv="search" type="search" autocomplete="off" spellcheck="false" aria-controls="${id}-results" aria-describedby="${id}-search-status">
    <ul class="gv-results" id="${id}-results" data-gv="results" hidden></ul>
    <p class="gv-sr" id="${id}-search-status" role="status" aria-live="polite" data-gv="search-status"></p>
  </div>
  <div class="gv-controls">
    ${modeSupported(name) ? `<div class="gv-mode" role="group" aria-label="View">
      <button class="gv-button" type="button" data-gv="mode-focus" aria-pressed="false">Focus</button>
      <button class="gv-button" type="button" data-gv="mode-whole" aria-pressed="false">Whole network</button>
    </div>` : ""}
    <label class="gv-label" for="${id}-colour">Colour by</label>
    <select class="gv-select" id="${id}-colour" data-gv="colour">${colourOptions}</select>
    <button class="gv-button" type="button" data-gv="zoom-in">Zoom in</button>
    <button class="gv-button" type="button" data-gv="zoom-out">Zoom out</button>
    <button class="gv-button" type="button" data-gv="reset">Reset view</button>
    <button class="gv-button" type="button" data-gv="table-toggle" aria-expanded="false" aria-controls="${id}-table">Show as table</button>
  </div>
</div>
${name === "works" ? showMarkup(id) : ""}
<p class="gv-status" role="status" aria-live="polite" data-gv="status">Loading the graph.</p>
<div class="gv-main">
  <div class="gv-figure">
    <div class="gv-stage" data-gv="stage" role="application" tabindex="0" aria-label="Network graph loading." aria-describedby="${id}-keys"></div>
    <p class="gv-sr" id="${id}-keys">Keys when the graph has focus: plus and minus zoom, arrow keys move the view, 0 resets the view, Escape clears the selection. Use the Show as table button to read every node as a list.</p>
    <p class="gv-hint" data-gv="hint" aria-hidden="true" hidden></p>
    <div class="gv-focus-prompt" data-gv="focus-prompt" hidden>
      <p class="gv-focus-prompt__text">Focus shows one author and their strongest co-authors. Search for an author above, or start from one of the most connected authors.</p>
      <ul class="gv-focus-prompt__list" data-gv="focus-starts"></ul>
    </div>
    <p class="gv-focus-note" data-gv="focus-note" hidden></p>
    <div class="gv-legend" data-gv="legend"></div>
  </div>
  <aside class="gv-details" aria-labelledby="${id}-details-title" data-gv="details">
    <h2 class="gv-details__title" id="${id}-details-title" data-gv="details-title" tabindex="-1">Selected</h2>
    <p class="gv-sr" data-gv="announce" aria-live="polite"></p>
    <div data-gv="details-body"><p>Select a dot on the graph, search for a name, or pick a row in the table.</p></div>
  </aside>
</div>
<section class="gv-table-wrap" id="${id}-table" data-gv="table" hidden aria-labelledby="${id}-table-title">
  <h2 class="gv-table-title" id="${id}-table-title">Table of nodes</h2>
  <div class="gv-table-tools">
    <label class="gv-label" for="${id}-filter">Filter the table</label>
    <input class="gv-input" id="${id}-filter" data-gv="filter" type="search" autocomplete="off">
    <p class="gv-table-count" data-gv="table-count" role="status" aria-live="polite"></p>
  </div>
  <div class="gv-table-scroll">
    <table class="gv-table">
      <caption class="gv-sr">${caption}</caption>
      <thead><tr data-gv="sort-row"></tr></thead>
      <tbody data-gv="rows"></tbody>
    </table>
  </div>
</section>`;
}

export function mountGraph(root, options = {}) {
  if (!root) throw new Error("mountGraph needs an element to mount into");
  const name = graphName(options.graph, "institutions");
  const phone = usePhone(options.phone ?? "auto", window.innerWidth);
  const motionOff = reduceMotion();
  const abort = new AbortController();
  const {signal} = abort;

  root.classList.add("gv");
  root.dataset.graph = name;
  root.dataset.phone = String(phone);
  root.dataset.state = "loading";
  const prefix = options.hashPrefix ?? "";
  if (!hashPrefixOk(prefix)) throw new Error("hashPrefix may hold letters, digits, dot, dash or underscore only");
  const withNote = options.note !== false;
  root.innerHTML = shell(name, phone, withNote);
  const q = (key) => root.querySelector(`[data-gv="${key}"]`);
  const ui = {
    note: q("note"), search: q("search"), results: q("results"), searchStatus: q("search-status"),
    colour: q("colour"), zoomIn: q("zoom-in"), zoomOut: q("zoom-out"), reset: q("reset"),
    tableToggle: q("table-toggle"), status: q("status"), stage: q("stage"), hint: q("hint"),
    legend: q("legend"), details: q("details"), detailsTitle: q("details-title"),
    announce: q("announce"), detailsBody: q("details-body"), table: q("table"),
    filter: q("filter"), tableCount: q("table-count"), sortRow: q("sort-row"), rows: q("rows"),
    topRange: q("top-range"), topLabel: q("top-label"), yearFrom: q("year-from"), yearTo: q("year-to"),
    showReset: q("show-reset"), showSummary: q("show-summary"),
    modeFocus: q("mode-focus"), modeWhole: q("mode-whole"), prompt: q("focus-prompt"),
    starts: q("focus-starts"), focusNote: q("focus-note")
  };
  const initial = parseGraphHash(window.location.hash, prefix);
  // The hash belongs to a viewer whose graph matches it (or to a page with no graph named).
  const ownsHash = !initial.graph || initial.graph === name;

  let graph = null;
  let view = null;  // the graph sigma draws: the whole graph, or the small Focus graph
  let mode = "whole";
  let focusId = null;
  let focusIndices = [];
  let focusFull = false;
  let focusGraph = null;
  let expandedIds = [];  // authors whose co-authors were added with Expand, in order
  let focusStrong = new Set();  // the focus author's strongest co-authors: always labelled
  let renderer = null;
  let camera = null;
  let nodes = [];
  let byId = new Map();
  let adjacency = [];
  let colourMode = "community";
  let colours = null;
  let labelSet = new Set();
  let selectedId = null;
  let hoveredId = null;
  let activeNeighbourIds = new Set();
  let activeMaxWeight = 0;
  let labelledNeighbourIds = new Set();
  let sortKey = name === "works" ? "cited" : "works";
  let sortDir = "desc";
  let tableShown = false;
  let engaged = false;
  let hintTimer = 0;
  let hashFrame = 0;
  let disposed = false;
  let observer = null;
  let returnFocus = null;  // where focus goes when Escape clears a selection made from a control
  // Works view: the current {top, yearMin, yearMax} (null for other graphs), the node ids the controls
  // hide, and a change waiting for the debounce timer.
  let worksDefaults = null;
  let worksState = null;
  let hiddenIds = new Set();
  let pendingWorks = null;
  let filterTimer = 0;

  const setStatus = (text) => { ui.status.textContent = text; };

  function flash(text) {
    ui.hint.textContent = text;
    ui.hint.hidden = false;
    clearTimeout(hintTimer);
    hintTimer = window.setTimeout(() => { ui.hint.hidden = true; }, 2200);
  }

  // Teardown: sigma releases its WebGL context and listeners; our listeners go through the signal.
  function teardown() {
    if (disposed) return;
    disposed = true;
    abort.abort();
    observer?.disconnect();
    cancelAnimationFrame(hashFrame);
    clearTimeout(hintTimer);
    clearTimeout(filterTimer);
    renderer?.kill();
    renderer = null;
    camera = null;
    root.dataset.state = "closed";
  }

  observer = new MutationObserver(() => { if (!root.isConnected) teardown(); });
  observer.observe(document.documentElement, {childList: true, subtree: true});

  // Camera moves: instant under reduced motion, a short animation otherwise.
  function moveCamera(target, duration = 350) {
    if (!camera) return;
    if (motionOff) camera.setState(target);
    else camera.animate(target, {duration});
  }

  function zoomBy(factor) {
    if (!camera) return;
    const state = camera.getState();
    moveCamera({...state, ratio: state.ratio / factor}, 250);
  }

  function writeHash() {
    if (disposed || !camera || !ownsHash) return;
    const state = camera.getState();
    // Other keys in the hash (the host page's own state) are kept.
    const shared = {graph: name, node: selectedId};
    const stateOut = !modeSupported(name) ? {...shared, zoom: state.ratio, x: state.x, y: state.y}
      : mode === "focus" ? {...shared, mode, focus: focusId, expanded: expandedIds}
        : {...shared, mode, zoom: state.ratio, x: state.x, y: state.y};
    let hash = formatGraphHash(stateOut, prefix, window.location.hash);
    if (worksState) hash = formatWorksFilter(worksState, prefix, hash, worksDefaults);
    if (hash === window.location.hash) return;
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${window.location.search}${hash}`);
  }

  function scheduleHash() {
    if (hashFrame || disposed) return;
    hashFrame = requestAnimationFrame(() => { hashFrame = 0; writeHash(); });
  }

  // Wheel and touch: the page scrolls unless Ctrl or Cmd is held, or the graph was clicked first.
  // Two fingers always move the graph. Sigma listens on this same element, so a capture listener
  // here runs first and stops the event before sigma sees it.
  function gate(event) {
    if (event.ctrlKey || event.metaKey || engaged) return;
    if (event.type !== "wheel" && event.touches && event.touches.length > 1) return;
    event.stopImmediatePropagation();
    flash(event.type === "wheel" ? WHEEL_HINT : TOUCH_HINT);
  }

  // focus: move focus to the details heading (keyboard and search selections); pointer clicks on the
  // canvas leave focus where it is. The live region announces each change of selection.
  function updateActiveNode(id) {
    activeNeighbourIds = id === null || !view?.hasNode(id) ? new Set() : new Set(view.neighbors(id));
    activeMaxWeight = id === null
      ? 0
      : (adjacency[byId.get(id)?.index] || []).reduce((max, edge) => Math.max(max, edge.weight), 0);
    labelledNeighbourIds = id === null
      ? new Set()
      : strongestNeighbourIds((adjacency[byId.get(id)?.index] || []).map((edge) => ({id: nodes[edge.index]?.id, weight: edge.weight})));
    renderer?.refresh();
  }

  function fitSelection(id) {
    if (!renderer || id === null || !graph.hasNode(id)) return;
    if (!view.hasNode(id)) return;
    const points = [id, ...view.neighbors(id)]
      .map((key) => renderer.getNodeDisplayData(key))
      .filter(Boolean);
    const fit = fitCameraToPoints(points, ui.stage.clientWidth, ui.stage.clientHeight);
    if (fit) moveCamera({...fit, angle: camera.getState().angle});
  }

  function highlightHover(id) {
    hoveredId = id;
    updateActiveNode(hoveredId ?? selectedId);
  }

  function select(id, {focus = false, fit = true} = {}) {
    if (id !== null && !(graph && graph.hasNode(id))) return false;
    const changed = id !== selectedId;
    if (mode === "focus" && id !== null && !view.hasNode(id)) setFocus(id);
    selectedId = id;
    hoveredId = null;
    updateActiveNode(selectedId);
    renderDetails();
    renderTableRows();
    if (changed) {
      const node = id === null ? null : byId.get(id);
      ui.announce.textContent = node ? `Selected ${node.name}${name === "works" ? "." : `, ${formatWorks(node.works)}.`}` : "Selection cleared.";
    }
    if (id !== null && fit && renderer && mode === "whole") fitSelection(id);
    if (focus && id !== null) ui.detailsTitle.focus();
    scheduleHash();
    return true;
  }

  // Escape: clear the selection and return focus to the control that made it (or the graph or table toggle).
  function clearSelection() {
    const target = returnFocus?.isConnected ? returnFocus : (tableShown ? ui.tableToggle : ui.stage);
    returnFocus = null;
    select(null);
    target.focus({preventScroll: true});
  }

  function resetView() {
    select(null);
    if (mode === "focus") fitFocus();
    else moveCamera({...HOME_VIEW}, 300);
  }

  function panBy(dx, dy) {
    if (!camera) return;
    const state = camera.getState();
    moveCamera({...state, x: state.x + dx * state.ratio * PAN_STEP, y: state.y + dy * state.ratio * PAN_STEP}, 150);
  }

  // Keys on the focused graph (the stage) and on the details panel. Modified keys are left to the browser.
  function onGraphKey(event) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    switch (event.key) {
      case "+": case "=": zoomBy(1.5); break;
      case "-": case "_": zoomBy(1 / 1.5); break;
      case "0": resetView(); break;
      case "ArrowLeft": panBy(-1, 0); break;
      case "ArrowRight": panBy(1, 0); break;
      case "ArrowUp": panBy(0, -1); break;
      case "ArrowDown": panBy(0, 1); break;
      case "Escape": if (selectedId !== null) clearSelection(); return;
      default: return;
    }
    event.preventDefault();
  }

  function nodeReducer(id, data) {
    if (hiddenIds.has(id)) return {...data, hidden: true};
    const activeId = hoveredId ?? selectedId;
    if (mode === "focus") {
      return id === activeId || id === focusId
        ? selectionNodeStyle(data, "selected")
        : {...data, label: data.name, forceLabel: expandedIds.includes(id) || focusStrong.has(id), zIndex: 1};
    }
    if (activeId === null) return data;
    if (id === activeId) return selectionNodeStyle(data, "selected");
    if (activeNeighbourIds.has(id)) return selectionNodeStyle(data, "neighbour", {forceLabel: labelledNeighbourIds.has(id)});
    return selectionNodeStyle(data, "distant");
  }

  function edgeReducer(id, data) {
    if (mode === "focus") {
      const active = hoveredId ?? selectedId;
      return active !== null && view.extremities(id).includes(active) ? {...data, color: CHROME.text, zIndex: 1} : data;
    }
    if (!hiddenIds.size && selectedId === null && hoveredId === null) return data;
    const [a, b] = view.extremities(id);
    if (hiddenIds.has(a) || hiddenIds.has(b)) return {...data, hidden: true};
    const activeId = hoveredId ?? selectedId;
    if (activeId === null) return data;
    if (a !== activeId && b !== activeId) return {...data, hidden: true};
    return {...data, color: CHROME.text, size: selectedEdgeSize(data.weight, activeMaxWeight)};
  }

  // Works view: the nodes the Show controls leave out. The table, search and neighbour lists use these.
  const shownNodes = () => (hiddenIds.size ? nodes.filter((node) => !hiddenIds.has(node.id)) : nodes);

  function shownNeighbours(index, limit) {
    if (!hiddenIds.size) return topNeighbours(adjacency, index, limit);
    return topNeighbours(adjacency, index, Infinity)
      .filter((neighbour) => !hiddenIds.has(nodes[neighbour.index].id))
      .slice(0, limit);
  }

  function shownLinkCount() {
    let links = 0;
    graph.forEachEdge((edge, attributes, source, target) => {
      if (!hiddenIds.has(source) && !hiddenIds.has(target)) links += 1;
    });
    return links;
  }

  function worksSummary() {
    return `Showing ${formatCount(nodes.length - hiddenIds.size)} works and ${formatCount(shownLinkCount())} links.`;
  }

  function showTopLabel(top) {
    const text = `Most cited works shown: ${formatCount(top)} of ${formatCount(worksDefaults.top)}`;
    ui.topLabel.textContent = text;
    ui.topRange.setAttribute("aria-valuetext", text);
  }

  // Writes the state into the controls (slider, label and year fields). Typing is not interrupted:
  // the year fields are written only on change and by Reset.
  function syncShowControls() {
    const steps = topSteps(worksDefaults.top);
    ui.topRange.max = String(Math.max(0, steps.length - 1));
    ui.topRange.value = String(Math.max(0, steps.indexOf(worksState.top)));
    ui.topRange.disabled = steps.length === 0;
    showTopLabel(worksState.top);
    const years = worksDefaults.yearMin !== null;
    for (const input of [ui.yearFrom, ui.yearTo]) {
      input.disabled = !years;
      if (years) {
        input.min = String(worksDefaults.yearMin);
        input.max = String(worksDefaults.yearMax);
      }
    }
    ui.yearFrom.value = worksState.yearMin ?? "";
    ui.yearTo.value = worksState.yearMax ?? "";
    ui.showReset.disabled = false;
  }

  // Hides or shows nodes through the reducers. The graph and its layout are not rebuilt.
  function applyWorksState(next) {
    worksState = normaliseWorksFilter(next, worksDefaults);
    const shown = visibleWorks(nodes, worksState);
    hiddenIds = new Set(nodes.filter((node) => !shown.has(node.index)).map((node) => node.id));
    if (selectedId !== null && hiddenIds.has(selectedId)) select(null);
    renderer?.refresh();
    renderTableRows();
    const text = worksSummary();
    ui.showSummary.textContent = text;
    if (root.dataset.state === "ready") setStatus(text);
    scheduleHash();
  }

  // Slider and year changes are debounced (150 ms) so a drag or typing does not redraw on every step.
  function changeWorks(patch) {
    pendingWorks = {...(pendingWorks ?? worksState), ...patch};
    clearTimeout(filterTimer);
    filterTimer = window.setTimeout(flushWorks, 150);
  }

  function flushWorks() {
    clearTimeout(filterTimer);
    if (!pendingWorks) return;
    const next = pendingWorks;
    pendingWorks = null;
    applyWorksState(next);
  }

  function initWorksFilter() {
    worksDefaults = worksFilterDefaults(nodes);
    applyWorksState(ownsHash ? parseWorksFilter(window.location.hash, prefix, worksDefaults) : worksDefaults);
    syncShowControls();
  }

  function nodeColour(node) {
    if (colourMode === "country") return colourOf(colours.colours, node.country);
    return colourOf(colours.colours, node.community);
  }

  function applyColours() {
    const keys = nodes.map((node) => (colourMode === "country" ? node.country : node.community));
    colours = colourGroups(keys);
    for (const node of nodes) graph.setNodeAttribute(node.id, "color", nodeColour(node));
    if (focusGraph) focusGraph.forEachNode((key) => focusGraph.setNodeAttribute(key, "color", nodeColour(byId.get(key))));
    renderLegend();
    renderer?.refresh();
  }

  function renderLegend() {
    const legend = ui.legend;
    legend.replaceChildren();
    const title = colourMode === "country" ? "Primary country" : name === "works" ? "Topic community" : "Collaboration community";
    const list = el("ul", {class: "gv-legend__list", "aria-label": `${title} colours`});
    for (const row of colours.legend) {
      const label = colourMode === "country" ? `Country ${row.key}` : `Community ${Number(row.key) + 1}`;
      const li = el("li", {class: "gv-legend__item"});
      const swatch = el("span", {class: "gv-swatch", "aria-hidden": "true"});
      swatch.style.background = row.colour;
      li.append(swatch, el("span", {}, `${label} (${formatCount(row.count)})`));
      list.append(li);
    }
    if (colours.otherCount > 0) {
      const li = el("li", {class: "gv-legend__item"});
      const swatch = el("span", {class: "gv-swatch", "aria-hidden": "true"});
      swatch.style.background = colours.otherColour;
      li.append(swatch, el("span", {}, `Other (${formatCount(colours.otherCount)})`));
      list.append(li);
    }
    const sizeTitle = el("p", {class: "gv-legend__title"}, name === "works" ? "Dot size: links" : "Dot size: works");
    const sizeKey = el("ul", {class: "gv-size-key", "aria-label": "Dot size key"});
    const top = maxWorks(nodes, name);
    for (const value of [1, Math.max(1, Math.round(top / 10)), top]) {
      const size = nodeSize(value, top);
      const li = el("li", {class: "gv-size-key__item"});
      const dot = el("span", {class: "gv-size-key__dot", "aria-hidden": "true"});
      dot.style.width = `${size * 2}px`;
      dot.style.height = `${size * 2}px`;
      const sizeText = name === "works" ? `${formatCount(value)} ${value === 1 ? "link" : "links"}` : formatWorks(value);
      li.append(dot, el("span", {}, sizeText));
      sizeKey.append(li);
    }
    legend.append(el("p", {class: "gv-legend__title"}, title), list, sizeTitle, sizeKey);
  }

  function detailRow(dl, term, value) {
    dl.append(el("dt", {}, term), el("dd", {}, value));
  }

  function renderDetails() {
    const body = ui.detailsBody;
    body.replaceChildren();
    const node = selectedId === null ? null : byId.get(selectedId);
    const heading = ui.detailsTitle;
    if (!node) {
      heading.textContent = "Selected";
      body.append(el("p", {}, "Select a dot on the graph, search for a name, or pick a row in the table."));
      return;
    }
    heading.textContent = node.name;
    const dl = el("dl", {class: "gv-facts"});
    if (name === "works") {
      detailRow(dl, "Title", node.name);
      detailRow(dl, "Year", node.year ?? "Not recorded");
      detailRow(dl, "Times cited", formatCount(node.cited_by_count ?? 0));
      detailRow(dl, "Text quality", node.embedding_quality === "low"
        ? "Not English: similarity is less reliable" : "English text");
    } else {
      detailRow(dl, "Works", formatWorks(node.works));
      if (name === "authors") {
        detailRow(dl, "Primary country", node.country ?? "Not recorded");
      } else {
        detailRow(dl, "Country", node.country ?? "Not recorded");
        detailRow(dl, "Type", node.type ?? "Not recorded");
      }
    }
    detailRow(dl, "Community", node.community === null ? "Not assigned" : `Community ${Number(node.community) + 1}`);
    body.append(dl);

    const links = el("ul", {class: "gv-links"});
    const openalex = openAlexUrl(node.id);
    if (node.ror) links.append(linkItem("ROR record", node.ror));
    if (openalex) links.append(linkItem("OpenAlex record", openalex));
    if (links.children.length) body.append(links);

    if (mode === "focus" && modeSupported(name) && view?.hasNode(node.id)) body.append(focusActions(node));
    const neighbours = shownNeighbours(node.index, 10);
    body.append(el("h3", {class: "gv-subhead"}, name === "works" ? "Most similar works" : "Strongest links (shared works)"));
    if (!neighbours.length) {
      body.append(el("p", {}, "No links in this graph."));
      return;
    }
    const list = el("ul", {class: "gv-neighbours"});
    for (const {index, weight} of neighbours) {
      const other = nodes[index];
      const li = el("li");
      const button = el("button", {class: "gv-link", type: "button"}, other.name);
      button.addEventListener("click", () => { returnFocus = button; select(other.id, {focus: true}); }, {signal});
      button.addEventListener("pointerenter", () => highlightHover(other.id), {signal});
      button.addEventListener("pointerleave", () => highlightHover(null), {signal});
      button.addEventListener("focus", () => highlightHover(other.id), {signal});
      button.addEventListener("blur", () => highlightHover(null), {signal});
      // Works edges weigh the similarity of the two titles and abstracts (0 to 1), shown as a percentage.
      const label = name === "works" ? `${Math.round(weight * 100)}% similar` : `${formatCount(weight)} shared`;
      li.append(button, el("span", {class: "gv-muted"}, ` ${label}`));
      list.append(li);
    }
    body.append(list);
  }

  function linkItem(label, href) {
    const li = el("li");
    const a = el("a", {href, target: "_blank", rel: "noopener noreferrer"}, label);
    li.append(a);
    return li;
  }

  function renderSortHeaders() {
    ui.sortRow.replaceChildren();
    for (const [key, label] of Object.entries(name === "works" ? WORKS_SORTABLE : SORTABLE)) {
      const th = el("th", {scope: "col", "aria-sort": sortKey === key ? (sortDir === "asc" ? "ascending" : "descending") : "none"});
      const button = el("button", {class: "gv-sort", type: "button", "data-sort": key}, label);
      button.addEventListener("click", () => {
        if (sortKey === key) sortDir = sortDir === "asc" ? "desc" : "asc";
        else { sortKey = key; sortDir = key === "name" || key === "country" ? "asc" : "desc"; }
        renderSortHeaders();
        renderTableRows();
      }, {signal});
      th.append(button);
      ui.sortRow.append(th);
    }
    ui.sortRow.append(el("th", {scope: "col"}, "Strongest links"));
  }

  function renderTableRows() {
    if (!tableShown || !nodes.length) return;
    const filtered = ui.filter.value.trim() ? matchNodes(shownNodes(), ui.filter.value) : shownNodes();
    const ordered = sortNodes(filtered, sortKey, sortDir);
    const shown = ordered.slice(0, TABLE_LIMIT);
    ui.rows.replaceChildren();
    for (const node of shown) {
      const tr = el("tr", {class: node.id === selectedId ? "gv-row gv-row--selected" : "gv-row"});
      const nameCell = el("th", {scope: "row"});
      const button = el("button", {class: "gv-link", type: "button"}, node.name);
      button.addEventListener("click", () => { returnFocus = button; select(node.id, {focus: true}); }, {signal});
      nameCell.append(button);
      let kind;
      if (name === "works") kind = node.year ?? "Not recorded";
      else if (name === "authors") kind = node.country ?? "No country";
      else kind = [node.country, node.type].filter(Boolean).join(", ") || "Not recorded";
      const cells = name === "works" ? node.cited_by_count ?? 0 : node.works;
      const strongest = shownNeighbours(node.index, 3).map(({index}) => nodes[index].name).join("; ") || "No links";
      tr.append(nameCell, el("td", {}, String(kind)), el("td", {class: "gv-num"}, formatCount(cells)),
        el("td", {class: "gv-num"}, formatCount(node.links)),
        el("td", {}, node.community === null ? "Not assigned" : String(Number(node.community) + 1)),
        el("td", {}, strongest));
      ui.rows.append(tr);
    }
    const total = filtered.length;
    ui.tableCount.textContent = total > shown.length
      ? `Showing the first ${formatCount(shown.length)} of ${formatCount(total)} matches. Use the filter to narrow the list.`
      : `${formatCount(total)} ${total === 1 ? "node" : "nodes"}.`;
  }

  function setTable(show) {
    tableShown = show;
    ui.table.hidden = !show;
    ui.stage.hidden = show;
    if (view) updatePrompt();
    ui.tableToggle.setAttribute("aria-expanded", String(show));
    ui.tableToggle.textContent = show ? "Show the graph" : "Show as table";
    if (show) renderTableRows();
    else if (renderer) renderer.resize();
  }

  // Search: type-ahead over the node names; a chosen name is selected and brought to the centre.
  function renderResults() {
    const matches = matchNodes(shownNodes(), ui.search.value, SEARCH_LIMIT);
    ui.results.replaceChildren();
    ui.results.hidden = matches.length === 0;
    for (const node of matches) {
      const li = el("li");
      const button = el("button", {class: "gv-result", type: "button", "data-id": node.id}, node.name);
      button.addEventListener("click", () => chooseFromSearch(node.id), {signal});
      li.append(button);
      ui.results.append(li);
    }
    ui.searchStatus.textContent = !ui.search.value.trim() ? ""
      : matches.length ? `${matches.length} matching ${matches.length === 1 ? "name" : "names"}` : "No matching names";
  }

  function chooseFromSearch(id) {
    ui.results.hidden = true;
    returnFocus = ui.search;
    if (mode === "focus") setFocus(id);
    select(id, {focus: true});
  }

  // Focus (ego) view, authors only (docs/EVIDENCE_MAP_IA.md section 10). The focus author, their
  // strongest co-authors and the links among them are drawn as a small graph of their own, laid out
  // in the browser from the already loaded edges. The whole graph is untouched underneath.
  function applyView(next) {
    view = next;
    renderer?.setGraph(view);
    // The focus graph is small, so sigma's label grid can be gentler than for the whole network.
    if (renderer) {
      renderer.setSetting("labelDensity", mode === "focus" ? 0.5 : 0.07);
      renderer.setSetting("labelGridCellSize", mode === "focus" ? 85 : 70);
      renderer.setSetting("labelRenderedSizeThreshold", mode === "focus" ? 0 : 6);
    }
  }

  function buildFocusGraph(indices, prior = null, parentId = null) {
    const g = new Graph({type: "undirected", multi: false, allowSelfLoops: false});
    const top = maxWorks(nodes, name);
    const starts = startPositions(indices.length);
    const edges = focusEdges(adjacency, indices);
    const heaviest = edges.reduce((max, edge) => Math.max(max, edge[2]), 0);
    let fresh = 0;
    indices.forEach((index, i) => {
      const node = nodes[index];
      let position = starts[i];
      if (prior) {
        position = prior.get(node.id);
        if (!position) {
          const parent = prior.get(parentId) ?? {x: 0, y: 0};
          const angle = fresh * 2.399963;  // golden angle: a deterministic spread around the parent
          fresh += 1;
          position = {x: parent.x + Math.cos(angle) * 0.4, y: parent.y + Math.sin(angle) * 0.4};
        }
      }
      g.addNode(node.id, {
        x: position.x, y: position.y, size: nodeSize(sizeValue(node, name), top) + 3,
        color: nodeColour(node), name: node.name, label: node.name
      });
    });
    for (const [a, b, weight] of edges) {
      g.addEdge(nodes[a].id, nodes[b].id, {size: selectedEdgeSize(weight, heaviest) * 0.7, color: CHROME.axis, weight});
    }
    if (g.order > 1) {
      forceAtlas2.assign(g, {
        iterations: prior ? Math.round(FOCUS.iterations * 0.6) : FOCUS.iterations,
        settings: {...forceAtlas2.inferSettings(g), edgeWeightInfluence: 0.3, scalingRatio: 24, slowDown: 2}
      });
      if (!prior) {
        // Fresh layouts take the stage's shape; expansions keep the positions the reader already knows.
        const keys = g.nodes();
        const shaped = stretchToAspect(keys.map((key) => g.getNodeAttributes(key)),
          (ui.stage.clientWidth || 1) / (ui.stage.clientHeight || 1));
        keys.forEach((key, i) => { g.setNodeAttribute(key, "x", shaped[i].x); g.setNodeAttribute(key, "y", shaped[i].y); });
      }
    }
    return g;
  }

  function showFocusGraph(g) {
    focusGraph = g;
    if (mode === "focus") applyView(g);
  }

  function updatePrompt() {
    ui.prompt.hidden = !(mode === "focus" && focusId === null && !tableShown);
  }

  function updateFocusNote() {
    const show = mode === "focus" && focusId !== null && focusGraph !== null;
    ui.focusNote.hidden = !show;
    if (!show) return;
    const count = focusGraph.order;
    ui.focusNote.textContent = focusFull
      ? `Showing ${formatCount(count)} authors. The focus view stops at ${FOCUS.cap} authors, so Expand adds no more. Choose Focus on this author to start again from someone else.`
      : `Showing ${formatCount(count)} authors: ${byId.get(focusId)?.name ?? ""} and their strongest co-authors. Use Expand on a co-author to add theirs.`;
  }

  function fitFocus() {
    if (!renderer || mode !== "focus" || !view?.order) return;
    renderer.refresh();
    const points = view.nodes().map((key) => renderer.getNodeDisplayData(key)).filter(Boolean);
    const fit = fitCameraToPoints(points, ui.stage.clientWidth, ui.stage.clientHeight, 0.2);
    if (fit) camera.setState({...fit, angle: 0});
  }

  function setFocus(id) {
    const node = byId.get(id);
    if (!node) return false;
    focusId = id;
    expandedIds = [];
    focusStrong = strongestNeighbourIds((adjacency[node.index] || []).map((edge) => ({id: nodes[edge.index]?.id, weight: edge.weight})));
    focusIndices = egoSelection(adjacency, node.index).indices;
    focusFull = focusIndices.length >= FOCUS.cap;
    showFocusGraph(buildFocusGraph(focusIndices));
    updatePrompt();
    updateFocusNote();
    fitFocus();
    return true;
  }

  function expandFocus(id) {
    const node = byId.get(id);
    if (!node || mode !== "focus" || !focusIndices.includes(node.index)) return;
    const result = expandSelection(adjacency, focusIndices, node.index);
    if (!result.added.length) {
      focusFull = focusFull || result.capped;
      ui.announce.textContent = result.capped
        ? `The focus view is full at ${FOCUS.cap} authors.`
        : `${node.name} has no more co-authors to add.`;
    } else {
      const prior = new Map();
      view.forEachNode((key, attributes) => prior.set(key, {x: attributes.x, y: attributes.y}));
      focusIndices = result.indices;
      if (!expandedIds.includes(id)) expandedIds = [...expandedIds, id];
      focusFull = result.capped || focusIndices.length >= FOCUS.cap;
      showFocusGraph(buildFocusGraph(focusIndices, prior, id));
      fitFocus();
      ui.announce.textContent = `Added ${result.added.length} co-authors of ${node.name}. ${focusIndices.length} authors shown.${focusFull ? ` The focus view is full at ${FOCUS.cap} authors.` : ""}`;
    }
    updateFocusNote();
    renderDetails();
    scheduleHash();
  }

  function renderStarts() {
    ui.starts.replaceChildren();
    for (const node of mostConnected(nodes)) {
      const li = el("li");
      const button = el("button", {class: "gv-button gv-start", type: "button"}, node.name);
      button.addEventListener("click", () => { returnFocus = button; select(node.id, {focus: true}); }, {signal});
      li.append(button);
      ui.starts.append(li);
    }
  }

  function setMode(next) {
    if (!modeSupported(name) || next === mode || !view) return;
    mode = next;
    ui.modeFocus.setAttribute("aria-pressed", String(mode === "focus"));
    ui.modeWhole.setAttribute("aria-pressed", String(mode === "whole"));
    if (mode === "focus") {
      if (focusId === null && selectedId !== null) setFocus(selectedId);
      else applyView(focusGraph ?? new Graph());
      fitFocus();
      ui.announce.textContent = focusId === null ? "Focus view. Search for an author to begin." : `Focus view: ${view.order} authors shown.`;
    } else {
      applyView(graph);
      renderer.refresh();
      if (selectedId !== null) fitSelection(selectedId);
      else camera.setState({...HOME_VIEW});
      ui.announce.textContent = "Whole network view.";
    }
    updatePrompt();
    updateFocusNote();
    updateActiveNode(selectedId);
    renderDetails();
    scheduleHash();
  }

  function focusActions(node) {
    const box = el("div", {class: "gv-focus-actions"});
    const have = new Set(focusIndices);
    const remaining = (adjacency[node.index] ?? []).filter((edge) => !have.has(edge.index)).length;
    const full = focusIndices.length >= FOCUS.cap;
    const expand = el("button", {class: "gv-button", type: "button", "data-gv": "expand"},
      remaining && !full ? `Expand (${Math.min(remaining, FOCUS.coAuthors)} more co-authors)` : "Expand");
    expand.disabled = remaining === 0 || full;
    expand.addEventListener("click", () => expandFocus(node.id), {signal});
    box.append(expand);
    if (node.id !== focusId) {
      const recentre = el("button", {class: "gv-button", type: "button", "data-gv": "refocus"}, "Focus on this author");
      recentre.addEventListener("click", () => {
        setFocus(node.id);
        ui.announce.textContent = `Focus on ${node.name}: ${view.order} authors shown.`;
        renderDetails();
        scheduleHash();
      }, {signal});
      box.append(recentre);
    }
    if (full) box.append(el("p", {class: "gv-muted"}, `The focus view is full at ${FOCUS.cap} authors.`));
    else if (remaining === 0) box.append(el("p", {class: "gv-muted"}, "Every co-author is already shown."));
    return box;
  }

  function bindControls() {
    ui.search.addEventListener("input", renderResults, {signal});
    ui.search.addEventListener("keydown", (event) => {
      if (event.key === "Escape") { ui.results.hidden = true; return; }
      if (event.key === "ArrowDown") {
        const first = ui.results.querySelector("button");
        if (first) { event.preventDefault(); first.focus(); }
        return;
      }
      if (event.key === "Enter") {
        const first = matchNodes(shownNodes(), ui.search.value, 1)[0];
        if (first) { event.preventDefault(); chooseFromSearch(first.id); }
      }
    }, {signal});
    ui.results.addEventListener("keydown", (event) => {
      if (event.key === "Escape") { ui.results.hidden = true; ui.search.focus(); return; }
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      const buttons = [...ui.results.querySelectorAll("button")];
      const at = buttons.indexOf(document.activeElement);
      if (at < 0) return;
      event.preventDefault();
      const next = event.key === "ArrowDown" ? Math.min(at + 1, buttons.length - 1) : at - 1;
      if (next < 0) ui.search.focus();
      else buttons[next].focus();
    }, {signal});
    ui.stage.addEventListener("keydown", onGraphKey, {signal});
    ui.details.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && selectedId !== null) { event.preventDefault(); clearSelection(); }
    }, {signal});
    ui.colour.addEventListener("change", () => {
      colourMode = ui.colour.value === "country" ? "country" : "community";
      applyColours();
      renderTableRows();
    }, {signal});
    ui.zoomIn.addEventListener("click", () => zoomBy(1.5), {signal});
    ui.zoomOut.addEventListener("click", () => zoomBy(1 / 1.5), {signal});
    ui.reset.addEventListener("click", resetView, {signal});
    ui.tableToggle.addEventListener("click", () => setTable(!tableShown), {signal});
    ui.modeFocus?.addEventListener("click", () => setMode("focus"), {signal});
    ui.modeWhole?.addEventListener("click", () => setMode("whole"), {signal});
    ui.filter.addEventListener("input", renderTableRows, {signal});
    document.addEventListener("pointerdown", (event) => {
      if (!root.contains(event.target)) {
        engaged = false;
        ui.results.hidden = true;
      }
    }, {signal, passive: true});
    ui.stage.addEventListener("pointerdown", (event) => { if (event.pointerType !== "touch") engaged = true; }, {signal, passive: true});
    ui.stage.addEventListener("wheel", gate, {capture: true, passive: true, signal});
    ui.stage.addEventListener("touchstart", gate, {capture: true, passive: true, signal});
    ui.stage.addEventListener("touchmove", gate, {capture: true, passive: true, signal});
    if (name === "works") bindShowControls();
    window.addEventListener("hashchange", () => {
      const next = parseGraphHash(window.location.hash, prefix);
      if (next.graph && next.graph !== name) return;
      if (worksDefaults) {
        const filter = parseWorksFilter(window.location.hash, prefix, worksDefaults);
        const same = filter.top === worksState.top && filter.yearMin === worksState.yearMin && filter.yearMax === worksState.yearMax;
        if (!same) {
          pendingWorks = null;
          applyWorksState(filter);
          syncShowControls();
        }
      }
      const node = next.node && !hiddenIds.has(next.node) ? next.node : null;
      if (node !== selectedId) select(node, {fit: node !== null && next.zoom === undefined && next.x === undefined && next.y === undefined});
      if (modeSupported(name) && view) {
        if (next.mode && next.mode !== mode) setMode(next.mode);
        if (mode === "focus" && next.focus && next.focus !== focusId && byId.has(next.focus)) setFocus(next.focus);
      }
      if (camera && mode === "whole" && (next.zoom !== undefined || next.x !== undefined)) {
        moveCamera({x: next.x ?? HOME_VIEW.x, y: next.y ?? HOME_VIEW.y, ratio: next.zoom ?? HOME_VIEW.ratio, angle: 0}, 0);
      }
    }, {signal});
  }

  function bindShowControls() {
    ui.topRange.addEventListener("input", () => {
      const top = topSteps(worksDefaults.top)[Number(ui.topRange.value)];
      showTopLabel(top);
      changeWorks({top});
    }, {signal});
    for (const input of [ui.yearFrom, ui.yearTo]) {
      input.addEventListener("input", () => changeWorks(input === ui.yearFrom ? {yearMin: input.value} : {yearMax: input.value}), {signal});
      input.addEventListener("change", () => { flushWorks(); syncShowControls(); }, {signal});
    }
    ui.showReset.addEventListener("click", () => {
      pendingWorks = null;
      applyWorksState(worksDefaults);
      syncShowControls();
    }, {signal});
  }

  async function getJson(url) {
    const response = await fetch(url, {cache: "no-cache"});
    if (!response.ok) throw new Error(`${url} returned HTTP ${response.status}`);
    return response.json();
  }

  async function getBuffer(url) {
    const response = await fetch(url, {cache: "no-cache"});
    if (!response.ok) throw new Error(`${url} returned HTTP ${response.status}`);
    return response.arrayBuffer();
  }

  function buildGraph(json, layout) {
    nodes = nodesFromRows(json);
    const edges = edgesFromRows(json, nodes.length);
    adjacency = buildAdjacency(edges, nodes.length);
    for (const node of nodes) node.links = adjacency[node.index].length;
    const top = maxWorks(nodes, name);
    labelSet = labelIndices(nodes, phone ? LABEL_COUNT.phone : LABEL_COUNT.desktop, name);
    colours = colourGroups(nodes.map((node) => (colourMode === "country" ? node.country : node.community)));
    graph = new Graph({type: "undirected", multi: false, allowSelfLoops: false});
    byId = new Map();
    for (const node of nodes) {
      byId.set(node.id, node);
      graph.addNode(node.id, {
        x: layout[2 * node.index],
        y: layout[2 * node.index + 1],
        size: nodeSize(sizeValue(node, name), top),
        color: nodeColour(node),
        name: node.name,
        label: labelSet.has(node.index) ? node.name : undefined
      });
    }
    for (const {source, target, weight} of edges) {
      const a = nodes[source].id;
      const b = nodes[target].id;
      if (!graph.hasEdge(a, b)) graph.addEdge(a, b, {size: 0.6, color: CHROME.grid, weight});
    }
  }

  function createRenderer() {
    renderer = new Sigma(view, ui.stage, {
      renderEdgeLabels: false,
      labelDensity: 0.07,
      labelGridCellSize: 70,
      labelRenderedSizeThreshold: 6,
      minCameraRatio: 0.02,
      maxCameraRatio: 5,
      defaultNodeColor: CHROME.axis,
      defaultEdgeColor: CHROME.grid,
      nodeReducer,
      edgeReducer
    });
    camera = renderer.getCamera();
    ui.stage.querySelectorAll("canvas").forEach((canvas) => canvas.setAttribute("aria-hidden", "true"));
    renderer.on("clickNode", ({node}) => select(node));
    renderer.on("enterNode", ({node}) => highlightHover(node));
    renderer.on("leaveNode", () => highlightHover(null));
    renderer.on("clickStage", () => select(null));
    camera.on("updated", scheduleHash);
  }

  async function start() {
    setStatus(`Loading ${GRAPH_TITLES[name].toLowerCase()} graph.`);
    const manifest = await getJson(globalDataUrl(manifestPathFor(name)));
    if (disposed) return;
    const entry = manifest.graphs?.[graphFileKey(name, phone)];
    if (!entry) throw new Error(`manifest has no entry for ${graphFileKey(name, phone)}`);
    if (ui.note) ui.note.textContent = manifestNoteFor(name, manifest);
    const [json, bytes] = await Promise.all([
      getJson(globalDataUrl(`graphs/${entry.file}`)),
      getBuffer(globalDataUrl(`graphs/${entry.layout_file}`))
    ]);
    if (disposed) return;
    const layout = decodeLayout(bytes, json.nodes.rows.length);
    buildGraph(json, layout);
    if (disposed) return;
    if (name === "works") initWorksFilter();
    const at = parseGraphHash(window.location.hash, prefix);
    if (modeSupported(name)) {
      mode = ownsHash && at.mode ? at.mode : defaultMode(name, nodes.length, phone);
      const seed = ownsHash ? (at.focus ?? at.node) : undefined;
      if (mode === "focus" && seed !== undefined && byId.has(seed)) {
        setFocus(seed);
        if (ownsHash) for (const id of at.expanded ?? []) expandFocus(id);
      }
      ui.modeFocus.setAttribute("aria-pressed", String(mode === "focus"));
      ui.modeWhole.setAttribute("aria-pressed", String(mode === "whole"));
      renderStarts();
    }
    view = mode === "focus" ? (focusGraph ?? new Graph()) : graph;
    try {
      createRenderer();
    } catch {
      showFallback("The graphic could not start in this browser, so the table lists the same nodes.");
      return;
    }
    updatePrompt();
    updateFocusNote();
    if (mode === "focus") fitFocus();
    if (ownsHash && mode === "whole" && (at.zoom !== undefined || at.x !== undefined || at.y !== undefined)) {
      camera.setState({x: at.x ?? HOME_VIEW.x, y: at.y ?? HOME_VIEW.y, ratio: at.zoom ?? HOME_VIEW.ratio, angle: 0});
    }
    if (ownsHash && at.node !== undefined && graph.hasNode(at.node) && !hiddenIds.has(at.node) &&
        (mode === "whole" || view.hasNode(at.node))) {
      select(at.node, {fit: at.zoom === undefined && at.x === undefined && at.y === undefined});
    }
    renderLegend();
    renderSortHeaders();
    ui.stage.setAttribute("aria-label", `${GRAPH_TITLES[name]} network graph: ${formatCount(nodes.length)} nodes and ${formatCount(graph.size)} links. The same nodes are listed in the table; use the Show as table button.`);
    root.dataset.state = "ready";
    root.dataset.readyMs = String(Math.round(performance.now()));
    if (name === "works") {
      const summary = worksSummary();
      setStatus(summary);
      ui.showSummary.textContent = summary;
      return;
    }
    const noun = {authors: "authors", works: "works", institutions: "institutions"}[name];
    if (mode === "focus") ui.announce.textContent = focusId === null ? "Focus view. Search for an author to begin." : `Focus view: ${view.order} authors shown.`;
    setStatus(`${formatCount(nodes.length)} ${noun} and ${formatCount(graph.size)} links.`);
  }

  function showFallback(message) {
    root.dataset.state = "fallback";
    setStatus(message);
    renderSortHeaders();
    setTable(true);
  }

  bindControls();

  start().catch((error) => {
    if (disposed) return;
    root.dataset.state = "error";
    setStatus(`The graph could not be loaded. ${error.message}`);
    renderSortHeaders();
    console.error(error);
  });

  return {teardown, select, get state() { return root.dataset.state; }};
}
