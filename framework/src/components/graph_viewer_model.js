// Pure helpers for the global graph viewer (BQ-V.3, components/graph_viewer.js). No DOM, no npm
// imports, so tests/framework_graph_viewer_runtime.mjs can load this file under Node.
// Data: site/data/global/graphs/ (docs/NETWORK_BUILD.md §16 and §16b). Node rows follow the JSON
// `nodes.fields`; edge rows are [source, target, weight] with node indices.
import {CHROME, OTHER, SECONDARY, SECONDARY_ALL_PAIRS} from "./shared/palette.js";

export const GRAPHS = Object.freeze(["institutions", "authors", "works"]);
export const PHONE_MAX_WIDTH = 860;
export const NODE_SIZE = Object.freeze({min: 2.5, max: 16});
export const LABEL_COUNT = Object.freeze({desktop: 40, phone: 20});
export const SEARCH_LIMIT = 8;
export const TABLE_LIMIT = 200;
export const ZOOM_TO_NODE = 0.25;

export const SELECTION_STYLE = Object.freeze({
  distantOpacity: 0.06,
  distantSize: 0.35,
  cameraPadding: 0.15,
  edgeMinSize: 1.5,
  edgeMaxSize: 5,
  labelledNeighbours: 12
});

// The strongest neighbours get forced labels; the rest label only where sigma's grid has room, so a
// dense neighbourhood (California's core authors) does not pile names on top of each other.
export function strongestNeighbourIds(weighted, limit = SELECTION_STYLE.labelledNeighbours) {
  return new Set((weighted || [])
    .filter((entry) => entry && entry.id !== undefined)
    .sort((a, b) => (Number(b.weight) || 0) - (Number(a.weight) || 0) || String(a.id).localeCompare(String(b.id)))
    .slice(0, Math.max(0, limit))
    .map((entry) => entry.id));
}

function colourChannels(value) {
  const match = /^#([\da-f]{6})$/i.exec(String(value ?? ""));
  if (!match) return [67, 100, 135];
  const hex = match[1];
  return [0, 2, 4].map((offset) => Number.parseInt(hex.slice(offset, offset + 2), 16));
}

export function mixColour(foreground, background = CHROME.page, foregroundShare = SELECTION_STYLE.distantOpacity) {
  const share = Math.max(0, Math.min(1, Number(foregroundShare) || 0));
  const front = colourChannels(foreground);
  const back = colourChannels(background);
  return `#${front.map((value, i) => Math.round(back[i] + (value - back[i]) * share)
    .toString(16).padStart(2, "0")).join("")}`;
}

export function selectionNodeStyle(data, role, {forceLabel = true} = {}) {
  const label = data.label ?? data.name ?? null;
  if (role === "selected") return {...data, label, highlighted: true, forceLabel: true, zIndex: 2};
  if (role === "neighbour") return {...data, label, forceLabel: Boolean(forceLabel), zIndex: forceLabel ? 1.5 : 1};
  if (role === "distant") {
    return {
      ...data,
      color: mixColour(data.color),
      size: (Number(data.size) || 0) * SELECTION_STYLE.distantSize,
      label: null,
      forceLabel: false,
      zIndex: 0
    };
  }
  return data;
}

// Shorten only the text painted on the community map. Side lists and details keep the full name.
// Whole " · " parts are dropped from the end first ("Thompson · GB · 662 authors" -> "Thompson · GB"),
// so a count is never cut mid-word; a single long part ends with an ellipsis.
export function communityDrawLabel(value, limit = 22) {
  const label = String(value ?? "");
  const cap = Math.max(1, Math.floor(Number(limit) || 22));
  const parts = label.split(" · ");
  while (parts.length > 1 && [...parts.join(" · ")].length > cap) parts.pop();
  const kept = parts.join(" · ");
  const chars = [...kept];
  return chars.length <= cap ? kept : `${chars.slice(0, cap - 1).join("")}…`;
}

// Greedily keep screen-space label boxes in rank order. Anchors are considered first and never
// discarded for overlap; stage bounds still apply so an anchor cannot be clipped at the edge.
export function pickForcedLabels(items, {gap = 0, width = Infinity, height = Infinity} = {}) {
  const padding = Math.max(0, Number(gap) || 0);
  const candidates = [...(items ?? [])].filter((item) => item && item.id !== undefined &&
    [item.x, item.y, item.width, item.height].every((value) => Number.isFinite(Number(value))) &&
    item.width >= 0 && item.height >= 0);
  const bounded = candidates.filter((item) => item.x >= 0 && item.y >= 0 &&
    item.x + item.width <= width && item.y + item.height <= height);
  bounded.sort((a, b) => Number(Boolean(b.anchor)) - Number(Boolean(a.anchor)) ||
    (Number(a.rank ?? Infinity) - Number(b.rank ?? Infinity)) || String(a.id).localeCompare(String(b.id)));
  const kept = [];
  const ids = new Set();
  for (const item of bounded) {
    const overlaps = kept.some((other) => item.x - padding < other.x + other.width + padding &&
      item.x + item.width + padding > other.x - padding &&
      item.y - padding < other.y + other.height + padding &&
      item.y + item.height + padding > other.y - padding);
    if (!item.anchor && overlaps) continue;
    kept.push(item);
    ids.add(item.id);
  }
  return ids;
}

export function selectedEdgeSize(weight, maxWeight) {
  const max = Math.max(0, Number(maxWeight) || 0);
  const value = Math.max(0, Number(weight) || 0);
  const share = max > 0 ? Math.sqrt(Math.min(1, value / max)) : 0;
  return SELECTION_STYLE.edgeMinSize + (SELECTION_STYLE.edgeMaxSize - SELECTION_STYLE.edgeMinSize) * share;
}

// Sigma camera coordinates are graph units. Convert the padded graph bounds to its shorter
// viewport dimension, which keeps the entire neighbourhood visible on landscape and phone stages.
export function fitCameraToPoints(points, width, height, padding = SELECTION_STYLE.cameraPadding) {
  const valid = (points || []).filter((point) => Number.isFinite(point?.x) && Number.isFinite(point?.y));
  const w = Math.max(1, Number(width) || 1);
  const h = Math.max(1, Number(height) || 1);
  if (!valid.length) return null;
  const bounds = valid.reduce((box, point) => ({
    minX: Math.min(box.minX, point.x), maxX: Math.max(box.maxX, point.x),
    minY: Math.min(box.minY, point.y), maxY: Math.max(box.maxY, point.y)
  }), {minX: Infinity, maxX: -Infinity, minY: Infinity, maxY: -Infinity});
  const x = (bounds.minX + bounds.maxX) / 2;
  const y = (bounds.minY + bounds.maxY) / 2;
  const usable = Math.max(0.1, 1 - 2 * Math.max(0, Math.min(0.45, Number(padding) || 0)));
  const unit = Math.min(w, h);
  let spanX = bounds.maxX - bounds.minX;
  let spanY = bounds.maxY - bounds.minY;
  if (spanX === 0 && spanY === 0) spanX = spanY = 0.05;
  const ratio = Math.max(0.02, spanX * unit / (w * usable), spanY * unit / (h * usable));
  return {x, y, ratio};
}

