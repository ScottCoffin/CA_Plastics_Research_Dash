import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {mountGroupsScopePanels} from "../framework/src/components/groups_scope_panels.js";
import {controlsHtml, DEFAULT_STATE, resultsHtml} from "../framework/src/components/groups.js";

const source = readFileSync(new URL("../framework/src/components/groups_scope_panels.js", import.meta.url), "utf8");
assert.match(source, /rootMargin: "600px 0px"/);
assert.match(source, /import\("\.\/groups_network\.js"\)/);
assert.match(source, /import\("npm:@observablehq\/plot"\)/);

let near = false;
const sections = ["coverage", "roster", "composition", "flows", "network"].map((key) => ({dataset: {groupsSection: key}, getBoundingClientRect: () => ({top: near ? 0 : 9000}), replaceChildren() {}, closest() { return this; }}));
const hosts = new Map(sections.map((section) => [section.dataset.groupsSection, {textContent: "", dataset: {}, replaceChildren() {}, closest: () => section}]));
const listeners = new Map();
const root = {
  classList: {add() {}},
  set innerHTML(value) { this.markup = value; },
  get innerHTML() { return this.markup; },
  querySelectorAll() { return sections; },
  querySelector(selector) {
    const content = selector.match(/data-groups-section="([^"]+)" .gv-lazy-content/)?.[1];
    if (content) return hosts.get(content);
    const key = selector.match(/data-groups-section="([^"]+)/)?.[1];
    return key ? sections.find((section) => section.dataset.groupsSection === key) : null;
  },
  addEventListener(type, callback) { listeners.set(type, callback); },
};
let observe;
globalThis.IntersectionObserver = class {
  constructor(callback) { observe = callback; }
  observe() {}
  disconnect() {}
};
globalThis.window = {addEventListener() {}, removeEventListener() {}};
globalThis.CSS = {escape: (value) => value};
globalThis.location = {hash: ""};
globalThis.innerHeight = 844;

let detailCalls = 0;
let rosterCalls = 0;
let precisionCalls = 0;
let failDetail = true;
let failRoster = true;
const fixture = Array.from({length: 2675}, (_, index) => ({
  group_id: `group-${index}`,
  name: `Group ${String(index).padStart(4, "0")}`,
  country: index < 300 ? ["FR", "BE", "DE", "ES"][index % 4] : `X${String((index % 140)).padStart(2, "0")}`,
  region: index < 300 ? ["Western Europe", "Northern Europe"][index % 2] : `Region ${String(((index % 22) + 3)).padStart(2, "0")}`,
  status: "unlabelled",
  url: `https://group-${index}.example.org`,
}));
const europeIds = fixture.slice(0, 300).map((group) => group.group_id);
const renderedRosters = [];
const update = mountGroupsScopePanels(root, {
  scopeDetail: async (scope) => {
    detailCalls += 1;
    if (failDetail) { failDetail = false; throw new Error("temporary"); }
    return {group_ids: scope.key === "world" ? undefined : europeIds, coverage: {}, tree: {}, flows: {}, graph: {}, precision: {}};
  },
  scopeRoster: async () => { rosterCalls += 1; if (failRoster) { failRoster = false; throw new Error("temporary"); } return fixture; },
  scopePrecision: async () => { precisionCalls += 1; return {}; },
  mountRoster: async (_host, data) => {
    assert.ok(Array.isArray(data.groups), "the roster renderer receives a filtered group list, not the payload wrapper");
    const controls = controlsHtml(data.groups, DEFAULT_STATE);
    const results = resultsHtml(data.groups, DEFAULT_STATE);
    renderedRosters.push({groups: data.groups, controls, results});
  },
});
assert.equal(detailCalls, 0, "sections remain unmounted until the observer or keyboard reaches them");
observe([{isIntersecting: true, target: sections[4]}]);
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(detailCalls, 1);
observe([{isIntersecting: true, target: sections[4]}]);
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(detailCalls, 2, "a failed scope request is removed from the cache and retried");
observe([{isIntersecting: true, target: sections[1]}]);
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(detailCalls, 2, "all visible sections share one successful detail request per scope");
assert.equal(rosterCalls, 1, "the roster request is shared and a failed request is not retained");
observe([{isIntersecting: true, target: sections[1]}]);
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(rosterCalls, 2, "a failed roster request can retry");
observe([{isIntersecting: true, target: sections[1]}]);
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(renderedRosters.at(-1).groups.length, 2675, "World without group_ids defaults to every group");
const worldControls = renderedRosters.at(-1).controls;
assert.equal((worldControls.match(/<select id="gv-region">([\s\S]*?)<\/select>/)[1].match(/<option value=/g) || []).length - 1, 24, "World has 24 region choices");
assert.equal((worldControls.match(/<select id="gv-country">([\s\S]*?)<\/select>/)[1].match(/<option value=/g) || []).length - 1, 144, "World has 144 country choices");
assert.match(renderedRosters.at(-1).results, /Page 1 of 54/);
near = true;
await update({key: "continent:europe", kind: "continent", label: "Europe"});
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(renderedRosters.at(-1).groups.length, 300, "a continent scope shows only its group_ids subset");
const europeControls = renderedRosters.at(-1).controls;
assert.equal((europeControls.match(/<select id="gv-region">([\s\S]*?)<\/select>/)[1].match(/<option value=/g) || []).length - 1, 2, "Europe has its two region choices");
assert.equal((europeControls.match(/<select id="gv-country">([\s\S]*?)<\/select>/)[1].match(/<option value=/g) || []).length - 1, 4, "Europe has its four country choices");
assert.match(renderedRosters.at(-1).results, /Showing 1 to 50 of 300 groups/);
await update({key: "country:FR", kind: "country", label: "France", group_ids: ["france"]});
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(rosterCalls, 2, "World, Europe, and France reuse one successful full-roster fetch");
listeners.get("focusin")({target: sections[2]});
await new Promise((resolve) => setTimeout(resolve, 0));
assert.equal(precisionCalls, 1, "keyboard focus mounts the Composition section and fetches its data");
update.dispose();
console.log("groups performance lazy-mount and per-scope fetch checks passed");
