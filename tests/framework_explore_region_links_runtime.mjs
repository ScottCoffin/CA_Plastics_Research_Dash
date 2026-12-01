// Runtime check for the Explore region links in framework/src/components/explore.js, run by
// tests/test_explore_region_links.py. It reads the committed site/data/global/regions.json and asserts
// the ISO2 index and the region page URLs. No network, no DOM.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname, join} from "node:path";
import {REGION_PAGE_LINKS, regionPageUrl, regionsByIso} from "../framework/src/components/explore.js";

const here = dirname(fileURLToPath(import.meta.url));
const regions = JSON.parse(readFileSync(join(here, "..", "site", "data", "global", "regions.json"), "utf8"));

// Every listed region is keyed by its ISO2. California's "US-CA" never matches the US country.
const byIso = regionsByIso(regions);
assert.equal(byIso.size, regions.regions.length);
assert.equal(byIso.get("KE").slug, "kenya");
assert.equal(byIso.get("KE").name, "Kenya");
assert.equal(byIso.get("NO").slug, "norway");
assert.equal(byIso.get("US")?.slug, "united-states", "the US country maps to its own region, never California");
assert.equal(byIso.has("ZZ"), false, "an unlisted country has no region");
assert.equal(byIso.get("CN").slug, "china");

// An unknown schema or a missing list gives an empty index, so every country gets the rollout note.
assert.equal(regionsByIso({schema_version: "regions-v0", regions: regions.regions}).size, 0);
assert.equal(regionsByIso(null).size, 0);

// Page links: the overview is the folder, the other pages are routes under it (region_templates/routes.json).
const root = new URL("http://localhost/");
assert.equal(regionPageUrl("kenya", "", root), "http://localhost/kenya/");
assert.equal(regionPageUrl("kenya", "evidence", root), "http://localhost/kenya/evidence");
assert.equal(regionPageUrl("../kenya", "authors", root), "http://localhost/kenya/authors");
assert.deepEqual(REGION_PAGE_LINKS.map(([label]) => label), ["Overview", "Evidence", "Authors", "Institutions", "Network"]);
assert.deepEqual(REGION_PAGE_LINKS.map(([, route]) => route), ["", "evidence", "authors", "institutions", "network"]);

console.log("ok explore region links");
