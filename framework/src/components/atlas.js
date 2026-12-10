import {ATLAS_REGIONS} from "./region_registry.js";

// Shared runtime helpers for the Framework pages (AT-5).
// Data: pages fetch their region's payloads from Pages or R2 at runtime. Since PLAT-1
// (2026-11-17) the California pages live in src/california/ and deploy to /california/, while
// data/ and assets/ stay at the site root, so a California page reads ../data/. The side-by-side
// layout (app under /app/, scripts/serve_framework_preview.py without --assembled) adds one more
// level.

// Resolved lazily so Node tests can import this module (and modules that import it).
function pageBase() {
  return typeof document !== "undefined" ? document.baseURI : "http://localhost/app/";
}

// Region slugs with a data folder under data/<slug>/, from the generated region_registry.js (which
// reproduces regions/_registry.yml, tier A). California is the default region.
export const REGION_SLUGS = Object.freeze(ATLAS_REGIONS.map((r) => r.slug));
export const DEFAULT_REGION_SLUG = "california";
// Display names for the region slugs (wording on region pages). Keys are REGION_SLUGS.
export const REGION_NAMES = Object.freeze(Object.fromEntries(ATLAS_REGIONS.map((r) => [r.slug, r.name])));
const REGION_HOSTING = new Map(ATLAS_REGIONS.map((r) => [r.slug, r.hostingTier]));
const REGION_R2_BASE = "https://data.plastiverse.live/regions/";

// The display name of a region slug, or the slug itself when it is not in the registry.
export function regionName(slug = regionSlug()) {
  return REGION_NAMES[slug] || String(slug);
}

// The folder that holds data/, assets/, status.html and feed.xml, as an absolute URL.
export function siteRoot(base = pageBase()) {
  const url = new URL(base);
  // Region pages (every registry region; docs/REGION_PAGES.md) sit one folder deep.
  const slugs = REGION_SLUGS.join("|");
  const depth = (new RegExp(`\\/(?:${slugs})\\/[^/]*$`).test(url.pathname) ? 1 : 0) +
    (new RegExp(`\\/app\\/(?:(?:${slugs})\\/)?[^/]*$`).test(url.pathname) ? 1 : 0);
  return new URL(depth ? "../".repeat(depth) : "./", url);
}

// A file in the current page's folder (the California pages and expert.html share one folder).
export function pageUrl(path, base = pageBase()) {
  return new URL(String(path).replace(/^\/+/, ""), base).href;
}

// Data folders (docs/DATA_LAYOUT.md). California files live in data/california/, global files in
// data/global/, and only release.json and status.json sit at data/ itself. Pages build data URLs
// only through these helpers.
function dataFolderUrl(folder, path, base = pageBase()) {
  return new URL(String(path).replace(/^\/+/, ""), new URL(folder, siteRoot(base))).href;
}

// The region whose data a page reads: the region folder the page sits in, matched with the same
// one-folder-deep rule as siteRoot (so /norway/institutions, /app/norway/x and /<prefix>/belgium/x
// resolve), else California. Global pages such as /explore and / keep California data.
const REGION_FOLDER = new RegExp(`\\/(${REGION_SLUGS.join("|")})\\/[^/]*$`);

export function regionSlug(base = pageBase()) {
  const match = REGION_FOLDER.exec(new URL(base).pathname);
  return match ? match[1] : DEFAULT_REGION_SLUG;
}

export function regionHostingTier(slug = regionSlug()) {
  return REGION_HOSTING.get(slug) ?? "pages";
}

function regionDataFolder(slug, base) {
  if (regionHostingTier(slug) === "pages") return new URL(`data/${slug}/`, siteRoot(base));
  const page = new URL(base);
  const override = page.searchParams.get("regiondata");
  if (!override) return new URL(`${slug}/`, REGION_R2_BASE);
  const folder = new URL(override, page);
  if (/^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(override.trim()) ||
      override.includes("\\") || folder.origin !== page.origin || folder.search || folder.hash) {
    throw new TypeError("The regiondata override must be a same-origin relative folder");
  }
  if (!folder.pathname.endsWith("/")) folder.pathname += "/";
  return folder;
}

