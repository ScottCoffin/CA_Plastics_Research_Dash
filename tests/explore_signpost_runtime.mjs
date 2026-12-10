import assert from "node:assert/strict";
import {renderExploreSignpost} from "../framework/src/components/explore_signpost.js";

const root = new URL("https://example.test/base/");
const registryEntry = {slug: "china", views: ["index", "evidence", "authors", "institutions", "network"]};
const cases = [
  ["countries", "Overview", "china/"],
  ["evidence", "Evidence", "china/evidence"],
  ["trend", "Overview", "china/"],
  ["experts", "Authors", "china/authors"],
  ["institutions", "Institutions", "china/institutions"],
  ["network", "Network", "china/network"],
  ["works", "Evidence", "china/evidence"],
];

for (const [view, destination, route] of cases) {
  const html = renderExploreSignpost({scopeName: "China", scopeKind: "country", view, registryEntry, root});
  assert.ok(html.includes(`href="https://example.test/base/${route}"`), `${view} route`);
  assert.ok(html.includes(`aria-label="Open the full China ${destination} page"`), `${view} accessible name`);
  assert.ok(html.includes("aria-hidden=\"true\">→</span>"), `${view} hides its decorative arrow`);
}

assert.match(renderExploreSignpost({scopeName: "World", scopeKind: "world", view: "evidence", registryEntry, root}), /^<p[^>]*>Explore preview of World\.<\/p>$/);
assert.match(renderExploreSignpost({scopeName: "Asia", scopeKind: "cont", view: "countries", registryEntry, root}), /^<p[^>]*>Explore preview of Asia\.<\/p>$/);
assert.match(renderExploreSignpost({scopeName: "Unknown", scopeKind: "country", view: "evidence", registryEntry: null, root}), /^<p[^>]*>Explore preview of Unknown\.<\/p>$/);
assert.doesNotMatch(renderExploreSignpost({scopeName: "Unknown", scopeKind: "country", view: "evidence", registryEntry: null, root}), /href=/);

const absent = renderExploreSignpost({scopeName: "China", scopeKind: "country", view: "network", registryEntry: {slug: "china", views: ["index", "evidence"]}, root});
assert.ok(absent.includes("Open the China overview for the full page."));
assert.ok(absent.includes("href=\"https://example.test/base/china/\""));
assert.ok(absent.includes("aria-label=\"Open the full China Overview page\""));
assert.doesNotMatch(absent, /yet|coming soon|planned|on the way/i);

const escaped = renderExploreSignpost({scopeName: "A <B> & 'C'", scopeKind: "world", view: "countries", registryEntry: null, root});
assert.ok(escaped.includes("A &lt;B&gt; &amp; &#39;C&#39;"));
assert.doesNotMatch(escaped, /<B>|href=/);

const trend = renderExploreSignpost({scopeName: "China", scopeKind: "country", view: "trend", registryEntry, root});
assert.ok(trend.includes("The full yearly trend is on the China Overview page."));
const works = renderExploreSignpost({scopeName: "China", scopeKind: "country", view: "works", registryEntry, root});
assert.ok(works.includes("Browse all matching works on the China Evidence page."));
console.log("ok explore signpost");
