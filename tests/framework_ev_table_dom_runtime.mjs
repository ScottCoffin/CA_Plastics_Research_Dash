// DOM runtime checks for the Evidence table's profile controls and author links.
import assert from "node:assert/strict";
import {profileRowsFromWorks} from "../framework/src/components/ev_table_model.js";

// Profile-mode topic controls, row tags, Clear all and controller setTopic share one selection.
{
  const {JSDOM} = await import("../framework/node_modules/jsdom/lib/api.js");
  const dom = new JSDOM("<!doctype html><html><head></head><body><div id='table'></div></body></html>", {url: "https://plastiverse.live/authors/A1/"});
  globalThis.window = dom.window;
  globalThis.document = dom.window.document;
  globalThis.location = dom.window.location;
  globalThis.history = dom.window.history;
  globalThis.CSS = {escape: (value) => String(value).replace(/[^a-zA-Z0-9_-]/g, "\\$&")};
  const {mountWorksTable} = await import("../framework/src/components/ev_table.js");
  const {authorWorksOptions} = await import("../site/assets/author_page.js");
  const table = document.querySelector("#table");
  const changes = [];
  const rows = profileRowsFromWorks([
    {work_id: "W101", title: "Air study", year: 2024, domain_tags: ["air", "common"]},
    {work_id: "W102", title: "Water study", year: 2023, domain_tags: ["common"]},
  ]);
  const controller = mountWorksTable(table, {initialRows: rows, profileMode: true, hint: "", onFilter: (change) => changes.push(change)});
  await controller.ready;
  const topicButtons = () => [...table.querySelectorAll("[data-role='topic-filters'] button[data-filter-key='topic']")];
  const topicButton = (key) => topicButtons().find((button) => button.dataset.filterLabel === key);
  assert.deepEqual(topicButtons().map((button) => button.dataset.filterLabel), ["common", "air"]);
  assert.equal(topicButton("common").getAttribute("aria-pressed"), "false");
  topicButton("air").click();
  assert.equal(table.querySelectorAll("tbody tr.ev-profile-work").length, 1);
  assert.equal(table.querySelector("tbody tr.ev-profile-work").textContent.includes("Air study"), true);
  assert.equal(topicButton("air").getAttribute("aria-pressed"), "true");
  assert.deepEqual(changes.at(-1), {key: "topic", label: "air"});
  table.querySelector(".ev-profile-row-topics button[data-filter-label='common']").click();
  assert.equal(table.querySelectorAll("tbody tr.ev-profile-work").length, 2);
  assert.equal(topicButton("common").getAttribute("aria-pressed"), "true");
  controller.setTopic("air");
  assert.equal(table.querySelectorAll("tbody tr.ev-profile-work").length, 1);
  assert.equal(topicButton("air").getAttribute("aria-pressed"), "true");
  table.querySelector("[data-role='clear']").click();
  assert.equal(table.querySelectorAll("tbody tr.ev-profile-work").length, 2);
  assert.equal(topicButton("air").getAttribute("aria-pressed"), "false");
  assert.equal(changes.at(-1).key, "clear");

  const linkedTable = document.createElement("div");
  document.body.append(linkedTable);
  const authorWork = {work_id: "W-AUTHORS", title: "Linked names", authors: ["Tatiana Recabarren", "Mariett Torres"], author_ids: ["A101", "A102"]};
  const authorRows = profileRowsFromWorks([authorWork]);
  const authorOptions = authorWorksOptions([authorWork], {scope: "norway"}, {}, {registry: []});
  const linkedController = mountWorksTable(linkedTable, {
    ...authorOptions, initialRows: authorRows, profileMode: true, hint: "",
  });
  await linkedController.ready;
  assert.deepEqual([...linkedTable.querySelectorAll(".ev-profile-authors a")].map((link) => [link.textContent, link.getAttribute("href")]), [
    ["Tatiana Recabarren", "https://plastiverse.live/author#author=A101&scope=norway"],
    ["Mariett Torres", "https://plastiverse.live/author#author=A102&scope=norway"],
  ], "author_page options preserve linked contributor names and shell hrefs");
  dom.window.close();
  delete globalThis.window;
  delete globalThis.document;
  delete globalThis.location;
  delete globalThis.history;
  delete globalThis.CSS;
}

console.log("framework_ev_table_dom_runtime: all checks passed");
