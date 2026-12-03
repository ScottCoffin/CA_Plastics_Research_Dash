// Runtime contract for continent aggregate adaptation in Explore.
import assert from "node:assert/strict";
import {continentSample, continentScopeSlug} from "../framework/src/components/explore.js";

assert.equal(continentScopeSlug("North America"), "north-america");
assert.equal(continentScopeSlug("South America"), "south-america");
assert.equal(continentScopeSlug("Africa"), "africa");
assert.equal(continentSample({kind: "world", recent_works: []}), null);

const sample = continentSample({
  kind: "continent",
  top_researchers: [{id: "A1", name: "Ada", works: 4}],
  top_institutions: [{id: "I1", name: "Institute", works: 3}],
  top_topics: [{id: "T1", name: "Topic", count: 2}],
  works_by_year: [{year: 2024, count: 2}],
  recent_works: [{id: "W1", title: "Plastic", date: "2024-01-01", countries: ["KE"]}],
  countries: ["KE", "NG"],
  country_links: [{a: "KE", b: "NG", works: 1}],
});
assert.deepEqual(sample.authors, [{key: "A1", name: "Ada", count: 4}]);
assert.deepEqual(sample.institutions, [{key: "I1", name: "Institute", count: 3}]);
assert.deepEqual(sample.topics, [{key: "T1", name: "Topic", count: 2}]);
assert.deepEqual(sample.years, [{key: 2024, count: 2}]);
assert.equal(sample.recent[0].id, "W1");
assert.deepEqual(sample.countries, ["KE", "NG"]);
assert.deepEqual(sample.country_links, [{a: "KE", b: "NG", works: 1}]);

console.log("ok explore continent data");
