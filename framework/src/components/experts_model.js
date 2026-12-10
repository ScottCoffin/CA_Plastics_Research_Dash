// Pure helpers for the Experts page (AT-5d). Ported from the classic site's Experts script
// (site/index.html: filteredAuthors, authorSummary, expertComparator, expertMetricsHtml,
// profileHtml, drawerStatsHtml, renderVirtualRows, openDrawer, the CSV export and the hash
// read/write). No DOM access at module load; the Node runtime test imports this file.
// Topic helpers come from the global AtlasTopics (components/shared/topics.js).
import {escapeHtml, loadJson, pageUrl, regionFileUrl, regionSlug} from "./atlas.js";

export const SORT_KEYS = ["ca_works", "cited_by", "h_index", "plastic_citations", "plastic_works", "m_quotient", "rising"];
export const SORT_FIELDS = Object.freeze({cited_by: "cited_by_count", h_index: "h_index", plastic_citations: "plastic_citations", plastic_works: "plastic_works_count", m_quotient: "m_quotient", rising: "rising_score"});

export function hasNumericRisingPct(authors) {
  return authors.some((author) => typeof author.rising_pct === "number" && Number.isFinite(author.rising_pct));
}
// Owner request 2026-11-12: experts default to plastics citations.
export const DEFAULT_SORT = "plastic_citations";
const OA_VALUES = ["", "oa", "closed"];
// Current affiliation (owner request 2026-11-13): "" is any; the rest match currentAffiliationStatus.
export const NOW_VALUES = ["", "ca", "outside", "unknown"];
export const CORRECTION_EMAIL = "theplastiverse@gmail.com";
export const EMPTY_MATCH_TEXT = "No authors match these filters.";
export const RISING_TITLE = "Rising citation momentum: trend in this author's share of all Atlas authors' plastics citations over the last 5 complete years (percentile among authors with at least 10 plastics citations in that window).";
export const CSV_HEADER = ["author_id", "name", "work_count", "ca_works_count", "first_year", "last_year", "ca_basis", "domain_tags", "institution_ids", "cited_by_count", "h_index", "plastic_works_count", "plastic_citations", "plastic_citation_share_pct", "topic_counts"];

export function loadScopeJson(scope, path) {
  return loadJson(path, {url: (file) => regionFileUrl(scope, file)});
}

// Both scope lists share this file layout. Detect older exports by the missing summary.
export async function loadScopeSummary(view, scope = regionSlug()) {
  const path = `views/${view}_summary.json`;
  // Only a 404 means the export predates views/. A rejected fetch or any other error propagates.
  const response = await fetch(regionFileUrl(scope, path), {cache: "no-cache"});
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
  const summary = await response.json();
  if (summary.schema !== 1 || !Number.isSafeInteger(summary.count) || summary.count < 0 ||
      !Number.isSafeInteger(summary.pageSize) || summary.pageSize < 1) {
    throw new Error(`Invalid ${view} summary`);
  }
  return summary;
}

export function scopePageSource(view, size, scope = regionSlug()) {
  const pages = new Map();
  function page(number) {
    let pending = pages.get(number);
    if (pending) {
      pages.delete(number);
    } else {
      pending = loadScopeJson(scope, `views/${view}_pages/${number + 1}.json`).catch((error) => {
        if (pages.get(number) === pending) pages.delete(number);
        throw error;
      });
    }
    pages.set(number, pending);
    if (pages.size > 48) pages.delete(pages.keys().next().value);
    return pending;
  }
  async function rows(ordinals) {
    const numbers = [...new Set(ordinals.map((ordinal) => Math.floor(ordinal / size)))];
    const loaded = await Promise.all(numbers.map(async (number) => [number, await page(number)]));
    const byNumber = new Map(loaded);
    return ordinals.map((ordinal) => {
      const row = byNumber.get(Math.floor(ordinal / size))[ordinal % size];
      if (!row) throw new Error(`Missing row ${ordinal + 1} in the ${view} snapshot`);
      return row;
    });
  }
  return {page, rows};
}

export function scopePager(anchor, label, onPage, {after = false, id = ""} = {}) {
  const container = document.createElement("nav");
  container.setAttribute("aria-label", label);
  if (id) {
    document.getElementById(id)?.remove();
    container.id = id;
  }
  container.hidden = true;
  container.innerHTML = '<button class="atlas-btn atlas-btn--secondary" type="button">Previous page</button> <button class="atlas-btn atlas-btn--secondary" type="button">Next page</button>';
  const [previous, next] = container.querySelectorAll("button");
  previous.addEventListener("click", () => onPage(-1));
  next.addEventListener("click", () => onPage(1));
  if (after) anchor.after(container);
  else anchor.before(container);
  return (page, size, count) => {
    const ended = (page + 1) * size >= count;
    const active = document.activeElement;
    container.hidden = count <= size;
    container.classList.toggle("button-row", !container.hidden);
    previous.disabled = page === 0;
    next.disabled = ended;
    if (previous.disabled && active === previous && !ended) next.focus();
    if (next.disabled && active === next && page > 0) previous.focus();
  };
}

// Sparse facet postings are delta-coded row numbers, packed unsigned LEB128 in base64.
export function decodeScopePosting(encoded = "") {
  const packed = atob(encoded);
  const rows = new Uint32Array(packed.length);
  let length = 0, delta = 0, scale = 1, ordinal = 0;
  for (let offset = 0; offset < packed.length; offset += 1) {
    const byte = packed.charCodeAt(offset);
    delta += (byte & 127) * scale;
    if (byte & 128) {
      scale *= 128;
      continue;
    }
    ordinal += delta;
    rows[length++] = ordinal;
    delta = 0;
    scale = 1;
  }
  return rows.subarray(0, length);
}

