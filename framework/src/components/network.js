// Collaboration network page. sigma.js (WebGL) draws a graphology graph; ForceAtlas2 re-runs the
// layout on request. Every filter change rebuilds the graph from the model and keeps each expert
// where it was. Without WebGL, or when sigma fails to start, the table view opens instead.
// Pure logic lives in network_model.js.
import Graph from "npm:graphology@0.26.0";
import Sigma from "npm:sigma@3.0.3";
import forceAtlas2 from "npm:graphology-layout-forceatlas2@0.10.1";
import "./shared/topics.js";
import {escapeHtml, formatCount, loadJson, pageUrl, regionFileUrl, regionSlug} from "./atlas.js";
import {icon, injectIconSprite} from "./shared/icons.js";
import {CHROME} from "./shared/palette.js";
import {ATLAS_REGIONS} from "./region_registry.js";
import {
  clusterAnchors,
  clusterName,
  colourGroups,
  communityLabelMap,
  communityLabelText,
  emptyNetworkState,
  foldSearchText,
  formatNetworkHash,
  graphAttributes,
  groupCounts,
  legendGroups,
  matchExperts,
  matchingNodeIds,
  NAME_SEARCH_MIN,
  normalizeNetworkState,
  OTHER_COLOUR,
  parseNetworkHash,
  sectorLabel,
  sectorOptions,
  shownEdgeWeights,
  sortByCollaborators,
  tagOptions,
  topCoauthors,
  yearBounds
} from "./network_model.js";
import {fitCameraToPoints, selectedEdgeSize, selectionNodeStyle, strongestNeighbourIds} from "./graph_viewer_model.js";

const GRAPH_BUTTONS = ["zoomIn", "zoomOut", "resetView", "fullscreen", "layout", "restore"];
const GRAPH_BUTTON_ICONS = {
  zoomIn: "search",
  zoomOut: "search",
  resetView: "arrow",
  fullscreen: "external",
  layout: "tools",
  restore: "download"
};
const GRAPH_BUTTON_MARKS = {zoomIn: "+", zoomOut: "−"};

function labelFor(tag) {
  const api = window.AtlasTopics;
  return api ? api.label(tag) : String(tag);
}

function topicColour(tag) {
  const api = window.AtlasTopics;
  return api ? api.color(tag) : null;
}

function expertUrl(id) {
  return pageUrl(`expert.html#author=${encodeURIComponent(id)}`);
}

// Profile link for the side panel: the Framework experts page with the author in the hash. A
// reference region's network opens that region's author profile (expert.html, GP-3) instead.
function profileUrl(id, scope = regionSlug()) {
  if (scope !== "california") return expertUrl(id);
  return new URL(`authors#author=${encodeURIComponent(id)}`, document.baseURI).href;
}

