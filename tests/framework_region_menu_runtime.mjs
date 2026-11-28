import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";

const moduleUrl = pathToFileURL(`${process.cwd()}/framework/src/components/region_menu.js`).href;
const mod = await import(moduleUrl);

assert.equal(mod.normalizeName("  Côte   d'Ivoire "), "cote d'ivoire");
assert.equal(mod.normalizeName("Curaçao"), "curacao");
assert.deepEqual(mod.matchRegions(["Curaçao", "Côte d'Ivoire", "Norway"], ""), [true, true, true]);
assert.deepEqual(mod.matchRegions(["Curaçao", "Côte d'Ivoire", "Norway"], "CURA"), [true, false, false]);
assert.deepEqual(mod.matchRegions(["Côte d'Ivoire", "Norway"], "cote"), [true, false]);
assert.deepEqual(mod.matchRegions(["Norway", "Bhutan"], "Atlantis"), [false, false]);

function makeRow({className = "", text = "", href = ""} = {}) {
  const classes = new Set(className.split(/\s+/).filter(Boolean));
  const link = href ? {textContent: text, href} : null;
  return {
    tagName: "LI",
    hidden: false,
    classList: {contains: (name) => classes.has(name)},
    querySelector: (selector) => selector === "a" ? link : null,
    link,
  };
}

const findRow = makeRow({className: "rg-regions-find"});
const curacao = makeRow({text: "Curaçao", href: "/curacao/"});
const cote = makeRow({text: "Côte d'Ivoire", href: "/cote/"});
const norway = makeRow({text: "Norway", href: "/norway/"});
const none = makeRow({className: "rg-regions-none"});
const all = makeRow({className: "rg-regions-all"});
const rows = [findRow, curacao, cote, norway, none, all];
const inputListeners = {};
const keyListeners = {};
const assigned = [];
const input = {
  value: "",
  closest: (selector) => selector === "ul" ? list : null,
  addEventListener: (type, listener) => (type === "input" ? inputListeners : keyListeners)[type] = listener,
};
const list = {
  children: rows,
  querySelector: (selector) => selector === ".rg-regions-none" ? none : null,
};
const details = {
  ownerDocument: {defaultView: {location: {assign: (href) => assigned.push(href)}}},
  querySelector: (selector) => selector === "[data-region-filter]" ? input : null,
};

assert.equal(mod.mountRegionMenu(null), undefined);
assert.equal(mod.mountRegionMenu({querySelector: () => null}), undefined);
mod.mountRegionMenu(details);
input.value = "cote";
inputListeners.input();
assert.equal(curacao.hidden, true);
assert.equal(cote.hidden, false);
assert.equal(norway.hidden, true);
assert.equal(none.hidden, true);
assert.equal(findRow.hidden, false);
assert.equal(all.hidden, false);

let prevented = false;
keyListeners.keydown({key: "Enter", preventDefault: () => { prevented = true; }});
assert.equal(prevented, true);
assert.deepEqual(assigned, ["/cote/"]);

input.value = "no-such-region";
inputListeners.input();
assert.equal(none.hidden, false);
prevented = false;
keyListeners.keydown({key: "Escape", preventDefault: () => { prevented = true; }});
assert.equal(prevented, true);
assert.equal(input.value, "");
assert.deepEqual([curacao.hidden, cote.hidden, norway.hidden], [false, false, false]);
assert.equal(none.hidden, true);

console.log("region menu runtime checks passed");