// Explicit scope loads (parameterised Framework routes, previews and cross-scope views) must name
// a registry scope. Path-derived regionDataUrl keeps its historical California fallback.
export function regionFileUrl(slug, file, base = pageBase()) {
  const scope = String(slug);
  if (!REGION_HOSTING.has(scope)) throw new RangeError(`Unknown region scope: ${scope}`);
  const folder = regionDataFolder(scope, base);
  return new URL(`./${String(file).replace(/^\/+/, "")}`, folder).href;
}

export function regionDataUrl(path, base = pageBase()) {
  return regionFileUrl(regionSlug(base), path, base);
}

export function globalDataUrl(path) {
  return dataFolderUrl("data/global/", path);
}

export function rootDataUrl(path) {
  return dataFolderUrl("data/", path);
}

export function classicUrl(path = "") {
  return new URL(String(path).replace(/^\/+/, ""), siteRoot()).href;
}

// The interactive author profile is the single full-profile destination in Phase 1.
export function authorProfileHref(id, scope = "", base = pageBase()) {
  // Never throws: a bad ID links to the profile chooser and an unknown scope is dropped, so one odd row
  // cannot break a whole list, network or search result.
  const authorId = String(id ?? "").trim();
  if (!/^A\d+$/.test(authorId)) return new URL("author", siteRoot(base)).href;
  const params = new URLSearchParams({author: authorId});
  if (scope && REGION_HOSTING.has(String(scope))) params.set("scope", String(scope));
  return new URL(`author#${params}`, siteRoot(base)).href;
}

// Loads a California file (data/california/<path>) unless {url} names another data folder helper.
export async function loadJson(path, {optional = false, url = regionDataUrl} = {}) {
  const response = await fetch(url(path), {cache: "no-cache"});
  if (!response.ok) {
    if (optional) return null;
    throw new Error(`${path} returned HTTP ${response.status}`);
  }
  return response.json();
}

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);
}

export function formatCount(value) {
  return Number.isSafeInteger(value) && value >= 0 ? new Intl.NumberFormat("en-US").format(value) : "Unavailable";
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// UX-14: "12 Nov 2026, 17:09 UTC" for prose; null when the value is not a timestamp.
export function formatRefresh(value) {
  const date = new Date(String(value ?? ""));
  if (!/^\d{4}-\d{2}-\d{2}T/.test(String(value ?? "")) || Number.isNaN(date.getTime())) return null;
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}, ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())} UTC`;
}

// Same view model as the classic About tab (site/index.html aboutViewModel).
export function aboutViewModel(metadata, index) {
  const current = metadata && typeof metadata === "object" ? metadata : {};
  const indexData = index && typeof index === "object" ? index : {};
  const counts = current.counts && typeof current.counts === "object" ? current.counts : {};
  const generatedAt = typeof current.generated_at === "string" ? current.generated_at.trim() : "";
  const isFixture = generatedAt === "fixture";
  const refreshDisplay = isFixture ? null : formatRefresh(generatedAt);
  const refreshIso = refreshDisplay ? new Date(generatedAt).toISOString() : null;
  const refreshText = isFixture
    ? "Example data loaded — sample data, not a current refresh."
    : refreshDisplay
      ? `Last refresh: ${refreshDisplay}`
      : generatedAt
        ? `Last refresh (UTC): ${generatedAt}`
        : "Refresh time unavailable";
  // UX-6: each count carries its definition, so pages with different filters can be compared.
  const stats = [
    ["Authors", counts.authors, "California-affiliated authors with at least one published work."],
    ["Works", counts.works, "Distinct published works with a California author."],
    ["Institutions", counts.institutions, "Every institution on those works, including out-of-state co-authors."],
    ["California institutions", counts.ca_institutions, "California institutions with any published work. The Institutions page lists only those with a plastic-related work, so it shows fewer."]
  ];
  // UX-14: "Labeled works" is shown only when it differs from Works (every published work carries a label row).
  if (counts.labeled_works !== counts.works) stats.push(["Labeled works", counts.labeled_works, "Published works with a topic and relevance label."]);
  const rows = stats.map(([label, value, note]) => ({label, value: formatCount(value), note}));
  rows.push({label: "Schema", value: current.schema_version || indexData.schema_version || "Unavailable"});
  return {isFixture, refreshText, refreshDisplay, refreshIso, stats: rows};
}

// A DOI is shown only when it looks like a DOI (same rule as the classic About tab).
export function releaseDoi(release) {
  return release && typeof release.doi === "string" && /^10\.\d+\/[\w./-]+$/.test(release.doi) ? release.doi : null;
}
