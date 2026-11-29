import assert from "node:assert/strict";
import "../framework/src/components/shared/topics.js";
import {regionName} from "../framework/src/components/atlas.js";
import {drawerContentHtml} from "../framework/src/components/experts_model.js";

const californiaFixture = {
  author: {author_id: "A-SNAPSHOT", name: "Snapshot Researcher", work_count: 0, ca_works_count: 0},
  works: [],
  authorId: "A-SNAPSHOT",
  profile: null,
  expertsById: new Map(),
  institutionsById: new Map()
};

// Frozen output from drawerContentHtml before the regional drawer changes.
const californiaSnapshot = "<p class=\"detail-meta\">A-SNAPSHOT · 0 works · 0 CA-connected works</p><p class=\"drawer-actions\"><a class=\"button-link\" href=\"http://localhost/app/expert.html#author=A-SNAPSHOT\">Open full profile page</a></p><dl class=\"drawer-stats\" aria-label=\"Summary metrics\"><div class=\"drawer-stat\"><dt>h-index</dt><dd>—</dd></div><div class=\"drawer-stat\"><dt>Total citations</dt><dd>—</dd></div><div class=\"drawer-stat\"><dt>Plastics citations</dt><dd>—<span class=\"drawer-stat-note\">—% of total</span></dd></div><div class=\"drawer-stat\"><dt>Plastics works</dt><dd>—</dd></div><div class=\"drawer-stat\"><dt>CA-affiliated works</dt><dd>0</dd></div><div class=\"drawer-stat\"><dt>m-quotient</dt><dd>—</dd></div><div class=\"drawer-stat\"><dt>Rising (percentile)</dt><dd>—</dd></div><div class=\"drawer-stat\"><dt>Years active</dt><dd>—</dd></div><div class=\"drawer-stat\"><dt>Recent works (last 5 years)</dt><dd>—</dd></div></dl><h3>Topics</h3><p class=\"detail-meta\">No topic tags yet.</p><details class=\"drawer-section\"><summary>Affiliation history <span class=\"drawer-section-count\">(0 institutions)</span></summary><div class=\"drawer-section-body\"><p class=\"detail-meta\">No institution affiliations in this snapshot.</p></div></details><details class=\"drawer-section\"><summary>Frequent co-authors <span class=\"drawer-section-count\">(0 CA authors)</span></summary><div class=\"drawer-section-body\"><p class=\"detail-meta\">No co-authors on the California author list.</p></div></details><h3>Works</h3><ul class=\"works-list\"><li class=\"empty\">No works are available for this researcher.</li></ul><p><a href=\"mailto:theplastiverse@gmail.com?subject=Atlas%20correction%3A%20Snapshot%20Researcher%20(A-SNAPSHOT)\">Report an error about this profile</a></p>";
assert.equal(drawerContentHtml(californiaFixture), californiaSnapshot, "California drawer output stays byte-identical");

const thailand = regionName("thailand");
assert.equal(thailand, "Thailand", "region labels use atlas.js display names");
const thailandHtml = drawerContentHtml({
  author: {
    author_id: "A-TH",
    name: "Thailand Researcher",
    work_count: 9,
    h_index: null,
    cited_by_count: 10,
    plastic_citations: 0,
    plastic_basis: "atlas_corpus",
    plastic_works_count: 4,
    ca_works_count: 0,
    m_quotient: "",
    rising_pct: 90,
    first_year: 2010,
    last_year: 2024
  },
  works: [{work_id: "W-TH", title: "Thailand study", year: 2024, journal: "Journal", ca_led: true, author_ids: ["A-TH", "A-TH2"], authors: [{id: "A-TH", name: "Thailand Researcher"}, {id: "A-TH2", name: "Coauthor Two"}]}],
  authorId: "A-TH",
  profile: null,
  expertsById: new Map(),
  institutionsById: new Map(),
  regionSlug: "thailand",
  regionName: thailand
});
assert.ok(thailandHtml.includes('<p class="detail-meta">A-TH · 9 works</p>'), thailandHtml);
assert.ok(!thailandHtml.includes("CA-") && !thailandHtml.includes("California"), "regional drawer has no California wording");
assert.ok(thailandHtml.includes("0 Thailand authors"), thailandHtml);
assert.ok(thailandHtml.includes("not on the Thailand author list"), thailandHtml);
assert.ok(!thailandHtml.includes("ca-led") && !thailandHtml.includes("CA-connected"), "regional works omit California basis and summary count");
assert.match(thailandHtml, /<p>2024 · Journal<\/p>/, "work line omits its California basis label");
assert.doesNotMatch(thailandHtml, /affiliated works/i, "regional stats omit the California affiliation count, even when set to zero");
assert.doesNotMatch(thailandHtml, /corpus only/, "the California corpus note does not appear on regional stats");
const statRows = [...thailandHtml.matchAll(/<div class="drawer-stat"><dt>(.*?)<\/dt><dd>(.*?)<\/dd><\/div>/g)];
assert.ok(statRows.some(([, label, value]) => label === "Citations of those works" && value.startsWith('0<span')), "valid zero metrics remain visible");
assert.ok(statRows.some(([, label]) => label === "Works matching the plastics query"), "regional work counts explain their query basis");
assert.ok(statRows.some(([, label]) => label === "Citations of those works"), "regional citation counts explain which works they cover");
assert.ok(statRows.some(([, label, value]) => label === "Citations of those works" && value.includes("% of total")), "citation share is shown when the total is known");
assert.ok(statRows.length > 0, "the available recent-work and co-author stats remain visible");
assert.ok(thailandHtml.includes("Years active") && thailandHtml.includes("2010"), "valid date ranges remain visible");
assert.ok(thailandHtml.includes("Rising (percentile)") && thailandHtml.includes("90th"), "valid percentiles remain visible");
assert.ok(statRows.every(([, , value]) => value !== "" && value !== "\u2014"), "missing metrics do not render blank or dash rows");

const noStatsHtml = drawerContentHtml({
  author: {author_id: "A-EMPTY", name: "Empty Researcher"},
  works: [], authorId: "A-EMPTY", profile: null,
  expertsById: new Map(), institutionsById: new Map(),
  regionSlug: "thailand", regionName: thailand
});
assert.ok(!noStatsHtml.includes('class="drawer-stats"'), "empty metrics omit the table");

const noCitationTotalHtml = drawerContentHtml({
  author: {author_id: "A-NO-TOTAL", name: "No Total Researcher", plastic_citations: 5},
  works: [], authorId: "A-NO-TOTAL", profile: null,
  expertsById: new Map(), institutionsById: new Map(),
  regionSlug: "thailand", regionName: thailand
});
const noTotalRow = [...noCitationTotalHtml.matchAll(/<div class="drawer-stat"><dt>(.*?)<\/dt><dd>(.*?)<\/dd><\/div>/g)]
  .find(([, label]) => label === "Citations of those works");
assert.ok(noTotalRow, "regional plastics citations remain visible without career citations");
assert.ok(!noTotalRow[2].includes("% of total"), "citation share is omitted when the total is unknown");

console.log("framework_region_drawer_runtime: all assertions passed");
