import assert from "node:assert/strict";
import {canonicalQuery, feedUrl} from "../framework/src/components/updates_channels.js";

const state = {
  topics: ["fate_transport_and_sorption", "air", "air"],
  places: ["norway", "US", "US"],
  authors: ["A9", "A2", "A9"],
  institutions: ["I8", "I3"],
  excludeSources: ["S7", "S1", "S7"],
  minCitedness: 2.5,
};
const rule = encodeURIComponent(JSON.stringify({
  allTopics: false,
  topics: ["air", "fate_transport_and_sorption"],
  places: ["US", "norway"],
}));
assert.equal(
  canonicalQuery(state),
  `rule=${rule}&author=A2&author=A9&institution=I3&institution=I8&exclude=S1&exclude=S7&min_citedness=2.5`,
  "parameters keep their canonical order and each list is sorted and deduplicated",
);

const allTopics = canonicalQuery({topics: [], places: ["US"], authors: [], institutions: [], excludeSources: [], minCitedness: null});
assert.equal(allTopics, `rule=${encodeURIComponent('{"allTopics":true,"topics":[],"places":["US"]}')}`);
assert.equal(canonicalQuery({topics: [], places: [], authors: [], institutions: [], excludeSources: ["S2"], minCitedness: 4}), "");
assert.equal(canonicalQuery({topics: [], places: [], authors: [], institutions: [], excludeSources: [], minCitedness: null}), "");

const followed = canonicalQuery({topics: [], places: [], authors: ["A42"], institutions: [], excludeSources: [], minCitedness: null});
assert.equal(followed, "author=A42", "follow-only choices send no rule, as in the email payload");
const topicsOnly = canonicalQuery({topics: ["air"], places: [], authors: [], institutions: [], excludeSources: [], minCitedness: null});
assert.equal(topicsOnly, `rule=${encodeURIComponent('{"allTopics":false,"topics":["air"],"places":["world"]}')}`, "topics without a place mean Worldwide");
assert.match(canonicalQuery({...state, minCitedness: 2.500}), /&min_citedness=2\.5$/);
assert.equal(feedUrl(state, "https://api.example.test/"), `https://api.example.test/alerts/atom?${canonicalQuery(state)}`);
assert.equal(feedUrl({topics: [], places: [], authors: [], institutions: [], excludeSources: []}), "");

console.log("updates channels runtime checks passed");
