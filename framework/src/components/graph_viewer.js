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
import {layoutSettings, runLayout, subgraphOf} from "./graph_layout.js";
import {CHROME, OTHER, SECONDARY} from "./shared/palette.js";
import {
  bridgeAll,
  bridgeAuthors,
  bridgeColour,
  bridgeScale,
  BRIDGES,
  bridgeSentence,
  continentLayout,
  communityDrawLabel,
  pickForcedLabels,
  authorCommunityLinks,
  authorCommunityShare,
  buildAdjacency,
  communityShareSentence,
  communityShortLabel,
  fitPointsToBox,
  layoutSubset,
  pointsBox,
  ropeStep,
  shareSegments,
  COMMUNITIES,
  communityPartners,
  continentColour,
  continentOf,
  CONTINENTS,
  networkSummary,
  opennessFill,
  summaryLines,
  communityAggregate,
  communityHiddenIds,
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
  topCommunityLinks,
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
${name === "authors" ? '<section class="gv-summary" data-gv="summary" aria-label="How these authors collaborate" hidden></section>' : ""}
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
      <button class="gv-button" type="button" data-gv="mode-communities" aria-pressed="false">Communities</button>
      <button class="gv-button" type="button" data-gv="mode-whole" aria-pressed="false">Whole network</button>
    </div>` : ""}
    <label class="gv-label" for="${id}-colour">Colour by</label>
    <select class="gv-select" id="${id}-colour" data-gv="colour">${colourOptions}</select>
    <button class="gv-button" type="button" data-gv="zoom-in">Zoom in</button>
    <button class="gv-button" type="button" data-gv="zoom-out">Zoom out</button>
    <button class="gv-button" type="button" data-gv="reset">Reset view</button>
    <button class="gv-button" type="button" data-gv="redraw" aria-pressed="false" aria-describedby="${id}-redraw-help" disabled>Re-draw on this view</button>
    <button class="gv-button" type="button" data-gv="restore" disabled>Restore layout</button>
    <button class="gv-button" type="button" data-gv="fullscreen" aria-pressed="false">Full screen</button>
    <button class="gv-button" type="button" data-gv="table-toggle" aria-expanded="false" aria-controls="${id}-table">Show as table</button>
  </div>
</div>
${name === "works" ? showMarkup(id) : ""}
<p class="gv-status" role="status" aria-live="polite" data-gv="status">Loading the graph.</p>
<div class="gv-main">
  <div class="gv-figure">
    <div class="gv-stage" data-gv="stage" role="application" tabindex="0" aria-label="Network graph loading." aria-describedby="${id}-keys"></div>
    <p class="gv-sr" id="${id}-redraw-help">Re-draw runs the layout again on the authors, institutions or works now in view, so crowded groups spread out. Stop ends it early. Restore layout returns to the original positions. Dragging a dot moves it and pulls its neighbours along.</p>
    <p class="gv-sr" id="${id}-keys">Keys when the graph has focus: plus and minus zoom, arrow keys move the view, 0 resets the view, Escape clears the selection. Use the Show as table button to read every node as a list.</p>
    <p class="gv-hint" data-gv="hint" aria-hidden="true" hidden></p>
    <div class="gv-focus-prompt" data-gv="focus-prompt" hidden>
      <p class="gv-focus-prompt__text">Focus shows one author and their strongest co-authors. Search for an author above, or start from one of the most connected authors.</p>
      <ul class="gv-focus-prompt__list" data-gv="focus-starts"></ul>
    </div>
    <p class="gv-focus-note" data-gv="focus-note" hidden></p>
    <div class="gv-filter-note" data-gv="filter-note" hidden></div>
    <ol class="gv-community-list" data-gv="community-list" aria-label="Communities, largest first" hidden></ol>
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
    modeFocus: q("mode-focus"), modeWhole: q("mode-whole"), modeCommunities: q("mode-communities"),
    prompt: q("focus-prompt"), starts: q("focus-starts"), focusNote: q("focus-note"),
    filterNote: q("filter-note"), communityList: q("community-list"), summary: q("summary"),
    redraw: q("redraw"), restore: q("restore"), fullscreen: q("fullscreen")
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
  let communityData = null;  // communityAggregate result, built on first use (authors only)
  let communityGraph = null;
  let communityForcedLabels = new Set();
  let communityLabelFrame = 0;
  let communityResizeObserver = null;
  let communityLookup = null;  // community id -> aggregate entry, built with communityData
  let communityFilter = null;  // community id shown alone in the whole network, or null
  let bridgeSort = "abroad";  // "Bridge authors" ranking: "abroad" or "spread"
  let bridgeRef = null;  // shared works abroad that earns the full accent in Colour by Bridging
  let bridgeData = null;  // bridgeAll result per node index, built on first use (authors only)
  let focusColours = null;  // colourGroups of the communities in the focus graph (Focus colours by community)
  let communityAuthor = null;  // Communities view: {id, share, links} for the author found by search
  let overlayEdges = [];  // keys of the temporary author-to-community links on the community map
  let layoutRun = null;  // the running re-draw: {controller, keys, sub}
  const baseLayouts = new WeakMap();  // sigma graph -> Map(key -> {x, y}): positions before any re-draw or drag
  let drag = null;  // {id, links, moved, frame}
  let dragMoved = false;  // true after a drag, so the click that ends it does not select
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
    communityResizeObserver?.disconnect();
    cancelAnimationFrame(hashFrame);
    cancelAnimationFrame(communityLabelFrame);
    clearTimeout(hintTimer);
    clearTimeout(filterTimer);
    stopRedraw({silent: true});
    cancelAnimationFrame(drag?.frame ?? 0);
    drag = null;
    if (document.fullscreenElement === root) document.exitFullscreen?.().catch(() => {});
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
        : mode === "communities" ? {graph: name, mode, community: selectedCommunity()?.id}
          : {...shared, mode, community: communityFilter ?? undefined, zoom: state.ratio, x: state.x, y: state.y};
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
    if (mode === "communities") {
      const known = id !== null && view?.hasNode(id);
      if (known && communityAuthor && id === communityAuthor.key) {
        // The author's own community: its partners are the communities where the author has co-authors.
        activeNeighbourIds = new Set(communityAuthor.result.links.map((link) => `c${link.community}`));
        activeMaxWeight = communityAuthor.result.links.reduce((max, link) => Math.max(max, link.weight), 0);
      } else {
        activeNeighbourIds = known ? new Set(view.neighbors(id)) : new Set();
        activeMaxWeight = known ? view.edges(id).reduce((max, edge) => (view.getEdgeAttribute(edge, "overlay") ? max : Math.max(max, view.getEdgeAttribute(edge, "raw"))), 0) : 0;
      }
      labelledNeighbourIds = new Set(activeNeighbourIds);
      renderer?.refresh();
      return;
    }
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
    if (id !== null && mode === "communities" && view?.getNodeAttribute(id, "anchor")) return;
    hoveredId = id;
    updateActiveNode(hoveredId ?? selectedId);
  }

  function select(id, {focus = false, fit = true} = {}) {
    if (mode === "communities") return selectCommunity(id, {focus});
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
    else if (mode === "communities") fitCommunities();
    else if (communityFilter !== null) fitCommunityMembers();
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
    if (mode === "communities") {
      if (data.anchor) {
        const show = communityForcedLabels.has(id);
        return {...data, label: show ? communityDrawLabel(data.name) : null, forceLabel: show, zIndex: 3};
      }
      if (activeId === null) {
        const show = communityForcedLabels.has(id);
        return {...data, label: show ? communityDrawLabel(data.name) : null, forceLabel: show, zIndex: 1};
      }
      if (id === activeId) return {...selectionNodeStyle(data, "selected"), label: communityDrawLabel(data.name)};
      if (activeNeighbourIds.has(id)) return {...selectionNodeStyle(data, "neighbour", {forceLabel: true}), label: communityDrawLabel(data.name)};
      return selectionNodeStyle(data, "distant");
    }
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
    if (mode === "communities") {
      const active = hoveredId ?? selectedId;
      const authorActive = communityAuthor !== null && active === communityAuthor.key;
      // The author's links show only while their community is the active one; other links give way to them.
      if (data.overlay) return authorActive ? {...data, size: selectedEdgeSize(data.raw, activeMaxWeight) + 0.5, zIndex: 2} : {...data, hidden: true};
      if (authorActive) return {...data, hidden: true};
      if (active === null) return data;
      if (!view.extremities(id).includes(active)) return {...data, hidden: true};
      return {...data, color: CHROME.text, size: selectedEdgeSize(data.raw, activeMaxWeight), zIndex: 1};
    }
    if (mode === "focus") {
      const active = hoveredId ?? selectedId;
      return active !== null && view.extremities(id).includes(active)
        ? {...data, color: data.cross ? data.color : CHROME.text, zIndex: 1} : data;
    }
    if (!hiddenIds.size && selectedId === null && hoveredId === null) return data;
    const [a, b] = view.extremities(id);
    if (hiddenIds.has(a) || hiddenIds.has(b)) return {...data, hidden: true};
    const activeId = hoveredId ?? selectedId;
    if (activeId === null) return data;
    if (a !== activeId && b !== activeId) return {...data, hidden: true};
    return {...data, color: CHROME.text, size: selectedEdgeSize(data.weight, activeMaxWeight), zIndex: 1};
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

  // "Colour by" choices per view (authors). The first entry is the default for that view.
  const COLOUR_CHOICES = {
    communities: [["continent", "Continent of main country"], ["country", "Main country"]],
    focus: [["community", "Collaboration community"], ["reach", "Same or other country"], ["country", "Primary country"]],
    whole: [["community", "Collaboration community"], ["country", "Primary country"], ["bridging", "Bridging"]]
  };

  const bridges = () => (bridgeData ??= bridgeAll(nodes, adjacency));

  function syncColourOptions() {
    if (name !== "authors") return;
    ui.colour.replaceChildren(...COLOUR_CHOICES[mode].map(([value, label]) => el("option", {value}, label)));
    ui.colour.value = colourMode;
  }

  function nodeColour(node) {
    if (colourMode === "country") return colourOf(colours.colours, node.country);
    if (colourMode === "continent") return continentColour(node.country);
    if (colourMode === "bridging") return bridgeColour(bridges()[node.index].abroad, bridgeRef ??= bridgeScale(nodes, bridges()));
    if (colourMode === "reach") {
      const own = byId.get(focusId)?.country ?? null;
      if (!node.country || !own) return OTHER;
      return node.country === own ? SECONDARY[0] : SECONDARY[1];
    }
    // Focus colours the co-authors by their community, grouped among the authors shown.
    return colourOf(mode === "focus" && focusColours ? focusColours.colours : colours.colours, node.community);
  }

  // A community dot takes its continent (or main country) colour, faded toward the page when few of its
  // links leave the community.
  function communityColour(community) {
    const base = colourMode === "country" ? colourOf(colours.colours, community.country) : continentColour(community.country);
    return opennessFill(base, community.openness);
  }

  function applyColours() {
    if (colourMode === "country" || colourMode === "community") {
      colours = colourGroups(nodes.map((node) => (colourMode === "country" ? node.country : node.community)));
    }
    if (mode === "whole" || !modeSupported(name)) {
      for (const node of nodes) graph.setNodeAttribute(node.id, "color", nodeColour(node));
    }
    if (communityGraph && mode === "communities") {
      communityGraph.forEachNode((key, attributes) => {
        if (!attributes.anchor) communityGraph.setNodeAttribute(key, "color", communityColour(communityData.communities[attributes.rank]));
      });
    }
    if (focusGraph && mode === "focus") focusGraph.forEachNode((key) => focusGraph.setNodeAttribute(key, "color", nodeColour(byId.get(key))));
    renderLegend();
    renderer?.refresh();
  }

  function setColourMode(value) {
    const choices = name === "authors" ? COLOUR_CHOICES[mode] : [["community"], ["country"]];
    colourMode = choices.some(([key]) => key === value) ? value : choices[0][0];
    if (name === "authors") ui.colour.value = colourMode;
    applyColours();
  }

  function legendSwatches(title, rows) {
    const list = el("ul", {class: "gv-legend__list", "aria-label": `${title} colours`});
    for (const [colour, text] of rows) {
      const li = el("li", {class: "gv-legend__item"});
      const swatch = el("span", {class: "gv-swatch", "aria-hidden": "true"});
      swatch.style.background = colour;
      li.append(swatch, el("span", {}, text));
      list.append(li);
    }
    return [el("p", {class: "gv-legend__title"}, title), list];
  }

  function dotSizeKey(title, values, top, label) {
    const sizeKey = el("ul", {class: "gv-size-key", "aria-label": "Dot size key"});
    for (const value of values) {
      const size = nodeSize(value, top) + (mode === "communities" ? 3 : 0);
      const li = el("li", {class: "gv-size-key__item"});
      const dot = el("span", {class: "gv-size-key__dot", "aria-hidden": "true"});
      dot.style.width = `${size * 2}px`;
      dot.style.height = `${size * 2}px`;
      li.append(dot, el("span", {}, label(value)));
      sizeKey.append(li);
    }
    return [el("p", {class: "gv-legend__title"}, title), sizeKey];
  }

  function renderLegend() {
    if (name === "authors" && mode === "communities" && communityData) return renderCommunityLegend();
    if (name === "authors" && colourMode === "bridging") return renderBridgeLegend();
    if (name === "authors" && mode === "focus" && colourMode === "reach") renderReachLegend();
    else if (name === "authors" && mode === "focus" && colourMode === "community" && focusColours) renderFocusCommunityLegend();
    else renderStandardLegend();
    if (name === "authors" && mode === "focus" && focusId !== null) ui.legend.append(...focusShareBar());
  }

  const communityIndex = () => {
    ensureCommunityData();
    return (communityLookup ??= new Map(communityData.communities.map((c) => [c.id, c])));
  };

  // A community's short name ("Rochman · CA"); communities outside the top list are numbered.
  function communityName(id) {
    const entry = communityIndex().get(id);
    return entry ? communityShortLabel(entry) : `Community ${typeof id === "number" ? id + 1 : id}`;
  }

  function renderFocusCommunityLegend() {
    const top = maxWorks(nodes, name);
    const rows = focusColours.legend.map((row) => [row.colour, `${communityName(row.key)} (${formatCount(row.count)})`]);
    if (focusColours.otherCount > 0) rows.push([OTHER, `Other communities (${formatCount(focusColours.otherCount)})`]);
    ui.legend.replaceChildren(
      ...legendSwatches("Collaboration community of each author shown", rows),
      el("p", {class: "gv-legend__title"}, "Lines"),
      el("p", {class: "gv-muted"}, "Orange lines join authors in different countries; grey lines join authors in the same country."),
      ...dotSizeKey("Dot size: works", [1, Math.max(1, Math.round(top / 10)), top], top, formatWorks));
  }

  // A bar of the focus author's shared works by co-author community, with the same numbers as a list.
  function focusShareBar() {
    const node = byId.get(focusId);
    if (!node) return [];
    const share = authorCommunityShare(nodes, adjacency, node.index);
    const segments = shareSegments(share);
    if (!segments.length) return [];
    const pct = (value) => `${Math.round(value * 100)}%`;
    const colourFor = (community) => (community === null || !focusColours ? OTHER : colourOf(focusColours.colours, community));
    const bar = el("div", {class: "gv-sharebar", "aria-hidden": "true"});
    const rows = [];
    for (const segment of segments) {
      const part = el("span", {class: "gv-sharebar__part"});
      part.style.flexGrow = String(Math.max(segment.share, 0.005));
      part.style.background = colourFor(segment.community);
      bar.append(part);
      rows.push([colourFor(segment.community),
        `${segment.community === null ? "All other communities" : communityName(segment.community)} ${pct(segment.share)}`]);
    }
    const [title, list] = legendSwatches(`Co-authors of ${node.name} by community (share of shared works)`, rows);
    return [title, bar, list];
  }
  function renderCommunityLegend() {
    const cs = communityData.communities;
    let rows;
    let title;
    if (colourMode === "country") {
      title = "Main country";
      rows = colours.legend.slice(0, 8).map((row) => [row.colour, `Country ${row.key}`]);
    } else {
      title = "Continent of the community's main country";
      const present = CONTINENTS.filter((c) => cs.some((x) => continentOf(x.country) === c));
      rows = present.map((c) => [continentColour(cs.find((x) => continentOf(x.country) === c).country),
        `${c} (${cs.filter((x) => continentOf(x.country) === c).length})`]);
      if (cs.some((x) => !continentOf(x.country))) rows.push([OTHER, `Not recorded (${cs.filter((x) => !continentOf(x.country)).length})`]);
    }
    const openness = [[opennessFill(CHROME.axis, 0), "Closed: its shared works stay inside the community"],
      [opennessFill(CHROME.axis, 0.5), "In between"],
      [opennessFill(CHROME.axis, 1), "Open: many shared works are with other communities"]];
    const top = cs.reduce((max, c) => Math.max(max, c.size), 0);
    const sizes = [cs.at(-1)?.size ?? 1, Math.max(1, Math.round(top / 4)), top];
    ui.legend.replaceChildren(
      ...legendSwatches(title, rows),
      ...legendSwatches("Fill: how open the community is", openness),
      ...dotSizeKey("Dot size: authors in the community", sizes, top, authorsText));
  }

  function renderBridgeLegend() {
    const top = maxWorks(nodes, name);
    const ref = (bridgeRef ??= bridgeScale(nodes, bridges()));
    ui.legend.replaceChildren(
      ...legendSwatches("Bridging: shared works with authors in other countries", [
        [bridgeColour(0, ref), "Few or none (silo)"],
        [bridgeColour(ref * 0.4, ref), "Some"],
        [bridgeColour(ref, ref), `${formatCount(ref)} or more (the level of the top ${BRIDGES.list} bridge authors)`]]),
      ...dotSizeKey("Dot size: works", [1, Math.max(1, Math.round(top / 10)), top], top, formatWorks));
  }

  function renderReachLegend() {
    const own = byId.get(focusId);
    const top = maxWorks(nodes, name);
    const rows = [[SECONDARY[0], own?.country ? `Same country as ${own.name} (${own.country})` : "Same country"],
      [SECONDARY[1], "A different country"], [OTHER, "Country not recorded"]];
    ui.legend.replaceChildren(
      ...legendSwatches("Country compared with the focus author", rows),
      el("p", {class: "gv-legend__title"}, "Lines"),
      el("p", {class: "gv-muted"}, "Orange lines join authors in different countries; grey lines join authors in the same country."),
      ...dotSizeKey("Dot size: works", [1, Math.max(1, Math.round(top / 10)), top], top, formatWorks));
  }

  function renderStandardLegend() {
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
    if (mode === "communities") { renderCommunityDetails(); return; }
    const node = selectedId === null ? null : byId.get(selectedId);
    const heading = ui.detailsTitle;
    if (!node) {
      heading.textContent = "Selected";
      body.append(el("p", {}, "Select a dot on the graph, search for a name, or pick a row in the table."));
      if (name === "authors" && mode === "whole" && communityFilter === null) renderBridgeList(body);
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
    if (name === "authors") {
      const m = bridges()[node.index];
      detailRow(dl, "Reach", bridgeSentence(m));
      detailRow(dl, "Co-author communities", String(m.communities));
      detailRow(dl, "Shared works abroad", formatCount(m.abroad));
      detailRow(dl, "Spread over communities", `${m.participation.toFixed(2)} (0 = all co-authors in one community)`);
    }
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

  // The authors who dominate international collaboration (or, by the second sort, whose co-authors spread most
  // evenly over communities). Needs at least BRIDGES.minLinks co-authors. Each name opens that author in Focus.
  function renderBridgeList(body) {
    const ids = bridgeAuthors(nodes, bridges(), BRIDGES.list, bridgeSort);
    body.append(el("h3", {class: "gv-subhead"}, "Bridge authors"));
    const sorts = el("div", {class: "gv-bridge-sort", role: "group", "aria-label": "Rank bridge authors by"});
    for (const [value, label] of [["abroad", "Most shared works abroad"], ["spread", "Most evenly spread"]]) {
      const button = el("button", {class: "gv-button", type: "button", "data-gv": `bridge-sort-${value}`, "aria-pressed": String(bridgeSort === value)}, label);
      button.addEventListener("click", () => { bridgeSort = value; renderDetails(); }, {signal});
      sorts.append(button);
    }
    body.append(sorts);
    body.append(el("p", {class: "gv-muted"}, bridgeSort === "abroad"
      ? `Shared works with authors in other countries, for authors with at least ${BRIDGES.minLinks} co-authors in this graph. Select a name to open Focus view.`
      : `How evenly co-authors are spread over communities, for authors with at least ${BRIDGES.minLinks} co-authors in this graph. Select a name to open Focus view.`));
    const list = el("ol", {class: "gv-bridge-list"});
    for (const index of ids) {
      const node = nodes[index];
      const m = bridges()[index];
      const li = el("li");
      const button = el("button", {class: "gv-link", type: "button", "data-gv": "bridge-author"}, node.name);
      button.addEventListener("click", () => { returnFocus = button; openFocusOn(node.id); }, {signal});
      const countries = `${m.countries} ${m.countries === 1 ? "country" : "countries"}`;
      const text = bridgeSort === "abroad"
        ? ` ${formatCount(m.abroad)} shared works abroad \u00b7 ${countries}`
        : ` ${m.participation.toFixed(2)} spread \u00b7 ${formatCount(m.abroad)} shared works abroad \u00b7 ${countries}`;
      li.append(button, el("span", {class: "gv-muted"}, text));
      list.append(li);
    }
    if (!ids.length) body.append(el("p", {class: "gv-muted"}, "No author has that many co-authors in this graph."));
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
    syncStage();
    if (view) updatePrompt();
    ui.tableToggle.setAttribute("aria-expanded", String(show));
    ui.tableToggle.textContent = show ? "Show the graph" : "Show as table";
    if (show) renderTableRows();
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
    if (mode === "communities") { showAuthorOnMap(id); return; }
    if (mode === "focus") setFocus(id);
    select(id, {focus: true});
  }

  // Focus (ego) view, authors only (docs/EVIDENCE_MAP_IA.md section 10). The focus author, their
  // strongest co-authors and the links among them are drawn as a small graph of their own, laid out
  // in the browser from the already loaded edges. The whole graph is untouched underneath.
  function applyView(next) {
    stopRedraw({silent: true});
    view = next;
    renderer?.setGraph(view);
    // The focus graph is small, so sigma's label grid can be gentler than for the whole network.
    if (renderer) {
      const small = mode !== "whole";
      renderer.setSetting("labelDensity", mode === "communities" ? 0.3 : small ? 0.5 : 0.07);
      renderer.setSetting("labelGridCellSize", mode === "communities" ? 110 : small ? 85 : 70);
      renderer.setSetting("labelRenderedSizeThreshold", small ? 0 : 6);
    }
    syncLayoutButtons();
  }

  function buildFocusGraph(indices, prior = null, parentId = null) {
    const g = new Graph({type: "undirected", multi: false, allowSelfLoops: false});
    const top = maxWorks(nodes, name);
    focusColours = colourGroups(indices.map((i) => nodes[i].community));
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
      // Links between authors in different countries get their own colour and a heavier line.
      const cross = Boolean(nodes[a].country && nodes[b].country && nodes[a].country !== nodes[b].country);
      g.addEdge(nodes[a].id, nodes[b].id, {
        size: selectedEdgeSize(weight, heaviest) * (cross ? 1 : 0.7), color: cross ? SECONDARY[1] : CHROME.axis, weight, cross
      });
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
    stopRedraw({silent: true});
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
    if (renderer) renderLegend();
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
      renderLegend();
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

  // Community map (docs/EVIDENCE_MAP_IA.md section 10, item 2), authors only. One dot per community
  // (top 150 by authors), linked by the summed shared works between communities; each community keeps
  // its strongest three links. Laid out with forceAtlas2 in the browser from a deterministic spiral.
  function ensureCommunityData() {
    if (!communityData) communityData = communityAggregate(nodes, adjacency);
    return communityData;
  }

  function ensureCommunityGraph() {
    if (communityGraph) return communityGraph;
    ensureCommunityData();
    const {communities, links} = communityData;
    const g = new Graph({type: "undirected", multi: true, allowSelfLoops: false});  // multi: an author's link may run beside the community link between the same two dots
    const biggest = communities.reduce((max, c) => Math.max(max, c.size), 0);
    const aspect = (ui.stage.clientWidth || 1) / (ui.stage.clientHeight || 1);
    const {positions, anchors} = continentLayout(communities, aspect);
    communities.forEach((c, i) => {
      g.addNode(`c${c.id}`, {
        x: positions[i].x, y: positions[i].y, size: nodeSize(c.size, biggest) + 3,
        color: communityColour(c), name: c.label, label: c.label, rank: i
      });
    });
    // Continent names: tiny page-coloured dots whose labels are always drawn.
    for (const anchor of anchors) {
      g.addNode(`a:${anchor.name}`, {x: anchor.x, y: anchor.y, size: 0.5, color: CHROME.page, name: anchor.name.toUpperCase(),
        label: anchor.name.toUpperCase(), anchor: true});
    }
    const kept = new Set(topCommunityLinks(links, COMMUNITIES.linksPer));
    const heaviest = [...kept].reduce((max, link) => Math.max(max, link[2]), 0);
    for (const link of kept) {
      g.addEdge(`c${communities[link[0]].id}`, `c${communities[link[1]].id}`,
        {size: selectedEdgeSize(link[2], heaviest) * 0.7, color: CHROME.axis, weight: Math.log1p(link[2]), raw: link[2]});
    }
    communityGraph = g;
    return g;
  }

  const selectedCommunity = () => (mode === "communities" && selectedId !== null && communityGraph?.hasNode(selectedId)
    ? communityData.communities[communityGraph.getNodeAttribute(selectedId, "rank")]
    : null);

  function selectCommunity(key, {focus = false} = {}) {
    if (key !== null && !(communityGraph && communityGraph.hasNode(key) && !communityGraph.getNodeAttribute(key, "anchor"))) return false;
    const changed = key !== selectedId;
    if (communityAuthor && (key === null || key !== communityAuthor.key)) clearAuthorOverlay();
    selectedId = key;
    hoveredId = null;
    updateActiveNode(selectedId);
    renderDetails();
    renderCommunityList();
    if (changed) {
      const community = selectedCommunity();
      ui.announce.textContent = community ? `Selected community: ${community.label}.` : "Selection cleared.";
    }
    if (focus && key !== null) ui.detailsTitle.focus();
    scheduleHash();
    return true;
  }

  function fitCommunities() {
    if (!renderer || mode !== "communities" || !view?.order || ui.stage.hidden) return;
    renderer.refresh();
    const points = view.nodes().map((key) => renderer.getNodeDisplayData(key)).filter(Boolean);
    const fit = fitCameraToPoints(points, ui.stage.clientWidth, ui.stage.clientHeight, 0.12);
    if (fit) camera.setState({...fit, angle: 0});
  }

  function updateCommunityForcedLabels() {
    communityLabelFrame = 0;
    if (!renderer || mode !== "communities" || ui.stage.hidden || !communityGraph) return;
    const font = renderer.getSetting("labelFont");
    const fontSize = renderer.getSetting("labelSize");
    const fontWeight = renderer.getSetting("labelWeight");
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d");
    if (context) context.font = `${fontWeight} ${fontSize}px ${font}`;
    const items = [];
    communityGraph.forEachNode((id, attributes) => {
      if (!attributes.anchor && (attributes.rank ?? 99) >= 20) return;
      const point = renderer.graphToViewport({x: attributes.x, y: attributes.y});
      const display = renderer.getNodeDisplayData(id);
      if (!point || !display) return;
      const label = communityDrawLabel(attributes.name);
      const measured = context?.measureText(label);
      const width = measured?.width ?? [...label].length * fontSize * 0.62;
      const ascent = measured?.actualBoundingBoxAscent ?? fontSize * 0.8;
      const descent = measured?.actualBoundingBoxDescent ?? fontSize * 0.25;
      const height = ascent + descent + 1;
      items.push({
        id, rank: attributes.rank, anchor: Boolean(attributes.anchor),
        x: point.x + display.size + 3,
        y: point.y - ascent - 0.5,
        width, height
      });
    });
    const next = pickForcedLabels(items, {
      gap: 3,
      width: ui.stage.clientWidth,
      height: ui.stage.clientHeight
    });
    if (next.size === communityForcedLabels.size && [...next].every((id) => communityForcedLabels.has(id))) return;
    communityForcedLabels = next;
    renderer.refresh();
  }

  function scheduleCommunityLabels() {
    if (communityLabelFrame || disposed) return;
    communityLabelFrame = requestAnimationFrame(updateCommunityForcedLabels);
  }

  const membersOf = (id) => nodes.filter((node) => node.community === id);
  const communityHasMembers = (id) => Number.isInteger(id) && nodes.some((node) => node.community === id);

  function fitCommunityMembers() {
    if (!renderer || communityFilter === null || ui.stage.hidden) return;
    renderer.refresh();
    const points = membersOf(communityFilter).map((node) => renderer.getNodeDisplayData(node.id)).filter(Boolean);
    const fit = fitCameraToPoints(points, ui.stage.clientWidth, ui.stage.clientHeight, 0.1);
    if (fit) moveCamera({...fit, angle: 0});
  }

  // Labels for the whole network: the biggest authors overall, or the biggest inside the shown community.
  function setLabels(indices) {
    for (const node of nodes) graph.setNodeAttribute(node.id, "label", indices.has(node.index) ? node.name : undefined);
  }

  function clearCommunityFilter() {
    if (communityFilter === null) return;
    communityFilter = null;
    hiddenIds = new Set();
    setLabels(labelSet);
    renderer?.refresh();
    renderTableRows();
    if (root.dataset.state === "ready") setStatus(`${formatCount(nodes.length)} authors and ${formatCount(graph.size)} links.`);
  }

  // Shows one community alone in the whole network (the hiddenIds mechanism the works filter uses).
  function showCommunity(id, {fit = true} = {}) {
    if (!communityHasMembers(id)) return false;
    if (mode !== "whole") setMode("whole", {keepFilter: true});
    if (selectedId !== null) select(null);
    communityFilter = id;
    hiddenIds = communityHiddenIds(nodes, id);
    const members = membersOf(id);
    const labelled = [...members].sort((a, b) => (b.works - a.works) || (a.index - b.index))
      .slice(0, phone ? LABEL_COUNT.phone : LABEL_COUNT.desktop);
    setLabels(new Set(labelled.map((node) => node.index)));
    renderer?.refresh();
    if (fit) fitCommunityMembers();
    renderTableRows();
    updateFilterNote();
    renderDetails();
    const text = `Showing community ${id + 1}: ${formatCount(members.length)} authors.`;
    setStatus(text);
    ui.announce.textContent = text;
    scheduleHash();
    return true;
  }

  function updateFilterNote() {
    const show = mode === "whole" && communityFilter !== null;
    ui.filterNote.hidden = !show;
    ui.filterNote.replaceChildren();
    if (!show) return;
    const entry = communityData?.communities.find((c) => c.id === communityFilter);
    const label = entry ? entry.label : `Community ${communityFilter + 1}`;
    const button = el("button", {class: "gv-button", type: "button", "data-gv": "clear-filter"}, "Show the whole network");
    button.addEventListener("click", () => {
      clearCommunityFilter();
      updateFilterNote();
      camera.setState({...HOME_VIEW});
      renderDetails();
      scheduleHash();
    }, {signal});
    ui.filterNote.append(el("span", {}, `Showing only this community: ${label}. `), button);
  }

  function clearAuthorOverlay() {
    for (const key of overlayEdges) if (communityGraph?.hasEdge(key)) communityGraph.dropEdge(key);
    overlayEdges = [];
    communityAuthor = null;
  }

  // Authors only, Communities view: where one author sits. Their community is selected, a link runs from it
  // to every drawn community where they have co-authors (width: shared works), and the panel says how siloed
  // they are. The text is the source; the highlighted map repeats it.
  function showAuthorOnMap(id) {
    const node = byId.get(id);
    if (!node || mode !== "communities" || !communityGraph) return false;
    clearAuthorOverlay();
    ensureCommunityData();
    const share = authorCommunityShare(nodes, adjacency, node.index);
    const result = authorCommunityLinks(share, new Map(communityData.communities.map((c) => [c.id, c.rank])));
    const key = result.from === null ? null : `c${communityData.communities[result.from].id}`;
    selectCommunity(key);
    communityAuthor = {id, node, share, result, key};
    if (key !== null) {
      const heaviest = result.links.reduce((max, link) => Math.max(max, link.weight), 0);
      for (const link of result.links) {
        const edge = `ov:${key}:${link.community}`;
        communityGraph.addEdgeWithKey(edge, key, `c${link.community}`,
          {size: selectedEdgeSize(link.weight, heaviest), color: SECONDARY[1], weight: Math.log1p(link.weight), raw: link.weight, overlay: true});
        overlayEdges.push(edge);
      }
    }
    updateActiveNode(selectedId);
    renderDetails();
    const text = communityShareSentence(share, communityName);
    ui.announce.textContent = `${node.name}. ${text}`;
    if (key !== null && !ui.stage.hidden) fitKeys([key, ...result.links.map((link) => `c${link.community}`)], 0.2);
    scheduleHash();
    return true;
  }

  function renderAuthorOnMap(body) {
    const {node, share, result} = communityAuthor;
    const box = el("section", {class: "gv-author-map", "aria-label": `${node.name} on the community map`});
    box.append(el("h3", {class: "gv-subhead"}, `${node.name} among the communities`));
    box.append(el("p", {"data-gv": "author-sentence"}, communityShareSentence(share, communityName)));
    if (result.from === null && share.community !== null) {
      box.append(el("p", {class: "gv-muted"}, "Their own community is too small to be drawn on the map, so no community is highlighted."));
    }
    if (result.undrawn.communities) {
      box.append(el("p", {class: "gv-muted"}, `${formatCount(result.undrawn.communities)} smaller ${result.undrawn.communities === 1 ? "community" : "communities"} with ${formatCount(result.undrawn.weight)} shared works are not drawn.`));
    }
    const m = bridges()[node.index];
    const dl = el("dl", {class: "gv-facts"});
    detailRow(dl, "Reach", bridgeSentence(m));
    detailRow(dl, "Co-author communities", String(m.communities));
    detailRow(dl, "Shared works abroad", formatCount(m.abroad));
    detailRow(dl, "Spread over communities", `${m.participation.toFixed(2)} (0 = all co-authors in one community)`);
    box.append(dl);
    const actions = el("div", {class: "gv-focus-actions"});
    const open = el("button", {class: "gv-button", type: "button", "data-gv": "open-focus-author"}, `Open Focus for ${node.name}`);
    open.addEventListener("click", () => openFocusOn(node.id), {signal});
    const clear = el("button", {class: "gv-button", type: "button", "data-gv": "clear-author"}, "Clear author");
    clear.addEventListener("click", () => { returnFocus = ui.search; select(null); ui.search.focus({preventScroll: true}); }, {signal});
    actions.append(open, clear);
    box.append(actions);
    body.append(box);
  }

  // Authors only: leave the community map and open one author's Focus view.
  function openFocusOn(id) {
    if (!byId.has(id)) return;
    returnFocus = null;
    setMode("focus");
    select(id, {focus: true});
  }

  function syncStage() {
    const listOnly = phone && mode === "communities";
    ui.stage.hidden = tableShown || listOnly;
    ui.communityList.hidden = tableShown || !listOnly;
    if (!ui.stage.hidden && renderer) { renderer.resize(); renderer.refresh(); }
  }

  const authorsText = (n) => `${formatCount(n)} ${n === 1 ? "author" : "authors"}`;

  // The ranked list: the phone's whole Communities view (no canvas).
  function renderCommunityList() {
    if (!communityData) return;
    ui.communityList.replaceChildren();
    for (const c of communityData.communities) {
      const key = `c${c.id}`;
      const li = el("li");
      const button = el("button", {class: "gv-link", type: "button", "aria-pressed": String(key === selectedId)}, c.label);
      button.addEventListener("click", () => { returnFocus = button; selectCommunity(key, {focus: true}); }, {signal});
      li.append(button);
      ui.communityList.append(li);
    }
    const {rest} = communityData;
    if (rest.communities) {
      ui.communityList.append(el("li", {class: "gv-muted"}, `Smaller communities: ${formatCount(rest.communities)} communities, ${authorsText(rest.authors)}.`));
    }
  }

  function renderCommunityDetails() {
    const body = ui.detailsBody;
    const heading = ui.detailsTitle;
    const community = selectedCommunity();
    if (communityAuthor) renderAuthorOnMap(body);
    if (!community) {
      heading.textContent = communityAuthor ? communityAuthor.node.name : "Communities";
      body.append(el("p", {}, `Each dot is one collaboration community, sized by authors. A line joins communities whose authors share the most works. Select a community to see its authors.`));
      const {rest, communities} = communityData;
      if (rest.communities) {
        body.append(el("h3", {class: "gv-subhead"}, "Smaller communities"));
        body.append(el("p", {}, `${formatCount(rest.communities)} more communities with ${authorsText(rest.authors)} in total are not drawn. The largest drawn community has ${authorsText(communities[0]?.size ?? 0)}.`));
      }
      renderBridgeList(body);
      return;
    }
    heading.textContent = community.label;
    const dl = el("dl", {class: "gv-facts"});
    detailRow(dl, "Authors", formatCount(community.size));
    detailRow(dl, "Community", `Community ${Number(community.id) + 1}`);
    detailRow(dl, "Openness", `${Math.round(community.openness * 100)}% of its shared works are with authors outside it`);
    detailRow(dl, "Continent", continentOf(community.country) ?? "Not recorded");
    detailRow(dl, "Most connected author", community.hubName);
    detailRow(dl, "Top countries", community.countries.map((c) => `${c.code} (${formatCount(c.count)})`).join(", ") || "Not recorded");
    body.append(dl);

    const actions = el("div", {class: "gv-focus-actions"});
    const show = el("button", {class: "gv-button", type: "button", "data-gv": "show-community"}, "Show this community");
    show.addEventListener("click", () => showCommunity(community.id), {signal});
    actions.append(show);
    body.append(actions);

    body.append(el("h3", {class: "gv-subhead"}, `Top ${COMMUNITIES.authors} authors (open Focus view)`));
    const list = el("ul", {class: "gv-neighbours"});
    for (const index of community.members.slice(0, COMMUNITIES.authors)) {
      const node = nodes[index];
      const li = el("li");
      const button = el("button", {class: "gv-link", type: "button", "data-gv": "open-focus"}, node.name);
      button.addEventListener("click", () => openFocusOn(node.id), {signal});
      li.append(button, el("span", {class: "gv-muted"}, ` ${formatWorks(node.works)}${node.country ? `, ${node.country}` : ""}`));
      list.append(li);
    }
    body.append(list);

    const partners = communityPartners(communityData.links, community.rank);
    if (partners.length) {
      body.append(el("h3", {class: "gv-subhead"}, "Top partner communities (shared works)"));
      const others = el("ul", {class: "gv-neighbours"});
      for (const {rank, weight} of partners) {
        const key = `c${communityData.communities[rank].id}`;
        const li = el("li");
        const button = el("button", {class: "gv-link", type: "button"}, communityData.communities[rank].label);
        button.addEventListener("click", () => { returnFocus = button; selectCommunity(key, {focus: true}); }, {signal});
        button.addEventListener("pointerenter", () => highlightHover(key), {signal});
        button.addEventListener("pointerleave", () => highlightHover(null), {signal});
        li.append(button, el("span", {class: "gv-muted"}, ` ${formatCount(weight)} shared`));
        others.append(li);
      }
      body.append(others);
    }
  }

  function setMode(next, {keepFilter = false} = {}) {
    if (!modeSupported(name) || next === mode || !view) return;
    if (mode === "communities") select(null);
    mode = next;
    if (mode !== "whole" || !keepFilter) clearCommunityFilter();
    if (mode !== "whole") selectedId = null;
    ui.modeFocus.setAttribute("aria-pressed", String(mode === "focus"));
    ui.modeCommunities.setAttribute("aria-pressed", String(mode === "communities"));
    ui.modeWhole.setAttribute("aria-pressed", String(mode === "whole"));
    syncStage();
    colourMode = COLOUR_CHOICES[mode][0][0];
    syncColourOptions();
    if (mode === "communities") {
      hoveredId = null;
      applyView(ensureCommunityGraph());
      renderCommunityList();
      fitCommunities();
      ui.announce.textContent = `Community map: ${communityData.communities.length} communities shown.`;
    } else if (mode === "focus") {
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
    applyColours();
    updatePrompt();
    updateFocusNote();
    updateFilterNote();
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

  // ---- Layout tools: re-draw on the current view, restore, drag with the neighbours following, full screen ----
  const REDRAW = Object.freeze({iterations: 300, cap: 3000, settle: 24, stiffness: 0.3, followers: 400});

  // Fits the camera to the named nodes of the current view.
  function fitKeys(keys, padding = 0.15) {
    if (!renderer || !camera || !keys.length) return;
    renderer.refresh();
    const points = keys.map((key) => (view.hasNode(key) ? renderer.getNodeDisplayData(key) : null)).filter(Boolean);
    const fit = fitCameraToPoints(points, ui.stage.clientWidth, ui.stage.clientHeight, padding);
    if (fit) moveCamera({...fit, angle: camera.getState().angle});
  }

  // The positions a view had before the first re-draw or drag (the precomputed layout), kept per sigma graph.
  function baseOf(g) {
    let base = baseLayouts.get(g);
    if (!base) {
      base = new Map();
      g.forEachNode((key, attributes) => base.set(key, {x: attributes.x, y: attributes.y}));
      baseLayouts.set(g, base);
    }
    return base;
  }

  function syncLayoutButtons() {
    const ready = Boolean(renderer && view && view.order > 1) && !ui.stage.hidden;
    ui.redraw.disabled = !ready;
    ui.restore.disabled = !(ready && view && baseLayouts.has(view));
    const running = layoutRun !== null;
    ui.redraw.setAttribute("aria-pressed", String(running));
    ui.redraw.textContent = running ? "Stop re-drawing" : "Re-draw on this view";
  }

  function stopRedraw({silent = false} = {}) {
    const run = layoutRun;
    if (!run) return;
    run.silent = silent;
    run.controller?.stop();
    if (layoutRun === run) { layoutRun = null; syncLayoutButtons(); }
  }

  // Lays out a copy of the nodes now in view (or all of them when under three are in view), in short bursts,
  // then fits the camera. The copy is rescaled into the box those nodes already filled, so the rest of the
  // graph is not overlapped. Reduced motion: every pass runs at once.
  function startRedraw() {
    if (!renderer || !view || view.order < 2 || ui.stage.hidden) return;
    stopRedraw({silent: true});
    const points = [];
    view.forEachNode((key, attributes) => {
      if (attributes.anchor || hiddenIds.has(key)) return;
      const at = renderer.graphToViewport({x: attributes.x, y: attributes.y});
      points.push({key, x: at.x, y: at.y, size: attributes.size});
    });
    const subset = layoutSubset(points, ui.stage.clientWidth, ui.stage.clientHeight, {cap: REDRAW.cap});
    if (subset.keys.length < 2) { ui.announce.textContent = "Too few nodes in view to re-draw."; return; }
    const target = view;
    baseOf(target);
    const box = pointsBox(subset.keys.map((key) => target.getNodeAttributes(key)));
    const sub = subgraphOf(target, subset.keys);
    const settings = layoutSettings(sub, {small: target !== graph});
    const burst = sub.order > 1500 ? 4 : sub.order > 400 ? 2 : 3;
    const iterations = motionOff ? Math.max(60, Math.min(REDRAW.iterations, Math.round(400000 / sub.order))) : (sub.order > 1500 ? 160 : REDRAW.iterations);
    const run = {controller: null, silent: false};
    let frames = 0;
    layoutRun = run;
    const note = subset.capped
      ? `the ${formatCount(subset.keys.length)} largest of ${formatCount(subset.total)} ${subset.inViewport ? "in view" : "shown"}`
      : `${formatCount(subset.keys.length)} ${subset.inViewport ? "in view" : "shown"}`;
    ui.announce.textContent = `Re-drawing ${note}.`;
    syncLayoutButtons();
    run.controller = runLayout(sub, {
      iterations, burst, animate: !motionOff, settings,
      onFrame: (g) => {
        if (view !== target || disposed || !renderer) return;
        const keys = g.nodes();
        const mapped = fitPointsToBox(keys.map((key) => g.getNodeAttributes(key)), box);
        keys.forEach((key, i) => target.mergeNodeAttributes(key, {x: mapped[i].x, y: mapped[i].y}));
        // A full redraw of a big graph is the costly part, so large sets draw every third frame.
        frames += 1;
        if (sub.order <= 1500 || frames % 3 === 0) renderer.refresh();
      },
      onDone: (stopped) => {
        if (layoutRun === run) layoutRun = null;
        syncLayoutButtons();
        if (run.silent || disposed || view !== target) return;
        fitKeys(subset.keys);
        ui.announce.textContent = `${stopped ? "Stopped. " : ""}Re-drawn: ${note}. Restore layout returns the original positions.`;
        scheduleHash();
      }
    });
  }

  function restoreLayout() {
    if (!view) return;
    stopRedraw({silent: true});
    const base = baseLayouts.get(view);
    if (!base) return;
    view.forEachNode((key) => {
      const at = base.get(key);
      if (at) view.mergeNodeAttributes(key, {x: at.x, y: at.y});
    });
    baseLayouts.delete(view);
    renderer?.refresh();
    if (mode === "focus") fitFocus();
    else if (mode === "communities") fitCommunities();
    else if (communityFilter !== null) fitCommunityMembers();
    else if (selectedId !== null) fitSelection(selectedId);
    else moveCamera({...HOME_VIEW}, 300);
    syncLayoutButtons();
    ui.announce.textContent = "Original layout restored.";
  }

  // Drag a dot: it follows the pointer and its neighbours follow on a rope (they stay put while within
  // their starting distance, then trail behind and settle for a few frames after release).
  function beginDrag(id) {
    dragMoved = false;
    if (!renderer || !view?.hasNode(id) || mode === "communities" || hiddenIds.has(id) || view.getNodeAttribute(id, "anchor")) return;
    stopRedraw({silent: true});
    baseOf(view);
    const here = view.getNodeAttributes(id);
    const links = view.edges(id)
      .map((edge) => ({key: view.opposite(id, edge), weight: Number(view.getEdgeAttribute(edge, "weight")) || 0}))
      .filter((link) => !hiddenIds.has(link.key))
      .sort((a, b) => b.weight - a.weight)
      .slice(0, REDRAW.followers)
      .map((link) => {
        const at = view.getNodeAttributes(link.key);
        return {key: link.key, rest: Math.hypot(at.x - here.x, at.y - here.y)};
      });
    const points = new Map([[id, {x: here.x, y: here.y}]]);
    for (const link of links) points.set(link.key, {x: view.getNodeAttribute(link.key, "x"), y: view.getNodeAttribute(link.key, "y")});
    cancelAnimationFrame(drag?.frame ?? 0);
    drag = {id, links, points, moved: false, released: false, frame: 0, settle: 0};
  }

  function pullFollowers(stiffness) {
    if (!drag) return 0;
    const largest = ropeStep(drag.points, drag.id, drag.links, stiffness);
    if (largest > 0) {
      for (const {key} of drag.links) {
        const at = drag.points.get(key);
        if (view.hasNode(key)) view.mergeNodeAttributes(key, {x: at.x, y: at.y});
      }
    }
    renderer?.refresh();
    return largest;
  }

  function moveDrag(event) {
    const d = drag;
    if (!d || d.released || !view.hasNode(d.id)) return;
    const at = renderer.viewportToGraph(event);
    d.moved = true;
    dragMoved = true;
    view.mergeNodeAttributes(d.id, {x: at.x, y: at.y});
    d.points.set(d.id, {x: at.x, y: at.y});
    if (motionOff) pullFollowers(1);
    else if (!d.frame) d.frame = requestAnimationFrame(() => dragTick(d));
    event.preventSigmaDefault();
    event.original.preventDefault();
    event.original.stopPropagation();
  }

  // One animation frame of the rope; runs while the dot is held and for a few frames after release.
  function dragTick(d) {
    d.frame = 0;
    if (drag !== d || disposed || !renderer) return;
    const largest = pullFollowers(REDRAW.stiffness);
    if (!d.released) { if (largest > 1e-5) d.frame = requestAnimationFrame(() => dragTick(d)); return; }
    d.settle += 1;
    if (largest > 1e-5 && d.settle < REDRAW.settle) d.frame = requestAnimationFrame(() => dragTick(d));
    else { drag = null; syncLayoutButtons(); }
  }

  function endDrag() {
    const d = drag;
    if (!d || d.released) return;
    d.released = true;
    if (!d.moved) { cancelAnimationFrame(d.frame); drag = null; return; }
    syncLayoutButtons();
    scheduleHash();
    if (motionOff) { drag = null; return; }
    if (!d.frame) d.frame = requestAnimationFrame(() => dragTick(d));
  }

  async function toggleFullscreen() {
    try {
      if (document.fullscreenElement === root) await document.exitFullscreen();
      else await root.requestFullscreen();
    } catch {
      setStatus("Full screen is not available in this browser.");
    }
  }

  function onFullscreenChange() {
    const on = document.fullscreenElement === root;
    ui.fullscreen.textContent = on ? "Exit full screen" : "Full screen";
    ui.fullscreen.setAttribute("aria-pressed", String(on));
    ui.announce.textContent = on ? "Full screen. Press Escape to leave." : "Left full screen.";
    // Sigma measures its container when it draws, so redraw once the layout has settled.
    requestAnimationFrame(() => {
      if (disposed || !renderer) return;
      renderer.resize();
      renderer.refresh();
      if (mode === "focus") fitFocus();
      else if (mode === "communities") fitCommunities();
    });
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
      setColourMode(ui.colour.value);
      renderTableRows();
    }, {signal});
    ui.zoomIn.addEventListener("click", () => zoomBy(1.5), {signal});
    ui.zoomOut.addEventListener("click", () => zoomBy(1 / 1.5), {signal});
    ui.reset.addEventListener("click", resetView, {signal});
    ui.redraw.addEventListener("click", () => { if (layoutRun) stopRedraw(); else startRedraw(); }, {signal});
    ui.restore.addEventListener("click", restoreLayout, {signal});
    if (!root.requestFullscreen) ui.fullscreen.hidden = true;
    ui.fullscreen.addEventListener("click", toggleFullscreen, {signal});
    document.addEventListener("fullscreenchange", onFullscreenChange, {signal});
    ui.tableToggle.addEventListener("click", () => setTable(!tableShown), {signal});
    ui.modeFocus?.addEventListener("click", () => setMode("focus"), {signal});
    ui.modeCommunities?.addEventListener("click", () => setMode("communities"), {signal});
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
      if (mode !== "communities" && node !== selectedId) select(node, {fit: node !== null && next.zoom === undefined && next.x === undefined && next.y === undefined});
      if (modeSupported(name) && view) {
        if (next.mode && next.mode !== mode) setMode(next.mode, {keepFilter: next.community !== undefined});
        if (mode === "communities") {
          const key = next.community === undefined ? null : `c${next.community}`;
          if (key !== selectedId && (key === null || view.hasNode(key))) select(key);
        }
        if (mode === "whole" && next.community !== (communityFilter ?? undefined)) {
          if (next.community !== undefined && communityHasMembers(next.community)) showCommunity(next.community);
          else if (next.community === undefined) { clearCommunityFilter(); updateFilterNote(); }
        }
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
      allowInvalidContainer: true,  // the phone community list hides the stage
      labelDensity: 0.07,
      labelGridCellSize: 70,
      labelRenderedSizeThreshold: 6,
      zIndex: true,  // sigma ignores node and edge zIndex without this: greyed dots would cover highlighted ones
      minCameraRatio: 0.02,
      maxCameraRatio: 5,
      defaultNodeColor: CHROME.axis,
      defaultEdgeColor: CHROME.grid,
      nodeReducer,
      edgeReducer
    });
    camera = renderer.getCamera();
    communityResizeObserver = new ResizeObserver(scheduleCommunityLabels);
    communityResizeObserver.observe(ui.stage);
    ui.stage.querySelectorAll("canvas").forEach((canvas) => canvas.setAttribute("aria-hidden", "true"));
    renderer.on("clickNode", ({node}) => {
      if (dragMoved) { dragMoved = false; return; }  // the click that ends a drag is not a selection
      select(node);
    });
    renderer.on("downNode", ({node}) => beginDrag(node));
    const captor = renderer.getMouseCaptor();
    captor.on("mousemovebody", moveDrag);
    captor.on("mouseup", endDrag);
    renderer.on("enterNode", ({node}) => highlightHover(node));
    renderer.on("leaveNode", () => highlightHover(null));
    renderer.on("clickStage", () => select(null));
    camera.on("updated", () => {
      scheduleHash();
      if (mode === "communities") scheduleCommunityLabels();
    });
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
      const seed = ownsHash ? (at.focus ?? at.node) : undefined;
      mode = ownsHash && at.mode ? at.mode : defaultMode(name, nodes.length, phone, seed !== undefined && byId.has(seed));
      colourMode = COLOUR_CHOICES[mode][0][0];
      syncColourOptions();
      if (mode === "focus" && seed !== undefined && byId.has(seed)) {
        setFocus(seed);
        if (ownsHash) for (const id of at.expanded ?? []) expandFocus(id);
      }
      ui.modeFocus.setAttribute("aria-pressed", String(mode === "focus"));
      ui.modeCommunities.setAttribute("aria-pressed", String(mode === "communities"));
      ui.modeWhole.setAttribute("aria-pressed", String(mode === "whole"));
      renderStarts();
    }
    view = mode === "focus" ? (focusGraph ?? new Graph()) : mode === "communities" ? ensureCommunityGraph() : graph;
    try {
      createRenderer();
    } catch {
      showFallback("The graphic could not start in this browser, so the table lists the same nodes.");
      return;
    }
    updatePrompt();
    updateFocusNote();
    renderSummary(manifest);
    if (mode === "focus") fitFocus();
    if (mode === "communities") {
      applyView(view);
      renderCommunityList();
      fitCommunities();
      const key = ownsHash && at.community !== undefined ? `c${at.community}` : null;
      if (key !== null && view.hasNode(key)) selectCommunity(key);
      syncStage();
    }
    if (ownsHash && mode === "whole" && at.community !== undefined && communityHasMembers(at.community)) {
      showCommunity(at.community, {fit: at.zoom === undefined && at.x === undefined});
    }
    if (ownsHash && mode === "whole" && (at.zoom !== undefined || at.x !== undefined || at.y !== undefined)) {
      camera.setState({x: at.x ?? HOME_VIEW.x, y: at.y ?? HOME_VIEW.y, ratio: at.zoom ?? HOME_VIEW.ratio, angle: 0});
    }
    if (ownsHash && at.node !== undefined && graph.hasNode(at.node) && !hiddenIds.has(at.node) &&
        (mode === "whole" || view.hasNode(at.node))) {
      select(at.node, {fit: at.zoom === undefined && at.x === undefined && at.y === undefined});
    }
    applyColours();
    if (modeSupported(name)) renderDetails();
    renderSortHeaders();
    ui.stage.setAttribute("aria-label", `${GRAPH_TITLES[name]} network graph: ${formatCount(nodes.length)} nodes and ${formatCount(graph.size)} links. The same nodes are listed in the table; use the Show as table button.`);
    root.dataset.state = "ready";
    syncLayoutButtons();
    root.dataset.readyMs = String(Math.round(performance.now()));
    if (name === "works") {
      const summary = worksSummary();
      setStatus(summary);
      ui.showSummary.textContent = summary;
      return;
    }
    const noun = {authors: "authors", works: "works", institutions: "institutions"}[name];
    if (mode === "focus") ui.announce.textContent = focusId === null ? "Focus view. Search for an author to begin." : `Focus view: ${view.order} authors shown.`;
    if (communityFilter === null) setStatus(`${formatCount(nodes.length)} ${noun} and ${formatCount(graph.size)} links.`);
  }

  // World-scope summary above the authors graph: how much collaboration stays inside a country or a community.
  function renderSummary(manifest) {
    if (name !== "authors" || !ui.summary) return;
    const lines = summaryLines(networkSummary(nodes, adjacency, manifest?.author_graph?.modularity ?? null));
    ui.summary.replaceChildren(
      el("h2", {class: "gv-summary__title"}, "Silos and bridges in this snapshot"),
      el("ul", {class: "gv-summary__list"}),
      el("p", {class: "gv-muted"}, "These measure the strongest co-authorship links in this snapshot. They do not rate any author or country."));
    for (const line of lines) ui.summary.querySelector("ul").append(el("li", {}, line));
    ui.summary.hidden = false;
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
