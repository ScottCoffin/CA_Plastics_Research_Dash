// Runtime checks for the region-aware data URL helpers (GP-5 step 1) in framework/src/components/atlas.js.
// Run by tests/test_region_data_url.py with the node binary found on PATH.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";

const atlasUrl = process.argv[2] ? pathToFileURL(process.argv[2]) : new URL("../framework/src/components/atlas.js", import.meta.url);
const atlas = await import(atlasUrl.href);
const {ATLAS_REGIONS} = await import(new URL("region_registry.js", atlasUrl).href);
const {regionDataUrl, regionFileUrl, regionSlug, REGION_SLUGS, siteRoot} = atlas;

// The country slugs, passed in by the Python runner (regions/_registry.yml, tier A).
const registrySlugs = process.argv[3] ? JSON.parse(process.argv[3]) : ATLAS_REGIONS.map(({slug}) => slug);
const countryRegionSlugs = ATLAS_REGIONS
  .filter(({kind}) => kind !== "world" && kind !== "continent")
  .map(({slug}) => slug);
assert.deepEqual([...REGION_SLUGS].filter((slug) => countryRegionSlugs.includes(slug)).sort(), [...registrySlugs].sort());

const HOST = "https://example.org";
const at = (pathname) => `${HOST}${pathname}`;

// Region slug from the page path.
assert.equal(regionSlug(at("/california/institutions")), "california");
assert.equal(regionSlug(at("/norway/institutions")), "norway");
assert.equal(regionSlug(at("/belgium/institution")), "belgium");
assert.equal(regionSlug(at("/explore")), "california");
assert.equal(regionSlug(at("/")), "california");
assert.equal(regionSlug(at("/app/norway/x")), "norway");
assert.equal(regionSlug(at("/CA_Plastics_Research_Dash/belgium/x")), "belgium");
// Only the first segment after the site root counts.
assert.equal(regionSlug(at("/explore/norway")), "california");
assert.equal(regionSlug(at("/norway-extra/institutions")), "california");

// California pages and global pages: byte-identical to the pre-GP-5 California URLs.
assert.equal(regionDataUrl("bundle/", at("/california/institutions")), `${HOST}/data/california/bundle/`);
assert.equal(regionDataUrl("open_calls.json", at("/california/")), `${HOST}/data/california/open_calls.json`);
assert.equal(regionDataUrl("/grants.json", at("/explore")), `${HOST}/data/california/grants.json`);
assert.equal(regionDataUrl("bundle/", at("/")), `${HOST}/data/california/bundle/`);
assert.equal(regionDataUrl("x.json", at("/groups")), `${HOST}/data/california/x.json`);
assert.equal(regionDataUrl("x.json", at("/app/california/x")), `${HOST}/data/california/x.json`);
assert.equal(regionDataUrl("x.json", at("/app/x")), `${HOST}/data/california/x.json`);
assert.equal(
  regionDataUrl("x.json", at("/CA_Plastics_Research_Dash/california/x")),
  `${HOST}/CA_Plastics_Research_Dash/data/california/x.json`,
);
assert.equal(
  regionDataUrl("x.json", at("/CA_Plastics_Research_Dash/explore")),
  `${HOST}/CA_Plastics_Research_Dash/data/california/x.json`,
);

// Other regions resolve under their own folder, with the same site-root handling.
assert.equal(regionDataUrl("institutions.json", at("/norway/institutions")), `${HOST}/data/norway/institutions.json`);
assert.equal(regionFileUrl("norway", "region.json", at("/norway/authors")), `${HOST}/data/norway/region.json`);
assert.equal(regionFileUrl("norway", "region.json", at("/app/norway/authors")), `${HOST}/data/norway/region.json`);
assert.equal(regionFileUrl("norway", "region.json", at("/CA_Plastics_Research_Dash/norway/authors")), `${HOST}/CA_Plastics_Research_Dash/data/norway/region.json`);
assert.equal(regionDataUrl("bundle/", at("/belgium/institution")), `${HOST}/data/belgium/bundle/`);
assert.equal(regionDataUrl("x.json", at("/app/norway/x")), `${HOST}/data/norway/x.json`);
assert.equal(
  regionDataUrl("x.json", at("/CA_Plastics_Research_Dash/norway/x")),
  `${HOST}/CA_Plastics_Research_Dash/data/norway/x.json`,
);

// The root site helper still resolves from the same page base as the region helper.
assert.equal(siteRoot(at("/norway/institutions")).href, `${HOST}/`);
assert.equal(siteRoot(at("/app/norway/x")).href, `${HOST}/`);
assert.equal(siteRoot(at("/app/california/x")).href, `${HOST}/`);
// Generated-registry regions (depth is computed from REGION_SLUGS, not a literal list).
assert.equal(siteRoot(at("/belgium/x")).href, `${HOST}/`);
assert.equal(siteRoot(at("/app/belgium/x")).href, `${HOST}/`);
assert.equal(siteRoot(at("/explore")).href, `${HOST}/`);

