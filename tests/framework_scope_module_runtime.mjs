import assert from "node:assert/strict";
import {scopeDynamicPaths} from "../framework/observablehq.config.js";
import {MODULE_CAVEAT, mountScopeModule, renderScopeModule, validateScopeModule} from "../framework/src/components/scope_module.js";

class TestNode {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attributes = {};
    this.textContent = "";
    this.listeners = {};
    this.hidden = false;
  }
  append(child) { this.children.push(child); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(key, value) { this.attributes[key] = value; }
  addEventListener(type, callback) { this.listeners[type] = callback; }
  dispatch(type) { this.listeners[type]?.(); }
}
const documentImpl = {createElement: (tag) => new TestNode(tag)};
const fixtureRegions = [
  {slug: "brazil", templated: true, modules: ["monitoring", "policy"]},
  {slug: "kenya", templated: true, modules: []},
  {slug: "norway", templated: true},
  {slug: "california", templated: false, modules: ["monitoring", "funding", "policy", "resources"]},
];
const routes = [["Overview", "index"], ["Evidence", "evidence"]];
const paths = scopeDynamicPaths(fixtureRegions, routes);
assert.ok(paths.includes("/brazil/monitoring"));
assert.ok(paths.includes("/brazil/policy"));
assert.ok(!paths.includes("/brazil/funding"));
assert.ok(!paths.some((path) => path.startsWith("/kenya/") && ["monitoring", "funding", "policy", "resources"].some((key) => path.endsWith(`/${key}`))));
assert.ok(!paths.some((path) => path.startsWith("/norway/") && ["monitoring", "funding", "policy", "resources"].some((key) => path.endsWith(`/${key}`))));
assert.ok(!paths.some((path) => path.startsWith("/california/")));

const payload = {
  schema_version: "scope-module-v1",
  scope: {slug: "brazil", name: "Brazil", kind: "country"},
  module: "monitoring",
  items: [
    {title: "<script>alert(1)</script>", url: "https://example.org/source", kind: "dataset", note: "<b>note</b>", source_ids: ["src"]},
    {title: "Insecure link", url: "http://example.org/", kind: "resource", source_ids: ["src"]},
  ],
  provenance: [{source_id: "src", name: "<Local source>"}],
};
assert.equal(validateScopeModule(payload, "brazil", "monitoring"), true);
for (const invalid of [
  {...payload, schema_version: "wrong"},
  {...payload, scope: {...payload.scope, slug: "kenya"}},
  {...payload, module: "funding"},
  {...payload, items: []},
  {...payload, provenance: []},
  {...payload, items: [null]},
  {...payload, provenance: [null]},
]) {
  assert.equal(validateScopeModule(invalid, "brazil", "monitoring"), false);
  const container = new TestNode("div");
  assert.equal(renderScopeModule(container, invalid, "brazil", "monitoring", documentImpl), false);
  assert.equal(container.children[0].textContent, "This section could not be loaded.");
}
const container = new TestNode("div");
const policyPayload = {...payload, module: "policy"};
assert.equal(renderScopeModule(container, policyPayload, "brazil", "policy", documentImpl), true);
const renderedText = (node) => node.textContent + node.children.map(renderedText).join("");
const text = renderedText(container);
assert.ok(text.includes("<script>alert(1)</script>"));
assert.ok(text.includes("<b>note</b>"));
assert.ok(text.includes("<Local source>"));
assert.ok(text.includes(MODULE_CAVEAT));
const links = [];
const visit = (node) => { if (node.tagName === "A") links.push(node); node.children.forEach(visit); };
visit(container);
assert.equal(links.length, 1);
assert.equal(links[0].href, "https://example.org/source");
assert.equal(links[0].rel, "noopener noreferrer");
assert.equal(links[0].target, "_blank");
const shape = (node) => ({
  tag: node.tagName,
  className: node.className || "",
  text: node.textContent,
  attributes: node.attributes,
  href: node.href || "",
  rel: node.rel || "",
  target: node.target || "",
  children: node.children.map(shape),
});
assert.deepEqual(shape(container), {
  tag: "DIV", className: "", text: "", attributes: {}, href: "", rel: "", target: "", children: [
    {tag: "UL", className: "scope-module-list", text: "", attributes: {}, href: "", rel: "", target: "", children: [
      {tag: "LI", className: "scope-module-item atlas-card", text: "", attributes: {}, href: "", rel: "", target: "", children: [
        {tag: "H2", className: "scope-module-item__title", text: "", attributes: {}, href: "", rel: "", target: "", children: [
          {tag: "A", className: "", text: "<script>alert(1)</script>", attributes: {}, href: "https://example.org/source", rel: "noopener noreferrer", target: "_blank", children: []},
        ]},
        {tag: "SPAN", className: "scope-module-item__kind", text: "dataset", attributes: {}, href: "", rel: "", target: "", children: []},
        {tag: "P", className: "scope-module-item__note", text: "<b>note</b>", attributes: {}, href: "", rel: "", target: "", children: []},
        {tag: "P", className: "scope-module-item__provenance", text: "Source: <Local source>", attributes: {}, href: "", rel: "", target: "", children: []},
      ]},
      {tag: "LI", className: "scope-module-item atlas-card", text: "", attributes: {}, href: "", rel: "", target: "", children: [
        {tag: "H2", className: "scope-module-item__title", text: "Insecure link", attributes: {}, href: "", rel: "", target: "", children: []},
        {tag: "SPAN", className: "scope-module-item__kind", text: "resource", attributes: {}, href: "", rel: "", target: "", children: []},
        {tag: "P", className: "scope-module-item__provenance", text: "Source: <Local source>", attributes: {}, href: "", rel: "", target: "", children: []},
      ]},
    ]},
    {tag: "P", className: "atlas-callout atlas-callout--info scope-module-caveat", text: MODULE_CAVEAT, attributes: {}, href: "", rel: "", target: "", children: []},
  ],
});

