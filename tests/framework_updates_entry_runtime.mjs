// ALERTS-GLOBAL slice 4c: /updates entry-point helpers. Pure checks, run with node (no browser).
import assert from "node:assert/strict";
import {
  UPDATES_OPEN, cleanAuthorId, cleanInstitutionId, continentPlaceKey, fillUpdatesSlot, mountRegionUpdatesLink,
  placeKeyForRegion, updatesBlockHtml, updatesLinkHtml, updatesUrl,
} from "../framework/src/components/updates_entry.js";

const ROOT = "https://plastiverse.live/";
const check = (name, fn) => { fn(); console.log(`ok - ${name}`); };
const fakeSlot = () => ({innerHTML: "x", hidden: false});
const REGIONS = [
  {slug: "california", name: "California", iso: "US-CA"},
  {slug: "norway", name: "Norway", iso: "NO"},
];

check("the switch is ON since the owner opened updates (2026-12-08)", () => {
  assert.equal(UPDATES_OPEN, true);
});

check("updatesUrl builds a prefilled /updates URL under the root", () => {
  const url = updatesUrl({
    places: ["KE", "africa", "california", "world"], topics: ["occurrence_and_monitoring"], authors: ["A123"], institutions: ["I456"],
  }, ROOT);
  assert.equal(url, "https://plastiverse.live/updates?place=KE&place=africa&place=california&place=world&topic=occurrence_and_monitoring&author=A123&institution=I456");
  assert.equal(updatesUrl({}, "https://plastiverse.live/app/"), "https://plastiverse.live/app/updates");
  assert.equal(updatesUrl({places: "KE"}, ROOT), "https://plastiverse.live/updates?place=KE");
});

check("updatesUrl drops hostile and malformed values", () => {
  const url = new URL(updatesUrl({
    places: ["<script>", "../x", "ke", "KE&place=x", "US-CA", "a".repeat(500), "", null, {}, "NO", "NO", " SE "],
    topics: ["Bad Topic", "../x", "occurrence_and_monitoring\"><b>"],
    authors: ["A1<b>", "A", "X123", "I456", "A123 ", "https://evil.example/A1"],
    institutions: ["I456x", "A123", "I1;drop"],
  }, ROOT));
  assert.deepEqual(url.searchParams.getAll("place"), ["NO", "SE"]);
  assert.deepEqual(url.searchParams.getAll("topic"), []);
  assert.deepEqual(url.searchParams.getAll("author"), ["A123"]);
  assert.deepEqual(url.searchParams.getAll("institution"), []);
  assert.equal(url.pathname, "/updates");
});

check("updatesUrl caps each list and removes duplicates", () => {
  const many = Array.from({length: 30}, (_, i) => `A${i + 1}`);
  const url = new URL(updatesUrl({authors: [...many, "A1"]}, ROOT));
  assert.equal(url.searchParams.getAll("author").length, 20);
  assert.equal(new Set(url.searchParams.getAll("author")).size, 20);
});

check("placeKeyForRegion: country-wide uses ISO2, sub-national uses the slug", () => {
  assert.equal(placeKeyForRegion({slug: "norway", iso: "NO"}), "NO");
  assert.equal(placeKeyForRegion({slug: "kenya", iso: "KE"}), "KE");
  assert.equal(placeKeyForRegion({slug: "california", iso: "US-CA"}), "california");
  assert.equal(placeKeyForRegion({slug: "california"}), "california");
  assert.equal(placeKeyForRegion({slug: "<x>", iso: "bad"}), "");
  assert.equal(placeKeyForRegion({slug: "not-a-region", iso: "xx"}), "");
  assert.equal(placeKeyForRegion(undefined), "");
  assert.equal(placeKeyForRegion(null), "");
});

check("continentPlaceKey maps groups continent names and rejects the rest", () => {
  assert.equal(continentPlaceKey("North America"), "north-america");
  assert.equal(continentPlaceKey("Europe"), "europe");
  assert.equal(continentPlaceKey("Narnia"), "");
  assert.equal(continentPlaceKey(""), "");
});

