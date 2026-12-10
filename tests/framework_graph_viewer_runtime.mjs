// Runtime checks for the global graph viewer (BQ-V.3). The pure helpers live in
// framework/src/components/graph_viewer_model.js; the DOM component is checked in a browser.
import assert from "node:assert/strict";
import {
  BRIDGES,
  authorCommunityLinks,
  authorCommunityShare,
  communityShareSentence,
  communityDrawLabel,
  communityShortLabel,
  fitPointsToBox,
  layoutSubset,
  pointsBox,
  pickForcedLabels,
  ropeStep,
  shareSegments,
  bridgeScale,
  continentLayout,
  blendColour,
  bridgeAll,
  bridgeAuthors,
  bridgeColour,
  bridgeSentence,
  communityPartners,
  continentColour,
  continentOf,
  CONTINENTS,
  networkSummary,
  opennessFill,
  summaryLines,
  buildAdjacency,
  COMMUNITIES,
  communityAggregate,
  communityHiddenIds,
  communityLabel,
  communityStart,
  topCommunityLinks,
  defaultMode,
  egoSelection,
  expandSelection,
  FOCUS,
  focusEdges,
  mostConnected,
  startPositions,
  stretchToAspect,
  formatGraphHash as formatHashFocus,
  colourGroups,
  colourOf,
  decodeLayout,
  edgesFromRows,
  fitCameraToPoints,
  exportFiles,
  formatGraphHash,
  formatWorks,
  graphFileKey,
  graphName,
  hashPrefixOk,
  labelIndices,
  manifestNoteFor,
  manifestPathFor,
  matchNodes,
  mixColour,
  maxWorks,
  nodeSize,
  nodesFromRows,
  noteText,
  openAlexUrl,
  parseGraphHash,
  sizeValue,
  sortNodes,
  selectedEdgeSize,
  selectionNodeStyle,
  SELECTION_STYLE,
  strongestNeighbourIds,
  formatWorksFilter,
  normaliseWorksFilter,
  parseWorksFilter,
  topNeighbours,
  topSteps,
  usePhone,
  visibleWorks,
  worksFilterDefaults
} from "../framework/src/components/graph_viewer_model.js";
import {OTHER, SECONDARY, SECONDARY_ALL_PAIRS} from "../framework/src/components/shared/palette.js";

let passed = 0;
const check = (name, fn) => {
  fn();
  passed += 1;
  console.log(`ok - ${name}`);
};

check("graph names and file keys", () => {
  assert.equal(graphName("authors"), "authors");
  assert.equal(graphName("nope"), "institutions");
  assert.equal(graphFileKey("institutions", false), "institutions");
  assert.equal(graphFileKey("authors", true), "authors_phone");
});

check("phone choice: width <= 860 or forced", () => {
  assert.equal(usePhone("auto", 860), true);
  assert.equal(usePhone(undefined, 861), false);
  assert.equal(usePhone("auto", 390), true);
  assert.equal(usePhone(false, 390), false);
  assert.equal(usePhone("true", 1440), true);
  assert.equal(usePhone(true, 1440), true);
});

check("forced community labels avoid overlap, preserve rank and anchors, and stay on stage", () => {
  const kept = pickForcedLabels([
    {id: "later", x: 0, y: 0, width: 30, height: 10, rank: 2},
    {id: "first", x: 0, y: 0, width: 30, height: 10, rank: 1},
    {id: "clear", x: 40, y: 0, width: 20, height: 10, rank: 3},
    {id: "anchor-a", x: 10, y: 20, width: 24, height: 10, anchor: true},
    {id: "anchor-b", x: 10, y: 20, width: 24, height: 10, anchor: true},
    {id: "blocked-by-anchor", x: 12, y: 20, width: 20, height: 10, rank: 0},
    {id: "clipped", x: 90, y: 0, width: 20, height: 10, rank: 0}
  ], {gap: 0, width: 100, height: 40});
  assert.deepEqual([...kept], ["anchor-a", "anchor-b", "first", "clear"]);
  assert.equal(communityDrawLabel("Short name"), "Short name");
  assert.equal(communityDrawLabel("A community name longer than twenty-two", 22), "A community name long…");
  assert.equal(communityDrawLabel("Thompson · GB · 662 authors", 22), "Thompson · GB", "drop whole parts, not mid-word");
  assert.equal(communityDrawLabel("Paul-Pont · FR · 311 authors", 22), "Paul-Pont · FR");
  assert.equal(communityDrawLabel("Guo · CN · 334 authors", 22), "Guo · CN · 334 authors");
  assert.equal(communityDrawLabel("Averyveryverylongsurname · BR · 10 authors", 22), "Averyveryverylongsurn…");
});

check("layout decodes float32 little-endian x, y pairs in node order", () => {
  const buffer = new ArrayBuffer(16);
  const view = new DataView(buffer);
  [[1.5, -2.25], [0.125, 3]].forEach(([x, y], i) => {
    view.setFloat32(8 * i, x, true);
    view.setFloat32(8 * i + 4, y, true);
  });
  const out = decodeLayout(buffer, 2);
  assert.equal(out.length, 4);
  assert.deepEqual([...out], [1.5, -2.25, 0.125, 3]);
});

check("layout rejects a file shorter than its node count", () => {
  assert.throws(() => decodeLayout(new ArrayBuffer(8), 2), /shorter/);
  assert.throws(() => decodeLayout(null, 1), /shorter/);
});

const instJson = {
  nodes: {
    fields: ["id", "display_name", "ror", "country_code", "type", "works", "community"],
    rows: [
      ["I1", "Alpha University", "https://ror.org/a", "US", "education", 40, 0],
      ["I2", "Beta Institute", null, "FR", "government", 10, 1],
      ["I3", "Gamma Lab", null, null, null, 25, 0],
      ["I4", "Delta", null, "US", "facility", 5, null]
    ]
  },
  edges: {rows: [[0, 1, 3], [0, 2, 7], [2, 3, 1]]}
};

check("rows become node objects keyed by field names", () => {
  const nodes = nodesFromRows(instJson);
  assert.equal(nodes.length, 4);
  assert.deepEqual(
    {id: nodes[0].id, name: nodes[0].name, country: nodes[0].country, works: nodes[0].works, community: nodes[0].community, index: nodes[0].index},
    {id: "I1", name: "Alpha University", country: "US", works: 40, community: 0, index: 0}
  );
  assert.equal(nodes[2].country, null);
  assert.equal(nodes[1].ror, null);
  assert.equal(nodes[3].community, null);
});