export function graphName(value, fallback = "institutions") {
  return GRAPHS.includes(value) ? value : fallback;
}

// phone: "auto" (or undefined) uses the viewport width; true/false (or the strings) force the choice.
export function usePhone(option, width) {
  if (option === true || option === "true") return true;
  if (option === false || option === "false") return false;
  return Number(width) <= PHONE_MAX_WIDTH;
}

// Manifest key for a graph: "institutions" or "institutions_phone" (graphs_manifest.json `graphs`).
export function graphFileKey(name, phone) {
  return phone ? `${graphName(name)}_phone` : graphName(name);
}

// The works graph has its own manifest (works_manifest.json); the other two share graphs_manifest.json.
export function manifestPathFor(name) {
  return graphName(name) === "works" ? "graphs/works_manifest.json" : "graphs/graphs_manifest.json";
}

// The plain-language note for the graph's caption. Each manifest keeps its note in a different place.
export function manifestNoteFor(name, manifest) {
  const graph = graphName(name);
  if (graph === "works") return noteText(manifest?.what_this_is);
  if (graph === "authors") return noteText(manifest?.author_graph?.what_this_is_and_is_not);
  return noteText(manifest?.what_this_is_and_is_not);
}


// Layout: float32 little-endian x, y pairs in node order (node i at bytes 8i to 8i+7).
export function decodeLayout(buffer, count) {
  const n = Number(count);
  if (!Number.isInteger(n) || n < 0) throw new Error("layout needs a node count");
  if (!buffer || buffer.byteLength < n * 8) throw new Error("layout file is shorter than its node count");
  const view = new DataView(buffer);
  const out = new Float32Array(n * 2);
  for (let i = 0; i < n; i += 1) {
    out[2 * i] = view.getFloat32(8 * i, true);
    out[2 * i + 1] = view.getFloat32(8 * i + 4, true);
  }
  return out;
}

const FIELD_MAP = {display_name: "name", title: "name", country_code: "country"};

// Rows -> node objects. Fields may be missing for one graph (type, ror); they become null.
export function nodesFromRows(json) {
  const fields = json?.nodes?.fields;
  const rows = json?.nodes?.rows;
  if (!Array.isArray(fields) || !Array.isArray(rows)) throw new Error("graph file has no nodes.fields or nodes.rows");
  const seen = new Set();
  return rows.map((row, index) => {
    if (!Array.isArray(row) || row.length !== fields.length) throw new Error(`node row ${index} does not match fields`);
    const node = {index, id: null, name: "", country: null, type: null, ror: null, works: 0, community: null};
    fields.forEach((field, i) => {
      const key = FIELD_MAP[field] ?? field;
      node[key] = row[i];
    });
    node.id = String(node.id);
    node.name = node.name ? String(node.name) : node.id;
    node.works = Number(node.works) || 0;
    node.country = node.country ?? null;
    node.type = node.type ?? null;
    node.ror = node.ror ?? null;
    node.community = node.community ?? null;
    if (seen.has(node.id)) throw new Error(`duplicate node id ${node.id}`);
    seen.add(node.id);
    return node;
  });
}

export function edgesFromRows(json, count) {
  const rows = json?.edges?.rows;
  if (!Array.isArray(rows)) throw new Error("graph file has no edges.rows");
  return rows.map((row, index) => {
    const [source, target, weight] = row;
    if (!Number.isInteger(source) || !Number.isInteger(target) || source < 0 || target < 0 ||
        source >= count || target >= count || source === target) {
      throw new Error(`edge row ${index} points outside the node list`);
    }
    return {source, target, weight: Number(weight) || 1};
  });
}

function compareKeys(a, b) {
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b));
}

