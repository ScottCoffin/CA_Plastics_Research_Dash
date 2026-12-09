import assert from "node:assert/strict";
import {scopeDynamicPaths} from "../framework/observablehq.config.js";
import {MODULE_CAVEAT, renderScopeModule, validateScopeModule} from "../framework/src/components/scope_module.js";

class TestNode {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attributes = {};
    this.textContent = "";
  }
  append(child) { this.children.push(child); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(key, value) { this.attributes[key] = value; }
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
assert.equal(renderScopeModule(container, payload, "brazil", "monitoring", documentImpl), true);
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
console.log("scope module runtime checks passed");
