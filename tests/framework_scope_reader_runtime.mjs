import assert from "node:assert/strict";
import {loadScopeJson, loadScopeSummary, scopePageSource} from "../framework/src/components/experts_model.js";
import {regionDataUrl, regionFileUrl} from "../framework/src/components/atlas.js";

const requests = [];
globalThis.fetch = async (url) => {
  const href = String(url);
  requests.push(href);
  const body = href.includes("authors_summary.json")
    ? {schema: 1, count: 37, pageSize: 36, defaultSort: "work_count", facetCounts: {}}
    : href.includes("authors_index.json")
      ? {schema: "authors-index-pointer-v1", count: 37, partitions: [{start: 0, end: 37, file: "authors_index/000000-000037.json"}]}
      : [];
  return new Response(JSON.stringify(body), {status: 200, headers: {"content-type": "application/json"}});
};

const summary = await loadScopeSummary("authors", "belgium");
assert.equal(summary.defaultSort, "work_count");
const pages = scopePageSource("authors", 36, "belgium");
assert.deepEqual(await pages.page(0), []);
await loadScopeJson("belgium", "views/authors_index.json");
assert.deepEqual(requests, [
  regionFileUrl("belgium", "views/authors_summary.json"),
  regionFileUrl("belgium", "views/authors_pages/1.json"),
  regionFileUrl("belgium", "views/authors_index.json")
]);
assert.equal(requests.some((href) => href.includes("authors_index/")), false);

// Later pages are fetched only when requested.
await pages.page(1);
assert.equal(requests.at(-1), regionFileUrl("belgium", "views/authors_pages/2.json"));
await loadScopeJson("belgium", "views/authors_index/000000-000037.json");
assert.equal(requests.at(-1), regionFileUrl("belgium", "views/authors_index/000000-000037.json"));

// California's path-derived and explicit URLs remain identical in the country format.
assert.equal(
  regionFileUrl("california", "views/authors_pages/1.json"),
  regionDataUrl("views/authors_pages/1.json")
);
console.log("scope reader URL and lazy page checks passed");