function textEl(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function fillSelect(select, pairs) {
  for (const [value, text] of pairs) select.append(new Option(text, value));
}

function webglAvailable() {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") || canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

function sharedWorksText(weight) {
  return weight === 1 ? "1 shared work" : `${formatCount(weight)} shared works`;
}

function prepareGraphButtons(buttons) {
  injectIconSprite();
  for (const key of GRAPH_BUTTONS) {
    const button = buttons[key];
    const tooltip = textEl("span", button.dataset.tooltip, "net-btn__tooltip");
    tooltip.setAttribute("aria-hidden", "true");
    const children = [icon(GRAPH_BUTTON_ICONS[key])];
    if (GRAPH_BUTTON_MARKS[key]) {
      const mark = textEl("span", GRAPH_BUTTON_MARKS[key], "net-btn__mark");
      mark.setAttribute("aria-hidden", "true");
      children.push(mark);
    }
    button.replaceChildren(...children, tooltip);
  }
}

export async function mountNetwork(scope = regionSlug()) {
  const chart = document.getElementById("network-chart");
  if (!chart) return;
  const stage = document.getElementById("network-stage");
  const message = document.getElementById("network-message");
  const panel = document.getElementById("network-panel");
  const legend = document.getElementById("network-legend");
  const rowsBody = document.getElementById("network-rows");
  const caption = document.getElementById("network-table-caption");
  const tableDetails = document.getElementById("network-table");
  const status = document.getElementById("network-status");
  const search = document.getElementById("net-search");
  const searchWrap = document.getElementById("net-search-wrap");
  const searchList = document.getElementById("net-search-list");
  const searchPopup = document.getElementById("net-search-popup");
  const searchEmpty = document.getElementById("net-search-empty");
  const searchStatus = document.getElementById("net-search-status");
  const colourSelect = document.getElementById("net-colour");
  const sizeSelect = document.getElementById("net-size");
  const buttons = {
    zoomIn: document.getElementById("net-zoom-in"),
    zoomOut: document.getElementById("net-zoom-out"),
    resetView: document.getElementById("net-reset-view"),
    fullscreen: document.getElementById("net-fullscreen"),
    layout: document.getElementById("net-layout"),
    restore: document.getElementById("net-restore")
  };
  const controls = {
    topic: document.getElementById("net-topic"),
    sector: document.getElementById("net-sector"),
    institution: document.getElementById("net-institution"),
    yearFrom: document.getElementById("net-year-from"),
    yearTo: document.getElementById("net-year-to"),
    minWorks: document.getElementById("net-min"),
    minOut: document.getElementById("net-min-out"),
    currentOnly: document.getElementById("net-current"),
    form: document.getElementById("network-filters"),
    reset: document.getElementById("network-reset")
  };
  const required = [
    stage, message, panel, legend, rowsBody, caption, tableDetails, status, search, searchWrap,
    searchList, searchPopup, searchEmpty, searchStatus,
    colourSelect, sizeSelect, ...Object.values(buttons), ...Object.values(controls)
  ];
  if (required.some((item) => !item)) return;

  prepareGraphButtons(buttons);
  searchWrap.prepend(icon("search"));

  let data;
  try {
    const row = ATLAS_REGIONS.find((item) => item.slug === scope);
    const aggregate = row?.kind === "world" || row?.kind === "continent";
    data = await loadJson(aggregate ? "views/network.json" : "network.json", {
      url: (path) => regionFileUrl(scope, path)
    });
  } catch (error) {
    message.textContent = "The collaboration network could not be loaded. Try again later.";
    status.textContent = "Network unavailable.";
    return;
  }
  const nodes = (Array.isArray(data?.nodes) ? data.nodes : []).filter((node) => node && typeof node.id === "string");
  const nodeIds = new Set(nodes.map((node) => node.id));
  const edges = (Array.isArray(data?.edges) ? data.edges : []).filter(
    (edge) => nodeIds.has(edge.source) && nodeIds.has(edge.target) && edge.source !== edge.target
  );
  if (!nodes.length) {
    message.textContent = "The network export has no authors.";
    status.textContent = "No network data.";
    return;
  }

  // Algorithmic cluster names (VD-20): "Cluster 1 · UC Davis · Ecotoxicology" in the legend and table.
  const labelMap = communityLabelMap(data?.community_labels);

  // Filter options come from the data; a hash value that no option matches is dropped.
  const topics = tagOptions(nodes);
  const sectors = sectorOptions(nodes);
  fillSelect(controls.topic, topics.map((tag) => [tag, labelFor(tag)]));
  fillSelect(controls.sector, sectors.map((sector) => [sector, sectorLabel(sector)]));
  if (!topics.length) {
    controls.topic.disabled = true;
    controls.topic.title = "This export has no topic tags.";
  }
  const bounds = yearBounds(edges);
  if (bounds.min !== null) {
    controls.yearFrom.placeholder = String(bounds.min);
    controls.yearTo.placeholder = String(bounds.max);
  }

  // Search: one entry per name (first expert wins when two share a name). Matches are computed as the
  // user types (matchExperts), so no list of every name is ever drawn.
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const idByName = new Map();
  for (const node of [...nodes].sort((a, b) => String(a.name).localeCompare(String(b.name)))) {
    if (!idByName.has(node.name)) idByName.set(node.name, node.id);
  }

  function fromHash() {
    const parsed = parseNetworkHash(window.location.hash);
    if (!topics.includes(parsed.topic)) parsed.topic = "";
    if (!sectors.includes(parsed.sector)) parsed.sector = "";
    return normalizeNetworkState(parsed);
  }

  function writeControls(value) {
    controls.topic.value = value.topic;
    controls.sector.value = value.sector;
    controls.institution.value = value.institution;
    controls.yearFrom.value = value.yearFrom ?? "";
    controls.yearTo.value = value.yearTo ?? "";
    controls.minWorks.value = String(value.minWorks);
    controls.minOut.textContent = String(value.minWorks);
    controls.currentOnly.checked = value.currentOnly;
  }

  // Year fields are read raw so typing a year is not cleared mid-entry; normalizing happens in the model.
  function readControls() {
    return normalizeNetworkState({
      topic: controls.topic.value,
      sector: controls.sector.value,
      institution: controls.institution.value,
      yearFrom: controls.yearFrom.value,
      yearTo: controls.yearTo.value,
      minWorks: controls.minWorks.value,
      currentOnly: controls.currentOnly.checked
    });
  }

  // Graph state. The graphology graph is always kept in memory; sigma draws it when WebGL works.
  let state = emptyNetworkState();
  let colourMode = "cluster";
  let sizeMode = "works";
  let colours = colourGroups(nodes, colourMode, topicColour);
  const hiddenGroups = new Set();
  const positions = new Map(); // id -> {x, y} for experts moved by drag or by the layout
  const graph = new Graph({type: "undirected"});
  let renderer = null;
  let model = {matching: new Set(), weights: [], visible: new Set()};
  let selectedId = null;
  let hoveredId = null;
  let activeId = null;
  let activeSet = null;
  let activeMaxWeight = 0;
  let labelledIds = new Set();
  let dragId = null;
  let layoutRunning = false;
  let layoutFrame = 0;
  let layoutSettings = null;

  // Cluster names drawn over the canvas in cluster colour mode (VD-20). Decorative only: the legend
  // and table carry the same text, so the layer is hidden from assistive technology and ignores the
  // pointer. It sits inside the stage, so it never changes the layout around the chart.
  const labelLayer = document.createElement("div");
  labelLayer.className = "net-cluster-labels";
  labelLayer.setAttribute("aria-hidden", "true");
  labelLayer.hidden = true;
  stage.append(labelLayer);
  const labelEls = new Map(); // cluster key -> label element

  // Places each of the largest labelled clusters at the centre of its visible experts, skipping any
  // name that would overlap a name already placed. Runs after every sigma render (afterRender).
  function updateClusterLabels() {
    if (!renderer || colourMode !== "cluster" || activeId !== null) {
      labelLayer.hidden = true;
      return;
    }
    labelLayer.hidden = false;
    const width = stage.clientWidth;
    const height = stage.clientHeight;
    const placed = [];
    const shown = new Set();
    for (const {key, ids} of clusterAnchors(nodes, model.visible, labelMap)) {
      let sumX = 0;
      let sumY = 0;
      let count = 0;
      for (const id of ids) {
        if (!graph.hasNode(id)) continue;
        sumX += graph.getNodeAttribute(id, "x");
        sumY += graph.getNodeAttribute(id, "y");
        count += 1;
      }
      if (!count) continue;
      let el = labelEls.get(key);
      if (!el) {
        // The canvas shows the name only; the legend and table carry the "Cluster n" prefix too.
        el = document.createElement("span");
        el.className = "net-cluster-label";
        el.textContent = communityLabelText(labelMap.get(key), labelFor);
        labelLayer.append(el);
        labelEls.set(key, el);
      }
      // Text takes the cluster's colour; a cluster beyond the palette takes the grey "other" colour.
      el.style.color = colours.get(key) ?? OTHER_COLOUR;
      const point = renderer.graphToViewport({x: sumX / count, y: sumY / count});
      el.hidden = false;
      const w = el.offsetWidth;
      const h = el.offsetHeight;
      // Keep the name inside the stage (clamped at the edges) and skip it when the centre is off-stage.
      const left = Math.min(Math.max(point.x - w / 2, 4), Math.max(4, width - w - 4));
      const top = Math.min(Math.max(point.y - h / 2, 4), Math.max(4, height - h - 4));
      const inside = point.x >= 0 && point.y >= 0 && point.x <= width && point.y <= height;
      const clear = placed.every(
        (box) => left >= box.right + 4 || box.left >= left + w + 4 || top >= box.bottom + 4 || box.top >= top + h + 4
      );
      if (inside && clear) {
        el.style.transform = `translate(${left.toFixed(1)}px, ${top.toFixed(1)}px)`;
        placed.push({left, top, right: left + w, bottom: top + h});
        shown.add(key);
      } else {
        el.hidden = true;
      }
    }
    for (const [key, el] of labelEls) {
      if (!shown.has(key)) el.hidden = true;
    }
  }

  // Keep the current drawn positions so a rebuild does not move anyone.
  function savePositions() {
    graph.forEachNode((key, attrs) => positions.set(key, {x: attrs.x, y: attrs.y}));
  }

  // Hover wins over selection: the active expert and its neighbours stay bright, the rest dim.
  function refreshHighlight() {
    const candidate = hoveredId ?? selectedId;
    activeId = candidate !== null && graph.hasNode(candidate) ? candidate : null;
    activeSet = activeId === null ? null : new Set([activeId, ...graph.neighbors(activeId)]);
    activeMaxWeight = activeId === null
      ? 0
      : graph.edges(activeId).reduce(
          (max, edge) => Math.max(max, Number(graph.getEdgeAttribute(edge, "weight")) || 0),
          0
        );
    labelledIds = activeId === null
      ? new Set()
      : strongestNeighbourIds(graph.edges(activeId).map((edge) => ({
          id: graph.opposite(activeId, edge),
          weight: graph.getEdgeAttribute(edge, "weight")
        })));
    if (renderer) renderer.refresh();
  }

  const nodeReducer = (key, data) => {
    if (activeId === null) return data;
    if (key === activeId) return selectionNodeStyle(data, "selected");
    if (activeSet.has(key)) return selectionNodeStyle(data, "neighbour", {forceLabel: labelledIds.has(key)});
    return selectionNodeStyle(data, "distant");
  };

  const edgeReducer = (key, data) => {
    const res = {...data};
    if (activeId !== null) {
      const [a, b] = graph.extremities(key);
      if (a !== activeId && b !== activeId) return {...res, hidden: true};
      res.color = CHROME.text;
      res.size = selectedEdgeSize(data.weight, activeMaxWeight);
    }
    return res;
  };

  // Cluster numbers in the table follow the legend: largest cluster is Cluster 1.
  const clusterRank = new Map([...groupCounts(nodes, "cluster").keys()].map((key, i) => [key, i + 1]));

  function renderTable(visible) {
    const rows = sortByCollaborators(nodes, visible);
    rowsBody.innerHTML = rows
      .map((node) => {
        const degree = Number(node.degree) || 0;
        const works = Number(node.plastic_works) || 0;
        const key = String(node.community);
        const rank = clusterRank.get(key);
        const clusterCell = rank ? clusterName(rank, labelMap.get(key), labelFor) : "Other clusters";
        return (
          `<tr><th scope="row"><a href="${escapeHtml(expertUrl(node.id))}">${escapeHtml(node.name)}</a></th>` +
          `<td>${escapeHtml(clusterCell)}</td><td>${degree}</td><td>${works}</td></tr>`
        );
      })
      .join("");
    caption.textContent = `${formatCount(rows.length)} authors shown, most collaborators first.`;
  }

  function addFact(list, term, detail) {
    list.append(textEl("dt", term), textEl("dd", detail));
  }

  // Side panel for the selected expert. Co-author buttons select that co-author.
  function renderPanel() {
    panel.replaceChildren();
    const node = selectedId === null ? null : byId.get(selectedId);
    if (!node) {
      panel.append(textEl("p", "Select a dot on the chart, or search for a name, to see that author's collaborations here.", "net-panel-note"));
      return;
    }
    // The close button clears the selection, which folds the panel away in full screen (VD-28).
    const head = document.createElement("div");
    head.className = "net-panel-head";
    head.append(textEl("h2", node.name));
    const close = textEl("button", "Close", "atlas-btn atlas-btn--secondary net-panel-close");
    close.type = "button";
    close.setAttribute("aria-label", `Close details for ${node.name}`);
    close.addEventListener("click", () => select(null));
    head.append(close);
    panel.append(head);
    if (!model.visible.has(node.id)) {
      panel.append(textEl("p", "This author is hidden by the current filters or legend. Reset the filters to see them on the chart.", "net-panel-note"));
    }
    const facts = document.createElement("dl");
    facts.className = "net-facts";
    addFact(facts, "Affiliation", (node.primary_affiliations || [])[0] || "Affiliation not listed");
    addFact(facts, "Institutions", (node.institutions || []).join("; ") || "Not listed");
    addFact(facts, "Plastic works", formatCount(Number(node.plastic_works) || 0));
    addFact(facts, "Collaborators", formatCount(Number(node.degree) || 0));
    addFact(facts, "Topics", (node.topics || []).map(labelFor).join(", ") || "None listed");
    panel.append(facts);

    const coauthors = topCoauthors(edges, model.weights, node.id, 8);
    panel.append(textEl("h3", "Top co-authors"));
    if (!coauthors.length) {
      panel.append(textEl("p", "No co-authors with shown links.", "net-panel-note"));
    } else {
      const list = document.createElement("ul");
      list.className = "net-coauthors";
      for (const {id, weight} of coauthors) {
        const other = byId.get(id);
        const item = document.createElement("li");
        const button = textEl("button", `${other ? other.name : id} (${sharedWorksText(weight)})`, "net-link-button");
        button.type = "button";
        button.addEventListener("click", () => select(id));
        button.addEventListener("pointerenter", () => {
          hoveredId = id;
          refreshHighlight();
        });
        button.addEventListener("pointerleave", () => {
          hoveredId = null;
          refreshHighlight();
        });
        button.addEventListener("focus", () => {
          hoveredId = id;
          refreshHighlight();
        });
        button.addEventListener("blur", () => {
          hoveredId = null;
          refreshHighlight();
        });
        item.append(button);
        list.append(item);
      }
      panel.append(list);
    }
    const link = textEl("a", "Open author profile", "net-profile-link");
    link.href = profileUrl(node.id, scope);
    panel.append(link);
  }

  function panTo(id) {
    if (!renderer || !graph.hasNode(id)) return;
    const points = [id, ...graph.neighbors(id)]
      .map((key) => renderer.getNodeDisplayData(key))
      .filter(Boolean);
    const fit = fitCameraToPoints(points, stage.clientWidth, stage.clientHeight);
    if (!fit) return;
    const camera = renderer.getCamera();
    const target = {...fit, angle: camera.getState().angle};
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) camera.setState(target);
    else camera.animate(target, {duration: 350});
  }

  function select(id) {
    selectedId = id !== null && byId.has(id) ? id : null;
    hoveredId = null;
    setPanelOpen(selectedId !== null);
    refreshHighlight();
    renderPanel();
    if (selectedId !== null) panTo(selectedId);
  }

  // VD-28: the chart carries net-chart--selected while an expert is chosen. In full screen the CSS
  // gives the panel no room until then, so the canvas takes the space. Opening or folding the panel
  // changes the canvas height or width, so the canvas is redrawn at its new size.
  function setPanelOpen(open) {
    if (chart.classList.contains("net-chart--selected") === open) return;
    chart.classList.toggle("net-chart--selected", open);
    redrawCanvas();
  }

  // Sigma measures its container when it draws, so the redraw waits a frame for the layout to settle.
  function redrawCanvas() {
    window.requestAnimationFrame(() => {
      if (!renderer) return;
      renderer.resize();
      renderer.refresh();
    });
  }

  // Name search (VD-28): a combobox. Nothing shows until NAME_SEARCH_MIN characters are typed, then
  // up to eight matching names. Choosing one does what the search always did: centre the expert and
  // open its panel.
  const nameSearch = {rows: [], active: -1};

  function closeNameSearch() {
    nameSearch.rows = [];
    nameSearch.active = -1;
    searchList.replaceChildren();
    searchPopup.hidden = true;
    searchStatus.textContent = "";
    search.setAttribute("aria-expanded", "false");
    search.removeAttribute("aria-activedescendant");
  }

  function setActiveMatch(index) {
    nameSearch.active = index;
    [...searchList.children].forEach((option, i) => option.setAttribute("aria-selected", String(i === index)));
    if (index < 0) {
      search.removeAttribute("aria-activedescendant");
      return;
    }
    const option = searchList.children[index];
    search.setAttribute("aria-activedescendant", option.id);
    option.scrollIntoView({block: "nearest"});
  }

  function updateNameSearch() {
    if (foldSearchText(search.value).length < NAME_SEARCH_MIN) {
      closeNameSearch();
      return;
    }
    const rows = matchExperts(nodes, search.value);
    nameSearch.rows = rows;
    nameSearch.active = -1;
    searchList.replaceChildren(
      ...rows.map((row, i) => {
        const option = textEl("li", row.name, "net-search-option");
        option.id = `net-search-option-${i}`;
        option.setAttribute("role", "option");
        option.setAttribute("aria-selected", "false");
        option.addEventListener("click", () => pickExpert(row.id));
        return option;
      })
    );
    searchList.hidden = rows.length === 0;
    searchEmpty.hidden = rows.length > 0;
    searchPopup.hidden = false;
    search.setAttribute("aria-expanded", String(rows.length > 0));
    search.removeAttribute("aria-activedescendant");
    searchStatus.textContent = rows.length
      ? `${rows.length} matching ${rows.length === 1 ? "author" : "authors"}. Use the arrow keys to choose one.`
      : "No matching authors.";
  }

  // The expert the search last chose. Leaving the box after a choice must not choose it again, or
  // pressing Close (which blurs the box first) would re-select the expert before the click lands.
  let pickedId = null;

  function pickExpert(id) {
    const node = byId.get(id);
    if (!node) return;
    pickedId = id;
    search.value = node.name;
    closeNameSearch();
    select(id);
  }

  search.addEventListener("input", () => {
    pickedId = null;
    updateNameSearch();
  });
  // Leaving the box closes the list. Presses on an option are cancelled so focus stays here.
  search.addEventListener("blur", closeNameSearch);
  searchList.addEventListener("mousedown", (event) => event.preventDefault());
  search.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (searchPopup.hidden) updateNameSearch();
      const total = nameSearch.rows.length;
      if (!total) return;
      const step = event.key === "ArrowDown" ? 1 : -1;
      if (nameSearch.active < 0) setActiveMatch(step > 0 ? 0 : total - 1);
      else setActiveMatch((nameSearch.active + step + total) % total);
    } else if (event.key === "Enter") {
      if (!searchPopup.hidden && nameSearch.active >= 0) {
        event.preventDefault();
        pickExpert(nameSearch.rows[nameSearch.active].id);
      }
    } else if (event.key === "Escape" && !searchPopup.hidden) {
      event.preventDefault();
      closeNameSearch();
    }
  });

  // Legend: one toggle per group, aria-pressed shows whether the group is drawn.
  function renderLegend() {
    const groups = legendGroups(nodes, colourMode, colours, labelFor, (key, rank) =>
      clusterName(rank, labelMap.get(key), labelFor)
    );
    legend.replaceChildren(
      ...groups.map((group) => {
        const item = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "net-legend-item atlas-pill";
        button.setAttribute("aria-pressed", String(!hiddenGroups.has(group.key)));
        const swatch = textEl("span", "", "net-swatch");
        swatch.style.background = group.colour;
        button.append(swatch, textEl("span", `${group.label} (${formatCount(group.count)} authors)`));
        button.addEventListener("click", () => {
          if (hiddenGroups.has(group.key)) hiddenGroups.delete(group.key);
          else hiddenGroups.add(group.key);
          renderLegend();
          render();
        });
        item.append(button);
        return item;
      })
    );
  }

  // Rebuilds the graph from the model, then refreshes status, table and panel.
  function render() {
    savePositions();
    const attrs = graphAttributes(nodes, edges, state, colourMode, sizeMode, {colours, hiddenGroups, positions});
    graph.clear();
    for (const row of attrs.nodes) {
      const {key, ...rest} = row;
      graph.addNode(key, rest);
    }
    for (const row of attrs.edges) {
      graph.addEdgeWithKey(row.key, row.source, row.target, {size: row.size, color: row.color, weight: row.weight});
    }
    const matching = matchingNodeIds(nodes, state);
    model = {
      matching,
      weights: shownEdgeWeights(edges, matching, state),
      visible: new Set(attrs.nodes.map((row) => row.key))
    };
    const experts = attrs.nodes.length;
    const links = attrs.edges.length;
    status.textContent =
      experts === 0
        ? "No authors match these filters. Use Reset filters to see the whole network."
        : `${formatCount(experts)} authors, ${formatCount(links)} links shown`;
    renderTable(model.visible);
    refreshHighlight();
    if (selectedId !== null) renderPanel();
    updateClusterLabels();
  }

  // Controls are not rewritten here, so a half-typed year is never cleared mid-entry.
  function commit(next) {
    state = next;
    const networkHash = formatNetworkHash(state);
    const graph = new URLSearchParams(window.location.hash.slice(1)).get("graph");
    const hash = graph === "countries"
      ? `${networkHash}${networkHash ? "&" : "#"}graph=countries`
      : networkHash;
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}${hash}`);
    render();
  }

  // ForceAtlas2 in short synchronous bursts per animation frame, until stopped.
  function stepLayout() {
    if (!layoutRunning) return;
    if (!stage.isConnected) {
      stopLayout();
      return;
    }
    forceAtlas2.assign(graph, {iterations: 3, settings: layoutSettings});
    if (renderer) renderer.refresh();
    layoutFrame = window.requestAnimationFrame(stepLayout);
  }

  function setLayoutButton() {
    buttons.layout.setAttribute("aria-pressed", String(layoutRunning));
    const label = layoutRunning ? "Stop layout" : "Re-run layout";
    buttons.layout.setAttribute("aria-label", label);
    buttons.layout.dataset.tooltip = label;
    buttons.layout.querySelector(".net-btn__tooltip").textContent = label;
  }

  // VD-28: the button keeps its icon and tooltip; only the accessible name and tooltip text change.
  // (Replacing its text content used to push the long label out of the 2.5 rem square.)
  function setFullscreenButton(on) {
    const label = on ? "Exit full screen" : "Full screen";
    buttons.fullscreen.setAttribute("aria-label", label);
    buttons.fullscreen.dataset.tooltip = label;
    buttons.fullscreen.querySelector(".net-btn__tooltip").textContent = label;
  }

  function stopLayout() {
    if (!layoutRunning) return;
    layoutRunning = false;
    window.cancelAnimationFrame(layoutFrame);
    savePositions();
    setLayoutButton();
  }

  function showFallback(text) {
    renderer = null;
    labelLayer.hidden = true;
    message.hidden = false;
    message.textContent = text;
    tableDetails.open = true;
    for (const key of GRAPH_BUTTONS) buttons[key].disabled = true;
  }

  function bindRenderer() {
    renderer.on("afterRender", updateClusterLabels);
    renderer.on("enterNode", (event) => {
      hoveredId = event.node;
      refreshHighlight();
    });
    renderer.on("leaveNode", () => {
      hoveredId = null;
      refreshHighlight();
    });
    renderer.on("clickNode", (event) => select(event.node));
    renderer.on("clickStage", () => select(null));
    // Drag a dot to move it; the camera stays put while a dot is held.
    renderer.on("downNode", (event) => {
      dragId = event.node;
    });
    const captor = renderer.getMouseCaptor();
    captor.on("mousemovebody", (event) => {
      if (dragId === null || !graph.hasNode(dragId)) return;
      const point = renderer.viewportToGraph(event);
      graph.setNodeAttribute(dragId, "x", point.x);
      graph.setNodeAttribute(dragId, "y", point.y);
      event.preventSigmaDefault();
      event.original.preventDefault();
      event.original.stopPropagation();
    });
    captor.on("mouseup", () => {
      if (dragId === null) return;
      dragId = null;
      savePositions();
    });
  }

  function createRenderer() {
    if (!webglAvailable()) throw new Error("WebGL is unavailable");
    renderer = new Sigma(graph, stage, {
      renderEdgeLabels: false,
      labelDensity: 0.07,
      labelGridCellSize: 70,
      labelRenderedSizeThreshold: 8,
      zIndex: true,  // sigma draws nodes and edges by zIndex only with this set
      minCameraRatio: 0.02,
      maxCameraRatio: 5,
      nodeReducer,
      edgeReducer
    });
    bindRenderer();
  }

  // Controls.
  controls.form.addEventListener("input", () => commit(readControls()));
  controls.form.addEventListener("change", () => commit(readControls()));
  controls.reset.addEventListener("click", () => {
    writeControls(emptyNetworkState());
    commit(emptyNetworkState());
  });
  window.addEventListener("hashchange", () => {
    state = fromHash();
    writeControls(state);
    render();
  });

  colourSelect.addEventListener("change", () => {
    colourMode = colourSelect.value;
    colours = colourGroups(nodes, colourMode, topicColour);
    hiddenGroups.clear();
    renderLegend();
    render();
  });
  sizeSelect.addEventListener("change", () => {
    sizeMode = sizeSelect.value;
    render();
  });

  // A name typed exactly (then Enter or leaving the box) still chooses that expert.
  search.addEventListener("change", () => {
    const id = idByName.get(search.value.trim());
    if (id === undefined || id === pickedId) return;
    pickExpert(id);
  });

  buttons.zoomIn.addEventListener("click", () => renderer?.getCamera().animatedZoom({duration: 250}));
  buttons.zoomOut.addEventListener("click", () => renderer?.getCamera().animatedUnzoom({duration: 250}));
  buttons.resetView.addEventListener("click", () => renderer?.getCamera().animatedReset({duration: 250}));

  if (!chart.requestFullscreen) buttons.fullscreen.hidden = true;
  buttons.fullscreen.addEventListener("click", async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await chart.requestFullscreen();
    } catch {
      status.textContent = "Full screen is not available in this browser.";
    }
  });
  document.addEventListener("fullscreenchange", () => {
    const on = document.fullscreenElement === chart;
    setFullscreenButton(on);
    redrawCanvas();
  });

  buttons.layout.addEventListener("click", () => {
    if (layoutRunning) {
      stopLayout();
      return;
    }
    if (graph.order < 2) return;
    layoutSettings = forceAtlas2.inferSettings(graph);
    layoutRunning = true;
    setLayoutButton();
    layoutFrame = window.requestAnimationFrame(stepLayout);
  });
  buttons.restore.addEventListener("click", () => {
    stopLayout();
    positions.clear();
    render();
    renderer?.getCamera().animatedReset({duration: 400});
  });

  // First paint: the model and table first, then the sigma view if WebGL and sigma start.
  state = fromHash();
  writeControls(state);
  renderLegend();
  render();
  try {
    createRenderer();
    message.hidden = true;
    updateClusterLabels();
  } catch (error) {
    showFallback(
      "The network graphic could not start in this browser, so the table below lists the same authors."
    );
  }
}
