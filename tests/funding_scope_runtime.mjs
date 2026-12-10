import assert from "node:assert/strict";
import {acknowledgedRowsFromPayload, fundingFilterVisibility, fundingScopeConfig, nationalRowsForCountry, renderFundingMarkup} from "../framework/src/components/funding_scope.js";
import {grantRowHtml, grantsHeadHtml} from "../framework/src/components/funding.js";
import {tilesHtml} from "../framework/src/components/funding_viz.js";

const payload = {
  schema_version: "funding-awards-v1",
  generated_at: "2026-12-01T00:00:00Z",
  caveat: "National caveat",
  sector_labels: {academia: "Academia", government: "Government"},
  sources: {
    nih_reporter: {name: "NIH RePORTER", amount_basis: "NIH project cost."},
    nsf_awards: {name: "NSF Awards", amount_basis: "NSF award amount."},
    usaspending: {name: "USAspending.gov", amount_basis: "Obligation value."},
  },
  rows: [
    {id: "us-nih", source: "nih_reporter", recipient_country: "US", recipient_state: "CA", plastic_related: true, title: "US award", recipient: "Lab", amount: 42, amount_basis: "NIH project cost.", fiscal_year: 2025, domain_tags: ["air"], sector: "academia", sector_detail: "university", institution_type: "UC"},
    {id: "non-us", source: "nsf_awards", recipient_country: "NO", recipient_state: "NO", plastic_related: true, title: "Norway award", amount_basis: "NSF award amount."},
    {id: "held", source: "usaspending", recipient_country: "US", plastic_related: false, title: "Not relevant", amount_basis: "Obligation value."},
  ],
};
const mapped = nationalRowsForCountry(payload, "US");
assert.equal(mapped.rows.length, 1);
assert.deepEqual(mapped.rows[0], {
  grant_key: "us-nih", source: "nih_reporter", title: "US award", pi_names: [], org: "Lab", org_state: "CA",
  institution_type: "UC", start: undefined, end: undefined, fiscal_year: 2025, amount: 42, currency: undefined,
  amount_basis: "NIH project cost.", funder: undefined, funder_type: "federal", program: undefined, funder_chain: [],
  url: undefined, plastic_related: true, domain_tags: ["air"], ca_led: null, sector: "academia", sector_detail: "university",
  funder_agency: "NIH RePORTER",
});
assert.deepEqual(mapped.sector_labels, payload.sector_labels);
assert.deepEqual(Object.keys(mapped.sources), ["nih_reporter", "nsf_awards", "usaspending"]);
assert.equal(mapped.sources.nih_reporter.amount_basis, "NIH project cost.");
assert.equal(mapped.sources.nsf_awards.name, "NSF Awards");

const ca = fundingScopeConfig("california");
assert.equal(ca.geography.id, "grants-ca-led");
assert.equal(ca.geography.matches({ca_led: true}, "yes"), true);
const us = fundingScopeConfig("united-states");
assert.equal(us.geography.id, "grants-recipient-state");
assert.equal(us.geography.label, "Recipient state");
assert.equal(us.geography.matches({org_state: "CA"}, "CA"), true);
assert.equal(us.geography.matches({org_state: "NY"}, "CA"), false);
assert.match(us.caveat, /partial source-reported index/);
assert.ok(us.calls.load && us.calls.render);
const norway = fundingScopeConfig("norway");
assert.equal(norway.hasAwards, true);
assert.equal(norway.acknowledged, true);
assert.equal(norway.calls, null);
assert.match(norway.title, /Norway/);
assert.match(norway.emptyMessage, /No funder statements are recorded/);
const norwayMarkup = renderFundingMarkup("norway");
assert.match(norwayMarkup, /Funding in Norway/);
assert.match(norwayMarkup, /Year from/);
assert.match(norwayMarkup, /Year to/);
assert.match(norwayMarkup, /for="grants-agency">Funder</);
assert.match(norwayMarkup, /for="grants-program">Award ID</);
assert.match(norwayMarkup, /<div class="atlas-field grants-field" hidden><label class="atlas-label" for="grants-funder">Funder/);
assert.match(grantsHeadHtml({key: null, dir: "asc"}, {label: ""}, {acknowledged: true}), /Work/);
assert.match(grantsHeadHtml({key: null, dir: "asc"}, {label: ""}, {acknowledged: true}), /Award ID/);
assert.doesNotMatch(norwayMarkup, /Funding programmes/);
assert.doesNotMatch(norwayMarkup, /open-calls-heading/);
const mentionRows = acknowledgedRowsFromPayload(
  {works: [{work_id: "W1", title: "Plastic paper", domain_tags: ["microplastics"]}]},
  {funders: [["F1", "Research Council"]], works: [["W1", 2024, [0], ["Award 7"]]]},
);
assert.equal(mentionRows.length, 1);
assert.equal(mentionRows[0].grant_key, "W1:F1");
assert.equal(mentionRows[0].title, "Plastic paper");
assert.equal(mentionRows[0].program, "Award 7");
assert.equal(mentionRows[0].amount, null);
assert.deepEqual(mentionRows[0].domain_tags, ["microplastics"]);

