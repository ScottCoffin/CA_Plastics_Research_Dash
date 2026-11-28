// Runtime checks for lazy regional abstracts; pure module, no DOM or network.
import assert from "node:assert/strict";
import {abstractHtml, createRegionAbstractLoader} from "../framework/src/components/region_abstracts.js";

const url = (path) => `https://example.test/data/norway/${path}`;
let fetchCount = 0;
const load = createRegionAbstractLoader(async (requestUrl, options) => {
  fetchCount += 1;
  assert.equal(requestUrl, url("work_text/abstracts.json"));
  assert.deepEqual(options, {cache: "no-cache"});
  return {ok: true, json: async () => ({abstracts: {W1: "Known abstract"}})};
}, {regionSlug: "norway", url});

assert.deepEqual(await Promise.all([load("W1"), load("W1"), load("W2")]), ["Known abstract", "Known abstract", null]);
assert.equal(fetchCount, 1, "concurrent and later lookups share one request");

let retryCount = 0;
const retry = createRegionAbstractLoader(async () => {
  retryCount += 1;
  if (retryCount === 1) throw new Error("offline");
  return {ok: true, json: async () => ({abstracts: {W1: "Recovered"}})};
}, {regionSlug: "belgium", url});
await assert.rejects(retry("W1"), /offline/);
assert.equal(await retry("W1"), "Recovered");
assert.equal(retryCount, 2, "failed promise is cleared so the next call retries");

let californiaFetchCount = 0;
const california = createRegionAbstractLoader(async () => {
  californiaFetchCount += 1;
  throw new Error("must not fetch");
}, {regionSlug: "california", url});
assert.equal(await california("W1"), null);
assert.equal(californiaFetchCount, 0, "California never requests the regional abstracts file");

assert.equal(abstractHtml("<script>&"), "<p>&lt;script&gt;&amp;</p>");
console.log("framework region abstracts runtime: all checks passed");