check("author and institution IDs are cleaned", () => {
  assert.equal(cleanAuthorId(" A123 "), "A123");
  assert.equal(cleanAuthorId("A123x"), "");
  assert.equal(cleanAuthorId("<A1>"), "");
  assert.equal(cleanAuthorId(["A1"]), "");
  assert.equal(cleanInstitutionId("I456"), "I456");
  assert.equal(cleanInstitutionId("A456"), "");
});

check("every helper renders nothing while the switch is off", () => {
  assert.equal(updatesLinkHtml("Get updates", {places: ["KE"]}, {root: ROOT, open: false}), "");
  assert.equal(updatesBlockHtml("Lead.", "Follow", {authors: ["A1"]}, {root: ROOT, open: false}), "");
  assert.notEqual(updatesLinkHtml("Get updates", {places: ["KE"]}, {root: ROOT}), "");
  const slot = fakeSlot();
  assert.equal(fillUpdatesSlot(slot, updatesLinkHtml("x", {}, {root: ROOT, open: false})), false);
  assert.equal(slot.innerHTML, "");
  assert.equal(slot.hidden, true);
});

check("forced open: updatesLinkHtml renders an escaped, prefilled anchor", () => {
  const html = updatesLinkHtml("Get & updates", {places: ["KE"]}, {open: true, root: ROOT});
  assert.equal(html, '<a href="https://plastiverse.live/updates?place=KE">Get &amp; updates</a>');
  const classed = updatesLinkHtml("Follow", {authors: ["A1"]}, {open: true, root: ROOT, className: "atlas-btn"});
  assert.equal(classed, '<a class="atlas-btn" href="https://plastiverse.live/updates?author=A1">Follow</a>');
  const hostile = updatesLinkHtml("<img src=x onerror=1>", {}, {open: true, root: ROOT});
  assert.equal(hostile, '<a href="https://plastiverse.live/updates">&lt;img src=x onerror=1&gt;</a>');
});

check("forced open: updatesBlockHtml wraps the link in a paragraph", () => {
  const html = updatesBlockHtml("Lead.", "Follow", {institutions: ["I456"]}, {open: true, root: ROOT, className: "blk", linkClass: "btn"});
  assert.equal(html, '<p class="blk">Lead. <a class="btn" href="https://plastiverse.live/updates?institution=I456">Follow</a></p>');
});

check("forced open: fillUpdatesSlot shows a non-empty slot and keeps an empty one hidden", () => {
  const slot = fakeSlot();
  assert.equal(fillUpdatesSlot(slot, "<a href=\"#\">x</a>"), true);
  assert.equal(slot.hidden, false);
  assert.equal(fillUpdatesSlot(null, "<a>x</a>"), false);
});

// Region overview link (async: it awaits the region lookup).
const regionChecks = async () => {
  const norway = fakeSlot();
  assert.equal(await mountRegionUpdatesLink(norway, "norway", {open: true, entries: REGIONS, root: ROOT}), true);
  assert.equal(norway.innerHTML, '<a class="atlas-btn" href="https://plastiverse.live/updates?place=NO">Get updates for Norway</a>');
  assert.equal(norway.hidden, false);
  const california = fakeSlot();
  assert.equal(await mountRegionUpdatesLink(california, "california", {open: true, entries: REGIONS, root: ROOT}), true);
  assert.equal(california.innerHTML, '<a class="atlas-btn" href="https://plastiverse.live/updates?place=california">Get updates for California</a>');
  console.log("ok - region overview link uses the ISO2 code for a country and the slug for California");

  const closed = fakeSlot();
  assert.equal(await mountRegionUpdatesLink(closed, "norway", {open: false, entries: REGIONS, root: ROOT}), false);
  assert.equal(closed.innerHTML, "x");
  assert.equal(await mountRegionUpdatesLink(fakeSlot(), "norway", {open: true, entries: [], root: ROOT}), false);
  assert.equal(await mountRegionUpdatesLink(null, "norway", {open: true, entries: REGIONS, root: ROOT}), false);
  console.log("ok - region overview link writes nothing when closed, unknown or without a slot");
};
await regionChecks();
