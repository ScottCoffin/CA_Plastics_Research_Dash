import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
import {createDetailStore, loadEvidenceCore, loadEvidenceTitles} from "../framework/src/components/evidence_scope.js";

const require = createRequire(import.meta.url);
const {BitmaskIndex} = require(fileURLToPath(new URL("../site/assets/facets.js", import.meta.url)));

const ids = ["W1", "W2", "W3", "W4", "W5", "W6"];
const core = {
  schema: "evidence-core-v1", count: ids.length, detailPageSize: 2, detailPages: 3, bundleVersion: "0123456789abcdef",
  lists: {journal: ["Journal"], type: ["article"], tag: ["topic", "matrix:water"], first_seen: []},
  work_id: ids, year: [2020, 2021, 2022, 2023, 2024, 2025],
  pub_date: [20200101, 20210101, 20220101, 20230101, 20240101, 20250101],
  cited_by_count: [0, 1, 2, 3, 4, 5], author_count: [1, 1, 1, 1, 1, 1],
  journal: [0, 0, 0, 0, 0, 0], type: [0, 0, 0, 0, 0, 0], flags: [16, 17, 4, 8, 32, 0],
  facet_tags: [[1], [], [], [], [], []], domain_tags: [[0], [], [], [], [], []], rank: [0, 1, 2, 3, 4, 5]
};
const detailPages = new Map([1, 2, 3].map((page) => [page, {
  schema: "evidence-detail-v1", page,
  rows: ids.slice((page - 1) * 2, page * 2).map((work_id) => ({work_id, title: `Title ${work_id}`, authors: ["Ada"], author_ids: ["A1"]}))
}]));
const requests = [];
let failPageTwo = true;
const originalFetch = globalThis.fetch;
globalThis.fetch = async (url) => {
  const path = String(url);
  requests.push(path);
  if (path.endsWith("evidence_core.json")) return {ok: true, json: async () => core};
  if (path.endsWith("facets.json")) return {ok: true, json: async () => ({})};
  if (path.endsWith("facets.bin")) {
    const bytes = new ArrayBuffer(16);
    const view = new DataView(bytes);
    new Uint8Array(bytes).set(new TextEncoder().encode("BMF1"));
    view.setUint32(4, 1, true); view.setUint32(8, ids.length, true); view.setUint32(12, 0, true);
    return {ok: true, arrayBuffer: async () => bytes};
  }
  const page = Number(path.match(/evidence_detail\/(\d+)\.json$/)?.[1]);
  if (page === 2 && failPageTwo) {
    failPageTwo = false;
    return {ok: false, status: 503, json: async () => ({})};
  }
  if (page) return {ok: true, json: async () => detailPages.get(page)};
  if (path.endsWith("works_detail.json")) return {ok: true, json: async () => ({works: ids.map((work_id) => ({work_id, title: `Full ${work_id}`}))})};
  if (path.endsWith("works_index.json")) return {ok: true, json: async () => ({work_ids: ids, titles: ids.map((id) => `Title ${id}`)})};
  return {ok: false, status: 404, json: async () => ({})};
};