check("author rows (no ror or type) load with null for missing fields", () => {
  const nodes = nodesFromRows({
    nodes: {fields: ["id", "display_name", "country_code", "works", "community"], rows: [["A1", "Ana Ruiz", "NL", 9, 2]]},
    edges: {rows: []}
  });
  assert.equal(nodes[0].name, "Ana Ruiz");
  assert.equal(nodes[0].type, null);
  assert.equal(nodes[0].ror, null);
  assert.equal(nodes[0].country, "NL");
});

check("bad rows and duplicate ids are rejected", () => {
  assert.throws(() => nodesFromRows({nodes: {fields: ["id"], rows: [["a", "b"]]}}), /does not match/);
  assert.throws(() => nodesFromRows({nodes: {fields: ["id"], rows: [["a"], ["a"]]}}), /duplicate/);
});

check("edges map to indices and reject out-of-range endpoints", () => {
  const edges = edgesFromRows(instJson, 4);
  assert.deepEqual(edges[1], {source: 0, target: 2, weight: 7});
  assert.throws(() => edgesFromRows({edges: {rows: [[0, 9, 1]]}}, 4), /outside/);
  assert.throws(() => edgesFromRows({edges: {rows: [[1, 1, 1]]}}, 4), /outside/);
});

check("colours: top six groups by node count, the rest and unknowns grey", () => {
  const keys = [0, 0, 0, 1, 1, 2, 3, 4, 5, 6, 7, null, undefined];
  const out = colourGroups(keys);
  assert.equal(out.legend.length, SECONDARY_ALL_PAIRS.length);
  assert.equal(out.legend[0].key, 0);
  assert.equal(out.legend[0].count, 3);
  assert.equal(colourOf(out.colours, 0), SECONDARY_ALL_PAIRS[0]);
  assert.equal(colourOf(out.colours, 6), OTHER);
  assert.equal(out.otherCount, 2);
  assert.equal(colourOf(out.colours, null), OTHER);
  assert.equal(colourOf(out.colours, "missing"), OTHER);
});

check("colour ties keep key order and string keys sort as text", () => {
  const out = colourGroups(["b", "a", "b", "a"]);
  assert.deepEqual(out.legend.map((row) => row.key), ["a", "b"]);
  assert.equal(out.legend[0].colour, SECONDARY_ALL_PAIRS[0]);
  assert.equal(out.otherCount, 0);
});

check("node size scales with the square root of works", () => {
  assert.equal(nodeSize(0, 100), 2.5);
  assert.equal(nodeSize(100, 100), 16);
  const half = nodeSize(25, 100);
  assert.ok(Math.abs(half - (2.5 + 13.5 * 0.5)) < 1e-9);
  assert.equal(nodeSize(5, 0), 2.5);
});

check("selection rules keep neighbours strong and fade, shrink, and unlabeled distant nodes", () => {
  const base = {color: "#0072B2", size: 10, label: "Author"};
  assert.deepEqual(selectionNodeStyle(base, "neighbour"), {...base, forceLabel: true, zIndex: 1.5});
  assert.deepEqual(selectionNodeStyle(base, "neighbour", {forceLabel: false}), {...base, forceLabel: false, zIndex: 1});
  assert.deepEqual(selectionNodeStyle(base, "selected"), {...base, highlighted: true, forceLabel: true, zIndex: 2});
  // Nodes outside the build-time label set carry only a name; selection labels them from it.
  const unnamed = {color: "#0072B2", size: 10, name: "Co-author"};
  assert.equal(selectionNodeStyle(unnamed, "neighbour").label, "Co-author");
  assert.equal(selectionNodeStyle(unnamed, "selected").label, "Co-author");
  assert.deepEqual(selectionNodeStyle(base, "distant"), {
    color: "#e7f0f5", size: 3.5, label: null, forceLabel: false, zIndex: 0
  });
  assert.equal(mixColour("#000000", "#ffffff", 0.1), "#e6e6e6");
});

check("only the strongest neighbours get forced labels", () => {
  const weighted = Array.from({length: 15}, (_, i) => ({id: `n${i}`, weight: i}));
  const top = strongestNeighbourIds(weighted, 3);
  assert.deepEqual([...top], ["n14", "n13", "n12"]);
  assert.equal(strongestNeighbourIds(weighted).size, 12);
  assert.equal(strongestNeighbourIds([]).size, 0);
});

check("selected links scale from 1.5 to 5 pixels by relative weight", () => {
  assert.equal(selectedEdgeSize(0, 10), 1.5);
  assert.equal(selectedEdgeSize(10, 10), 5);
  assert.ok(Math.abs(selectedEdgeSize(2.5, 10) - 3.25) < 1e-9);
});

check("camera fitting centres the neighbourhood with 15 percent padding", () => {
  const fit = fitCameraToPoints([{x: 0.2, y: 0.25}, {x: 0.8, y: 0.75}], 1000, 500);
  assert.deepEqual(fit, {x: 0.5, y: 0.5, ratio: 0.7142857142857143});
  assert.ok(fitCameraToPoints([{x: 0.5, y: 0.5}], 1000, 500).ratio < 0.1);
  assert.equal(fitCameraToPoints([], 1000, 500), null);
});

check("labels go to the top-N nodes by works, ties by index", () => {
  const nodes = nodesFromRows(instJson);
  assert.deepEqual([...labelIndices(nodes, 2)].sort(), [0, 2]);
  assert.deepEqual([...labelIndices(nodes, 0)], []);
  assert.equal(labelIndices(nodes, 99).size, 4);
});

check("adjacency and neighbours sort by weight then index", () => {
  const nodes = nodesFromRows(instJson);
  const adjacency = buildAdjacency(edgesFromRows(instJson, nodes.length), nodes.length);
  assert.deepEqual(topNeighbours(adjacency, 0, 10).map((n) => n.index), [2, 1]);
  assert.deepEqual(topNeighbours(adjacency, 0, 1), [{index: 2, weight: 7}]);
  assert.deepEqual(topNeighbours(adjacency, 3, 10), [{index: 2, weight: 1}]);
});