const caMarkup = renderFundingMarkup("california");
for (const id of ["funding-root", "grants-filters", "grants-search", "grants-ca-led", "grants-chips", "grants-viz", "grants-table", "grants-basis", "open-calls"]) {
  assert.ok(caMarkup.includes(`id="${id}"`), `California markup keeps ${id}`);
}
assert.match(caMarkup, /Led from California/);
assert.match(caMarkup, /Public awards from federal, state and other funders/);
const usMarkup = renderFundingMarkup("united-states");
assert.match(usMarkup, /Funding in United States/);
assert.match(usMarkup, /Federal awards from NIH RePORTER, NSF Awards and USAspending\.gov to recipients in the United States/);
assert.doesNotMatch(usMarkup, /Public awards from federal, state and other funders/);
assert.match(usMarkup, /id="grants-recipient-state"/);
assert.doesNotMatch(usMarkup, /id="grants-ca-led"/);
assert.match(usMarkup, /Open federal funding calls/);
assert.match(usMarkup, /California awards and funding calls/);

const usRows = [
  {sector: "unknown", institution_type: "unknown", funder_type: "federal", funder_agency: "NIH", funder: "NIH", program: "", domain_tags: [], org_state: "CA"},
  {sector: " unknown ", institution_type: "", funder_type: "federal", funder_agency: "NIH", funder: "NIH", program: null, domain_tags: [], org_state: "CA"},
];
const hiddenUs = fundingFilterVisibility(usRows, us);
for (const id of ["grants-sector", "grants-institution-type", "grants-funder-type"]) assert.ok(hiddenUs.has(id), `${id} hides without two known choices`);
assert.match(tilesHtml({awards: 2, funders: 1, orgs: 1, sectors: 1, caShare: 0, hideSectors: true}), /data-kpi="sectors" hidden/);

const caRows = [
  {sector: "academia", institution_type: "UC", funder_type: "federal", funder_agency: "NIH", funder: "NIH", program: "P1", domain_tags: ["air"], ca_led: true},
  {sector: "government", institution_type: "CSU", funder_type: "state", funder_agency: "OPC", funder: "OPC", program: "P2", domain_tags: ["water"], ca_led: false},
];
assert.equal(fundingFilterVisibility(caRows, ca).size, 0, "California keeps every current select with multiple known choices");
assert.doesNotMatch(tilesHtml({awards: 2, funders: 2, orgs: 2, sectors: 2, caShare: 0.5, hideSectors: false}), /data-kpi="sectors" hidden/);

const html = grantRowHtml({
  title: '<img src=x onerror="bad">', url: "", pi_names: ["<script>bad</script>"], org: "<svg onload=bad>",
  institution_type: "unknown", domain_tags: [], sector: "unknown", funder_agency: "<b>agency</b>", funder: "",
  program: "", fiscal_year: 2025, start: "", end: "", amount_basis: "<i>basis</i>", amount: null,
  ca_led: null, plastic_related: true,
});
assert.doesNotMatch(html, /<img|<script>|<svg onload|<b>agency|<i>basis/);
assert.match(html, /&lt;img/);
const mentionHtml = grantRowHtml({
  title: "Plastic paper", url: "https://openalex.org/W1", pi_names: [], domain_tags: [],
  funder_agency: "Research Council", funder: "Research Council", program: "Award 7", fiscal_year: 2024,
  amount: null, amount_basis: "", org: "", sector: "unknown", plastic_related: true,
}, {}, {key: "none"}, {acknowledged: true});
assert.match(mentionHtml, /Plastic paper/);
assert.match(mentionHtml, /Research Council/);
assert.match(mentionHtml, /Award 7/);
assert.doesNotMatch(mentionHtml, /Amount|Recipient|Plastic-related/);
assert.doesNotMatch(grantsHeadHtml({key: null, dir: "asc"}, {label: ""}, {acknowledged: true}), /Recipient|Sector|End|Amount|CA-led|Plastic-related/);

console.log("funding scope runtime checks passed");

// Lead (2026-12-10): the US config hides the institution-type filter even when rows carry a few California types.
{
  const {fundingFilterVisibility: visibility, fundingScopeConfig: config} = await import("../framework/src/components/funding_scope.js");
  const rows = [{institution_type: "UC", sector: "academia"}, {institution_type: "CSU", sector: "industry"}];
  assert.ok(visibility(rows, config("united-states")).has("grants-institution-type"));
  assert.ok(!visibility(rows, config("california")).has("grants-institution-type"));
  console.log("funding scope hidden-filter checks passed");
}
