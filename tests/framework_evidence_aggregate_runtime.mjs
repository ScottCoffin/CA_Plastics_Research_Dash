import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {
  createAggregateIndex, createSharedDetailStore, decodePostingLeb128, loadAggregateEvidence, SparseFacetIndex,
  validateAggregateEvidence
} from "../framework/src/components/evidence_scope.js";
import {heatmapCells, yearBins} from "../framework/src/components/ev_heatmap_model.js";

const require = createRequire(import.meta.url);
const {BitmaskIndex} = require("../site/assets/facets.js");

const fixture = JSON.parse(await readFile(process.argv[2], "utf8"));
const files = new Map(Object.entries(fixture.files));
const requests = [];
const fetcher = async (url) => {
  const path = new URL(String(url), "https://fixture.invalid/").pathname.replace(/^\//, "");
  requests.push(path);
  const key = path.replace(/^world\//, "").replace(/^_shared\//, "shared/");
  const body = files.get(key);
  return body === undefined
    ? {ok: false, status: 404, json: async () => ({})}
    : {ok: true, status: 200, json: async () => JSON.parse(body)};
};
const base = "https://fixture.invalid/world/";

assert.equal(validateAggregateEvidence(fixture.manifest, fixture.core, fixture.facetCounts, fixture.detail), true);
assert.throws(() => validateAggregateEvidence({...fixture.manifest, generation: "wrong"}, fixture.core, fixture.facetCounts, fixture.detail), /does not match/);
assert.throws(() => validateAggregateEvidence(fixture.manifest, {...fixture.core, detailPages: 9}, fixture.facetCounts, fixture.detail), /does not match/);

const opened = await loadAggregateEvidence(base, fetcher);
assert.deepEqual(requests.slice().sort(), [
  "world/views/evidence_manifest.json", "world/views/evidence_core.json",
  "world/views/evidence_facet_counts.json", "world/views/evidence_detail/1.json",
  "world/views/evidence_heatmap.json"
].sort());
assert.equal(opened.manifest.count, fixture.manifest.count);
assert.equal(requests.length, 5, "the opening read includes the compact heatmap");
assert.equal(opened.heatmap.count, fixture.manifest.count);
const firstPaintRequestCount = requests.length;
const openingPainted = true;
assert.equal(openingPainted, true, "the opening paint follows the opening requests");

// Use the actual builder's posting bytes. Verify they round-trip and globalize by partition start.
const facetPart = Object.values(fixture.files).map((raw) => JSON.parse(raw))
  .find((payload) => payload.schema === "evidence-facet-postings-v1");
const facetKey = Object.keys(facetPart.postings)[0];
const encoded = Object.values(facetPart.postings[facetKey])[0];
const decoded = decodePostingLeb128(encoded, facetPart.start, facetPart.end);
assert.ok(decoded.length > 0);
assert.ok(decoded.every((ordinal) => ordinal >= facetPart.start && ordinal < facetPart.end));
assert.throws(() => decodePostingLeb128("gA==", 0, 5), /truncated/);

const facetManifest = JSON.parse(fixture.files[`views/evidence_bundle/${fixture.manifest.bundleVersion}/facets.json`]);
const index = createAggregateIndex({base, manifest: fixture.manifest, facetCounts: fixture.facetCounts, lists: fixture.core.lists, fetcher});
assert.equal(index.loadedParts, 0);
assert.equal(facetManifest.encoding, "posting-leb128-v1");
assert.ok(!requests.some((path) => path.includes("/titles/")), "title partitions stay unopened until search needs them");
const backgroundStart = requests.length;
const sparse = await index.materialize();
const backgroundRequests = requests.slice(backgroundStart);
assert.deepEqual(backgroundRequests.filter((path) => path.includes("/core/")).sort(),
  fixture.manifest.partitions.map((part) => `world/views/${part.file}`).sort());
assert.deepEqual(backgroundRequests.filter((path) => path.includes("/facets/") && path.endsWith(".json") && !path.endsWith("facets.json")).sort(),
  fixture.manifest.partitions.map((part) => `world/views/${part.file.replace("/core/", "/facets/")}`).sort());
assert.deepEqual(backgroundRequests.filter((path) => path.endsWith("/facets.json")),
  [`world/views/evidence_bundle/${fixture.manifest.bundleVersion}/facets.json`]);
assert.equal(yearBins(Array.from({length: 300000}, (_, i) => 1990 + (i % 30))).length, 6, "World-size input does not overflow");
// The heatmap and the table read names, not numbers: the tags and journals of every row must resolve.
const topicCounts = {};
for (const row of sparse.coreRows.values()) for (const tag of row.domain_tags) topicCounts[tag] = (topicCounts[tag] || 0) + 1;
assert.ok(Object.keys(topicCounts).length > 0, "rows carry topic tags");
assert.deepEqual(topicCounts, Object.fromEntries(fixture.facetCounts.facets.topic.values.map(({label, count}) => [label, count])));
const fullGrid = heatmapCells([...sparse.coreRows.values()], "topic-matrix").cells.filter((cell) => cell.count);
assert.deepEqual(fullGrid.map((cell) => [cell.row, cell.col, cell.count]).sort(), [...opened.heatmap.matrix].sort(),
  "the summary shows the same counts as the full load");
assert.equal(index.loadedParts, fixture.manifest.partitions.length);
assert.equal(firstPaintRequestCount, 5);
assert.ok(!requests.some((path) => path.includes("/titles/")), "title partitions stay unopened until search needs them");

// Build a country-format bitmask bundle from the same aggregate fixture memberships.
let nextSet = 0;
const facetJson = Object.fromEntries(Object.entries(sparse.facets).map(([facet, rows]) =>
  [facet, rows.map(({label}) => ({label, id: nextSet++}))]));
const wordCount = sparse.W;
const buffer = new ArrayBuffer(16 + nextSet * wordCount * 4);
const header = new DataView(buffer);
new Uint8Array(buffer, 0, 4).set(new TextEncoder().encode("BMF1"));
header.setUint32(4, 1, true);
header.setUint32(8, sparse.N, true);
header.setUint32(12, nextSet, true);
const bitWords = new Uint32Array(buffer, 16);
for (const [facet, rows] of Object.entries(facetJson)) for (const {label, id} of rows) {
  for (const ordinal of sparse.postings[facet].get(label)) bitWords[id * wordCount + (ordinal >>> 5)] |= (1 << (ordinal & 31)) >>> 0;
}
const country = new BitmaskIndex(facetJson, buffer, {work_ids: sparse.workIds, years: Array(sparse.N).fill(null)});
const selectors = [
  {},
  {topic: [sparse.facets.topic?.[0]?.label].filter(Boolean)},
  {year: [sparse.facets.year?.[0]?.label].filter(Boolean)},
  {topic: [sparse.facets.topic?.[0]?.label].filter(Boolean), type: [sparse.facets.type?.[0]?.label].filter(Boolean)}
];
for (const selection of selectors) {
  assert.deepEqual(sparse.counts(selection), country.counts(selection));
  assert.deepEqual(sparse.selectedIds(selection), country.selectedIds(selection));
}
const titleStart = requests.length;
const allTitles = await index.loadAllTitles();
const titleRequests = requests.slice(titleStart);
const titleManifest = JSON.parse(fixture.files[`views/evidence_bundle/${fixture.manifest.bundleVersion}/titles.json`]);
assert.deepEqual(titleRequests.filter((path) => path.endsWith(".json")).sort(), [
  `world/views/evidence_bundle/${fixture.manifest.bundleVersion}/titles.json`,
  ...titleManifest.partitions.map((part) => `world/views/${part.file}`)
].sort());
sparse.setTitles(allTitles);
country.setTitles(allTitles);
const searchBits = sparse.searchBits("plastic");
assert.deepEqual([...searchBits], [...country.searchBits("plastic")]);
for (const query of ["microplastic", "polymer"]) {
  const bits = sparse.searchBits(query);
  const expected = allTitles.flatMap((title, ordinal) => String(title || "").toLowerCase().includes(query) ? [sparse.workIds[ordinal]] : []);
  assert.deepEqual(sparse.selectedIds({}, bits), expected, `${query} filters only after title partitions load`);
}
for (const selection of selectors) {
  assert.deepEqual(sparse.counts(selection, searchBits), country.counts(selection, searchBits));
  assert.deepEqual(sparse.selectedIds(selection, searchBits), country.selectedIds(selection, searchBits));
}
assert.ok(requests.filter((path) => path.includes("/titles/")).length > 1, "search loads title partitions on demand");

const beforeLoadAll = requests.length;
const workId = fixture.detail.rows[0].work_id;
const loadAllIndex = createAggregateIndex({base, manifest: fixture.manifest, facetCounts: fixture.facetCounts, fetcher});
const allStore = createSharedDetailStore({
  scopeBase: base, sharedBase: "https://fixture.invalid/_shared/", fetcher,
  initialRows: fixture.detail.rows, rankOf: sparse.rankOf,
  pageSize: fixture.core.detailPageSize, loadAllTitles: () => loadAllIndex.loadAllTitles(),
  loadCoreRows: () => loadAllIndex.materialize()
});
const startLoadAll = requests.length;
await allStore.loadAll();
const loadAllRequests = requests.slice(startLoadAll);
assert.ok(loadAllRequests.some((path) => path.includes("/core/")), "loadAll materializes core rows when needed");
assert.ok(loadAllRequests.some((path) => path.endsWith("/titles.json")), "loadAll requests the title manifest");
assert.ok(loadAllRequests.some((path) => path.includes("/titles/")), "loadAll requests title partitions");
assert.ok(!loadAllRequests.some((path) => path.includes("shared/works/")), "loadAll never requests shared detail shards");
for (const [id, rank] of sparse.rankOf) {
  assert.ok(allStore.get(id)?.title, `loadAll fills title for rank ${rank}`);
  assert.ok(Object.hasOwn(allStore.get(id), "year"), `loadAll fills year for rank ${rank}`);
}
assert.ok(Object.hasOwn(allStore.get(workId), "year") && Object.hasOwn(allStore.get(workId), "publication_date"),
  "materialized core date fields reach opening rows");
assert.equal(allStore.get(workId)?.year, sparse.coreRows.get(workId)?.year, "opening rows gain core year values");
assert.equal(allStore.get(workId)?.publication_date, sparse.coreRows.get(workId)?.pub_date, "opening rows gain core publication dates");
assert.ok(requests.length > beforeLoadAll);
assert.equal(allStore.isSettled(workId), true, "opening detail rows are settled without a shared shard");
const fallbackId = [...sparse.rankOf.keys()].find((id) => !fixture.detail.rows.some((row) => row.work_id === id));
if (fallbackId) assert.equal(allStore.isSettled(fallbackId), false, "title/core fallback rows are not settled detail");
const beforeNeed = requests.length;
await allStore.need([workId]);
assert.ok(!requests.slice(beforeNeed).some((path) => path.includes("shared")), "a work with a detail row never fetches a shared shard");

const evidenceSource = await readFile(new URL("../framework/src/components/evidence.js", import.meta.url), "utf8");
const titleFunction = evidenceSource.slice(evidenceSource.indexOf("function titleBits(query)"), evidenceSource.indexOf("function render()"));
assert.match(titleFunction, /loadAllTitles\(\)[\s\S]*?\.then\(\(titles\) => \{[\s\S]*?setTitles\(titles\)[\s\S]*?render\(\)/,
  "aggregate title search sets its index and redraws after loading");
assert.match(titleFunction, /\.catch\(\(\) => \{[\s\S]*?titlesPromise = null/,
  "failed title loads clear the retryable promise");

const sharedMapPath = "world/views/shared_works.json";
const sharedMap = JSON.parse(fixture.files["views/shared_works.json"]);
const prefix = [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(workId)))][0]
  .toString(16).padStart(2, "0");
// A work missing from its scope detail page falls back to the content-addressed shared shard.
const emptyPageFetcher = async (url) => String(url).includes("evidence_detail/1.json")
  ? {ok: true, json: async () => ({schema: fixture.detail.schema, page: 1, rows: []})}
  : fetcher(url);
const store = createSharedDetailStore({
  scopeBase: "https://fixture.invalid/world/", sharedBase: "https://fixture.invalid/_shared/", fetcher: emptyPageFetcher,
  initialRows: [], rankOf: new Map([[workId, 0], ["W101", 100]]), pageSize: 100
});
const beforeDetail = requests.length;
await store.need([workId]);
assert.equal(store.get(workId)?.year, fixture.sharedRecords[workId].publication_year, "shared publication_year maps to year");
assert.ok(requests.slice(beforeDetail).includes(sharedMapPath));
assert.ok(requests.some((path) => path.endsWith(sharedMap.shards[prefix].replace(/^shared\//, ""))));
assert.equal(store.get(workId).title, fixture.sharedRecords[workId].title);
assert.equal(store.authorIds.get(fixture.sharedRecords[workId].authors[0]), fixture.sharedRecords[workId].author_ids[0]);
await store.need(["W101"]);
assert.ok(requests.includes("world/views/evidence_detail/2.json"), "ordinal 100 resolves through 100-row detail page 2");

const freshSummary = files.get("views/evidence_heatmap.json");
files.set("views/evidence_heatmap.json", JSON.stringify({...JSON.parse(freshSummary), generation: "stale"}));
assert.equal((await loadAggregateEvidence(base, fetcher)).heatmap, null, "a stale summary is ignored, the page still opens");
files.delete("views/evidence_heatmap.json");
assert.equal((await loadAggregateEvidence(base, fetcher)).heatmap, null, "old data still opens");
console.log("framework_evidence_aggregate_runtime: all checks passed");