check("search folds diacritics, puts name starts first, and caps results", () => {
  const nodes = nodesFromRows({
    nodes: {
      fields: ["id", "display_name", "works"],
      rows: [["A1", "Anna Müller", 3], ["A2", "Hans Mueller-Lang", 9], ["A3", "Anna Schmidt", 5], ["A4", "Lena Muller", 1]]
    },
    edges: {rows: []}
  });
  assert.deepEqual(matchNodes(nodes, "muller").map((n) => n.id), ["A1", "A4"]);
  assert.deepEqual(matchNodes(nodes, "mueller").map((n) => n.id), ["A2"]);
  assert.deepEqual(matchNodes(nodes, "anna").map((n) => n.id), ["A3", "A1"]);
  assert.deepEqual(matchNodes(nodes, "a").map((n) => n.id), ["A3", "A1", "A2", "A4"]);
  assert.deepEqual(matchNodes(nodes, "   "), []);
  assert.equal(matchNodes(nodes, "a", 2).length, 2);
});

check("table sort is numeric for works and textual for name", () => {
  const nodes = nodesFromRows(instJson);
  assert.deepEqual(sortNodes(nodes, "works", "desc").map((n) => n.id), ["I1", "I3", "I2", "I4"]);
  assert.deepEqual(sortNodes(nodes, "works", "asc").map((n) => n.id), ["I4", "I2", "I3", "I1"]);
  const linked = nodes.map((n, i) => ({...n, links: [1, 3, 0, 2][i]}));
  assert.deepEqual(sortNodes(linked, "links", "desc").map((n) => n.id), ["I2", "I4", "I1", "I3"]);
  assert.deepEqual(sortNodes(nodes, "name", "asc").map((n) => n.name)[0], "Alpha University");
  assert.equal(sortNodes(nodes, "community", "asc").at(-1).id, "I2");
});

check("hash parses the documented keys and rejects bad values", () => {
  assert.deepEqual(
    parseGraphHash("#g=authors&n=A5023220319&z=0.25&x=0.4&y=0.61"),
    {graph: "authors", node: "A5023220319", zoom: 0.25, x: 0.4, y: 0.61}
  );
  assert.deepEqual(parseGraphHash("#g=other&n=<script>&z=-1&x=abc"), {});
  assert.deepEqual(parseGraphHash("#n=I12&z=5000"), {node: "I12"});
  assert.deepEqual(parseGraphHash(""), {});
});

check("hash serialises with rounding and round-trips", () => {
  const hash = formatGraphHash({graph: "institutions", node: "I19820366", zoom: 0.123456789, x: 0.5, y: 0.25});
  assert.equal(hash, "#g=institutions&n=I19820366&z=0.1235&x=0.5&y=0.25");
  assert.deepEqual(parseGraphHash(hash), {graph: "institutions", node: "I19820366", zoom: 0.1235, x: 0.5, y: 0.25});
  assert.equal(formatGraphHash({graph: "x", node: "a b"}), "");
  assert.equal(formatGraphHash({}), "");
});

check("manifest note reads a string or an is / is_not object", () => {
  assert.equal(noteText("plain"), "plain");
  assert.equal(noteText({is: "A graph.", is_not: "Not a measure."}), "A graph. Not a measure.");
  assert.equal(noteText(null), "");
});

check("works wording and OpenAlex links", () => {
  assert.equal(formatWorks(1), "1 work");
  assert.equal(formatWorks(2970), "2,970 works");
  assert.equal(openAlexUrl("A5023220319"), "https://openalex.org/A5023220319");
  assert.equal(openAlexUrl("../x"), null);
});

check("hash prefix keeps the viewer keys apart from the page's own keys", () => {
  assert.equal(hashPrefixOk("gv."), true);
  assert.equal(hashPrefixOk(""), true);
  assert.equal(hashPrefixOk("gv.<x>"), false);
  const page = "#scope=cont%3AEurope&view=network&gv.g=authors&gv.n=A5023220319&gv.z=0.25";
  assert.deepEqual(parseGraphHash(page, "gv."), {graph: "authors", node: "A5023220319", zoom: 0.25});
  assert.deepEqual(parseGraphHash(page), {});
  // Writing replaces only the viewer's keys and keeps scope= and view=.
  const written = formatGraphHash({graph: "institutions", node: "I19820366", zoom: 0.5, x: 0.1, y: 0.2}, "gv.", page);
  assert.equal(written, "#scope=cont%3AEurope&view=network&gv.g=institutions&gv.n=I19820366&gv.z=0.5&gv.x=0.1&gv.y=0.2");
  assert.deepEqual(parseGraphHash(written, "gv."), {graph: "institutions", node: "I19820366", zoom: 0.5, x: 0.1, y: 0.2});
  // An empty state drops only the viewer's keys; with no prefix the viewer keys are the bare names.
  assert.equal(formatGraphHash({}, "gv.", page), "#scope=cont%3AEurope&view=network");
  assert.equal(formatGraphHash({graph: "authors"}, "", "#scope=world&g=institutions"), "#scope=world&g=authors");
});

check("export rows: only the graph's GEXF and GraphML files, plain names, GEXF first", () => {
  const manifest = {files: [
    {file: "authors.graphml.gz", format: "graphml", graph: "authors", bytes: 1114768},
    {file: "institutions.graphml.gz", format: "graphml", graph: "institutions", bytes: 1159056},
    {file: "institutions.gexf.gz", format: "gexf", graph: "institutions", bytes: 1327908},
    {file: "../evil.gexf", format: "gexf", graph: "institutions", bytes: 1},
    {file: "california_network.gexf", format: "gexf"}
  ]};
  assert.deepEqual(exportFiles(manifest, "institutions"), [
    {file: "institutions.gexf.gz", format: "gexf", label: "GEXF", bytes: 1327908},
    {file: "institutions.graphml.gz", format: "graphml", label: "GraphML", bytes: 1159056}
  ]);
  assert.deepEqual(exportFiles(manifest, "other"), []);
  assert.deepEqual(exportFiles(null, "authors"), []);
});

const worksJson = {
  graph: "works",
  nodes: {
    fields: ["id", "title", "year", "cited_by_count", "embedding_quality", "community"],
    rows: [
      ["W1", "Microplastics in soil", 2019, 120, "ok", 0],
      ["W2", "Plastique en mer", 2011, 4, "low", 1],
      ["W3", "Plastic litter on beaches", 2015, 40, "ok", 0]
    ]
  },
  edges: {fields: ["source", "target", "weight"], rows: [[0, 1, 0.912], [0, 2, 0.8]]}
};

check("works: graph name, file keys and the works manifest path", () => {
  assert.equal(graphName("works"), "works");
  assert.equal(graphFileKey("works", true), "works_phone");
  assert.equal(graphFileKey("works", false), "works");
  assert.equal(manifestPathFor("works"), "graphs/works_manifest.json");
  assert.equal(manifestPathFor("authors"), "graphs/graphs_manifest.json");
  assert.equal(manifestPathFor("institutions"), "graphs/graphs_manifest.json");
});

