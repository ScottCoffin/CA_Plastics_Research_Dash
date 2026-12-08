// Runtime check for the Explore region links in framework/src/components/explore.js, run by
// tests/test_explore_region_links.py. It reads the committed site/data/global/regions.json and asserts
// the ISO2 index and the region page URLs. No network, no DOM.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname, join} from "node:path";
import {regionPageUrl, regionsByIso} from "../framework/src/components/explore.js";

const here = dirname(fileURLToPath(import.meta.url));
const regions = JSON.parse(readFileSync(join(here, "..", "site", "data", "global", "regions.json"), "utf8"));
const explore = JSON.parse(readFileSync(join(here, "..", "site", "data", "global", "explore.json"), "utf8"));

// Every country and California region is keyed by its ISO. Aggregate scopes have no ISO.
const byIso = regionsByIso(regions);
const isoRegions = regions.regions.filter(({kind}) => kind !== "world" && kind !== "continent");
assert.equal(byIso.size, isoRegions.length);
assert.equal(byIso.get("KE").slug, "kenya");
assert.equal(byIso.get("KE").name, "Kenya");
assert.equal(byIso.get("NO").slug, "norway");
assert.equal(byIso.get("US")?.slug, "united-states", "the US country maps to its own region, never California");
assert.equal(byIso.get("US-CA")?.slug, "california", "California remains separately addressable");
for (const country of explore.countries) assert.ok(byIso.has(country.iso), `${country.iso} has a region page`);
assert.equal(byIso.has("ZZ"), false, "an unlisted country has no region");
assert.equal(byIso.get("CN").slug, "china");

// An unknown schema or a missing list gives an empty index.
assert.equal(regionsByIso({schema_version: "regions-v0", regions: regions.regions}).size, 0);
assert.equal(regionsByIso(null).size, 0);

// Region page URLs are built from a registry slug and the site root.
const root = new URL("http://localhost/");
assert.equal(regionPageUrl("kenya", "", root), "http://localhost/kenya/");
assert.equal(regionPageUrl("kenya", "evidence", root), "http://localhost/kenya/evidence");
assert.equal(regionPageUrl("../kenya", "authors", root), "http://localhost/kenya/authors");

console.log("ok explore region links");
