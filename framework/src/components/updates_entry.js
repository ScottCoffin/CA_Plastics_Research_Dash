// ALERTS-GLOBAL slice 4c: entry points to the research-updates sign-up page (/updates).
// Pure helpers: no DOM work at import time. Every render helper returns "" while UPDATES_OPEN is false,
// so the pages that call them look the same until the switch is flipped.
import {REGION_SLUGS, escapeHtml, globalDataUrl, loadJson, siteRoot} from "./atlas.js";

// Owner go/no-go: flip to true together with the Worker's ALERTS_OPEN, never before.
export const UPDATES_OPEN = false;

export const CONTINENT_KEYS = Object.freeze(["africa", "asia", "europe", "north-america", "south-america", "oceania", "antarctica"]);
export const WORLD_KEY = "world";
export const LIMITS = Object.freeze({places: 20, topics: 20, authors: 20, institutions: 20});

const ISO2 = /^[A-Z]{2}$/;
const TOPIC_ID = /^[a-z][a-z0-9_]{0,63}$/;
const AUTHOR_ID = /^A\d{1,15}$/;
const INSTITUTION_ID = /^I\d{1,15}$/;

// A place key is an ISO2 country code (upper case), a continent key, "world", or a registry region slug.
export function isPlaceKey(value) {
  return ISO2.test(value) || CONTINENT_KEYS.includes(value) || value === WORLD_KEY || REGION_SLUGS.includes(value);
}

// Keeps only well-formed, unique values, capped at the limit. Anything else (markup, paths, long text) is dropped.
function cleanList(values, isValid, limit) {
  const list = Array.isArray(values) ? values : [values];
  const kept = [];
  for (const raw of list) {
    const value = typeof raw === "string" ? raw.trim() : "";
    if (value && isValid(value) && !kept.includes(value)) kept.push(value);
    if (kept.length >= limit) break;
  }
  return kept;
}

// The /updates URL under the site root, prefilled with the selection. Invalid values are left out.
export function updatesUrl({places = [], topics = [], authors = [], institutions = []} = {}, root = siteRoot()) {
  const url = new URL("updates", root);
  for (const place of cleanList(places, isPlaceKey, LIMITS.places)) url.searchParams.append("place", place);
  for (const topic of cleanList(topics, (v) => TOPIC_ID.test(v), LIMITS.topics)) url.searchParams.append("topic", topic);
  for (const author of cleanList(authors, (v) => AUTHOR_ID.test(v), LIMITS.authors)) url.searchParams.append("author", author);
  for (const institution of cleanList(institutions, (v) => INSTITUTION_ID.test(v), LIMITS.institutions)) url.searchParams.append("institution", institution);
  return url.href;
}

// The place key of a registry region: its ISO2 country code for a country-wide region, else its slug
// (California has iso US-CA, so it uses "california"). "" when neither is usable.
export function placeKeyForRegion(entry = {}) {
  const iso = typeof entry?.iso === "string" ? entry.iso.trim() : "";
  if (ISO2.test(iso)) return iso;
  const slug = typeof entry?.slug === "string" ? entry.slug.trim() : "";
  return REGION_SLUGS.includes(slug) ? slug : "";
}

// Maps a continent name from the groups data (for example "North America") to its place key, or "".
export function continentPlaceKey(name) {
  const key = String(name ?? "").trim().toLowerCase().replace(/\s+/g, "-");
  return CONTINENT_KEYS.includes(key) ? key : "";
}

// An author or institution ID as /updates accepts it (A123 or I456), or "" when it is not one.
export function cleanAuthorId(raw) {
  const id = typeof raw === "string" ? raw.trim() : "";
  return AUTHOR_ID.test(id) ? id : "";
}

export function cleanInstitutionId(raw) {
  const id = typeof raw === "string" ? raw.trim() : "";
  return INSTITUTION_ID.test(id) ? id : "";
}

// An anchor to /updates with the selection prefilled. "" while the switch is off.
export function updatesLinkHtml(label, selection = {}, {className = "", open = UPDATES_OPEN, root = siteRoot()} = {}) {
  if (!open) return "";
  const cls = className ? ` class="${escapeHtml(className)}"` : "";
  return `<a${cls} href="${escapeHtml(updatesUrl(selection, root))}">${escapeHtml(label)}</a>`;
}

// A paragraph with one updates link, for pages that add a block (follow author, follow institution, groups).
export function updatesBlockHtml(lead, label, selection = {}, {className = "", linkClass = "", open = UPDATES_OPEN, root = siteRoot()} = {}) {
  if (!open) return "";
  const link = updatesLinkHtml(label, selection, {className: linkClass, open, root});
  return `<p${className ? ` class="${escapeHtml(className)}"` : ""}>${escapeHtml(lead)} ${link}</p>`;
}

// Shows html in a slot that is hidden in the markup. An empty html keeps the slot hidden, so a closed switch adds nothing visible.
export function fillUpdatesSlot(slot, html) {
  if (!slot) return false;
  slot.innerHTML = html;
  slot.hidden = !html;
  return Boolean(html);
}

// Fills a region overview's link once the region's place key is known. Reads the region's country code
// from regions.json, so the page needs no build-time placeholder. Returns true when the link was written.
export async function mountRegionUpdatesLink(slot, slug, {open = UPDATES_OPEN, entries = null, root = siteRoot()} = {}) {
  if (!open || !slot) return false;
  const list = entries ?? (await loadJson("regions.json", {url: globalDataUrl, optional: true}))?.regions ?? [];
  const entry = list.find((region) => region?.slug === slug);
  const key = placeKeyForRegion(entry);
  if (!key) return false;
  const name = entry.name || slug;
  return fillUpdatesSlot(slot, updatesLinkHtml(`Get updates for ${name}`, {places: [key]}, {className: "atlas-btn", open, root}));
}