check("manifest note for each graph reads its own manifest field", () => {
  assert.equal(manifestNoteFor("works", {what_this_is: "Works note."}), "Works note.");
  assert.equal(manifestNoteFor("authors", {author_graph: {what_this_is_and_is_not: {is: "A.", is_not: "B."}}}), "A. B.");
  assert.equal(manifestNoteFor("institutions", {what_this_is_and_is_not: "Inst note."}), "Inst note.");
  assert.equal(manifestNoteFor("works", null), "");
});

check("works rows load as nodes: title becomes the name, quality and year are kept", () => {
  const nodes = nodesFromRows(worksJson);
  assert.equal(nodes[1].id, "W2");
  assert.equal(nodes[1].name, "Plastique en mer");
  assert.equal(nodes[1].embedding_quality, "low");
  assert.equal(nodes[1].year, 2011);
  assert.equal(nodes[1].cited_by_count, 4);
  const edges = edgesFromRows(worksJson, nodes.length);
  assert.deepEqual(edges[0], {source: 0, target: 1, weight: 0.912});
});

check("works dots size by links, other graphs by works", () => {
  const nodes = nodesFromRows(worksJson);
  const adjacency = buildAdjacency(edgesFromRows(worksJson, nodes.length), nodes.length);
  nodes.forEach((node) => { node.links = adjacency[node.index].length; });
  assert.equal(sizeValue(nodes[0], "works"), 2);
  assert.equal(sizeValue(nodes[1], "works"), 1);
  assert.equal(sizeValue(nodes[0], "institutions"), 0);
  assert.equal(maxWorks(nodes, "works"), 2);
  assert.equal(maxWorks(nodes), 0);
  assert.deepEqual([...labelIndices(nodes, 1, "works")], [0]);
});

check("works table sorts by citations and by year", () => {
  const nodes = nodesFromRows(worksJson);
  assert.deepEqual(sortNodes(nodes, "cited", "desc").map((n) => n.id), ["W1", "W3", "W2"]);
  assert.deepEqual(sortNodes(nodes, "year", "asc").map((n) => n.id), ["W2", "W3", "W1"]);
});

check("works hash selects the works graph and keeps the page's keys", () => {
  assert.deepEqual(parseGraphHash("#gv.g=works&gv.n=W1", "gv."), {graph: "works", node: "W1"});
  assert.deepEqual(parseGraphHash("#g=works"), {graph: "works"});
});

// Works view controls. Defaults come from the data; null years are ignored when the range is set.
const yearNodes = [
  {index: 0, year: 2019}, {index: 1, year: null}, {index: 2, year: 2011}, {index: 3, year: 2015}
];

check("works filter defaults: the data's top count and year range, null years ignored", () => {
  assert.deepEqual(worksFilterDefaults(yearNodes), {top: 4, yearMin: 2011, yearMax: 2019});
  assert.deepEqual(worksFilterDefaults([{index: 0, year: null}]), {top: 1, yearMin: null, yearMax: null});
  assert.deepEqual(topSteps(15000), [500, 1000, 2000, 5000, 10000, 15000]);
  assert.deepEqual(topSteps(5000), [500, 1000, 2000, 5000]);
  assert.deepEqual(topSteps(3000), [500, 1000, 2000, 3000]);
  assert.deepEqual(topSteps(0), []);
});

const worksDefaults = {top: 15000, yearMin: 2000, yearMax: 2020};

check("works filter clamps top to the nearest step and years to the data range", () => {
  assert.equal(normaliseWorksFilter({top: 1234}, worksDefaults).top, 1000);
  assert.equal(normaliseWorksFilter({top: 100}, worksDefaults).top, 500);
  assert.equal(normaliseWorksFilter({top: 99999}, worksDefaults).top, 15000);
  assert.equal(normaliseWorksFilter({top: "abc"}, worksDefaults).top, 15000);
  assert.deepEqual(normaliseWorksFilter({yearMin: 1990, yearMax: 2100}, worksDefaults), {top: 15000, yearMin: 2000, yearMax: 2020});
  assert.equal(normaliseWorksFilter({yearMin: 2010.4}, worksDefaults).yearMin, 2010);
  assert.equal(normaliseWorksFilter({yearMin: null}, worksDefaults).yearMin, 2000);
});

check("works filter hash round trip keeps other keys and leaves out defaults", () => {
  const state = {top: 2000, yearMin: 2005, yearMax: 2010};
  const hash = formatWorksFilter(state, "gv.", "#g=works&gv.n=W1", worksDefaults);
  assert.equal(hash, "#g=works&gv.n=W1&gv.top=2000&gv.y0=2005&gv.y1=2010");
  assert.deepEqual(parseWorksFilter(hash, "gv.", worksDefaults), state);
  assert.equal(formatWorksFilter(worksDefaults, "gv.", "#g=works&gv.n=W1", worksDefaults), "#g=works&gv.n=W1");
  assert.equal(formatWorksFilter(worksDefaults, "gv.", "#gv.top=2000&gv.y0=2005", worksDefaults), "");
  assert.equal(formatWorksFilter({top: 2000, yearMin: null, yearMax: 2010}, "", ""), "#top=2000&y1=2010");
  assert.deepEqual(parseWorksFilter("#top=1&y0=abc", "", worksDefaults), {top: 500, yearMin: 2000, yearMax: 2020});
});

// 1200 works: every 7th has no year; the others run 2000 to 2009 (index order is citation order).
const gridNodes = Array.from({length: 1200}, (_, i) => ({index: i, id: `W${i}`, year: i % 7 === 0 ? null : 2000 + (i % 10)}));
const indices = (set) => [...set].sort((a, b) => a - b);
const expectedWorks = (top, from, to) => gridNodes
  .filter((n) => n.index < top && n.year !== null && n.year >= from && n.year <= to)
  .map((n) => n.index);

check("visible works: top only (null years shown on the full range), years only, both", () => {
  const full = worksFilterDefaults(gridNodes);
  assert.deepEqual([full.top, full.yearMin, full.yearMax], [1200, 2000, 2009]);
  const topOnly = visibleWorks(gridNodes, {top: 1000, yearMin: 2000, yearMax: 2009});
  assert.equal(topOnly.size, 1000);
  assert.ok(topOnly.has(0) && topOnly.has(999) && !topOnly.has(1000));
  assert.deepEqual(indices(visibleWorks(gridNodes, {top: 1200, yearMin: 2003, yearMax: 2004})), expectedWorks(1200, 2003, 2004));
  assert.deepEqual(indices(visibleWorks(gridNodes, {top: 500, yearMin: 2003, yearMax: 2004})), expectedWorks(500, 2003, 2004));
});

