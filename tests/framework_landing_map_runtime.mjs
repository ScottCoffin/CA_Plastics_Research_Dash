// Runtime check for landing_story.js region links. No browser or network required.
import assert from "node:assert/strict";

class Element {
  constructor(tag) { this.tagName = tag; this.attributes = {}; this.children = []; this.style = {}; this.listeners = {}; this.clientWidth = 1000; this.clientHeight = 434.7; this.hidden = false; }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return this.attributes[k] ?? null; }
  append(child) { if (child.parentNode) child.parentNode.children = child.parentNode.children.filter((x) => x !== child); child.parentNode = this; this.children.push(child); }
  replaceChildren(...children) { this.children = []; children.forEach((child) => this.append(child)); }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  querySelector(selector) { return selector === "canvas" ? this.canvas : selector === "svg" ? this.svg : null; }
  getBoundingClientRect() { return {left: 0, top: 0}; }
  closest() { return null; }
}

const box = new Element("div");
box.canvas = new Element("canvas");
box.canvas.getContext = () => ({setTransform() {}, fillRect() {}});
box.svg = new Element("svg");
const root = {querySelector: (selector) => selector === "#plv-mapbox" ? box : null};
const world = {
  crop: [0, 100], w: 1000, h: 100, sphere: "M0 0", ca: "M1 1",
  countries: [
    {id: "076", name: "Brazil", iso_a2: "BR", d: "M1 1"},
    {id: "840", name: "United States", iso_a2: "US", d: "M2 2"},
  ],
  small: [{iso: "BB", x: 5, y: 5}],
};
const regions = {regions: [
  {slug: "brazil", name: "Brazil", iso: "BR", works: 1234},
  {slug: "california", name: "California", iso: "US-CA", works: 56},
  {slug: "barbados", name: "Barbados", iso: "BB", works: 7},
]};

globalThis.matchMedia = () => ({matches: true});
globalThis.devicePixelRatio = 1;
globalThis.getComputedStyle = () => ({getPropertyValue: () => "#000"});
globalThis.ResizeObserver = class { observe() {} };
globalThis.IntersectionObserver = class {
  constructor(callback) { this.callback = callback; }
  observe(target) { this.callback([{isIntersecting: true}], this); }
  disconnect() {}
};
globalThis.document = {
  readyState: "loading",
  baseURI: "http://localhost/app/",
  addEventListener() {},
  createElementNS: (_ns, tag) => new Element(tag),
  createElement: (tag) => new Element(tag),
};
globalThis.fetch = async (url) => {
  const value = String(url).includes("world_raster.json") ? {world: "..", cell: 7}
    : String(url).includes("world.json") ? world : regions;
  return {ok: true, json: async () => value};
};

const {mountRegionsMap} = await import("../framework/src/components/landing_story.js");
mountRegionsMap(root);
await new Promise((resolve) => setTimeout(resolve, 0));

const all = (node) => [node, ...node.children.flatMap(all)];
const links = all(box.svg).filter((node) => node.tagName === "a");
const byName = Object.fromEntries(links.map((node) => [node.getAttribute("data-country"), node]));
assert.equal(byName.Brazil.getAttribute("href"), "http://localhost/brazil/");
assert.equal(byName.California.getAttribute("href"), "http://localhost/california/");
assert.equal(byName.Barbados.getAttribute("href"), "http://localhost/barbados/");
assert.ok(links.every((node) => node.getAttribute("tabindex") === "-1"));
assert.equal(all(box.svg).filter((node) => node.getAttribute("class") === "no").length, 0);
assert.equal(box.svg.getAttribute("aria-label"), "World map of plastics research by country. Select a country to open its region page, or use the list of every region beside the map.");
assert.ok(byName.Barbados.children.some((node) => node.tagName === "ellipse"), "small islands get an enlarged hit area");
console.log("ok landing map links");
