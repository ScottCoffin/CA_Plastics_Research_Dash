import assert from "node:assert/strict";
import {loadFederalCalls, mountFederalCalls, renderFederalCalls} from "../framework/src/components/federal_calls.js";

const payload = {
  schema: "funding-calls-v1",
  generated_at: "2026-12-09T18:39:18Z",
  calls: [
    {title: "No date", agency: "EPA", number: "B", status: "anticipated", close_date: null, award_ceiling: null, currency: "USD", source: "serdp", first_seen: "2026-12-01", url: "https://example.gov/b"},
    {title: "Later", agency: "NOAA", number: "C", status: "posted", close_date: "2027-03-01", award_ceiling: 1250000, currency: "USD", source: "grants_gov", first_seen: "2026-12-02", url: "http://bad.example/c"},
    {title: "<img src=x onerror=alert(1)>", agency: "<script>", number: "A&1", status: "forecasted", close_date: "2027-01-01", award_ceiling: 500, currency: "USD", source: "epa_page", first_seen: "2026-12-03", url: "https://example.gov/a?x=1&y=2"},
  ],
};

const html = renderFederalCalls(payload);
assert.ok(html.indexOf("A&amp;1") < html.indexOf("C</dd>") && html.indexOf("C</dd>") < html.indexOf("B</dd>"));
assert.ok(html.includes("<img src=x onerror=alert(1)>") === false);
assert.ok(html.includes("&lt;img src=x onerror=alert(1)&gt;"));
assert.ok(html.includes("&lt;script&gt;"));
assert.ok(html.includes("href=\"https://example.gov/a?x=1&amp;y=2\" target=\"_blank\" rel=\"noopener noreferrer\""));
assert.ok(!html.includes("href=\"http://bad.example/c\""));
assert.ok(html.includes("No close date listed"));
assert.ok(html.includes("$1,250,000"));
assert.ok(html.includes("First seen"));

const empty = renderFederalCalls({...payload, calls: []});
assert.ok(empty.includes("No open or forecast federal funding calls"));
assert.throws(() => renderFederalCalls({schema: "wrong", calls: []}), /unexpected format/);

const fetched = await loadFederalCalls({url: "/data/global/funding_calls.json", fetchImpl: async (url, options) => {
  assert.equal(url, "/data/global/funding_calls.json");
  assert.equal(options.cache, "no-cache");
  return {ok: true, json: async () => payload};
}});
assert.equal(fetched.calls.length, 3);
await assert.rejects(loadFederalCalls({fetchImpl: async () => ({ok: false, status: 503})}), /503/);

const container = {innerHTML: "", textContent: "", className: "", attributes: {}, setAttribute(name, value) { this.attributes[name] = value; }};
const mounted = await mountFederalCalls(container, {fetchImpl: async () => ({ok: true, json: async () => payload})});
assert.equal(mounted.schema, payload.schema);
assert.equal(container.innerHTML, html);
const failedContainer = {innerHTML: "", textContent: "", className: "", attributes: {}, setAttribute(name, value) { this.attributes[name] = value; }};
assert.equal(await mountFederalCalls(failedContainer, {fetchImpl: async () => ({ok: false, status: 500})}), null);
assert.match(failedContainer.textContent, /could not be loaded/);
assert.equal(failedContainer.attributes.role, "status");
console.log("federal calls runtime checks passed");