export function scopedAuthorDirectory(rows) {
  const fields = Object.values(SORT_FIELDS);
  const authors = rows.map(([author_id, name, primary_affiliations, ca_works_count, work_count, ...metrics], ordinal) => ({
    author_id, name, primary_affiliations, ca_works_count, work_count, ordinal,
    ...Object.fromEntries(fields.map((field, index) => [field, metrics[index]]))
  }));
  return {authors, byId: new Map(authors.map((author) => [author.author_id, author]))};
}

// The author search file is needed for a text query or for any sort other than the page's default.
export function needsAuthorDirectory(filters, defaultSort) {
  return Boolean(filters.search.trim()) || filters.sort !== defaultSort;
}

export function scopedAuthorOrdinals(summary, index, filters, directory, rankedIds) {
  const facets = ["tag", "institution", "institutionType", "caBasis", "oa", "now", "early"];
  const sets = facets.filter((facet) => filters[facet]).map((facet) => {
    const key = facet === "early" ? "1" : filters[facet];
    const values = index.postings[facet];
    const encoded = Object.hasOwn(values, key) ? values[key] : "";
    return Array.isArray(encoded) ? encoded : decodeScopePosting(encoded);
  });
  sets.sort((a, b) => a.length - b.length);
  const first = sets.shift() ?? (index.years.length ? index.years.keys() : Array.from({length: summary.count}, (_, ordinal) => ordinal));
  const remaining = sets.map((set) => new Set(set));
  const query = filters.search.trim().toLowerCase();
  const result = Array.from(first).filter((ordinal) => {
    if (!remaining.every((set) => set.has(ordinal))) return false;
    const [min, max] = index.years[ordinal];
    if (filters.yearFrom && (max === null || !(max >= Number(filters.yearFrom)))) return false;
    if (filters.yearTo && (min === null || !(min <= Number(filters.yearTo)))) return false;
    if (!query) return true;
    const author = directory.authors[ordinal];
    return authorMatchesSearch(author, query, rankedIds);
  });
  if (directory && filters.sort !== summary.defaultSort) {
    const compare = expertComparator(filters.sort);
    result.sort((a, b) => compare(directory.authors[a], directory.authors[b]));
  }
  return result;
}

export function orderTopicWeights(entries) {
  // AtlasTopics.weights preserves encounter order for equal-weight unknown tags.
  const {order} = topics();
  return entries.sort((a, b) => b[1] - a[1] || order(a[0]) - order(b[0]));
}

function topics() {
  const api = globalThis.AtlasTopics;
  if (!api) throw new Error("AtlasTopics is not loaded (shared/topics.js)");
  return api;
}

// ---- Hash state -----------------------------------------------------------------------------

// Page numbers are 1-based in the URL and omitted for page 1. Returns the 0-based page.
export function pageIndex(value) {
  const number = Number(value);
  return Number.isSafeInteger(number) && number > 1 ? number - 1 : 0;
}

export function parseExpertPage(hash) {
  return pageIndex(expertHashParams(hash).get("page"));
}

export function pageStatusText(page, size, count) {
  return `Page ${page + 1} of ${Math.max(1, Math.ceil(count / size))}`;
}

export function defaultFilters() {
  return {search: "", institutionType: "", institution: "", tag: "", yearFrom: "", yearTo: "", caBasis: "", oa: "", now: "", early: false, sort: DEFAULT_SORT, collab: false};
}

// Clears the filter selections; the sort order and the collaborator flag are kept (classic reset).
export function resetFilters(filters) {
  return {...filters, search: "", institutionType: "", institution: "", tag: "", yearFrom: "", yearTo: "", caBasis: "", oa: "", now: "", early: false};
}

