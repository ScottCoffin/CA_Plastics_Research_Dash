import assert from "node:assert/strict";
import {safeHttpUrl} from "../framework/src/components/safe_url.js";
import {createModalDrawer} from "../framework/src/components/modal_drawer.js";
import {grantRowHtml} from "../framework/src/components/funding.js";

const hostile = ["javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,<b>x</b>", " https://example.org/", "\u0001https://example.org/", "//host/path", '\"><img onerror=alert(1)>', "https://user:pass@example.org/", "https://example.org\\@evil.test/"];
for (const url of hostile) assert.equal(safeHttpUrl(url), null, url);
assert.equal(safeHttpUrl("https://example.org/a"), "https://example.org/a");
assert.equal(safeHttpUrl("http://example.org/a"), "http://example.org/a");
for (const url of hostile) {
  const html = grantRowHtml({url, title: "Award", pi_names: [], domain_tags: [], sector_detail: ""});
  assert.ok(!html.includes('<a href="'), url);
}

class Node {
  constructor(name) { this.name = name; this.children = []; this.parentElement = null; this.inert = false; this.hidden = false; this.rects = 1; }
  add(child) { child.parentElement = this; this.children.push(child); return child; }
  contains(node) { return this === node || this.children.some((child) => child.contains(node)); }
  querySelectorAll() { return this.children.filter((child) => child.focusable); }
  closest(selector) { return selector === "[inert]" && this.inert ? this : null; }
  getClientRects() { return this.rects ? [1] : []; }
  focus() { doc.activeElement = this; }
}
const doc = {activeElement: null};
const body = new Node("body"), header = body.add(new Node("header")), main = body.add(new Node("main"));
const content = main.add(new Node("content")), drawer = main.add(new Node("drawer"));
const close = drawer.add(new Node("close")), later = drawer.add(new Node("later"));
close.focusable = later.focusable = true;
const modal = createModalDrawer(drawer, doc);
modal.open();
assert.ok(header.inert && content.inert && !drawer.inert);
close.focus();
let prevented = false;
modal.keydown({key: "Tab", shiftKey: true, preventDefault() { prevented = true; }});
assert.ok(prevented);
assert.equal(doc.activeElement, later);
prevented = false;
modal.keydown({key: "Tab", shiftKey: false, preventDefault() { prevented = true; }});
assert.ok(prevented);
assert.equal(doc.activeElement, close);
modal.close();
assert.ok(!header.inert && !content.inert);