check("visible works: null-year works are hidden once the year range is narrowed", () => {
  const full = visibleWorks(gridNodes, {top: 1200, yearMin: 2000, yearMax: 2009});
  assert.equal(full.size, 1200);
  assert.ok(full.has(0));
  const narrowed = visibleWorks(gridNodes, {top: 1200, yearMin: 2000, yearMax: 2008});
  assert.ok(!narrowed.has(0));
  assert.ok([...narrowed].every((i) => gridNodes[i].year !== null));
});

// Focus (ego) view helpers. A hub (0) with 40 co-authors weighted 40..1, plus a ring of links among 1..5
// and a second hub (1) with 60 further co-authors of its own.
const focusCount = 110;
const focusRows = [];
for (let i = 1; i <= 40; i += 1) focusRows.push({source: 0, target: i, weight: 41 - i});
for (let i = 1; i < 5; i += 1) focusRows.push({source: i, target: i + 1, weight: 3});
for (let i = 41; i < 101; i += 1) focusRows.push({source: 1, target: i, weight: 101 - i});
for (let i = 101; i < 110; i += 1) focusRows.push({source: 2, target: i, weight: 1});
const focusAdj = buildAdjacency(focusRows, focusCount);

check("focus: ego selection is the author plus the 30 strongest co-authors", () => {
  const {indices} = egoSelection(focusAdj, 0);
  assert.equal(indices.length, 1 + FOCUS.coAuthors);
  assert.deepEqual(indices.slice(0, 4), [0, 1, 2, 3]);
  assert.ok(!indices.includes(35));
  assert.deepEqual(egoSelection(focusAdj, 999).indices, []);
});

check("focus: links among the chosen nodes only, each once", () => {
  const edges = focusEdges(focusAdj, [0, 1, 2, 3, 100]);
  assert.deepEqual(edges.map((e) => e.slice(0, 2).join("-")), ["0-1", "0-2", "0-3", "1-2", "1-100", "2-3"]);
  assert.equal(edges.find((e) => e[0] === 1 && e[1] === 2)[2], 3);
});

check("focus: expansion adds the strongest unseen co-authors and respects the cap", () => {
  const ego = egoSelection(focusAdj, 0).indices;
  const grown = expandSelection(focusAdj, ego, 1);
  assert.equal(grown.added.length, FOCUS.coAuthors);
  assert.ok(grown.added.every((i) => i >= 41 || i === 0));
  assert.equal(grown.added[0], 41);
  assert.equal(new Set(grown.indices).size, grown.indices.length);
  assert.equal(grown.capped, false);
  const tight = expandSelection(focusAdj, ego, 1, {cap: 40});
  assert.equal(tight.indices.length, 40);
  assert.equal(tight.capped, true);
  const none = expandSelection(focusAdj, ego, 2, {limit: 30});
  assert.ok(none.added.length >= 9);
});

check("focus: start positions are deterministic, centred and distinct", () => {
  const a = startPositions(45);
  const b = startPositions(45);
  assert.deepEqual(a, b);
  assert.deepEqual(a[0], {x: 0, y: 0});
  assert.equal(new Set(a.map((p) => `${p.x.toFixed(6)},${p.y.toFixed(6)}`)).size, 45);
  assert.ok(a.slice(1, 31).every((p) => Math.abs(Math.hypot(p.x, p.y) - 1) < 1e-9));
});

check("focus: default mode, prompt list and hash keys", () => {
  assert.equal(defaultMode("authors", 20000, false), "communities");
  assert.equal(defaultMode("authors", 20000, false, true), "focus");
  assert.equal(defaultMode("authors", 400, false), "whole");
  assert.equal(defaultMode("authors", 400, true), "communities");
  assert.equal(defaultMode("institutions", 20000, true), "whole");
  const nodes = Array.from({length: 15}, (_, i) => ({index: i, links: i % 5, works: i}));
  const top = mostConnected(nodes);
  assert.equal(top.length, FOCUS.prompt);
  assert.equal(top[0].links, 4);
  const hash = formatHashFocus({graph: "authors", node: "A1", mode: "focus", focus: "A2"}, "gv.");
  assert.deepEqual(parseGraphHash(hash, "gv."), {graph: "authors", node: "A1", mode: "focus", focus: "A2"});
  assert.equal(parseGraphHash("#gv.m=bogus", "gv.").mode, undefined);
});

check("focus: layout stretches to the stage aspect, capped, deterministic", () => {
  const square = [{x: 0, y: 0}, {x: 2, y: 2}, {x: 1, y: 1}];
  const wide = stretchToAspect(square, 2);
  assert.deepEqual(wide.map((p) => p.x), [-1, 3, 1]);
  assert.deepEqual(wide.map((p) => p.y), [0, 2, 1]);
  const capped = stretchToAspect(square, 10);
  assert.equal(capped[1].x - capped[0].x, 5);
  assert.deepEqual(stretchToAspect(square, 10), capped);
  assert.deepEqual(stretchToAspect([{x: 1, y: 1}], 2), [{x: 1, y: 1}]);
});

check("focus: expanded authors round-trip through the hash, capped and validated", () => {
  const hash = formatHashFocus({graph: "authors", mode: "focus", focus: "A2", expanded: ["A3", "bad id", "A4"]}, "gv.");
  assert.equal(parseGraphHash(hash, "gv.").expanded.join(","), "A3,A4");
  const many = Array.from({length: 40}, (_, i) => `A${i}`);
  assert.equal(parseGraphHash(formatHashFocus({graph: "authors", expanded: many}), "").expanded.length, 20);
});

// Communities 0 (a, b, c), 1 (d, e) and 2 (f), with weighted edges inside and between them.
function communityFixture() {
  const rows = [["a", "Ann Rochman", "CA", 5, 0], ["b", "Bo Lee", "CA", 4, 0], ["c", "Cy Diaz", "MX", 3, 0],
    ["d", "Di Wu", "CN", 9, 1], ["e", "Ed Poe", "CN", 2, 1], ["f", "Flo Ng", null, 1, 2]];
  const nodes = nodesFromRows({nodes: {fields: ["id", "display_name", "country_code", "works", "community"], rows}});
  const edges = [[0, 1, 4], [1, 2, 1], [3, 4, 2], [0, 3, 3], [2, 3, 2], [4, 5, 7]]
    .map(([source, target, weight]) => ({source, target, weight}));
  return {nodes, adjacency: buildAdjacency(edges, nodes.length)};
}

