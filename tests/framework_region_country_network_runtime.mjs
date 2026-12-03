import assert from "node:assert/strict";
import {mountCountryNetwork} from "../framework/src/components/region_country_network.js";

class FakeClassList {
  values = new Set();
  add(value) { this.values.add(value); }
  toggle(value, force) {
    const next = force === undefined ? !this.values.has(value) : Boolean(force);
    if (next) this.values.add(value); else this.values.delete(value);
    return next;
  }
  contains(value) { return this.values.has(value); }
}

class FakeElement {
  constructor(className = "", dataset = {}, role = "") {
    this.className = className;
    this.dataset = dataset;
    this.role = role;
    this.classList = new FakeClassList();
    this.listeners = {};
  }
  addEventListener(name, callback) { (this.listeners[name] ||= []).push(callback); }
  getAttribute(name) { return name === "role" ? this.role : null; }
  fire(name, event = {}) { for (const callback of this.listeners[name] || []) callback(event); }
  contains() { return false; }
}

class FakeCountryRoot extends FakeElement {
  svg = new FakeElement();
  paths = [];
  nodes = [];
  rows = [];
  set innerHTML(value) {
    this._html = value;
    this.paths = [...value.matchAll(/<path class="net-country-link" data-iso="([^"]+)"/g)].map((match) => new FakeElement("net-country-link", {iso: match[1]}));
    this.nodes = [...value.matchAll(/<([ag]) class="net-country-node([^"]*)" data-iso="([^"]*)"/g)]
      .map((match) => new FakeElement(`net-country-node${match[2]}`, {iso: match[3]}, match[1] === "a" ? "link" : "button"));
    this.rows = [...value.matchAll(/<li data-iso="([^"]+)"/g)].map((match) => new FakeElement("", {iso: match[1]}));
    this.svg.paths = this.paths;
    this.svg.nodes = this.nodes;
  }
  get innerHTML() { return this._html; }
  querySelector(selector) { return selector === ".net-countries__svg" ? this.svg : null; }
  querySelectorAll(selector) {
    if (selector === ".net-countries__ranked li") return this.rows;
    return [];
  }
}

class FakeSvg extends FakeElement {
  paths = [];
  nodes = [];
  querySelectorAll(selector) {
    if (selector === ".net-country-link") return this.paths;
    if (selector === ".net-country-node:not(.is-centre)") return this.nodes.filter((node) => !node.className.includes("is-centre"));
    return [];
  }
}

const root = new FakeCountryRoot();
root.svg = new FakeSvg();
globalThis.document = {baseURI: "https://example.test/norway/network"};
const region = {schema_version: "region-v1", slug: "norway", name: "Norway", iso: "NO", stats: {works_total: 100},
  partner_countries: [{iso: "SE", name: "Sweden", works: 8}, {iso: "DK", name: "Denmark", works: 3}, {iso: "US-CA", name: "California", works: 2}]};
const registry = {schema_version: "regions-v1", regions: [
  {iso: "NO", name: "Norway", slug: "norway"}, {iso: "SE", name: "Sweden", slug: "sweden"}, {iso: "DK", name: "Denmark", slug: "denmark"}
]};
const requested = [];
globalThis.fetch = async (url) => {
  requested.push(url);
  const payload = String(url).endsWith("regions.json") ? registry : region;
  return {ok: true, json: async () => payload};
};

await mountCountryNetwork(root);
assert.deepEqual(requested, [
  "https://example.test/data/norway/region.json",
  "https://example.test/data/global/regions.json"
]);
assert.match(root.innerHTML, /Countries whose authors co-wrote works with Norway authors\. Lines are shared works\./);
assert.match(root.innerHTML, /role="group" aria-label="Countries whose authors co-wrote works with Norway authors"/);
assert.match(root.innerHTML, /class="net-country-node" data-iso="SE" href="https:\/\/example\.test\/sweden\/network#graph=countries" tabindex="0" role="link" aria-label="Sweden, 8 shared works"/);
assert.match(root.innerHTML, /href="https:\/\/example\.test\/sweden\/network#graph=countries"/);
assert.match(root.innerHTML, /Norway · Sweden/);
assert.match(root.innerHTML, /8 shared works/);
assert.doesNotMatch(root.innerHTML, /California/);
assert.equal(root.nodes.length, 3); // Norway centre and two partner countries.
assert.equal(root.nodes[1].listeners.focus.length, 1);
root.nodes[1].fire("focus");
assert.equal(root.paths[0].classList.contains("is-active"), true);
assert.equal(root.rows[0].classList.contains("is-active"), true);
root.svg.fire("pointerleave");
assert.equal(root.paths[0].classList.contains("is-active"), false);

const empty = new FakeCountryRoot();
globalThis.fetch = async (url) => ({ok: true, json: async () => String(url).endsWith("regions.json") ? registry : {...region, partner_countries: []}});
await mountCountryNetwork(empty);
assert.match(empty.innerHTML, /No partner countries are listed for Norway yet\./);

const failed = new FakeCountryRoot();
globalThis.fetch = async () => ({ok: false, status: 503});
await mountCountryNetwork(failed);
assert.match(failed.innerHTML, /Country network could not load\. Reload the page to try again\./);
console.log("region country network runtime: 3 scenarios passed");