// Accepts "#<params>" and the legacy "#experts?<params>" (and bare "#experts").
function expertHashParams(hash) {
  let raw = String(hash ?? "").replace(/^#/, "");
  if (raw === "experts") raw = "";
  else if (raw.startsWith("experts?")) raw = raw.slice("experts?".length);
  return new URLSearchParams(raw);
}

export function parseExpertHash(hash) {
  const params = expertHashParams(hash);
  const pick = (name) => params.get(name) || "";
  const filters = {
    search: pick("search"),
    institutionType: pick("institution_type"),
    institution: pick("institution"),
    tag: pick("tag"),
    yearFrom: pick("year_from"),
    yearTo: pick("year_to"),
    caBasis: pick("ca_basis"),
    oa: OA_VALUES.includes(pick("oa")) ? pick("oa") : "",
    now: NOW_VALUES.includes(pick("now")) ? pick("now") : "",
    early: params.get("early") === "1",
    sort: SORT_KEYS.includes(pick("sort")) ? pick("sort") : DEFAULT_SORT,
    collab: params.get("collab") === "1"
  };
  // Deep link #author=<id> opens that researcher's drawer once the data is loaded.
  const author = /^[A-Za-z0-9]{1,40}$/.test(pick("author")) ? pick("author") : "";
  return {filters, author};
}

export function formatExpertQuery(filters) {
  const params = new URLSearchParams();
  if (filters.search) params.set("search", filters.search);
  if (filters.institutionType) params.set("institution_type", filters.institutionType);
  if (filters.institution) params.set("institution", filters.institution);
  if (filters.tag) params.set("tag", filters.tag);
  if (filters.yearFrom) params.set("year_from", filters.yearFrom);
  if (filters.yearTo) params.set("year_to", filters.yearTo);
  if (filters.caBasis) params.set("ca_basis", filters.caBasis);
  if (filters.oa) params.set("oa", filters.oa);
  if (filters.now) params.set("now", filters.now);
  if (filters.early) params.set("early", "1");
  if (filters.sort && filters.sort !== DEFAULT_SORT) params.set("sort", filters.sort);
  if (filters.collab) params.set("collab", "1");
  return params.toString();
}

// "#<params>", or "" when every filter is at its default (the caller then drops the hash).
// `page` is the 0-based page; page 1 is omitted.
export function formatExpertHash(filters, page = 0) {
  const params = new URLSearchParams(formatExpertQuery(filters));
  if (page > 0) params.set("page", String(page + 1));
  const query = params.toString();
  return query ? `#${query}` : "";
}

// ---- Summaries and filtering ----------------------------------------------------------------

export function metricValue(value) {
  return value === null || value === undefined || value === "" || !Number.isFinite(Number(value)) ? null : Number(value);
}

export function workBasis(work) {
  if (work.ca_basis) return String(work.ca_basis);
  const led = Boolean(work.ca_led);
  const sampled = Boolean(work.ca_sampled || work.ca_setting === "sampled");
  if (led && sampled) return "both";
  if (led) return "ca-led";
  if (sampled) return "ca-sampled";
  if (work.ca_any_author) return "ca-affiliated";
  return "none";
}

export function primaryAffiliationText(author) {
  const primary = (author.primary_affiliations || []).map((item) => (typeof item === "string" ? item : item && item.name)).filter(Boolean);
  return primary.join(", ");
}

export function buildLookups(index, institutionList) {
  return {
    worksById: new Map(((index && index.works) || []).map((work) => [work.work_id, work])),
    institutionsById: new Map((institutionList || []).map((institution) => [institution.inst_id, institution]))
  };
}

// Per-author view model: works, tags, institutions and CA basis derived from the index lookups.
export function summarizeAuthor(author, worksById, institutionsById) {
  const works = (author.work_ids || []).map((id) => worksById.get(id)).filter(Boolean);
  const tags = [...new Set(works.flatMap((work) => [...(work.domain_tags || []), ...(work.facet_tags || [])]))].sort();
  const institutionIds = [...new Set(works.flatMap((work) => work.institution_ids || []).concat(author.institution_ids || []))];
  const institutionRows = institutionIds.map((id) => institutionsById.get(id)).filter(Boolean);
  const types = [...new Set(institutionRows.map((institution) => institution.atlas_type || "other"))];
  const caInstitutions = institutionRows.filter((institution) => institution.ca_flag);
  const bases = new Set(works.map(workBasis));
  const basis = bases.has("both") || (bases.has("ca-led") && bases.has("ca-sampled")) ? "both" : bases.has("ca-led") ? "ca-led" : bases.has("ca-sampled") ? "ca-sampled" : bases.has("ca-affiliated") ? "ca-affiliated" : "none";
  const years = works.map((work) => Number(work.year)).filter(Number.isFinite);
  const latest = years.length ? Math.max(...years) : null;
  const recentCount = latest === null ? 0 : works.filter((work) => Number(work.year) >= latest - 4).length;
  const topicWeights = topics().weights(works).filter(([tag]) => !topics().isMatrix(tag));
  const matrixWeights = topics().weights(works.map((work) => ({domain_tags: (work.facet_tags || []).filter(topics().isMatrix)}))).filter(([tag]) => topics().isMatrix(tag));
  return {...author, works, tags, topicWeights, matrixWeights, institutionRows, types, caInstitutions, basis, recentCount, latest};
}

export function buildAuthorSearchIndex(MiniSearchCtor, summaries) {
  const index = new MiniSearchCtor({idField: "author_id", fields: ["name", "author_id", "affiliation"], storeFields: []});
  index.addAll(summaries.map((author) => ({author_id: author.author_id, name: author.name || "", affiliation: primaryAffiliationText(author)})));
  return index;
}

// Ranked search (fuzzy, prefix, all words must match) returns the matching author ids.
export function searchAuthorIds(index, query) {
  return new Set(index.search(query, {prefix: true, fuzzy: 0.2, combineWith: "AND"}).map((hit) => hit.id));
}

function authorMatchesSearch(author, search, rankedIds) {
  const idMatch = String(author.author_id).toLowerCase() === search;
  return idMatch || (rankedIds ? rankedIds.has(author.author_id) :
    `${author.name} ${author.author_id}`.toLowerCase().includes(search));
}

// Tiebreak name key, as in scope_payloads.py _name_key: casefolded, NFKD, then without combining marks.
// toUpperCase().toLowerCase() approximates casefold (for example "ß" becomes "ss").
const nameKeys = new WeakMap();
function nameSortKey(author) {
  if (!nameKeys.has(author)) {
    const text = String(author.name ?? "");
    const folded = text.toUpperCase().toLowerCase().normalize("NFKD");
    nameKeys.set(author, [folded.replace(/\p{M}/gu, ""), folded, text]);
  }
  return nameKeys.get(author);
}

function compareTuples(a, b) {
  for (let index = 0; index < a.length; index += 1) {
    if (a[index] < b[index]) return -1;
    if (a[index] > b[index]) return 1;
  }
  return 0;
}

// Same order as the builder's default: works in the region, all works, name key, then author id.
function baseOrder(a, b) {
  return (b.ca_works_count || 0) - (a.ca_works_count || 0) || (b.work_count || 0) - (a.work_count || 0) ||
    compareTuples(nameSortKey(a), nameSortKey(b)) || compareTuples([a.author_id], [b.author_id]);
}

export function expertComparator(sortKey) {
  const field = Object.hasOwn(SORT_FIELDS, sortKey) ? SORT_FIELDS[sortKey] : undefined;
  if (!field) return baseOrder;
  // Null metrics sort last in either case; ties fall back to the CA-works order.
  return (a, b) => {
    const x = metricValue(a[field]);
    const y = metricValue(b[field]);
    if (x === null && y === null) return baseOrder(a, b);
    if (x === null) return 1;
    if (y === null) return -1;
    return y - x || baseOrder(a, b);
  };
}

// `rankedIds` is the MiniSearch id set for a non-empty query, or null (substring fallback).
export function filterAuthors(summaries, filters, rankedIds = null) {
  const search = filters.search.trim().toLowerCase();
  return summaries.filter((author) => {
    if (search && !authorMatchesSearch(author, search, rankedIds)) return false;
    if (filters.institutionType && !author.types.includes(filters.institutionType)) return false;
    if (filters.institution && !author.institutionRows.some((institution) => institution.inst_id === filters.institution)) return false;
    if (filters.tag && !author.tags.includes(filters.tag)) return false;
    if (filters.yearFrom && !author.works.some((work) => Number(work.year) >= Number(filters.yearFrom))) return false;
    if (filters.yearTo && !author.works.some((work) => Number(work.year) <= Number(filters.yearTo))) return false;
    if (filters.caBasis && author.basis !== filters.caBasis) return false;
    if (filters.oa === "oa" && !author.works.some((work) => work.is_oa)) return false;
    if (filters.oa === "closed" && !author.works.every((work) => !work.is_oa)) return false;
    if (filters.now && currentAffiliationStatus(author) !== filters.now) return false;
    if (filters.early && !author.early_career) return false;
    return true;
  }).sort(expertComparator(filters.sort));
}

// ca: at least one latest affiliation is in the California registry; outside: none is; unknown: no affiliation.
export function currentAffiliationStatus(author) {
  if (author.current_in_ca === true) return "ca";
  if (author.current_in_ca === false) return "outside";
  return "unknown";
}

// Badge for experts whose latest affiliations are outside California, with the last California year if known.
// Returns "" for everyone else.
export function currentAffiliationHtml(author) {
  if (author.current_in_ca !== false) return "";
  const year = Number.isInteger(author.last_ca_year) ? ` <span class="detail-meta">· last California affiliation ${escapeHtml(author.last_ca_year)}</span>` : "";
  return `<span class="now-badge">Now outside California</span>${year}`;
}

export function virtualWindow({scrollTop, clientHeight, rowHeight, count, overscan}) {
  const start = Math.max(0, Math.floor(scrollTop / rowHeight) - overscan);
  const end = Math.min(count, Math.ceil((scrollTop + clientHeight) / rowHeight) + overscan);
  return {start, end};
}

// Narrow screens wrap the metrics and affiliation lines more, so their slots are taller.
export function rowHeightForWidth(width) {
  return width < 640 ? 264 : 232;
}

// "N of M experts": N matching the filters, M in the whole index.
export function expertCountText(count, total) {
  return `${countFormat.format(count)} of ${countFormat.format(total)} author${total === 1 ? "" : "s"}`;
}

// ---- Row and drawer markup ------------------------------------------------------------------

const countFormat = new Intl.NumberFormat("en-US");
function metricNumber(value) {
  const number = metricValue(value);
  return number === null ? "—" : countFormat.format(number);
}

export function plasticShare(author) {
  const total = metricValue(author.cited_by_count);
  const plastic = metricValue(author.plastic_citations);
  return total && plastic !== null ? Math.round((plastic / total) * 100) : null;
}

export function mQuotientTitle(author) {
  return author.first_pub_year ? `m-quotient: h-index divided by years since first publication (${author.first_pub_year}).` : "m-quotient: h-index divided by years since first publication (first year unavailable).";
}

export function expertPageUrl(authorId) {
  return pageUrl(`expert.html#author=${encodeURIComponent(authorId)}`);
}

// Metric line; the active sort key is bold. Plastics citations carry their basis in a tooltip.
export function expertMetricsHtml(author, sortKey) {
  const share = plasticShare(author);
  const corpusOnly = author.plastic_basis === "atlas_corpus";
  const basisTitle = corpusOnly ? "Plastics citations are counted only over this author's works in the Atlas California corpus, not their whole OpenAlex record." : "Plastics citations are counted across this author's whole OpenAlex record (works classified as plastics-related).";
  const part = (key, text, title = "") => { const body = sortKey === key ? `<strong>${escapeHtml(text)}</strong>` : escapeHtml(text); return title ? `<span title="${escapeHtml(title)}">${body}</span>` : body; };
  return [part("h_index", `h ${metricNumber(author.h_index)}`), part("cited_by", `${metricNumber(author.cited_by_count)} citations`), part("plastic_citations", `${metricNumber(author.plastic_citations)} on plastics (${share === null ? "—" : `${share}%`})`, basisTitle), part("plastic_works", `${metricNumber(author.plastic_works_count)} plastics works`), part("m_quotient", `m ${author.m_quotient ?? "—"}`, mQuotientTitle(author)), ...(author.rising_pct === null || author.rising_pct === undefined ? [] : [part("rising", `rising: ${author.rising_pct}th percentile`, RISING_TITLE)])].join(" · ") + (corpusOnly ? ` <span class="basis-note" title="${escapeHtml(basisTitle)}">(CA corpus only)</span>` : "");
}

export function expertTopicsHtml(author) {
  if (!author.topicsHtml) {
    const chips = [...author.topicWeights, ...author.matrixWeights].map(([tag, count]) => topics().chip(tag, count));
    author.topicsHtml = chips.length
      ? `<div class="expert-topics" aria-label="Research topics with work counts">${chips.join("")}<button class="topic-more" type="button" data-author-id="${escapeHtml(author.author_id)}" hidden>+0 more</button></div>`
      : '<p class="card-meta">No topic tags yet</p>';
  }
  return author.topicsHtml;
}

// EM-SCOPE-3 phase 2: California-affiliation facts (the CA-only fallback, the CA basis and the
// "Now outside California" badge) appear only on the California scope; region rows omit them.
export function expertRowHtml(author, index, rowHeight, sortKey, {isCalifornia = true} = {}) {
  const years = author.first_year && author.last_year ? `${author.first_year}–${author.last_year}` : "Year unavailable";
  const primary = primaryAffiliationText(author);
  const caFallback = author.caInstitutions.length ? author.caInstitutions.map((institution) => institution.name).join(", ") : "No California affiliation";
  const affiliation = primary || (isCalifornia ? caFallback : "");
  const meta = [affiliation, years, `${author.recentCount} in recent 5 years`, isCalifornia ? author.basis : ""].filter(Boolean).join(" · ");
  const badge = isCalifornia ? currentAffiliationHtml(author) : "";
  const orcidUrl = safeOrcidUrl(author.orcid);
  const orcid = orcidUrl ? ` · <a href="${escapeHtml(orcidUrl)}" target="_blank" rel="noreferrer">ORCID</a>` : "";
  return `<div class="virtual-row" role="listitem" style="transform:translateY(${index * rowHeight}px);height:${rowHeight}px"><div class="card expert-card"><div class="card-header"><h3><button class="expert-link" type="button" data-author-id="${escapeHtml(author.author_id)}">${escapeHtml(author.name || "Unnamed author")}</button></h3><span class="expert-card-actions"><a class="expert-page-link" href="${escapeHtml(expertPageUrl(author.author_id))}" title="Open the full profile page">Full profile</a><span class="chip">${escapeHtml(author.ca_works_count ?? author.work_count ?? 0)} tagged works</span></span></div>${expertTopicsHtml(author)}<p class="expert-metrics">${expertMetricsHtml(author, sortKey)}${orcid}</p><p class="card-meta expert-affil" title="${escapeHtml(meta)}">${badge ? `${badge} · ` : ""}${escapeHtml(meta)}</p></div></div>`;
}

// Mail link for a profile correction (owner 2026-11-17: email, not a repository issue).
export function profileCorrectionUrl(name, authorId) {
  const subject = `Atlas correction: ${name || "Researcher"} (${authorId})`;
  return `mailto:${CORRECTION_EMAIL}?subject=${encodeURIComponent(subject)}`;
}

// Returns only HTTPS URLs (escaped by the caller), or "" for anything else.
export function safeHttpUrl(value) {
  try {
    const url = new URL(String(value ?? "").trim());
    return url.protocol === "https:" ? url.href : "";
  } catch {
    return "";
  }
}

export function safeOrcidUrl(value) {
  const match = /^(?:https:\/\/orcid\.org\/)?(\d{4}-\d{4}-\d{4}-\d{3}[\dX])$/.exec(String(value ?? "").trim());
  return match ? `https://orcid.org/${match[1]}` : "";
}

// Expert drawer profile from data/california/authors/<id>.json: owner-approved photo, ORCID bio, keywords and links.
// Returns "" when there is nothing to show. name labels the photo alt text.
export function profileHtml(profile, name = "") {
  if (!profile || typeof profile !== "object") return "";
  const parts = [];
  const photo = profile.photo || {};
  const thumb = safeHttpUrl(photo.thumb_url);
  if (thumb) {
    const source = safeHttpUrl(photo.source_url);
    const licenceUrl = safeHttpUrl(photo.license_url);
    const credit = photo.credit ? `Photo: ${escapeHtml(photo.credit)}` : "Photo";
    const licenceLabel = escapeHtml(photo.license || "Licence");
    const licenceHref = licenceUrl || source;
    const licence = licenceHref ? `<a href="${escapeHtml(licenceHref)}" target="_blank" rel="noreferrer">${licenceLabel}</a>` : escapeHtml(photo.license || "");
    const filePage = licenceUrl && source ? `<a href="${escapeHtml(source)}" target="_blank" rel="noreferrer">Source</a>` : "";
    const caption = [credit, licence, filePage].filter(Boolean).join(" · ");
    parts.push(`<figure class="drawer-photo"><img src="${escapeHtml(thumb)}" alt="Photo of ${escapeHtml(name || "researcher")}" loading="lazy" referrerpolicy="no-referrer" width="96"><figcaption>${caption}</figcaption></figure>`);
  }
  const bio = String(profile.bio || "").trim();
  if (bio) parts.push(`<p class="drawer-bio">${escapeHtml(bio)}<span class="detail-meta"> (from ORCID)</span></p>`);
  const keywords = (Array.isArray(profile.keywords) ? profile.keywords : []).filter((keyword) => String(keyword ?? "").trim());
  if (keywords.length) parts.push(`<div class="kw-chips">${keywords.map((keyword) => `<span class="kw-chip">${escapeHtml(String(keyword).trim())}</span>`).join("")}</div>`);
  const links = (Array.isArray(profile.links) ? profile.links : []).map((link) => ({label: String(link?.label ?? "").trim(), url: safeHttpUrl(link?.url)})).filter((link) => link.url);
  if (links.length) parts.push(`<ul class="drawer-links">${links.map((link) => `<li><a href="${escapeHtml(link.url)}" target="_blank" rel="noreferrer">${escapeHtml(link.label || link.url)}</a></li>`).join("")}</ul>`);
  const datasets = Array.isArray(profile.datasets) ? profile.datasets.filter((item) => item && typeof item === "object") : [];
  if (datasets.length) parts.push(`<h3>Datasets</h3><ul class="dataset-list">${datasets.map((item) => {
    const doi = String(item.doi ?? "").trim();
    const doiHref = /^10\.\d{4,9}\/\S+$/i.test(doi) ? safeHttpUrl(`https://doi.org/${doi}`) : "";
    const title = String(item.title || "Untitled dataset").trim();
    const titleHtml = doiHref ? `<a href="${escapeHtml(doiHref)}" target="_blank" rel="noreferrer">${escapeHtml(title)}</a>` : escapeHtml(title);
    const facts = [item.publisher, item.year, item.resourceType].map((value) => String(value ?? "").trim()).filter(Boolean);
    return `<li class="dataset"><h3>${titleHtml}</h3>${facts.length ? `<p class="grant-meta">${facts.map(escapeHtml).join(" · ")}</p>` : ""}</li>`;
  }).join("")}</ul>`);
  const funders = [...new Set((Array.isArray(profile.funders) ? profile.funders : []).map((value) => String(value ?? "").trim()).filter(Boolean))];
  if (funders.length) parts.push(`<h3>Funders acknowledged in works</h3><ul class="grant-list">${funders.map((funder) => `<li class="grant">${escapeHtml(funder)}</li>`).join("")}</ul>`);
  return parts.join("");
}

// California shows missing metrics as an em dash. Other regions omit those tiles.
// coauthorCount is null when the works carry no author_ids, so that tile is omitted.
export function drawerStatsHtml(author, works, coauthorCount, {isCalifornia = true} = {}) {
  const missing = isCalifornia ? "—" : null;
  const readMetric = (value) => {
    if (!isCalifornia && typeof value === "string" && !value.trim()) return null;
    return metricValue(value);
  };
  const formatStat = (value, format = metricNumber) => {
    if (value == null || (!isCalifornia && readMetric(value) === null)) return missing;
    return format(value);
  };
  const share = plasticShare(author);
  const corpusOnly = isCalifornia && author.plastic_basis === "atlas_corpus";
  const workYears = works.map((work) => isCalifornia ? Number(work.year) : readMetric(work.year));
  const years = workYears.filter(Number.isFinite);
  const latest = years.length ? Math.max(...years) : null;
  const recent = latest === null ? author.recentCount ?? null : workYears.filter((year) => year !== null && year >= latest - 4).length;
  const first = readMetric(author.first_year);
  const last = readMetric(author.last_year);
  const activeYears = first === null && last === null ? missing : `${first ?? "—"}–${last ?? "—"}`;
  const hasCitationTotal = typeof author.cited_by_count === "number" && Number.isFinite(author.cited_by_count);
  const plasticNote = [
    ...(!isCalifornia && !hasCitationTotal ? [] : [`${share === null ? "—" : share}% of total`]),
    corpusOnly ? "(CA corpus only)" : ""
  ].filter(Boolean).join(" ");
  const plasticsWorksLabel = isCalifornia ? "Plastics works" : "Works matching the plastics query";
  const plasticsCitationsLabel = isCalifornia ? "Plastics citations" : "Citations of those works";
  const tiles = [
    ["h-index", formatStat(author.h_index)],
    ["Total citations", formatStat(author.cited_by_count)],
    [plasticsCitationsLabel, formatStat(author.plastic_citations), plasticNote],
    [plasticsWorksLabel, formatStat(author.plastic_works_count)],
    ...(isCalifornia ? [["CA-affiliated works", metricNumber(author.ca_works_count)]] : []),
    ["m-quotient", formatStat(author.m_quotient, String), author.first_pub_year ? `first paper ${author.first_pub_year}` : ""],
    ["Rising (percentile)", formatStat(author.rising_pct, (value) => `${value}th`)],
    ["Years active", activeYears],
    ["Recent works (last 5 years)", formatStat(recent)]
  ];
  if (coauthorCount !== null) tiles.push(["Distinct co-authors", formatStat(coauthorCount)]);
  const visibleTiles = tiles.filter(([, value]) => value !== null);
  if (!visibleTiles.length) return "";
  const tileHtml = ([label, value, note = ""]) => `<div class="drawer-stat"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}${note ? `<span class="drawer-stat-note">${escapeHtml(note)}</span>` : ""}</dd></div>`;
  return `<dl class="drawer-stats" aria-label="Summary metrics">${visibleTiles.map(tileHtml).join("")}</dl>`;
}

// Affiliations are the author's own (owner 2026-11-12): OpenAlex affiliation history with years,
// else the institutions on this author's own authorships, never co-authors'.
export function historyFromAuthor(author, works, institutionsById, unnamedInstitution = "") {
  if (Array.isArray(author.affiliation_history) && author.affiliation_history.length) {
    return author.affiliation_history.map((item) => ({
      name: unnamedInstitution ? institutionsById.get(item.id)?.name || unnamedInstitution : item.name || item.id,
      years: item.years || []
    }));
  }
  return [...new Set(works.flatMap((work) => work.author_institution_ids || []).concat(author.institution_ids || []))]
    .map((id) => ({name: institutionsById.get(id)?.name || unnamedInstitution || id, years: []}));
}

// Id -> name from works' byline entries (authors: [{id, name}]). Entries without an id or name are skipped.
export function bylineNames(works) {
  const names = new Map();
  (Array.isArray(works) ? works : []).forEach((work) => {
    (Array.isArray(work?.authors) ? work.authors : []).forEach((author) => {
      const id = String(author?.id ?? "").trim();
      const name = String(author?.name ?? "").trim();
      if (id && name && !names.has(id)) names.set(id, name);
    });
  });
  return names;
}

// Byline under a work title (plain text): names in byline order (at most 10), the profiled author in bold,
// then "et al. (N authors)" using author_count. Returns "" when the work has no authors list (old snapshots).
const BYLINE_SHOWN = 10;
const DRAWER_OTHERS_SHOWN = 12;
export function workAuthorsHtml(work, authorId) {
  const raw = Array.isArray(work?.authors) ? work.authors : [];
  const named = raw.map((author) => ({id: String(author?.id ?? "").trim(), name: String(author?.name ?? "").trim()})).filter((author) => author.name);
  if (!named.length) return "";
  const shown = named.slice(0, BYLINE_SHOWN);
  const declared = Number.isInteger(work.author_count) && work.author_count > 0 ? work.author_count : 0;
  const total = declared > 0 ? Math.max(declared, named.length) : raw.length;
  const parts = shown.map(({id, name}) => (id && id === String(authorId) ? `<strong>${escapeHtml(name)}</strong>` : escapeHtml(name)));
  if (total > shown.length) parts.push(`et al. (${total} authors)`);
  return `<p class="work-authors">${parts.join(", ")}</p>`;
}

// Frequent co-authors: shared-work counts per co-author. CA experts are named from expertsById; other
// co-authors are named from the works' byline entries and left out when no name is recorded.
export function coauthorSummary(works, authorId, expertsById) {
  const coauthorIds = [...new Set(works.flatMap((work) => (work.author_ids || []).filter((id) => id !== authorId)))];
  const coauthorCount = works.some((work) => Array.isArray(work.author_ids)) ? coauthorIds.length : null;
  const sharedCounts = new Map();
  works.forEach((work) => new Set(work.author_ids || []).forEach((id) => { if (id !== authorId) sharedCounts.set(id, (sharedCounts.get(id) || 0) + 1); }));
  const namedCoauthors = [...sharedCounts.entries()].filter(([id]) => expertsById.has(id)).sort((a, b) => b[1] - a[1] || String(expertsById.get(a[0]).name).localeCompare(String(expertsById.get(b[0]).name)));
  const names = bylineNames(works);
  const otherCoauthors = [...sharedCounts.entries()]
    .filter(([id]) => !expertsById.has(id) && names.has(id))
    .map(([id, shared]) => ({author_id: id, name: names.get(id), shared}))
    .sort((a, b) => b.shared - a.shared || a.name.localeCompare(b.name));
  return {coauthorCount, namedCoauthors, otherCoauthors};
}

export function workDatasetsHtml(work) {
  const datasets = Array.isArray(work?.datasets) ? work.datasets : [];
  if (!datasets.length) return "";
  const labels = { "DataCite-relation": "DataCite relation", "DAS-match": "Data availability statement" };
  const items = datasets.map((dataset) => {
    const doi = String(dataset.doi ?? "").trim();
    const doiHref = /^10\.\d{4,9}\/[^\s<>"']+$/.test(doi) ? safeHttpUrl(`https://doi.org/${doi}`) : "";
    const relation = dataset.relation ? ` · relation: ${escapeHtml(dataset.relation)}` : "";
    const evidence = labels[dataset.evidence_type] || "Unrecognized evidence";
    return `<li>${doiHref ? `<a href="${escapeHtml(doiHref)}" target="_blank" rel="noreferrer">${escapeHtml(doi)}</a>` : escapeHtml(doi)} <span class="chip">Evidence: ${escapeHtml(evidence)}</span>${relation}</li>`;
  }).join("");
  return `<div class="work-datasets"><p><strong>Datasets</strong></p><ul>${items}</ul></div>`;
}