check("communities: aggregation ranks by size, picks the hub and country, rolls up the rest", () => {
  const {nodes, adjacency} = communityFixture();
  const all = communityAggregate(nodes, adjacency, {top: 2});
  assert.deepEqual(all.communities.map((c) => [c.id, c.size]), [[0, 3], [1, 2]]);
  assert.deepEqual(all.rest, {communities: 1, authors: 1});
  const [first, second] = all.communities;
  assert.equal(first.hubName, "Bo Lee");  // inside weighted degree: Bo 5, Ann 4, Cy 1
  assert.deepEqual(first.members, [1, 0, 2]);
  assert.deepEqual(first.countries, [{code: "CA", count: 2}, {code: "MX", count: 1}]);
  assert.equal(second.country, "CN");
  assert.equal(second.hubName, "Di Wu");
  assert.deepEqual(communityAggregate(nodes, adjacency, {top: 2}), all);
  assert.equal(communityAggregate(nodes, adjacency).rest.communities, 0);
});

check("communities: links sum the weights between communities, top-k keeps the strongest", () => {
  const {nodes, adjacency} = communityFixture();
  const {links} = communityAggregate(nodes, adjacency);
  assert.deepEqual(links, [[0, 1, 5], [1, 2, 7]]);  // 0-1: 3 + 2; 1-2: 7
  assert.equal(communityAggregate(nodes, adjacency, {top: 2}).links.length, 1);
  const many = [[0, 1, 9], [0, 2, 8], [0, 3, 7], [0, 4, 6], [1, 2, 1]];
  const kept = topCommunityLinks(many, 3);
  // 0-4 is outside community 0's top three but is community 4's only link, so it stays.
  assert.deepEqual(kept.map((l) => `${l[0]}-${l[1]}`), ["0-1", "0-2", "0-3", "0-4", "1-2"]);
  const tight = topCommunityLinks([[0, 1, 5], [0, 2, 4], [0, 3, 3], [1, 2, 2], [1, 3, 1], [2, 3, 1]], 1);
  assert.deepEqual(tight.map((l) => `${l[0]}-${l[1]}`), ["0-1", "0-2", "0-3"]);
  assert.deepEqual(topCommunityLinks([], 3), []);
});

check("communities: labels, spiral start and hidden ids", () => {
  const {nodes, adjacency} = communityFixture();
  const {communities} = communityAggregate(nodes, adjacency);
  assert.equal(communities[0].label, "Lee · CA · 3 authors");
  assert.equal(communities[2].label, "Ng · 1 author");
  assert.equal(communityLabel({hubName: "", country: "NL", size: 529}), "NL · 529 authors");
  const start = communityStart(150);
  assert.deepEqual(communityStart(150), start);
  assert.equal(new Set(start.map((p) => `${p.x.toFixed(6)},${p.y.toFixed(6)}`)).size, 150);
  assert.ok(Math.hypot(start[0].x, start[0].y) < Math.hypot(start[149].x, start[149].y));
  assert.deepEqual([...communityHiddenIds(nodes, 1)].sort(), ["a", "b", "c", "f"]);
  assert.equal(COMMUNITIES.top, 150);
  assert.equal(COMMUNITIES.linksPer, 3);
});

check("communities: hash keys m=communities and c=<id> round-trip", () => {
  const hash = formatHashFocus({graph: "authors", mode: "communities", community: 12}, "gv.");
  assert.deepEqual(parseGraphHash(hash, "gv."), {graph: "authors", mode: "communities", community: 12});
  assert.equal(parseGraphHash("#gv.c=abc", "gv.").community, undefined);
  assert.equal(parseGraphHash("#gv.c=-1", "gv.").community, undefined);
  assert.equal(parseGraphHash("#gv.m=whole&gv.c=0", "gv.").community, 0);
  assert.equal(formatHashFocus({graph: "authors", mode: "whole", community: 3}, "gv.", "#scope=world"), "#scope=world&gv.g=authors&gv.m=whole&gv.c=3");
  assert.equal(defaultMode("authors", 20000, false), "communities");
});


check("communities: openness and partners come from all loaded links", () => {
  const {nodes, adjacency} = communityFixture();
  const {communities, links} = communityAggregate(nodes, adjacency);
  // Community 0: inside a-b 4 and b-c 1 (5), outside a-d 3 and c-d 2 (5): openness 0.5.
  assert.equal(communities[0].openness, 0.5);
  // Community 1: inside d-e 2; outside 5 (to 0) and 7 (to 2): 12 / 14.
  assert.ok(Math.abs(communities[1].openness - 12 / 14) < 1e-9);
  assert.equal(communities[2].openness, 1);
  assert.deepEqual(communityPartners(links, 1), [{rank: 2, weight: 7}, {rank: 0, weight: 5}]);
  assert.deepEqual(communityPartners(links, 1, 1), [{rank: 2, weight: 7}]);
  assert.equal(communities[0].dominant, true);  // CA is 2 of 3 authors
  assert.equal(communities[2].dominant, false);  // no country recorded
});

check("bridges: country, community and participation measures", () => {
  const {nodes, adjacency} = communityFixture();
  const measures = bridgeAll(nodes, adjacency);
  // Cy (index 2): co-authors Bo (CA, community 0, weight 1) and Di (CN, community 1, weight 2).
  assert.equal(measures[2].countries, 2);
  assert.equal(measures[2].communities, 2);
  assert.ok(Math.abs(measures[2].participation - (1 - (1 / 9 + 4 / 9))) < 1e-9);
  assert.equal(measures[2].otherCountryShare, 1);  // Cy is MX: both co-authors are in other countries
  // Ann (index 0): Bo in community 0 (4), Di in community 1 (3).
  assert.ok(Math.abs(measures[0].participation - (1 - (16 + 9) / 49)) < 1e-9);
  assert.ok(Math.abs(measures[0].otherCountryShare - 3 / 7) < 1e-9);
  // Ed (index 4): co-authors Di (CN) and Flo (no country): share is of known countries only.
  assert.equal(measures[4].otherCountryShare, 0);
  assert.equal(measures[5].otherCountryShare, null);  // Flo has no country
  assert.equal(measures[5].participation, 0);
  // Shared works abroad: Di 5, Ann 3, Cy 3 (Ann has more works), Bo 1, Ed 0, Flo 0.
  assert.deepEqual(measures.map((m) => m.abroad), [3, 1, 3, 5, 0, 0]);
  assert.deepEqual(bridgeAuthors(nodes, measures, 6, "abroad", 1), [3, 0, 2, 1, 4, 5]);
  assert.deepEqual(bridgeAuthors(nodes, measures, 3, "spread", 1), [0, 2, 3]);  // 0.49, 0.44, 0.41
  assert.deepEqual(bridgeAuthors(nodes, measures), []);  // nobody has 10 co-authors
  assert.equal(BRIDGES.minLinks, 10);
  assert.equal(bridgeScale(nodes, measures, 3, 1), 3);
  assert.equal(bridgeSentence(measures[0]), "Co-authors in 2 countries; 43% of shared works with other countries.");
  assert.equal(bridgeSentence({links: 0}), "No co-authors in this graph.");
  assert.equal(bridgeSentence({links: 2, countries: 1, otherCountryShare: null}), "Co-authors in 1 country.");
});