// Colour for the top groups by node count (ties: key order); every other group, and an unknown
// value, takes the shared grey. Returns the Map used by colourOf, the legend rows and the other count.
export function colourGroups(keys, palette = SECONDARY_ALL_PAIRS) {
  const counts = new Map();
  for (const key of keys) {
    if (key === null || key === undefined || key === "") continue;
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  const ranked = [...counts].sort((a, b) => (b[1] - a[1]) || compareKeys(a[0], b[0]));
  const colours = new Map();
  const legend = ranked.slice(0, palette.length).map(([key, count], i) => {
    colours.set(key, palette[i]);
    return {key, colour: palette[i], count};
  });
  const otherCount = ranked.slice(palette.length).reduce((sum, [, count]) => sum + count, 0);
  return {colours, legend, otherCount, otherColour: OTHER};
}

export function colourOf(colours, key) {
  return (key !== null && key !== undefined && colours.get(key)) || OTHER;
}

// Node area scales with works (square root), so a node with twice the works is not twice as wide.
export function nodeSize(works, maxWorks) {
  const {min, max} = NODE_SIZE;
  if (!(maxWorks > 0) || !(works > 0)) return min;
  return min + (max - min) * Math.sqrt(Math.min(1, works / maxWorks));
}

// The value that sets a dot's size and its label rank. Works nodes have no works count (their
// `works` is 0), so the works graph sizes by links (degree) instead. Other graphs use works.
export function sizeValue(node, name) {
  return graphName(name, "") === "works" ? (node.links ?? 0) : node.works;
}

export function maxWorks(nodes, name) {
  return nodes.reduce((best, node) => Math.max(best, sizeValue(node, name)), 0);
}

// Labels only for the top-N nodes by dot size (ties: the canonical index order). Returns a Set of indices.
export function labelIndices(nodes, count, name) {
  const size = (node) => sizeValue(node, name);
  const order = nodes.map((node) => node.index).sort((a, b) => (size(nodes[b]) - size(nodes[a])) || (a - b));
  return new Set(order.slice(0, Math.max(0, count)));
}

export function buildAdjacency(edges, count) {
  const adjacency = Array.from({length: count}, () => []);
  for (const {source, target, weight} of edges) {
    adjacency[source].push({index: target, weight});
    adjacency[target].push({index: source, weight});
  }
  return adjacency;
}

// The strongest neighbours by shared works (ties: lower node index).
export function topNeighbours(adjacency, index, limit = 10) {
  return [...(adjacency[index] ?? [])]
    .sort((a, b) => (b.weight - a.weight) || (a.index - b.index))
    .slice(0, limit);
}

export function foldText(value) {
  return String(value ?? "").normalize("NFD").replace(/\p{M}+/gu, "").toLowerCase().trim();
}

// Type-ahead: names that start with the query come first, then names that contain it; more works first.
export function matchNodes(nodes, query, limit = Infinity) {
  const q = foldText(query);
  if (!q) return [];
  const starts = [];
  const inside = [];
  for (const node of nodes) {
    const name = foldText(node.name);
    if (name.startsWith(q)) starts.push(node);
    else if (name.includes(q)) inside.push(node);
  }
  const byWorks = (a, b) => (b.works - a.works) || (a.index - b.index);
  return [...starts.sort(byWorks), ...inside.sort(byWorks)].slice(0, limit);
}

// Table sort. Works and links sort numerically; name and country sort as text. Ties keep the canonical order.
export function sortNodes(nodes, key = "works", direction = "desc") {
  const sign = direction === "asc" ? 1 : -1;
  return [...nodes].sort((a, b) => {
    let diff;
    if (key === "name") diff = foldText(a.name).localeCompare(foldText(b.name));
    else if (key === "country") diff = String(a.country ?? "").localeCompare(String(b.country ?? ""));
    else if (key === "community") diff = (Number(a.community) || 0) - (Number(b.community) || 0);
    else if (key === "links") diff = (a.links ?? 0) - (b.links ?? 0);
    else if (key === "year") diff = (Number(a.year) || 0) - (Number(b.year) || 0);
    else if (key === "cited") diff = (Number(a.cited_by_count) || 0) - (Number(b.cited_by_count) || 0);
    else diff = a.works - b.works;
    return (sign * diff) || (a.index - b.index);
  });
}

// URL state: #g=<graph>&n=<nodeId>&z=<camera ratio>&x=<camera x>&y=<camera y>. Smaller z is closer.
// A host page can prefix the keys (hashPrefix, e.g. "gv." gives #gv.g=...) so other keys in the same
// hash (explore's scope= and view=) coexist with the viewer's.
const NODE_ID = /^[A-Za-z0-9]{1,24}$/;
export const MODES = Object.freeze(["focus", "communities", "whole"]);
const HASH_PREFIX = /^[A-Za-z0-9_.-]{0,16}$/;
export const GRAPH_HASH_KEYS = Object.freeze(["g", "n", "z", "x", "y", "m", "f", "fx", "c"]);
export const MAX_EXPANDED_IN_HASH = 20;

export function hashPrefixOk(prefix) {
  return typeof prefix === "string" && HASH_PREFIX.test(prefix);
}

export function parseGraphHash(hash, prefix = "") {
  const params = new URLSearchParams(String(hash ?? "").replace(/^#/, ""));
  const out = {};
  if (GRAPHS.includes(params.get(`${prefix}g`))) out.graph = params.get(`${prefix}g`);
  if (NODE_ID.test(params.get(`${prefix}n`) ?? "")) out.node = params.get(`${prefix}n`);
  const num = (key, test) => {
    const raw = params.get(`${prefix}${key}`);
    if (raw === null || raw.trim() === "") return undefined;
    const value = Number(raw);
    return Number.isFinite(value) && test(value) ? value : undefined;
  };
  const z = num("z", (v) => v > 0 && v <= 1000);
  const x = num("x", () => true);
  const y = num("y", () => true);
  const mode = params.get(`${prefix}m`);
  if (MODES.includes(mode)) out.mode = mode;
  if (NODE_ID.test(params.get(`${prefix}f`) ?? "")) out.focus = params.get(`${prefix}f`);
  const fx = (params.get(`${prefix}fx`) ?? "").split(",").filter((id) => NODE_ID.test(id)).slice(0, MAX_EXPANDED_IN_HASH);
  if (fx.length) out.expanded = fx;
  const community = params.get(`${prefix}c`) ?? "";
  if (/^\d{1,6}$/.test(community)) out.community = Number(community);
  if (z !== undefined) out.zoom = z;
  if (x !== undefined) out.x = x;
  if (y !== undefined) out.y = y;
  return out;
}

const round = (value, digits) => String(Number(Number(value).toFixed(digits)));

// Returns the whole hash: the viewer's keys are replaced (or dropped when state is empty) and every
// other key in `current` is kept, so a page can keep its own state beside the viewer's.
export function formatGraphHash(state = {}, prefix = "", current = "") {
  const params = new URLSearchParams(String(current ?? "").replace(/^#/, ""));
  for (const key of GRAPH_HASH_KEYS) params.delete(`${prefix}${key}`);
  if (GRAPHS.includes(state.graph)) params.set(`${prefix}g`, state.graph);
  if (state.node && NODE_ID.test(String(state.node))) params.set(`${prefix}n`, String(state.node));
  if (MODES.includes(state.mode)) params.set(`${prefix}m`, state.mode);
  if (state.focus && NODE_ID.test(String(state.focus))) params.set(`${prefix}f`, String(state.focus));
  if (Number.isInteger(state.community) && state.community >= 0) params.set(`${prefix}c`, String(state.community));
  const fx = (state.expanded || []).map(String).filter((id) => NODE_ID.test(id)).slice(0, MAX_EXPANDED_IN_HASH);
  if (fx.length) params.set(`${prefix}fx`, fx.join(","));
  if (Number.isFinite(state.zoom) && state.zoom > 0) params.set(`${prefix}z`, round(state.zoom, 4));
  if (Number.isFinite(state.x)) params.set(`${prefix}x`, round(state.x, 5));
  if (Number.isFinite(state.y)) params.set(`${prefix}y`, round(state.y, 5));
  const text = params.toString();
  return text ? `#${text}` : "";
}

// Works view controls. Works nodes are in descending citation order, so `top` keeps the first `top`
// indices. The state is {top, yearMin, yearMax}; the years are null when the data has no year.
// Hash keys (with the prefix): top, y0 (from year), y1 (to year). A key is left out at its default.
export const TOP_STEPS = Object.freeze([500, 1000, 2000, 5000, 10000, 15000]);
export const WORKS_HASH_KEYS = Object.freeze(["top", "y0", "y1"]);

// The slider steps for `count` works: the TOP_STEPS below count, then count itself.
export function topSteps(count) {
  const n = Math.max(0, Math.floor(Number(count) || 0));
  const steps = TOP_STEPS.filter((step) => step < n);
  if (n > 0) steps.push(n);
  return steps;
}

function yearOf(node) {
  const value = node?.year;
  if (value === null || value === undefined || value === "") return null;
  const year = Number(value);
  return Number.isFinite(year) ? year : null;
}

// The full view: every work, and the first and last recorded years (null when none is recorded).
export function worksFilterDefaults(nodes) {
  const list = Array.isArray(nodes) ? nodes : [];
  let yearMin = null;
  let yearMax = null;
  for (const node of list) {
    const year = yearOf(node);
    if (year === null) continue;
    yearMin = yearMin === null ? year : Math.min(yearMin, year);
    yearMax = yearMax === null ? year : Math.max(yearMax, year);
  }
  return {top: list.length, yearMin, yearMax};
}

const finiteOrNull = (value) => {
  if (value === null || value === undefined || String(value).trim() === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
};

// Clamps a state to the data: top snaps to the nearest slider step; years are whole numbers inside
// the data range. A missing or unreadable value takes the default.
export function normaliseWorksFilter(state, defaults) {
  const s = state ?? {};
  const steps = topSteps(defaults.top);
  const wanted = finiteOrNull(s.top);
  let top = defaults.top;
  if (wanted !== null && steps.length) {
    const clamped = Math.min(steps.at(-1), Math.max(steps[0], wanted));
    top = steps.reduce((best, step) => (Math.abs(step - clamped) < Math.abs(best - clamped) ? step : best));
  }
  const year = (value, fallback) => {
    if (fallback === null) return null;
    const y = finiteOrNull(value) ?? fallback;
    return Math.min(defaults.yearMax, Math.max(defaults.yearMin, Math.round(y)));
  };
  return {top, yearMin: year(s.yearMin, defaults.yearMin), yearMax: year(s.yearMax, defaults.yearMax)};
}

export function parseWorksFilter(hash, prefix, defaults) {
  const params = new URLSearchParams(String(hash ?? "").replace(/^#/, ""));
  return normaliseWorksFilter({
    top: params.get(`${prefix}top`),
    yearMin: params.get(`${prefix}y0`),
    yearMax: params.get(`${prefix}y1`)
  }, defaults);
}

// Returns the whole hash, like formatGraphHash. With `defaults`, the state is clamped first and keys
// equal to the defaults are left out; without it, every finite value is written.
export function formatWorksFilter(state = {}, prefix = "", current = "", defaults = null) {
  const params = new URLSearchParams(String(current ?? "").replace(/^#/, ""));
  for (const key of WORKS_HASH_KEYS) params.delete(`${prefix}${key}`);
  const s = defaults ? normaliseWorksFilter(state, defaults) : state;
  const write = (key, value, fallback) => {
    if (!Number.isFinite(value) || (defaults && value === fallback)) return;
    params.set(`${prefix}${key}`, String(value));
  };
  write("top", s.top, defaults?.top);
  write("y0", s.yearMin, defaults?.yearMin);
  write("y1", s.yearMax, defaults?.yearMax);
  const text = params.toString();
  return text ? `#${text}` : "";
}

// The indices (node.index) of the works the state shows. A work with no year is shown only while the
// years are the full default range.
export function visibleWorks(nodes, state) {
  const list = Array.isArray(nodes) ? nodes : [];
  const defaults = worksFilterDefaults(list);
  const s = normaliseWorksFilter(state ?? {}, defaults);
  const allYears = s.yearMin === defaults.yearMin && s.yearMax === defaults.yearMax;
  const shown = new Set();
  for (const node of list) {
    if (node.index >= s.top) continue;
    const year = yearOf(node);
    if (year === null) {
      if (allYears) shown.add(node.index);
    } else if (year >= s.yearMin && year <= s.yearMax) {
      shown.add(node.index);
    }
  }
  return shown;
}

// The manifest's plain-language note: a string, or an {is, is_not} object.
export function noteText(value) {
  if (typeof value === "string") return value;
  if (value && typeof value === "object") {
    return [value.is, value.is_not].filter(Boolean).join(" ");
  }
  return "";
}

export function formatWorks(value) {
  const n = Math.round(Number(value) || 0);
  return `${n.toLocaleString("en-US")} ${n === 1 ? "work" : "works"}`;
}

export function openAlexUrl(id) {
  return NODE_ID.test(String(id ?? "")) ? `https://openalex.org/${id}` : null;
}

// Download rows for one graph from site/data/global/graphs/exports/manifest.json (GEXF and GraphML).
// Only files whose `graph` matches are listed; the file name must be a plain name (no folders).
const FORMAT_LABEL = Object.freeze({gexf: "GEXF", graphml: "GraphML"});
export function exportFiles(manifest, name) {
  if (!GRAPHS.includes(name)) return [];
  const files = Array.isArray(manifest?.files) ? manifest.files : [];
  return files
    .filter((f) => f && f.graph === name && /^[A-Za-z0-9_.-]+$/.test(String(f.file ?? "")) && FORMAT_LABEL[f.format])
    .map((f) => ({file: f.file, format: f.format, label: FORMAT_LABEL[f.format], bytes: Number(f.bytes) || 0}))
    .sort((a, b) => Object.keys(FORMAT_LABEL).indexOf(a.format) - Object.keys(FORMAT_LABEL).indexOf(b.format));
}

// Focus (ego) view for large author graphs (docs/EVIDENCE_MAP_IA.md section 10). Pure selection and
// layout-start logic over the loaded graph: `adjacency` is buildAdjacency's output, `index` is node.index.
export const FOCUS = Object.freeze({
  autoAbove: 1500,   // graphs with more nodes open in Focus view
  coAuthors: 30,     // strongest co-authors drawn around the focus author
  cap: 150,          // most nodes a focus graph holds, expansions included
  iterations: 200,   // forceAtlas2 passes in the browser
  prompt: 10         // most connected authors offered when nothing is focused
});

// Authors open on the community map (the silo overview) when the graph is large or on a phone, and on the
// whole network when it is small. When an author is chosen (`seeded`: a search, gv.f or gv.n), Focus opens.
export function defaultMode(name, nodeCount, phone, seeded = false) {
  if (name !== "authors") return "whole";
  if (!(phone || Number(nodeCount) > FOCUS.autoAbove)) return "whole";
  return seeded ? "focus" : "communities";
}

export function modeSupported(name) {
  return name === "authors";
}

// The focus author first, then their strongest co-authors (ties: lower index).
export function egoSelection(adjacency, index, limit = FOCUS.coAuthors) {
  if (!adjacency?.[index]) return {indices: [], capped: false};
  return {indices: [index, ...topNeighbours(adjacency, index, limit).map((n) => n.index)], capped: false};
}

// Adds the strongest co-authors of `index` that are not in `current` yet, never beyond `cap` nodes.
// `capped` is true when the cap stopped candidates from being added.
export function expandSelection(adjacency, current, index, {limit = FOCUS.coAuthors, cap = FOCUS.cap} = {}) {
  const have = new Set(current);
  const indices = [...current];
  if (!adjacency?.[index]) return {indices, added: [], capped: false};
  const candidates = topNeighbours(adjacency, index, Infinity).filter((n) => !have.has(n.index)).slice(0, limit);
  const added = [];
  let capped = false;
  for (const {index: next} of candidates) {
    if (indices.length >= cap) { capped = true; break; }
    indices.push(next);
    added.push(next);
  }
  return {indices, added, capped};
}

// Links among the chosen nodes: [source, target, weight] with source < target.
export function focusEdges(adjacency, indices) {
  const set = new Set(indices);
  const edges = [];
  for (const a of indices) {
    for (const {index: b, weight} of adjacency[a] ?? []) {
      if (a < b && set.has(b)) edges.push([a, b, weight]);
    }
  }
  return edges.sort((x, y) => (x[0] - y[0]) || (x[1] - y[1]));
}

// Deterministic start for forceAtlas2: the first node (the focus author) at the centre, the rest on
// rings of up to 30 nodes in the given order (strongest first). Same input, same output.
export function startPositions(count) {
  const out = [];
  for (let i = 0; i < count; i += 1) {
    if (i === 0) { out.push({x: 0, y: 0}); continue; }
    const k = i - 1;
    const ring = Math.floor(k / FOCUS.coAuthors);
    const slot = k % FOCUS.coAuthors;
    const inRing = Math.min(FOCUS.coAuthors, count - 1 - ring * FOCUS.coAuthors);
    const angle = (2 * Math.PI * slot) / Math.max(1, inRing) + ring * 0.21;
    const radius = 1 + ring * 0.8;
    out.push({x: Math.cos(angle) * radius, y: Math.sin(angle) * radius});
  }
  return out;
}

// The most connected authors (links, then works, then index) for the empty Focus prompt.
export function mostConnected(nodes, limit = FOCUS.prompt) {
  return [...nodes]
    .sort((a, b) => ((b.links ?? 0) - (a.links ?? 0)) || (b.works - a.works) || (a.index - b.index))
    .slice(0, Math.max(0, limit));
}

// Stretches the shorter axis of the layout so its bounding box takes the stage's shape (width / height),
// capped at maxStretch so clusters do not distort badly. Returns new {x, y} points about the same centre.
export function stretchToAspect(points, aspect, maxStretch = 2.5) {
  const list = (points || []).map((p) => ({x: p.x, y: p.y}));
  if (list.length < 2 || !(aspect > 0)) return list;
  const xs = list.map((p) => p.x);
  const ys = list.map((p) => p.y);
  const w = Math.max(...xs) - Math.min(...xs);
  const h = Math.max(...ys) - Math.min(...ys);
  if (!(w > 0) || !(h > 0)) return list;
  const have = w / h;
  const cx = (Math.max(...xs) + Math.min(...xs)) / 2;
  const cy = (Math.max(...ys) + Math.min(...ys)) / 2;
  const factor = Math.min(maxStretch, Math.max(1, have < aspect ? aspect / have : have / aspect));
  const sx = have < aspect ? factor : 1;
  const sy = have < aspect ? 1 : factor;
  return list.map((p) => ({x: cx + (p.x - cx) * sx, y: cy + (p.y - cy) * sy}));
}

// Community map (docs/EVIDENCE_MAP_IA.md section 10, item 2): one dot per collaboration community.
// `nodes` are nodesFromRows rows (node.community is the Louvain id), `adjacency` is buildAdjacency's output.
export const COMMUNITIES = Object.freeze({
  top: 150,         // communities drawn; the rest are listed as one "Smaller communities" entry
  linksPer: 3,      // strongest links kept per community
  authors: 10,      // authors listed for a selected community
  countries: 5,     // countries listed for a selected community
  iterations: 300   // forceAtlas2 passes in the browser
});

export function communitySurname(name) {
  const parts = String(name ?? "").trim().split(/\s+/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : "";
}

// "Rochman · CA · 529 authors"; a part that is unknown is left out.
export function communityLabel(community) {
  const n = Number(community.size) || 0;
  return [communitySurname(community.hubName), community.country, `${n} ${n === 1 ? "author" : "authors"}`]
    .filter(Boolean).join(" · ");
}

// Top communities by author count (ties: lower id). Each has its members ranked by weighted degree
// inside the community (shared works with co-authors of the same community; ties: more works, lower
// index), the hub (first of those), and primary-country counts. `links` sum the weights of the loaded
// edges between every pair of drawn communities: [a, b, weight] with a < b (positions in
// `communities`). Authors with no community are skipped.
export function communityAggregate(nodes, adjacency, {top = COMMUNITIES.top} = {}) {
  const groups = new Map();
  for (const node of nodes) {
    if (node.community === null || node.community === undefined) continue;
    if (!groups.has(node.community)) groups.set(node.community, []);
    groups.get(node.community).push(node.index);
  }
  const ranked = [...groups].sort((a, b) => (b[1].length - a[1].length) || compareKeys(a[0], b[0]));
  const kept = ranked.slice(0, Math.max(0, top));
  const rest = ranked.slice(kept.length);
  const rankOf = new Map(kept.map(([id], position) => [id, position]));
  const communities = kept.map(([id, members], position) => {
    const inside = new Map(members.map((index) => [index, 0]));
    for (const index of members) {
      for (const edge of adjacency[index] ?? []) {
        if (nodes[edge.index].community === id) inside.set(index, inside.get(index) + edge.weight);
      }
    }
    const authors = [...members].sort((a, b) => (inside.get(b) - inside.get(a)) ||
      (nodes[b].works - nodes[a].works) || (a - b));
    const counts = new Map();
    for (const index of members) {
      const code = nodes[index].country;
      if (code) counts.set(code, (counts.get(code) ?? 0) + 1);
    }
    const countries = [...counts].sort((a, b) => (b[1] - a[1]) || String(a[0]).localeCompare(String(b[0])))
      .map(([code, count]) => ({code, count}));
    const community = {
      id, rank: position, size: members.length, members: authors, hub: authors[0],
      hubName: nodes[authors[0]].name, country: countries[0]?.code ?? null,
      countries: countries.slice(0, COMMUNITIES.countries)
    };
    community.label = communityLabel(community);
    return community;
  });
  const sums = new Map();
  const inside = new Map();
  const outside = new Map();
  const add = (map, key, weight) => map.set(key, (map.get(key) ?? 0) + weight);
  nodes.forEach((node, i) => {
    const a = rankOf.get(node.community);
    for (const edge of adjacency[i] ?? []) {
      if (edge.index <= i) continue;
      const other = nodes[edge.index];
      if (node.community === other.community) {
        if (a !== undefined) add(inside, a, edge.weight);
        continue;
      }
      if (a !== undefined) add(outside, a, edge.weight);
      const b = rankOf.get(other.community);
      if (b !== undefined) add(outside, b, edge.weight);
      if (a === undefined || b === undefined) continue;
      const key = a < b ? `${a},${b}` : `${b},${a}`;
      sums.set(key, (sums.get(key) ?? 0) + edge.weight);
    }
  });
  const links = [...sums].map(([key, weight]) => [...key.split(",").map(Number), weight])
    .sort((x, y) => (x[0] - y[0]) || (x[1] - y[1]));
  // Openness: the share of a community's link weight that leaves it (links inside count once).
  for (const community of communities) {
    const out = outside.get(community.rank) ?? 0;
    const inner = inside.get(community.rank) ?? 0;
    community.openness = out + inner > 0 ? out / (out + inner) : 0;
    community.dominant = community.countries[0] && community.size > 0
      ? community.countries[0].count / community.size >= BRIDGES.dominant : false;
  }
  return {
    communities, links,
    rest: {communities: rest.length, authors: rest.reduce((sum, [, members]) => sum + members.length, 0)}
  };
}

// A community's strongest partners among all aggregated links: [{rank, weight}], heaviest first.
export function communityPartners(links, position, limit = 5) {
  return (links || [])
    .filter((link) => link[0] === position || link[1] === position)
    .map((link) => ({rank: link[0] === position ? link[1] : link[0], weight: link[2]}))
    .sort((a, b) => (b.weight - a.weight) || (a.rank - b.rank))
    .slice(0, Math.max(0, limit));
}

// Strongest few links per community: a link stays when it is among the `limit` heaviest of either
// end (ties: the lower partner). Returns the kept links in input order.
export function topCommunityLinks(links, limit = COMMUNITIES.linksPer) {
  const byEnd = new Map();
  for (const link of links || []) {
    for (const [end, other] of [[link[0], link[1]], [link[1], link[0]]]) {
      if (!byEnd.has(end)) byEnd.set(end, []);
      byEnd.get(end).push({link, other});
    }
  }
  const keep = new Set();
  for (const list of byEnd.values()) {
    list.sort((x, y) => (y.link[2] - x.link[2]) || (x.other - y.other));
    for (const entry of list.slice(0, Math.max(0, limit))) keep.add(entry.link);
  }
  return (links || []).filter((link) => keep.has(link));
}

// Deterministic start for the community layout: a sunflower spiral in rank order (largest at the centre).
export function communityStart(count) {
  const golden = Math.PI * (3 - Math.sqrt(5));
  return Array.from({length: Math.max(0, count)}, (_, i) => ({
    x: Math.sqrt(i + 0.5) * Math.cos(i * golden), y: Math.sqrt(i + 0.5) * Math.sin(i * golden)
  }));
}

// Node ids hidden when one community is shown alone in the whole network.
export function communityHiddenIds(nodes, communityId) {
  return new Set(nodes.filter((node) => node.community !== communityId).map((node) => node.id));
}

// Silos and bridges (owner requirement 2026-11-29). Every measure here is read from the loaded graph:
// they describe this snapshot of strong backbone co-authorship links, not the quality of any author.
const CONTINENT_CODES = Object.freeze({
  Africa: "DZ AO BJ BW BF BI CM CV CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML MR MU MA MZ NA NE NG RW ST SN SC SL SO ZA SS SD TZ TG TN UG ZM ZW RE YT EH SH",
  Asia: "AF AM AZ BH BD BT BN KH CN CY GE HK IN ID IR IQ IL JP JO KZ KW KG LA LB MO MY MV MN MM NP KP OM PK PS PH QA SA SG KR LK SY TW TJ TH TL TR TM AE UZ VN YE",
  Europe: "AL AD AT BY BE BA BG HR CZ DK EE FO FI FR DE GI GR GG HU IS IE IM IT JE XK LV LI LT LU MT MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SE CH UA GB VA AX SJ",
  "North America": "AG BS BB BZ CA CR CU DM DO SV GD GT HT HN JM MX NI PA KN LC VC TT US PR AW BM KY CW SX TC VG VI GL GP MQ AI MS BL MF PM",
  "South America": "AR BO BR CL CO EC GY PY PE SR UY VE FK GF",
  Oceania: "AU FJ KI MH FM NR NZ PW PG WS SB TO TV VU NC PF GU AS CK NU MP"
});
export const CONTINENTS = Object.freeze(["Europe", "North America", "Asia", "Africa", "South America", "Oceania"]);
const CONTINENT_OF = new Map(Object.entries(CONTINENT_CODES).flatMap(([name, codes]) => codes.split(" ").map((code) => [code, name])));

export function continentOf(code) {
  return CONTINENT_OF.get(String(code ?? "").toUpperCase()) ?? null;
}

// Fixed colours for the six continents (the shared categorical set); an unknown country takes OTHER.
export function continentColour(code, palette = SECONDARY_ALL_PAIRS) {
  const at = CONTINENTS.indexOf(continentOf(code));
  return at >= 0 ? palette[at] : OTHER;
}

export const BRIDGES = Object.freeze({
  list: 25,         // authors in the "Bridge authors" list
  minLinks: 10,     // co-authors an author needs in the loaded graph to be ranked
  dominant: 0.6     // share of a community from one country that counts as "mostly" that country
});

// One author's reach, from the loaded edges. `participation` is 1 minus the sum of squared weight shares
// per community of the co-authors: 0 when every co-author is in one community, near 1 when spread evenly
// over many. `otherCountryShare` is the share of shared works with co-authors in a different country
// (null when the author's own country, or every co-author country, is unknown).
export function bridgeMeasures(nodes, adjacency, index) {
  const node = nodes[index];
  const edges = adjacency[index] ?? [];
  let total = 0;
  let known = 0;
  let other = 0;
  const countries = new Set();
  const byCommunity = new Map();
  for (const {index: j, weight} of edges) {
    const co = nodes[j];
    total += weight;
    if (co.country) {
      countries.add(co.country);
      if (node.country) {
        known += weight;
        if (co.country !== node.country) other += weight;
      }
    }
    if (co.community !== null && co.community !== undefined) {
      byCommunity.set(co.community, (byCommunity.get(co.community) ?? 0) + weight);
    }
  }
  const spread = [...byCommunity.values()].reduce((sum, w) => sum + (total > 0 ? (w / total) ** 2 : 0), 0);
  return {
    links: edges.length,
    countries: countries.size,
    communities: byCommunity.size,
    participation: total > 0 && byCommunity.size ? Math.max(0, 1 - spread) : 0,
    otherCountryShare: known > 0 ? other / known : null,
    abroad: other
  };
}

export function bridgeAll(nodes, adjacency) {
  return nodes.map((node) => bridgeMeasures(nodes, adjacency, node.index));
}

// Ranked bridge authors, with at least `minLinks` co-authors in the loaded graph. Sort "abroad" (default):
// shared works with authors in other countries (summed link weight), then more co-author countries. Sort
// "spread": participation coefficient, then more co-author countries. Further ties: more works, lower index.
export function bridgeAuthors(nodes, measures, limit = BRIDGES.list, sort = "abroad", minLinks = BRIDGES.minLinks) {
  const key = sort === "spread" ? "participation" : "abroad";
  return nodes.map((node) => node.index)
    .filter((i) => measures[i].links >= minLinks && measures[i].links > 0)
    .sort((a, b) => (measures[b][key] - measures[a][key]) ||
      (measures[b].countries - measures[a].countries) || (nodes[b].works - nodes[a].works) || (a - b))
    .slice(0, Math.max(0, limit));
}

// The shared works abroad of the last ranked bridge author: the level at which "Colour by Bridging" is full accent.
export function bridgeScale(nodes, measures, limit = BRIDGES.list, minLinks = BRIDGES.minLinks) {
  const ids = bridgeAuthors(nodes, measures, limit, "abroad", minLinks);
  return ids.length ? Math.max(1, measures[ids[ids.length - 1]].abroad) : 1;
}

const pct = (share) => `${Math.round(share * 100)}%`;

// Plain words for the details panel.
export function bridgeSentence(m) {
  if (!m || !m.links) return "No co-authors in this graph.";
  const countries = `Co-authors in ${m.countries} ${m.countries === 1 ? "country" : "countries"}`;
  if (m.otherCountryShare === null) return `${countries}.`;
  return `${countries}; ${pct(m.otherCountryShare)} of shared works with other countries.`;
}

// Linear blend of two #rrggbb colours: t = 0 gives `from`, t = 1 gives `to`.
export function blendColour(from, to, t) {
  const share = Math.max(0, Math.min(1, Number(t) || 0));
  const a = colourChannels(from);
  const b = colourChannels(to);
  return `#${a.map((v, i) => Math.round(v + (b[i] - v) * share).toString(16).padStart(2, "0")).join("")}`;
}

// "Colour by Bridging": muted for authors with few shared works abroad (silo), the accent from `scale`
// shared works abroad up (the level of the top-ranked bridge authors).
export function bridgeColour(abroad, scale, muted = mixColour(OTHER, CHROME.page, 0.55), accent = SECONDARY[1]) {
  return blendColour(muted, accent, scale > 0 ? (Number(abroad) || 0) / scale : 0);
}

// Fill for a community dot: the colour fades toward the page as fewer of its links leave the community.
export function opennessFill(colour, openness) {
  return blendColour(CHROME.page, colour, 0.3 + 0.7 * Math.max(0, Math.min(1, Number(openness) || 0)));
}

// Summary measures of the loaded author graph. Shares are of link weight (shared works); country shares
// use only links whose two authors both have a recorded country. `siloAuthors` counts authors with
// co-authors whose co-authors are all in their own country.
export function networkSummary(nodes, adjacency, modularity = null) {
  let weight = 0;
  let sameCommunity = 0;
  let countryKnown = 0;
  let sameCountry = 0;
  let withLinks = 0;
  let silo = 0;
  for (const node of nodes) {
    const edges = adjacency[node.index] ?? [];
    if (!edges.length) continue;
    withLinks += 1;
    let allOwn = Boolean(node.country);
    for (const {index: j, weight: w} of edges) {
      const co = nodes[j];
      if (!co.country || co.country !== node.country) allOwn = false;
      if (j <= node.index) continue;
      weight += w;
      if (node.community !== null && node.community === co.community) sameCommunity += w;
      if (node.country && co.country) {
        countryKnown += w;
        if (node.country === co.country) sameCountry += w;
      }
    }
    if (allOwn) silo += 1;
  }
  return {
    authors: nodes.length, authorsWithLinks: withLinks, linkWeight: weight,
    insideCountry: countryKnown > 0 ? sameCountry / countryKnown : null,
    insideCommunity: weight > 0 ? sameCommunity / weight : null,
    siloAuthors: silo,
    modularity: modularity !== null && Number.isFinite(Number(modularity)) ? Number(modularity) : null
  };
}

export function summaryLines(summary) {
  if (!summary) return [];
  const n = (value) => value.toLocaleString("en-US");
  const lines = [];
  if (summary.insideCountry !== null) lines.push(`${pct(summary.insideCountry)} of shared works stay inside one country.`);
  if (summary.insideCommunity !== null) lines.push(`${pct(summary.insideCommunity)} stay inside one collaboration community.`);
  lines.push(`${n(summary.siloAuthors)} of ${n(summary.authorsWithLinks)} authors with co-authors work only with people in their own country.`);
  if (summary.modularity !== null) lines.push(`Modularity of the communities: ${summary.modularity.toFixed(2)}.`);
  return lines;
}

// Community map layout by continent: six anchors on a wide ellipse (west to east: North America, South
// America at the lower left, Europe at the top, Africa and Oceania at the bottom, Asia at the right); each
// continent's communities (rank order, largest first) pack on a deterministic sunflower spiral around its
// anchor, so a continent reads as one clump and links between continents run long. Communities with no
// recorded continent sit in the middle. `aspect` is the stage width / height. Returns positions (one per
// community) and `anchors` ({name, x, y, count}) with the label point just above each clump.
const CONTINENT_ANGLE = Object.freeze({
  Europe: 275, Asia: 15, Oceania: 60, Africa: 105, "South America": 150, "North America": 215
});
export function continentLayout(communities, aspect = 1.6, spacing = 0.16) {
  const ry = 2.6;
  const rx = ry * Math.max(1, Math.min(2.5, Number(aspect) || 1));
  const golden = Math.PI * (3 - Math.sqrt(5));
  const groups = new Map();
  communities.forEach((community, i) => {
    const name = continentOf(community.country) ?? "Other";
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(i);
  });
  const positions = new Array(communities.length);
  const anchors = [];
  for (const [name, members] of groups) {
    const angle = ((CONTINENT_ANGLE[name] ?? 0) * Math.PI) / 180;
    const cx = name === "Other" ? 0 : rx * Math.cos(angle);
    const cy = name === "Other" ? 0 : ry * Math.sin(angle);
    const turn = CONTINENTS.indexOf(name) + 1;
    members.forEach((index, k) => {
      const radius = spacing * Math.sqrt(k + 0.5);
      positions[index] = {x: cx + radius * Math.cos(k * golden + turn), y: cy + radius * Math.sin(k * golden + turn)};
    });
    anchors.push({name, x: cx, y: cy - spacing * Math.sqrt(members.length + 0.5) - 0.3, count: members.length});
  }
  return {positions, anchors};
}

// ---------------------------------------------------------------------------------------------
// Where one author sits among the communities (owner 2026-11-29). Community ids are opaque keys: the
// functions read node.community as given, so a re-computed partition (other ids, other counts) works.

// The author's shared works by co-author community: {community, total, unassigned, own, shares}. `shares`
// lists every community the co-authors belong to, heaviest first (ties: smaller id); `own` is the author's
// own community's entry ({weight: 0, share: 0} when no co-author is inside it). Co-authors with no
// community are counted in `unassigned`.
export function authorCommunityShare(nodes, adjacency, index) {
  const node = nodes[index];
  const byCommunity = new Map();
  let total = 0;
  let unassigned = 0;
  for (const {index: j, weight} of adjacency[index] ?? []) {
    const co = nodes[j];
    total += weight;
    if (co.community === null || co.community === undefined) { unassigned += weight; continue; }
    const entry = byCommunity.get(co.community) ?? {community: co.community, weight: 0, authors: 0};
    entry.weight += weight;
    entry.authors += 1;
    byCommunity.set(co.community, entry);
  }
  const shares = [...byCommunity.values()]
    .map((entry) => ({...entry, share: total > 0 ? entry.weight / total : 0}))
    .sort((a, b) => (b.weight - a.weight) || compareKeys(a.community, b.community));
  const own = shares.find((entry) => entry.community === node?.community)
    ?? {community: node?.community ?? null, weight: 0, authors: 0, share: 0};
  return {community: node?.community ?? null, total, unassigned, own, shares};
}

// Links on the community map for one author: from the author's own community to every other drawn
// community where they have co-authors. `rankOf` maps a community id to its position among the drawn
// communities (a Map). Width is the author's shared works with that community. Communities that are not
// drawn are summed in `undrawn`.
export function authorCommunityLinks(share, rankOf) {
  const links = [];
  const undrawn = {communities: 0, weight: 0};
  for (const entry of share.shares) {
    if (entry.community === share.community) continue;
    if (rankOf.has(entry.community)) links.push({community: entry.community, rank: rankOf.get(entry.community), weight: entry.weight});
    else { undrawn.communities += 1; undrawn.weight += entry.weight; }
  }
  return {from: rankOf.has(share.community) ? rankOf.get(share.community) : null, links, undrawn};
}

// "Works mostly inside Rochman · CA (62%), with ties to Smith · US (20%), Lee · CN (9%) and 3 more."
// `labelOf(communityId)` gives the short name. The wording turns to "outside" when under half is inside.
export function communityShareSentence(share, labelOf, {limit = 4} = {}) {
  if (!share.total || !share.shares.length) return "No co-authors in this graph, so there is no community to compare.";
  const pctOf = (value) => `${Math.round(value * 100)}%`;
  const ownName = share.community === null ? "no community" : labelOf(share.community);
  const head = share.community === null ? "Not assigned to a community"
    : share.own.share >= 0.5 ? `Works mostly inside ${ownName} (${pctOf(share.own.share)})`
      : `Works mostly outside ${ownName}: ${pctOf(share.own.share)} of shared works are inside it`;
  const others = share.shares.filter((entry) => entry.community !== share.community);
  if (!others.length) return `${head}, with no ties to other communities.`;
  const shown = others.slice(0, limit).map((entry) => `${labelOf(entry.community)} (${pctOf(entry.share)})`);
  const more = others.length - shown.length;
  return `${head}, with ties to ${shown.join(", ")}${more > 0 ? ` and ${more} more` : ""}.`;
}

// "Rochman · CA": a community's name without its size, for legends and sentences.
export function communityShortLabel(community) {
  return [communitySurname(community.hubName), community.country].filter(Boolean).join(" · ")
    || `Community ${Number(community.id) + 1}`;
}

// Rope model for dragging a node: each neighbour keeps within `rest` (its distance at the start of the
// drag) of the dragged node, and is pulled toward that distance by `stiffness` (0 to 1) of the excess per
// call. A neighbour already close enough does not move. `points` is a Map key -> {x, y}; it is changed in
// place. Returns the largest move made, so a caller can stop when it is under a threshold.
export function ropeStep(points, anchorKey, links, stiffness = 0.25) {
  const anchor = points.get(anchorKey);
  if (!anchor) return 0;
  let largest = 0;
  for (const {key, rest} of links) {
    const p = points.get(key);
    if (!p) continue;
    const dx = p.x - anchor.x;
    const dy = p.y - anchor.y;
    const dist = Math.hypot(dx, dy);
    if (!(dist > rest) || dist === 0) continue;
    const pull = (dist - rest) * Math.max(0, Math.min(1, stiffness));
    p.x -= (dx / dist) * pull;
    p.y -= (dy / dist) * pull;
    largest = Math.max(largest, pull);
  }
  return largest;
}

export function pointsBox(points) {
  return (points || []).reduce((b, p) => ({
    minX: Math.min(b.minX, p.x), maxX: Math.max(b.maxX, p.x),
    minY: Math.min(b.minY, p.y), maxY: Math.max(b.maxY, p.y)
  }), {minX: Infinity, maxX: -Infinity, minY: Infinity, maxY: -Infinity});
}

// Maps a set of points into the bounding box `box` ({minX, maxX, minY, maxY}) with one uniform scale,
// centred. A re-drawn subset therefore keeps the footprint it had, and the rest of the graph is not
// overlapped by a layout that came out at a different scale. Returns new {x, y} points.
export function fitPointsToBox(points, box) {
  const list = points || [];
  if (!list.length) return [];
  const cur = pointsBox(list);
  const cw = cur.maxX - cur.minX;
  const ch = cur.maxY - cur.minY;
  const bw = box.maxX - box.minX;
  const bh = box.maxY - box.minY;
  const scales = [];
  if (cw > 0 && bw > 0) scales.push(bw / cw);
  if (ch > 0 && bh > 0) scales.push(bh / ch);
  const scale = scales.length ? Math.min(...scales) : 1;
  const cx = (cur.minX + cur.maxX) / 2;
  const cy = (cur.minY + cur.maxY) / 2;
  const tx = (box.minX + box.maxX) / 2;
  const ty = (box.minY + box.maxY) / 2;
  return list.map((p) => ({x: tx + (p.x - cx) * scale, y: ty + (p.y - cy) * scale}));
}

// The keys to re-draw: those whose viewport position (`points`: [{key, x, y, size}]) lies inside the
// width x height rectangle. Fewer than `minimum` there means the view shows too little to lay out, so every
// point is used. At most `cap` keys are kept (largest `size` first; ties: input order) so a huge view stays
// responsive. Returns {keys, inViewport, capped, total}.
export function layoutSubset(points, width, height, {minimum = 3, cap = 3000} = {}) {
  const all = points || [];
  const inside = all.filter((p) => p.x >= 0 && p.y >= 0 && p.x <= width && p.y <= height);
  const useInside = inside.length >= minimum;
  const pool = useInside ? inside : all;
  const ordered = pool.map((p, order) => ({...p, order}))
    .sort((a, b) => ((b.size ?? 0) - (a.size ?? 0)) || (a.order - b.order));
  const kept = ordered.slice(0, Math.max(0, cap));
  return {keys: kept.map((p) => p.key), inViewport: useInside, capped: kept.length < pool.length, total: pool.length};
}

// Share bar for the Focus view: the author's co-author shares by community as segments, largest first.
// Communities past `limit` (and co-authors with no community) fold into one segment with community null.
export function shareSegments(share, limit = 6) {
  const head = share.shares.slice(0, Math.max(0, limit));
  const rest = share.shares.slice(head.length);
  const segments = head.map((entry) => ({community: entry.community, share: entry.share, weight: entry.weight}));
  const tail = rest.reduce((sum, entry) => sum + entry.weight, 0) + share.unassigned;
  if (tail > 0 && share.total > 0) segments.push({community: null, share: tail / share.total, weight: tail});
  return segments;
}
