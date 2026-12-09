import assert from "node:assert/strict";
import {mountFederalAwards} from "../framework/src/components/federal_awards.js";

class TestElement {
  constructor(tagName, ownerDocument) {
    this.tagName = tagName;
    this.ownerDocument = ownerDocument;
    this.children = [];
    this.attributes = {};
    this.handlers = {};
    this.className = "";
    this.value = "";
    this.hidden = false;
    this._text = "";
  }
  set textContent(value) {
    this._text = String(value);
    this.children = [];
  }
  get textContent() {
    return this._text + this.children.map((child) => child.textContent).join("");
  }
  append(...nodes) {
    this._text = "";
    this.children.push(...nodes);
  }
  replaceChildren(...nodes) {
    this._text = "";
    this.children = [...nodes];
  }
  setAttribute(name, value) {
    this.attributes[name] = String(value);
  }
  getAttribute(name) {
    return this.attributes[name];
  }
  addEventListener(name, callback) {
    this.handlers[name] = callback;
  }
  dispatch(name) {
    this.handlers[name]?.({target: this});
  }
  focus() {
    this.ownerDocument.activeElement = this;
  }
}

class TestDocument {
  createElement(tagName) {
    return new TestElement(tagName, this);
  }
}

function find(node, predicate) {
  if (predicate(node)) return node;
  for (const child of node.children) {
    const result = find(child, predicate);
    if (result) return result;
  }
  return null;
}

function findAll(node, predicate, result = []) {
  if (predicate(node)) result.push(node);
  for (const child of node.children) findAll(child, predicate, result);
  return result;
}

function titleOf(card) {
  const heading = find(card, (node) => node.tagName === "h3");
  return heading.textContent;
}

const document = new TestDocument();
const container = document.createElement("div");
const rows = Array.from({length: 28}, (_, index) => ({
  id: `award-${index}`,
  record_type: index === 26 ? "contract" : "award",
  source: "usaspending",
  title: index === 27 ? "<script>alert(1)</script>" : `Award ${index}`,
  funder: index % 2 === 0 ? "Agency A" : "Agency B",
  program: `Program ${index}`,
  recipient: `Recipient ${index}`,
  recipient_state: "CA",
  start: `2026-${String(Math.floor(index / 27) + 1).padStart(2, "0")}-${String((index % 27) + 1).padStart(2, "0")}`,
  end: "2027-01-01",
  fiscal_year: 2026,
  amount: 100000 - index,
  currency: "USD",
  amount_basis: "Total obligated amount",
  url: index === 27 ? "http://example.gov/award" : `https://example.gov/award/${index}`,
  domain_tags: ["microplastics"],
}));
const payload = {
  schema_version: "funding-awards-v1",
  generated_at: "2026-12-09T18:39:18Z",
  caveat: "Amounts must not be added across awards.",
  counts: {exported_rows: 28},
  sources: {
    usaspending: {name: "USAspending.gov", checked_date: "2026-12-09", exported_rows: 28, available: true},
  },
  rows,
};

let requestedUrl;
let requestOptions;
const mounted = await mountFederalAwards(container, async (url, options) => {
  requestedUrl = url;
  requestOptions = options;
  return {ok: true, json: async () => payload};
});
assert.equal(mounted, payload);
assert.match(requestedUrl, /funding_awards\.json$/);
assert.equal(requestOptions.cache, "no-cache");
assert.equal(container.children[0].textContent, payload.caveat);
assert.match(container.children[1].textContent, /28 awards from USAspending\.gov, checked 2026-12-09/);

const cards = () => findAll(container, (node) => node.className === "upd-work");
assert.equal(cards().length, 25);
assert.equal(titleOf(cards()[0]), "<script>alert(1)</script>");
const unsafeTitleHeading = find(cards()[0], (node) => node.tagName === "h3");
assert.equal(unsafeTitleHeading.children.length, 0, "untrusted title is a text node, not markup");
assert.equal(unsafeTitleHeading.textContent, "<script>alert(1)</script>");
assert.equal(find(cards()[0], (node) => node.tagName === "a"), null, "HTTP URLs are not linked");
assert.ok(cards().some((card) => find(card, (node) => node.className === "federal-awards-tag")?.textContent === "Contract"));
assert.ok(cards()[0].textContent.includes("$99,973 USD"));
assert.ok(cards()[0].textContent.includes("Total obligated amount"));

const showAll = find(container, (node) => node.tagName === "button");
assert.equal(showAll.textContent, "Show all 28");
const shownLine = () => find(container, (node) => node.className === "upd-status federal-awards-shown");
assert.equal(shownLine().textContent, "Showing 25 of 28 awards.");
assert.equal(shownLine().getAttribute("aria-live"), "polite");
showAll.dispatch("click");
assert.equal(cards().length, 28);
assert.equal(showAll.hidden, true);
assert.equal(document.activeElement, cards()[25], "focus moves to the first revealed card");
assert.equal(shownLine().textContent, "Showing 28 of 28 awards.");

const sort = find(container, (node) => node.getAttribute("aria-label") === "Sort awards");
sort.value = "amount";
sort.dispatch("change");
assert.equal(titleOf(cards()[0]), "Award 0", "largest amount sorts first");
const funder = find(container, (node) => node.getAttribute("aria-label") === "Filter awards by funder");
funder.value = "Agency A";
funder.dispatch("change");
assert.equal(cards().length, 14, "funder filter narrows the awards");
assert.ok(cards().every((card) => card.textContent.includes("Agency A")));

const validContainer = document.createElement("div");
assert.equal(await mountFederalAwards(validContainer, async () => ({ok: true, json: async () => ({schema_version: "wrong", rows: []})})), null);
assert.equal(validContainer.textContent, "Federal awards are not available right now.");
assert.equal(validContainer.children.length, 1);
assert.equal(validContainer.children[0].getAttribute("role"), "status");

const failedContainer = document.createElement("div");
assert.equal(await mountFederalAwards(failedContainer, async () => ({ok: false, status: 503})), null);
assert.equal(failedContainer.textContent, "Federal awards are not available right now.");
console.log("federal awards runtime checks passed");

const amountContainer = document.createElement("div");
const amountRows = [
  {...rows[0], id: "blank", title: "Blank amount", amount: "", start: "2026-03-01"},
  {...rows[1], id: "euro", title: "Euro amount", amount: 5000, currency: "EUR", start: "2026-02-01"},
  {...rows[2], id: "usd", title: "Dollar amount", amount: 10, start: "2026-01-01"},
];
await mountFederalAwards(amountContainer, async () => ({ok: true, json: async () => ({...payload, rows: amountRows})}));
const amountCards = findAll(amountContainer, (node) => node.tagName === "article");
assert.ok(amountCards[0].textContent.includes("Amount not listed"), "an empty amount is not shown as $0");
assert.ok(amountCards[1].textContent.includes("5,000 EUR") && !amountCards[1].textContent.includes("$5,000"));
const amountSort = findAll(amountContainer, (node) => node.tagName === "select")[1];
amountSort.value = "amount";
amountSort.dispatch("change");
const sorted = findAll(amountContainer, (node) => node.tagName === "article");
assert.equal(titleOf(sorted[sorted.length - 1]), "Blank amount", "missing amounts sort last");
const noShowAll = find(amountContainer, (node) => node.tagName === "button");
assert.equal(noShowAll.hidden, true, "no Show all button for 25 rows or fewer");