check("bridges: colours, continents and the openness fill", () => {
  assert.equal(continentOf("US"), "North America");
  assert.equal(continentOf("de"), "Europe");
  assert.equal(continentOf("ZA"), "Africa");
  assert.equal(continentOf("BR"), "South America");
  assert.equal(continentOf("NZ"), "Oceania");
  assert.equal(continentOf("XX"), null);
  assert.equal(continentColour("XX"), OTHER);
  assert.notEqual(continentColour("US"), continentColour("DE"));
  assert.equal(new Set(CONTINENTS.map((c) => continentColour({Europe: "FR", "North America": "US", Asia: "JP", Africa: "KE", "South America": "AR", Oceania: "AU"}[c]))).size, 6);
  assert.equal(bridgeColour(40, 40), SECONDARY[1].toLowerCase());
  assert.equal(bridgeColour(400, 40), SECONDARY[1].toLowerCase());
  assert.notEqual(bridgeColour(0, 40), bridgeColour(40, 40));
  assert.equal(blendColour("#000000", "#ffffff", 0.5), "#808080");
  assert.equal(opennessFill("#0072B2", 1), "#0072b2");
  assert.notEqual(opennessFill("#0072B2", 0), opennessFill("#0072B2", 1));
});

check("summary: shares inside a country and a community, silo authors", () => {
  const {nodes, adjacency} = communityFixture();
  const s = networkSummary(nodes, adjacency, 0.83);
  // Weights: a-b 4 (CA/CA, same community), b-c 1 (CA/MX), d-e 2 (CN/CN, same), a-d 3 (CA/CN), c-d 2 (MX/CN), e-f 7 (CN/none).
  assert.equal(s.linkWeight, 19);
  assert.ok(Math.abs(s.insideCommunity - 7 / 19) < 1e-9);
  assert.ok(Math.abs(s.insideCountry - 6 / 12) < 1e-9);  // known pairs: 4+1+2+3+2 = 12; same country 4+2
  assert.equal(s.siloAuthors, 0);
  assert.equal(s.modularity, 0.83);
  assert.equal(networkSummary(nodes, adjacency).modularity, null);
  const lines = summaryLines(s);
  assert.equal(lines[0], "50% of shared works stay inside one country.");
  assert.ok(lines.at(-1).includes("0.83"));
  assert.equal(defaultMode("authors", 20000, false), "communities");
  assert.equal(defaultMode("authors", 20000, false, true), "focus");
  assert.equal(defaultMode("authors", 400, false, true), "whole");
  assert.equal(defaultMode("authors", 400, true), "communities");
});


check("communities: continent layout clumps each continent around its own anchor", () => {
  const countries = ["US", "DE", "FR", "CN", "JP", "US", "BR", "ZZ", "AU", "KE", "GB", "IN"];
  const communities = countries.map((country, rank) => ({country, rank}));
  const a = continentLayout(communities, 1.6);
  assert.deepEqual(continentLayout(communities, 1.6), a);
  assert.equal(a.positions.length, 12);
  assert.ok(a.positions.every((p) => Number.isFinite(p.x) && Number.isFinite(p.y)));
  assert.deepEqual(a.anchors.map((x) => x.name).sort(), ["Africa", "Asia", "Europe", "North America", "Oceania", "Other", "South America"]);
  const europe = a.anchors.find((x) => x.name === "Europe");
  const asia = a.anchors.find((x) => x.name === "Asia");
  assert.ok(asia.x - europe.x > 3, "continents sit far apart");
  const near = (index, anchor) => Math.hypot(a.positions[index].x - anchor.x, a.positions[index].y - anchor.y);
  assert.ok(near(1, europe) < 1 && near(2, europe) < 1 && near(10, europe) < 1);  // DE, FR, GB
  assert.ok(near(3, europe) > 3);  // CN is not near Europe
  const wide = continentLayout(communities, 2.4).anchors.find((x) => x.name === "Asia").x;
  assert.ok(wide > asia.x);  // a wider stage spreads the anchors
});


// Author among the communities: community ids are opaque (numbers here, strings in one check).
const ringNodes = (communities) => communities.map((community, index) => ({index, id: `A${index}`, name: `Author ${index}`, community, works: 1, country: "US"}));
const ringAdjacency = (count, edges) => buildAdjacency(edges.map(([source, target, weight]) => ({source, target, weight})), count);

check("authorCommunityShare splits shared works by co-author community", () => {
  const nodes = ringNodes([0, 0, 1, 1, 2, null]);
  const adjacency = ringAdjacency(6, [[0, 1, 6], [0, 2, 3], [0, 3, 1], [0, 4, 1], [0, 5, 1]]);
  const share = authorCommunityShare(nodes, adjacency, 0);
  assert.equal(share.total, 12);
  assert.equal(share.unassigned, 1);
  assert.deepEqual(share.shares.map((x) => [x.community, x.weight, x.authors]), [[0, 6, 1], [1, 4, 2], [2, 1, 1]]);
  assert.equal(share.own.community, 0);
  assert.equal(share.own.share, 0.5);
  assert.equal(authorCommunityShare(nodes, adjacency, 2).own.weight, 0, "no co-author in their own community");
  assert.equal(authorCommunityShare(nodes, ringAdjacency(6, []), 0).total, 0);
});