// With no base argument, the helper reads document.baseURI or the Node fallback (/app/ -> California).
assert.equal(regionDataUrl("x.json"), "http://localhost/data/california/x.json");

// Inject an R2 registry entry while the committed pilots are all on Pages.
const moduleUrl = (source) => `data:text/javascript,${encodeURIComponent(source)}`;
const registry = moduleUrl(`export const ATLAS_REGIONS = ${JSON.stringify([
  ...ATLAS_REGIONS,
  {slug: "sample-country", name: "Sample Country", templated: true, hostingTier: "r2"},
  {slug: "sample-aggregate", name: "Sample Aggregate", kind: "continent", parent: "world", templated: true, hostingTier: "r2"},
])}`);
const remoteAtlasUrl = moduleUrl((await readFile(atlasUrl, "utf8")).replace("./region_registry.js", registry));
const {regionDataUrl: remoteUrl, regionFileUrl: remoteFileUrl, regionHostingTier} = await import(remoteAtlasUrl);
const R2 = "https://data.plastiverse.live/regions/sample-country/";
const regional = at("/sample-country/authors");
assert.equal(regionHostingTier("sample-country"), "r2");
assert.equal(regionHostingTier("california"), "pages");
assert.equal(remoteUrl("index.json", regional), `${R2}index.json`);
assert.equal(remoteFileUrl("sample-country", "index.json", regional), `${R2}index.json`);
assert.equal(
  remoteFileUrl("sample-aggregate", "views/network.json", at("/evidence")),
  "https://data.plastiverse.live/regions/sample-aggregate/views/network.json",
);
assert.equal(remoteUrl("bundle/", at("/app/sample-country/evidence")), `${R2}bundle/`);
assert.equal(remoteFileUrl("sample-country", "/institutions.json", at("/ambassador-workspace")), `${R2}institutions.json`);
assert.equal(remoteFileUrl("norway", "index.json", at("/app/sample-country/authors")), `${HOST}/data/norway/index.json`);
assert.equal(remoteUrl("index.json", `${regional}?regiondata=./r2-sample/`), `${HOST}/sample-country/r2-sample/index.json`);
assert.equal(remoteUrl("index.json", `${regional}?regiondata=/r2-sample`), `${HOST}/r2-sample/index.json`);
assert.equal(remoteFileUrl("sample-country", "index.json", at("/ambassador-workspace?regiondata=./r2-sample/")), `${HOST}/r2-sample/index.json`);
for (const override of ["https://evil.test/", "//evil.test/", "/\\evil.test/", "javascript:alert(1)", "./folder/?q=1", "./folder/#x"]) {
  assert.throws(() => remoteUrl("index.json", `${regional}?regiondata=${encodeURIComponent(override)}`), /same-origin relative folder/);
}
assert.equal(remoteUrl("index.json", at("/california/authors?regiondata=./r2-sample/")), `${HOST}/data/california/index.json`);
assert.throws(() => remoteFileUrl("not-a-scope", "index.json", regional), /Unknown region scope/);

const notesUrl = moduleUrl((await readFile(new URL("region_notes.js", atlasUrl), "utf8"))
  .replace("./atlas.js", remoteAtlasUrl).replace("./region_registry.js", registry));
const {mountRegionNote} = await import(notesUrl);
const oldFetch = globalThis.fetch;
const oldDocument = globalThis.document;
try {
  globalThis.document = {baseURI: regional};
  const el = {dataset: {regionNote: "authors"}, innerHTML: ""};
  const requests = [];
  globalThis.fetch = async (url) => {
    requests.push(url);
    throw new Error("R2 is down");
  };
  await mountRegionNote(el);
  assert.deepEqual(requests, [`${R2}region.json`]);
  assert.match(el.innerHTML, /Data files for this region are served from data\.plastiverse\.live/);
  assert.match(el.innerHTML, /Data could not load/);

  // World and continent scopes read their network note data from views/network.json.
  const netNote = {dataset: {regionNote: "network"}, innerHTML: ""};
  const netRequests = [];
  globalThis.fetch = async (url) => {
    netRequests.push(String(url));
    return {ok: true, json: async () => (String(url).endsWith("network.json") ? {nodes: [], edges: []} : {stats: {works_total: 5}})};
  };
  await mountRegionNote(netNote, "sample-aggregate");
  assert.deepEqual(netRequests, [`${R2.replace("sample-country", "sample-aggregate")}region.json`, `${R2.replace("sample-country", "sample-aggregate")}views/network.json`]);
} finally {
  globalThis.fetch = oldFetch;
  globalThis.document = oldDocument;
}

console.log("region data URL runtime checks passed");