try {
  const loadedCore = await loadEvidenceCore("views/evidence_core.json");
  const index = await BitmaskIndex.load("bundle/", {works: {work_ids: loadedCore.workIds, years: loadedCore.years, titles: null}});
  assert.equal(index.hasTitles, false);
  assert.throws(() => index.searchBits("test"), /titles are not loaded/);
  assert.deepEqual(new Set(requests), new Set(["views/evidence_core.json", "bundle/facets.json", "bundle/facets.bin"]));
  assert.equal(loadedCore.rows.get("W1").pub_date, "2020-01-01");
  assert.equal(loadedCore.rows.get("W1").plastic_related, true);
  index.setTitles(await loadEvidenceTitles("bundle/works_index.json", index.workIds));
  assert.equal(index.hasTitles, true);
  assert.equal(index.selectedIds({}, index.searchBits("title w1")).join(","), "W1");
  const beforeDefaultLoad = requests.length;
  const defaultIndex = await BitmaskIndex.load("bundle/");
  assert.equal(defaultIndex.hasTitles, true);
  assert.deepEqual(requests.slice(beforeDefaultLoad).sort(), ["bundle/facets.bin", "bundle/facets.json", "bundle/works_index.json"].sort());

  const detail = createDetailStore((page) => `views/evidence_detail/${page}.json`, {
    loadAll: "works_detail.json", rankOf: loadedCore.rankOf, pageSize: loadedCore.pageSize
  });
  await Promise.all([detail.need(["W1", "W2"]), detail.need(["W2"])]);
  assert.deepEqual(requests.slice(-1), ["views/evidence_detail/1.json"], "visible page requests just shard one and dedupes it");
  await detail.need(["W5"]);
  assert.equal(requests.at(-1), "views/evidence_detail/3.json", "later page requests only its rank shard");
  await assert.rejects(detail.need(["W3"]), /503/, "failed shard errors reach the table for retry");
  await detail.need(["W3"]);
  assert.equal(detail.get("W3").title, "Title W3", "failed shard can be retried");
  await Promise.all([detail.loadAll(), detail.loadAll()]);
  await detail.loadAll();
  assert.equal(requests.filter((path) => path === "works_detail.json").length, 1, "full details load once");
  assert.equal(detail.get("W6").title, "Title W6", "shard rows are kept after a full load");
  // A full load does not stand in for a shard: the visible row still fetches its shard for author links.
  const fresh = createDetailStore((page) => `views/evidence_detail/${page}.json`, {
    loadAll: "works_detail.json", rankOf: loadedCore.rankOf, pageSize: loadedCore.pageSize
  });
  await fresh.loadAll();
  assert.equal(fresh.get("W6").title, "Full W6");
  assert.equal(fresh.hasShardRow("W6"), false);
  assert.equal(fresh.authorIds.size, 0);
  await fresh.need(["W6"]);
  assert.equal(fresh.hasShardRow("W6"), true);
  assert.equal(fresh.get("W6").title, "Title W6", "the shard row wins once loaded");
  assert.equal(fresh.authorIds.get("Ada"), "A1");
  // Titles from the core's bundle folder (no work_ids) are checked by count.
  await assert.rejects(loadEvidenceTitles("bundle/works_index.json", ["W1"]), /count/);

  // A shard that lacks a requested work falls back to works_detail.json once, then marks the work missing
  // so the table stops asking (no render loop).
  const skewRank = new Map([["W1", 0], ["W2", 1], ["WX", 2]]);
  const skew = createDetailStore((page) => `views/evidence_detail/${page}.json`, {
    loadAll: "works_detail.json", rankOf: skewRank, pageSize: 2
  });
  const beforeSkew = requests.length;
  await skew.need(["W1", "WX"]);
  assert.ok(skew.get("W1"), "the shard row is kept");
  assert.equal(skew.isMissing("WX"), true);
  assert.equal(skew.isSettled("WX"), true, "a finished lookup is never repeated by the table");
  assert.equal(skew.isSettled("W1"), true);
  assert.equal(skew.isSettled("W2"), false);
  assert.equal(skew.isMissing("W1"), false);
  assert.equal(requests.slice(beforeSkew).filter((path) => path === "works_detail.json").length, 1);
  await skew.need(["WX"]);
  assert.equal(requests.slice(beforeSkew).filter((path) => path === "works_detail.json").length, 1, "loadAll is not repeated");

  const evidenceSource = await readFile(new URL("../framework/src/components/evidence.js", import.meta.url), "utf8");
  assert.match(evidenceSource, /loadEvidenceCore\(evidenceUrl\("views\/evidence_core\.json"\)\)/);
  await assert.rejects(loadEvidenceCore("missing/core.json"), /404/, "a missing core is a detectable fallback condition");
  assert.match(evidenceSource, /BitmaskIndex\.load\(evidenceUrl\("bundle\/"\)\)/, "core failure retains the legacy bundle fallback");
  assert.match(evidenceSource, /if \(isRegion\(\)\)[\s\S]*?else \{[\s\S]*?BitmaskIndex\.load\(evidenceUrl\("bundle\/"\)\)/, "California keeps the legacy path");
} finally {
  globalThis.fetch = originalFetch;
}

console.log("framework_evidence_scope_runtime: all checks passed");
