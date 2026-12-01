// Runtime check for framework/src/components/regions_pop.js (run by tests/test_regions_pop.py). No network, no DOM.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname, join} from "node:path";
import {countLabel, regionsPopHtml, sortRegions} from "../framework/src/components/regions_pop.js";

const here = dirname(fileURLToPath(import.meta.url));
const payload = JSON.parse(readFileSync(join(here, "..", "site", "data", "global", "regions.json"), "utf8"));

const sorted = sortRegions(payload.regions);
assert.equal(sorted.length, payload.regions.length);
assert.equal(sorted[0].slug, "california", "California comes first");
assert.equal(countLabel(1), "1 region");
assert.equal(countLabel(1234), "1,234 regions");

const html = regionsPopHtml(payload.regions, {variant: "gx", root: "https://plastiverse.live/"});
assert.ok(html.includes(`<span>${countLabel(payload.regions.length)}</span>`));
assert.ok(!html.includes("<span>2 regions</span>"));
assert.ok(html.includes('href="https://plastiverse.live/kenya/"'));
assert.equal((html.match(/data-name=/g) || []).length, payload.regions.length);

// Hostile or malformed entries are dropped or escaped, never written as markup.
const hostile = regionsPopHtml([{slug: "x\"><img>", name: "Bad"}, {slug: "ok", name: "<b>Ok</b>"}], {root: "https://example.org/"});
assert.ok(!hostile.includes("<img>"));
assert.ok(hostile.includes("&lt;b&gt;Ok&lt;/b&gt;"));
assert.ok(hostile.includes("<span>1 region</span>"));

const plv = regionsPopHtml(payload.regions, {variant: "plv", root: "https://plastiverse.live/"});
assert.ok(plv.includes('class="plv-pk-h"') && plv.includes('class="plv-row"'));
console.log("ok regions pop");
