import assert from "node:assert/strict";
import {authorShardPath, fetchAuthorShard, loadGlobalAuthor, renderGlobalAuthor, resolveGlobalAuthorBase} from "../framework/src/components/global_author.js";

const known = new Map([
  ["A5023220319", "authors/a3/a3d.json"],
  ["A5034506802", "authors/c3/c3f.json"],
  ["A5031423229", "authors/61/61f.json"],
  ["A5009412499", "authors/bb/bb0.json"],
  ["A5001483262", "authors/00/003.json"]
]);
for (const [id, expected] of known) assert.equal(await authorShardPath(id), expected, `Python shard rule for ${id}`);

const baseUrl = "https://test.example/gx3-cache-check/";
let calls = 0;
const fetchMemo = async (url) => {
  calls += 1;
  assert.equal(url, `${baseUrl}${known.get("A5001483262")}`);
  return {ok: true, json: async () => ({schema: "gx3-author-shard-v1", authors: {A5001483262: {author: {author_id: "A5001483262"}, works: []}}})};
};
await Promise.all([
  fetchAuthorShard("A5001483262", {baseUrl, fetchImpl: fetchMemo}),
  fetchAuthorShard("A5001483262", {baseUrl, fetchImpl: fetchMemo})
]);
assert.equal(calls, 1, "same shard request is memoised");

const retryBase = "https://test.example/gx3-retry-check/";
let retryCalls = 0;
const fetchRetry = async () => {
  retryCalls += 1;
  return retryCalls === 1
    ? {ok: false, status: 503}
    : {ok: true, json: async () => ({schema: "gx3-author-shard-v1", authors: {A5001483262: {author: {author_id: "A5001483262"}, works: []}}})};
};
const failed = await loadGlobalAuthor("A5001483262", {baseUrl: retryBase, fetchImpl: fetchRetry});
assert.equal(failed.status, "error");
assert.equal((await loadGlobalAuthor("A5001483262", {baseUrl: retryBase, fetchImpl: fetchRetry})).status, "found");
assert.equal(retryCalls, 2, "failed shard request is evicted and can be retried");

const missing = await loadGlobalAuthor("A5001483262", {
  baseUrl: "https://test.example/gx3-not-found-check/",
  fetchImpl: async () => ({ok: true, json: async () => ({schema: "gx3-author-shard-v1", authors: {}})})
});
assert.equal(missing.status, "not-found", "a valid shard without the author is the not-found state");

const missingShard = await loadGlobalAuthor("A5001483262", {
  baseUrl: "https://test.example/gx3-missing-shard-check/",
  fetchImpl: async () => ({ok: false, status: 404})
});
assert.equal(missingShard.status, "not-found", "a 404 shard is also the not-found state");

globalThis.window = globalThis;
const html = renderGlobalAuthor({
  author: {
    name: "Sample Author", domain_tags: ["wastewater_and_treatment"],
    affiliation_history: [{id: "I1", name: "Known University"}],
    primary_affiliations: [{id: "I2", name: "Recent University"}, {id: "I3", name: "I3"}],
    institution_ids: ["I1", "I2", "I3"],
    orcid: "https://orcid.org/0000-0002-3782-4666"
  },
  works: [{title: "Sample work", institution_ids: ["I1", "I3"]}]
}, "A1");
assert.match(html, /<li>Wastewater &amp; treatment<\/li>/);
assert.match(html, /<h2>Institutions<\/h2><p>Known University, Recent University<\/p>/);
assert.match(html, /Affiliations: Known University/);
assert.doesNotMatch(html, /\bI[123]\b|drawer-actions|Open full profile page/);
assert.match(html, /https:\/\/orcid\.org\/0000-0002-3782-4666/);
assert.match(
  renderGlobalAuthor({author: {institution_ids: ["I3"]}, works: []}, "A1"),
  /<h2>Institutions<\/h2><p>An institution without a name in OpenAlex<\/p>/
);
const enriched = renderGlobalAuthor({
  author: {
    name: "Enriched Author",
    profile: {biography: "A profile biography", links: [{name: "Lab", url: "https://example.org/lab"}], keywords: ["polymer science"]},
    photo: {url: "https://upload.wikimedia.org/photo.jpg", licence: "CC BY-SA", credit: "Photographer", source: "https://commons.wikimedia.org/wiki/File:photo.jpg"},
    datasets: [{doi: "10.5281/zenodo.123", title: "Dataset title", year: 2024, publisher: "Zenodo", resourceType: "Dataset"}],
    funders: ["Example Research Council"]
  }, works: []
}, "A2");
for (const expected of ["A profile biography", "https://example.org/lab", "polymer science", "Photo: Photographer", "CC BY-SA", "Dataset title", "10.5281/zenodo.123", "Zenodo", "Example Research Council"]) assert.ok(enriched.includes(expected), `renders ${expected}`);
const bare = renderGlobalAuthor({author: {name: "Bare Author"}, works: []}, "A3");
for (const absent of ["expert-bio", "expert-photo", "dataset-list", "Funders acknowledged"]) assert.ok(!bare.includes(absent), `omits absent ${absent}`);

const unsafe = renderGlobalAuthor({
  author: {orcid: "javascript:alert(1)", profile: {links: [{label: "Bad", url: "http://example.org"}]}},
  works: [{title: "Unsafe work", doi: "javascript:alert(1)", oa_url: "http://example.org"}]
}, "A4");
assert.doesNotMatch(unsafe, /href="(?:javascript:|http:)/);
assert.doesNotMatch(unsafe, /ORCID<\/a>|Open access<\/a>|>DOI<\/a>|>Bad<\/a>/);
assert.match(renderGlobalAuthor({author: {orcid: "0000-0002-3782-4666"}, works: []}, "A5"), /https:\/\/orcid.org\/0000-0002-3782-4666/);

assert.equal(resolveGlobalAuthorBase("?gx3=./gx3-sample/", "https://plastiverse.live/author"), "https://plastiverse.live/gx3-sample/");
assert.equal(resolveGlobalAuthorBase("?gx3=https://data.plastiverse.live/gx3/", "https://plastiverse.live/author"), "https://data.plastiverse.live/gx3/");
assert.throws(() => resolveGlobalAuthorBase("?gx3=https://evil.example/gx3/", "https://plastiverse.live/author"), /official data host/);
assert.throws(() => resolveGlobalAuthorBase("?gx3=//evil.example/gx3/", "https://plastiverse.live/author"), /official data host/);
assert.throws(() => resolveGlobalAuthorBase("?gx3=https://plastiverse.live/other/", "https://plastiverse.live/author"), /official data host/);

console.log("framework global author runtime: OK");
