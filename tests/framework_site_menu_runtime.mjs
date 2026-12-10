import assert from "node:assert/strict";
import {bindSiteMenus} from "../framework/src/components/site_menu.js";

function makeNode(parent = null) {
  const listeners = new Map();
  return {
    parent,
    listeners,
    addEventListener(type, listener) {
      const registered = listeners.get(type) || [];
      registered.push(listener);
      listeners.set(type, registered);
    },
    contains(node) {
      for (let current = node; current; current = current.parent) {
        if (current === this) return true;
      }
      return false;
    },
    dispatch(type, event) {
      for (const listener of listeners.get(type) || []) listener(event);
    },
  };
}

const root = makeNode();
const menu = makeNode();
const summary = makeNode(menu);
let focusCount = 0;
summary.focus = () => { focusCount += 1; };
menu.open = true;
menu.ownerDocument = {activeElement: null};
menu.querySelector = (selector) => selector === "summary" ? summary : null;
menu.summary = summary;
root.querySelectorAll = (selector) => selector === "details.gm-mobile-menu" ? [menu] : [];

bindSiteMenus(root);
assert.equal(menu.listeners.get("keydown").length, 1);
assert.equal(menu.listeners.get("focusout").length, 1);
assert.equal(root.listeners.get("pointerdown").length, 1);

menu.ownerDocument.activeElement = makeNode(menu);
let prevented = false;
menu.dispatch("keydown", {key: "Escape", preventDefault: () => { prevented = true; }});
assert.equal(menu.open, false);
assert.equal(prevented, true);
assert.equal(focusCount, 1);

menu.open = true;
root.dispatch("pointerdown", {target: makeNode()});
assert.equal(menu.open, false);

menu.open = true;
root.dispatch("pointerdown", {target: makeNode(menu)});
assert.equal(menu.open, true);

menu.dispatch("focusout", {relatedTarget: makeNode()});
assert.equal(menu.open, false);

menu.open = true;
menu.dispatch("focusout", {relatedTarget: makeNode(menu)});
assert.equal(menu.open, true);
menu.dispatch("focusout", {relatedTarget: null});
assert.equal(menu.open, true);

menu.open = true;
bindSiteMenus(root);
assert.equal(menu.listeners.get("keydown").length, 1);
assert.equal(menu.listeners.get("focusout").length, 1);
assert.equal(root.listeners.get("pointerdown").length, 1);

menu.open = false;
menu.ownerDocument.activeElement = makeNode(menu);
menu.dispatch("keydown", {key: "Escape", preventDefault: () => { throw new Error("closed menu handled Escape"); }});
assert.equal(menu.open, false);

console.log("site menu dismissal checks passed");