check("authorCommunityLinks keeps drawn partner communities and sums the rest", () => {
  const nodes = ringNodes([0, 0, 1, 1, 2, 3]);
  const adjacency = ringAdjacency(6, [[0, 1, 6], [0, 2, 3], [0, 3, 1], [0, 4, 2], [0, 5, 4]]);
  const share = authorCommunityShare(nodes, adjacency, 0);
  const rankOf = new Map([[0, 0], [1, 1], [3, 2]]);  // community 2 is not drawn
  const out = authorCommunityLinks(share, rankOf);
  assert.equal(out.from, 0);
  assert.deepEqual(out.links.map((x) => [x.community, x.rank, x.weight]), [[1, 1, 4], [3, 2, 4]]);
  assert.deepEqual(out.undrawn, {communities: 1, weight: 2});
  assert.equal(authorCommunityLinks(share, new Map([[1, 0]])).from, null);
});

check("communityShareSentence names the home community and the ties, in plain words", () => {
  const nodes = ringNodes([0, 0, 1, 2, 3, 4, 5]);
  const inside = authorCommunityShare(nodes, ringAdjacency(7, [[0, 1, 8], [0, 2, 2]]), 0);
  const label = (id) => `C${id}`;
  assert.equal(communityShareSentence(inside, label), "Works mostly inside C0 (80%), with ties to C1 (20%).");
  const spread = authorCommunityShare(nodes, ringAdjacency(7, [[0, 1, 2], [0, 2, 3], [0, 3, 3], [0, 4, 3], [0, 5, 3], [0, 6, 1]]), 0);
  const text = communityShareSentence(spread, label, {limit: 2});
  assert.ok(text.startsWith("Works mostly outside C0: 13% of shared works are inside it, with ties to C1"), text);
  assert.ok(text.endsWith("and 3 more."), text);
  assert.equal(communityShareSentence(authorCommunityShare(nodes, ringAdjacency(7, []), 0), label),
    "No co-authors in this graph, so there is no community to compare.");
  const only = authorCommunityShare(nodes, ringAdjacency(7, [[0, 1, 4]]), 0);
  assert.equal(communityShareSentence(only, label), "Works mostly inside C0 (100%), with no ties to other communities.");
});

check("communityShortLabel drops the size and works with string community ids", () => {
  assert.equal(communityShortLabel({id: 3, hubName: "Chelsea M. Rochman", country: "CA"}), "Rochman · CA");
  assert.equal(communityShortLabel({id: 3, hubName: "", country: null}), "Community 4");
  const nodes = ringNodes(["x", "x", "y"]);
  const share = authorCommunityShare(nodes, ringAdjacency(3, [[0, 1, 1], [0, 2, 1]]), 0);
  assert.deepEqual(share.shares.map((x) => x.community), ["x", "y"]);
  assert.equal(authorCommunityLinks(share, new Map([["x", 0], ["y", 1]])).links[0].community, "y");
});

check("shareSegments sums to one and folds the tail into one segment", () => {
  const nodes = ringNodes([0, 1, 2, 3, 4, null]);
  const share = authorCommunityShare(nodes, ringAdjacency(6, [[0, 1, 5], [0, 2, 4], [0, 3, 3], [0, 4, 2], [0, 5, 1]]), 0);
  const segments = shareSegments(share, 2);
  assert.deepEqual(segments.map((x) => x.community), [1, 2, null]);
  assert.ok(Math.abs(segments.reduce((sum, x) => sum + x.share, 0) - 1) < 1e-9);
  assert.deepEqual(shareSegments(authorCommunityShare(nodes, ringAdjacency(6, []), 0)), []);
});

check("ropeStep pulls only stretched neighbours back to their starting distance", () => {
  const points = new Map([["a", {x: 10, y: 0}], ["n1", {x: 0, y: 0}], ["n2", {x: 9.5, y: 0}]]);
  const links = [{key: "n1", rest: 4}, {key: "n2", rest: 4}];
  const first = ropeStep(points, "a", links, 0.5);
  assert.equal(first, 3);  // n1 is 10 away, 6 too far, half of it is 3
  assert.deepEqual(points.get("n1"), {x: 3, y: 0});
  assert.deepEqual(points.get("n2"), {x: 9.5, y: 0}, "a close neighbour does not move");
  for (let i = 0; i < 60; i += 1) ropeStep(points, "a", links, 0.5);
  assert.ok(Math.abs(points.get("n1").x - 6) < 1e-6, "settles at the rest distance");
  assert.equal(ropeStep(points, "missing", links), 0);
});

check("fitPointsToBox keeps a re-drawn subset inside the box it filled before", () => {
  const box = {minX: 10, maxX: 20, minY: 0, maxY: 5};
  const out = fitPointsToBox([{x: -100, y: -100}, {x: 100, y: -90}, {x: 0, y: 100}], box);
  const fitted = pointsBox(out);
  assert.ok(fitted.minX >= 10 - 1e-9 && fitted.maxX <= 20 + 1e-9 && fitted.minY >= -1e-9 && fitted.maxY <= 5 + 1e-9);
  assert.ok(Math.abs((fitted.minX + fitted.maxX) / 2 - 15) < 1e-9 && Math.abs((fitted.minY + fitted.maxY) / 2 - 2.5) < 1e-9);
  assert.deepEqual(fitPointsToBox([{x: 3, y: 3}], box), [{x: 15, y: 2.5}]);
  assert.deepEqual(fitPointsToBox([], box), []);
});

check("layoutSubset takes what is in view, falls back to all, and caps by size", () => {
  const pts = [{key: "a", x: 10, y: 10, size: 1}, {key: "b", x: 50, y: 50, size: 5}, {key: "c", x: 60, y: 20, size: 3},
    {key: "d", x: 900, y: 10, size: 9}];
  const inView = layoutSubset(pts, 100, 100);
  assert.deepEqual(inView.keys, ["b", "c", "a"]);
  assert.equal(inView.inViewport, true);
  assert.equal(layoutSubset(pts, 100, 100, {cap: 2}).capped, true);
  assert.deepEqual(layoutSubset(pts, 100, 100, {cap: 2}).keys, ["b", "c"]);
  const few = layoutSubset(pts, 20, 20);
  assert.equal(few.inViewport, false);
  assert.deepEqual(few.keys, ["d", "b", "c", "a"]);
});

check("selection styling greys distant nodes lighter and smaller than before", () => {
  assert.ok(SELECTION_STYLE.distantOpacity <= 0.06 && SELECTION_STYLE.distantSize <= 0.35);
  assert.equal(selectionNodeStyle({color: "#0072B2", size: 10}, "distant").zIndex, 0);
  assert.ok(selectionNodeStyle({color: "#0072B2", size: 10}, "neighbour", {forceLabel: false}).zIndex > 0);
});


console.log(`framework graph viewer runtime: ${passed} checks passed`);
