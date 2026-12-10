import assert from "node:assert/strict";
import {authorProfileHref} from "../framework/src/components/atlas.js";
import {authorShardPath, loadAuthorProfile, parseAuthorRoute, resolveGlobalAuthorBase} from "../framework/src/components/global_author.js";

globalThis.document = {baseURI: "https://plastiverse.live/author"};
assert.equal(await authorShardPath("A5001483262"), "authors/00/003.json");
assert.deepEqual(parseAuthorRoute("#author=A12&scope=norway&topic=plastic&junk=x", "?id=A13"), {
  id: "A12", scope: "norway", filters: {topic: "plastic"}
});
assert.equal(parseAuthorRoute("", "?id=%20A3%20&scope=unknown").id, "A3");
assert.equal(parseAuthorRoute("#author=bad", "?author=A2").id, "");
assert.equal(authorProfileHref("A5", "norway"), "https://plastiverse.live/author#author=A5&scope=norway");
assert.equal(authorProfileHref("A5", "bogus"), "https://plastiverse.live/author#author=A5");
assert.equal(authorProfileHref("not-an-id", "norway"), "https://plastiverse.live/author");
assert.equal(resolveGlobalAuthorBase("", "https://plastiverse.live/author"), "https://data.plastiverse.live/gx3/");

const calls = [];
const gxRecord = {author: {author_id: "A5001483262", name: "Global", work_count: 1}, works: [{work_id: "W1", title: "G", year: 2020}]};
const regionRecord = {author: {author_id: "A5001483262", name: "Regional", affiliation_history: [{id: "I1", name: "Uni", years: [2020]}]}, works: [{work_id: "W2", title: "R", year: 2021}]};
const fetchImpl = async (url) => {
  calls.push(String(url));
  if (String(url).includes("/gx3")) return {ok: true, json: async () => ({schema: "gx3-author-shard-v1", authors: {A5001483262: gxRecord}})};
  if (String(url).endsWith("/authors/A5001483262.json")) return {ok: true, json: async () => regionRecord};
  if (String(url).endsWith("/expert_badges.json")) return {ok: true, json: async () => ({experts: {A5001483262: {}}})};
  throw new Error(`unexpected URL ${url}`);
};
const region = await loadAuthorProfile("A5001483262", "norway", {baseUrl: "https://data.plastiverse.live/gx3/", fetchImpl});
assert.equal(region.status, "found");
assert.equal(region.source.kind, "region");
assert.equal(region.raw.author.name, "Regional");
assert.deepEqual(region.raw.works.map((work) => work.work_id), ["W2", "W1"]);
assert.equal(calls.length, 2, "loads GX-3 before scoped author file");
calls.length = 0;
const california = await loadAuthorProfile("A5001483262", "california", {baseUrl: "https://data.plastiverse.live/gx3-ca-test/", fetchImpl});
assert.equal(california.status, "found");
assert.equal(california.source.kind, "california");
assert.ok(calls[1].endsWith("/authors/A5001483262.json"));
assert.ok(calls[2].endsWith("/expert_badges.json"));
console.log("framework global author runtime: OK");

// Empty scoped fields never hide GX-3 values (lead, 2026-12-10).
{
  const {mergeAuthor} = await import("../framework/src/components/global_author.js");
  const merged = mergeAuthor({h_index: 30, citations_by_year: [{year: 2020, all: 5}], name: "G"}, {h_index: null, citations_by_year: [], name: "R", current_in_ca: false});
  assert.equal(merged.h_index, 30);
  assert.equal(merged.citations_by_year.length, 1);
  assert.equal(merged.name, "R");
  assert.equal(merged.current_in_ca, false);
  console.log("framework global author merge checks passed");
}