const awardItems = Array.from({length: 26}, (_, index) => ({
  id: `award-${index + 1}`,
  title: index === 0 ? "<script>unsafe()</script>" : `Award ${index + 1}`,
  url: index === 1 ? "http://insecure.example/" : `https://example.org/award-${index + 1}`,
  record_type: "award",
  funder: index === 24 ? "Funder B" : "Funder A",
  program: "Research program",
  recipient: "Ocean Institute",
  recipient_state: "CA",
  fiscal_year: 2026,
  amount: index === 0 ? null : index === 1 ? 1250 : 300,
  currency: index === 1 ? "EUR" : "USD",
  amount_basis: "reported obligation",
  source_ids: ["src"],
}));
const fundingPayload = {
  schema_version: "scope-module-v1",
  scope: {slug: "united-states", name: "United States", kind: "country"},
  module: "funding",
  items: awardItems,
  provenance: [{source_id: "src", name: "Federal source"}],
};
const fundingContainer = new TestNode("div");
assert.equal(renderScopeModule(fundingContainer, fundingPayload, "united-states", "funding", documentImpl), true);
const find = (node, predicate) => predicate(node) ? node : node.children.map((child) => find(child, predicate)).find(Boolean);
const fundingText = renderedText(fundingContainer);
assert.ok(fundingText.includes("Amounts are reported by each source on its own basis (shown with each award). They are not converted, and totals across sources or years are not comparable."));
assert.ok(fundingText.includes("<script>unsafe()</script>"));
assert.ok(fundingText.includes("1,250 EUR (reported obligation)"));
assert.ok(fundingText.includes("$300 USD (reported obligation)"));
assert.ok(!fundingText.includes("$0"));
assert.ok(!fundingText.includes("$1,250"));
assert.ok(!fundingText.includes("Award 26"));
const fundingLinks = [];
visit(fundingContainer);
const visitFunding = (node) => { if (node.tagName === "A") fundingLinks.push(node); node.children.forEach(visitFunding); };
visitFunding(fundingContainer);
assert.equal(fundingLinks.length, 24);
assert.ok(!fundingLinks.some((link) => link.href.startsWith("http:")));
const funderSelect = find(fundingContainer, (node) => node.tagName === "SELECT");
const fundingStatus = find(fundingContainer, (node) => node.attributes["aria-live"] === "polite");
assert.equal(fundingStatus.textContent, "Showing 25 of 26 awards.");
assert.equal(fundingStatus.attributes.role, "status");
funderSelect.value = "Funder B";
funderSelect.dispatch("change");
assert.equal(fundingStatus.textContent, "Showing 1 of 1 awards.");
assert.ok(renderedText(fundingContainer).includes("Award 25"));
funderSelect.value = "";
funderSelect.dispatch("change");
const showAllButton = find(fundingContainer, (node) => node.tagName === "BUTTON");
showAllButton.dispatch("click");
assert.equal(fundingStatus.textContent, "Showing 26 of 26 awards.");
assert.ok(renderedText(fundingContainer).includes("Award 26"));
const allFundingLinks = [];
const collectFundingLinks = (node) => { if (node.tagName === "A") allFundingLinks.push(node); node.children.forEach(collectFundingLinks); };
collectFundingLinks(fundingContainer);
assert.equal(allFundingLinks.length, 25);
assert.equal(find(fundingContainer, (node) => node.attributes["aria-live"] != null).attributes["aria-live"], "polite");

globalThis.document = {...documentImpl, baseURI: "https://atlas.example/brazil/monitoring"};
const requestedUrls = [];
for (const [slug, module] of [["brazil", "monitoring"], ["united-states", "funding"]]) {
  const modulePayload = {...payload, scope: {...payload.scope, slug}, module};
  const moduleContainer = new TestNode("div");
  const loaded = await mountScopeModule(moduleContainer, module, slug, async (url, options) => {
    requestedUrls.push([url, options]);
    return {ok: true, json: async () => modulePayload};
  });
  assert.equal(loaded, true);
}
assert.deepEqual(requestedUrls, [
  ["https://atlas.example/data/brazil/modules/monitoring.json", {cache: "no-cache"}],
  ["https://atlas.example/data/united-states/modules/funding.json", {cache: "no-cache"}],
]);
console.log("scope module runtime checks passed");