// Inner HTML of the researcher drawer. author is the summary merged with detail.author;
// ctx.histogramSvg(rows, opts) is optional (null when the expert_page helpers are missing).
export function drawerContentHtml({author, works, authorId, profile, expertsById, institutionsById, histogramSvg = null, regionSlug = "california", regionName = regionSlug, showDrawerActions = true, unnamedInstitution = ""}) {
  const isCalifornia = regionSlug === "california";
  const authorList = `${isCalifornia ? "California" : escapeHtml(regionName)} author list`;
  const authorCountLabel = `${isCalifornia ? "CA" : escapeHtml(regionName)} authors`;
  const connectedWorks = isCalifornia ? ` · ${escapeHtml(author.ca_works_count || 0)} CA-connected works` : "";
  const drawerTopics = works.length ? topics().weights(works, {matrices: true}) :
    orderTopicWeights([...(author.topicWeights || []), ...(author.matrixWeights || [])]);
  const history = historyFromAuthor(author, works, institutionsById, unnamedInstitution);
  const historyHtml = history.map((item) => { const years = item.years.length ? ` <span class="detail-meta">(${item.years.length > 1 ? `${Math.min(...item.years)}–${Math.max(...item.years)}` : item.years[0]})</span>` : ""; return `<li>${escapeHtml(item.name)}${years}</li>`; }).join("");
  const primaryText = primaryAffiliationText(author);
  const histogram = histogramSvg && Array.isArray(author.citations_by_year) && author.citations_by_year.length ? `<h3>Citations per year</h3><div class="drawer-histogram">${histogramSvg(author.citations_by_year, {width: 420, height: 180})}</div>` : "";
  const {coauthorCount, namedCoauthors, otherCoauthors} = coauthorSummary(works, authorId, expertsById);
  const otherHtml = otherCoauthors.length
    ? `<p class="detail-meta">Other co-authors (not on the ${authorList})</p><ul class="coauthor-list">${otherCoauthors.slice(0, DRAWER_OTHERS_SHOWN).map((c) => `<li><span>${escapeHtml(c.name)}</span> <span class="detail-meta">${c.shared} shared ${c.shared === 1 ? "work" : "works"}</span></li>`).join("")}</ul>${otherCoauthors.length > DRAWER_OTHERS_SHOWN ? `<p class="detail-meta">Plus ${otherCoauthors.length - DRAWER_OTHERS_SHOWN} more co-authors.</p>` : ""}`
    : "";
  const worksHtml = works.map((work) => {
    const doiUrl = safeHttpUrl(work.doi);
    const oaUrl = safeHttpUrl(work.oa_url);
    const links = [doiUrl ? `<a href="${escapeHtml(doiUrl)}" target="_blank" rel="noreferrer">DOI</a>` : "", oaUrl ? `<a href="${escapeHtml(oaUrl)}" target="_blank" rel="noreferrer">Open access</a>` : ""].filter(Boolean).join("");
    const tags = [...(work.domain_tags || []), ...(work.facet_tags || [])];
    const affiliations = (work.institution_ids || []).map((id) => institutionsById.get(id)?.name || (unnamedInstitution ? "" : id)).filter(Boolean).join(", ") || (work.institution_ids?.length ? unnamedInstitution : "not recorded");
    const abstractText = String(work.abstract || "").trim();
    const workId = work.work_id || work.id || "";
    const missingAbstract = !abstractText && !isCalifornia ? " data-abstract-missing" : "";
    const basis = isCalifornia ? ` · ${escapeHtml(workBasis(work))}` : "";
    return `<li class="work-detail"><strong>${escapeHtml(work.title || "Untitled work")}</strong>${workAuthorsHtml(work, authorId)}<p>${escapeHtml(work.year || "Year unavailable")} · ${escapeHtml(work.journal || "Journal unavailable")}${basis}</p><p>Affiliations: ${escapeHtml(affiliations)}</p>${tags.length ? `<div class="topic-chips">${topics().sortTags(tags).map((tag) => topics().chip(tag)).join("")}</div>` : ""}<details class="work-abstract" data-work-id="${escapeHtml(workId)}"${missingAbstract}><summary>Abstract</summary>${abstractText ? `<p>${escapeHtml(abstractText)}</p>` : '<p class="detail-meta">No abstract available</p>'}</details>${workDatasetsHtml(work)}${links ? `<div class="work-links">${links}</div>` : ""}</li>`;
  }).join("");
  const orcidUrl = safeOrcidUrl(author.orcid);
  const drawerActions = showDrawerActions ? `<p class="drawer-actions"><a class="button-link" href="${escapeHtml(expertPageUrl(author.author_id || authorId))}">Open full profile page</a>${orcidUrl ? ` <a href="${escapeHtml(orcidUrl)}" target="_blank" rel="noreferrer">ORCID profile</a>` : ""}</p>` : "";
  return `${primaryText ? `<p class="drawer-primary"><span class="detail-meta">Primary affiliation:</span> <strong>${escapeHtml(primaryText)}</strong></p>` : ""}<p class="detail-meta">${escapeHtml(author.author_id)} · ${escapeHtml(author.work_count || works.length)} works${connectedWorks}</p>${drawerActions}${profileHtml(profile, author.name)}${drawerStatsHtml(author, works, coauthorCount, {isCalifornia})}${histogram}<h3>Topics</h3>${drawerTopics.length ? `<div class="topic-chips">${drawerTopics.map(([tag, count]) => topics().chip(tag, count)).join("")}</div>` : '<p class="detail-meta">No topic tags yet.</p>'}<details class="drawer-section"><summary>Affiliation history <span class="drawer-section-count">(${history.length} ${history.length === 1 ? "institution" : "institutions"})</span></summary><div class="drawer-section-body">${history.length ? `<ul class="affiliation-list">${historyHtml}</ul>` : '<p class="detail-meta">No institution affiliations in this snapshot.</p>'}</div></details><details class="drawer-section"><summary>Frequent co-authors <span class="drawer-section-count">(${namedCoauthors.length} ${authorCountLabel}${otherCoauthors.length ? `, ${otherCoauthors.length} others` : ""})</span></summary><div class="drawer-section-body">${namedCoauthors.length ? `<ul class="coauthor-list">${namedCoauthors.map(([id, count]) => `<li><button type="button" class="coauthor-link" data-author-id="${escapeHtml(id)}">${escapeHtml(expertsById.get(id).name || id)}</button> <span class="detail-meta">${count} shared ${count === 1 ? "work" : "works"}</span></li>`).join("")}</ul>` : `<p class="detail-meta">No co-authors on the ${authorList}.</p>`}${otherHtml}</div></details><h3>Works</h3>${works.length ? '<div class="abstract-controls" role="group" aria-label="Abstract display"><button type="button" id="abstracts-expand">Expand all abstracts</button><button type="button" id="abstracts-collapse">Collapse all</button></div>' : ""}<ul class="works-list">${works.length ? worksHtml : '<li class="empty">No works are available for this researcher.</li>'}</ul><p><a href="${escapeHtml(profileCorrectionUrl(author.name, author.author_id || authorId))}">Report an error about this profile</a></p>`;
}

// ---- CSV export -----------------------------------------------------------------------------

export function csvRow(author) {
  return [author.author_id, author.name, author.work_count, author.ca_works_count, author.first_year, author.last_year, author.basis, (author.tags || []).join(";"), (author.institution_ids || []).join(";"), author.cited_by_count, author.h_index, author.plastic_works_count, author.plastic_citations, plasticShare(author), author.topicWeights.map(([tag, count]) => `${tag}:${count}`).join(";")];
}

// Every cell is quoted with embedded quotes doubled; null and undefined become empty cells.
export function csvText(authors) {
  return [CSV_HEADER, ...authors.map(csvRow)].map((row) => row.map((value) => `"${String(value ?? "").replaceAll('"', '""')}"`).join(",")).join("\n");
}
