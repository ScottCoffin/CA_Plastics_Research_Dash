// Pure view model for the Evidence map publication table (EV-TABLE). No DOM access, no imports,
// so Node tests can run it directly. Dates are calendar days in UTC.

export const PAGE_SIZE = 25;
export const SORT_KEYS = ["pub_date", "added", "year", "cited_by_count", "title", "journal", "two_yr_mean_citedness"];
export const DEFAULT_DIRS = {
  pub_date: "desc",
  added: "desc",
  year: "desc",
  cited_by_count: "desc",
  title: "asc",
  journal: "asc",
  two_yr_mean_citedness: "desc"
};

const DAY_MS = 86400000;
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;
const ISO_MONTH = /^(\d{4})-(\d{2})$/;
const CSV_HEADER = [
  "work_id", "title", "authors", "journal", "publication_date", "year",
  "citations", "doi", "open_access", "open_access_url", "topics"
];

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);
}

// Only http(s) links are kept; anything else (javascript:, mailto:, junk) becomes "".
export function safeHttpUrl(value) {
  const text = typeof value === "string" ? value.trim() : "";
  if (!text) return "";
  try {
    const url = new URL(text);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : "";
  } catch (_error) {
    return "";
  }
}

export function safeHttpsUrl(value) {
  const text = typeof value === "string" ? value.trim() : "";
  if (!text) return "";
  try {
    const url = new URL(text);
    return url.protocol === "https:" ? url.href : "";
  } catch (_error) {
    return "";
  }
}

// Day number (days since 1970-01-01 UTC) for a YYYY-MM-DD string, or null when it is not a real date.
function parseIsoDay(value) {
  if (typeof value !== "string" || !ISO_DAY.test(value)) return null;
  const [year, month, day] = value.split("-").map(Number);
  const ms = Date.UTC(year, month - 1, day);
  const date = new Date(ms);
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return null;
  return Math.floor(ms / DAY_MS);
}

function isIsoMonth(value) {
  if (typeof value !== "string") return false;
  const match = ISO_MONTH.exec(value);
  return match !== null && Number(match[2]) >= 1 && Number(match[2]) <= 12;
}

function dayNumberOf(date) {
  if (!(date instanceof Date) || Number.isNaN(date.getTime())) return null;
  return Math.floor(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate()) / DAY_MS);
}

function textOf(value) {
  return typeof value === "string" ? value.trim() : "";
}

function stringList(value) {
  if (!Array.isArray(value)) return [];
  return [...new Set(value.map(textOf).filter(Boolean))];
}

function allTags(row) {
  return [...(row.domain_tags || []), ...(row.facet_tags || [])];
}

// One works_detail.json entry in the shape the table expects, or null when it has no work_id.
export function normaliseRow(raw) {
  if (!raw || typeof raw !== "object") return null;
  const workId = textOf(raw.work_id);
  if (!workId) return null;
  const pubDate = parseIsoDay(raw.pub_date) !== null || isIsoMonth(raw.pub_date) ? raw.pub_date : "";
  const yearNumber = Number(raw.year);
  const year = Number.isInteger(yearNumber) && yearNumber > 0 ? yearNumber : pubDate ? Number(pubDate.slice(0, 4)) : null;
  const authors = stringList(raw.authors);
  const authorCount = Number(raw.author_count);
  const citations = Number(raw.cited_by_count);
  return {
    work_id: workId,
    title: textOf(raw.title),
    year,
    pub_date: pubDate,
    first_seen: textOf(raw.first_seen),
    doi: safeHttpUrl(raw.doi),
    journal: textOf(raw.journal),
    type: textOf(raw.type),
    cited_by_count: Number.isFinite(citations) && citations > 0 ? Math.floor(citations) : 0,
    is_oa: raw.is_oa === true,
    oa_url: safeHttpUrl(raw.oa_url),
    plastic_related: raw.plastic_related === true ? true : raw.plastic_related === false ? false : null,
    ca_led: raw.ca_led === true,
    domain_tags: stringList(raw.domain_tags),
    facet_tags: stringList(raw.facet_tags),
    authors,
    author_count: Number.isInteger(authorCount) && authorCount >= authors.length ? authorCount : authors.length,
    has_abstract: raw.has_abstract === true,
    profile_row: raw.profile_row === true,
    author_ids: Array.isArray(raw.author_ids) ? raw.author_ids.map((author) => ({
      id: textOf(author && author.id),
      name: textOf(author && author.name)
    })).filter((author) => author.id && author.name) : []
  };
}

// Accepts the works_detail.json object (or a bare array); drops malformed and duplicate rows.
export function normaliseRows(payload) {
  const list = Array.isArray(payload) ? payload : payload && Array.isArray(payload.works) ? payload.works : [];
  const seen = new Set();
  const rows = [];
  for (const raw of list) {
    const row = normaliseRow(raw);
    if (row && !seen.has(row.work_id)) {
      seen.add(row.work_id);
      rows.push(row);
    }
  }
  return rows;
}

// Adapt author-file works to the shared table row shape without moving abstract text into table data.
export function profileRowsFromWorks(works) {
  const list = Array.isArray(works) ? works : works && Array.isArray(works.works) ? works.works : [];
  const rows = list.map((work) => {
    if (!work || typeof work !== "object") return null;
    const bylines = Array.isArray(work.bylines) ? work.bylines
      : Array.isArray(work.authorships) ? work.authorships
        : Array.isArray(work.authors) ? work.authors : [];
    const authorIds = Array.isArray(work.author_ids) ? work.author_ids : [];
    const authorNames = Array.isArray(work.author_names) ? work.author_names : [];
    const authors = bylines.map((author, index) => {
      if (typeof author === "string") return author;
      if (!author || typeof author !== "object") return "";
      return textOf(author.name || author.display_name || author.author?.display_name || author.author?.name
        || authorNames[index]);
    }).filter(Boolean);
    const rawAuthors = authors;
    const linkedAuthors = rawAuthors.map((name, index) => {
      const contributor = bylines[index];
      const rawId = contributor && typeof contributor === "object"
        ? contributor.author_id || contributor.id || contributor.author?.id
        : authorIds[index];
      const id = rawId && typeof rawId === "object" ? rawId.author_id || rawId.id : rawId;
      const idName = rawId && typeof rawId === "object" ? rawId.name || rawId.display_name : "";
      return {id: textOf(id), name: textOf(idName || name)};
    }).filter((author) => author.id);
    const publicationDate = textOf(work.pub_date || work.publication_date || work.publication_date_string);
    const rawDoi = textOf(work.doi_url || work.doi);
    const doiUrl = /^10\.\d{4,9}\/\S+$/i.test(rawDoi) ? `https://doi.org/${rawDoi}` : rawDoi;
    const year = Number(work.year) || (publicationDate ? Number(publicationDate.slice(0, 4)) : null);
    const hasAbstract = work.has_abstract === true || (typeof work.abstract === "string" && work.abstract.trim().length > 0);
    return {
      ...work,
      work_id: work.work_id || work.id,
      authors: rawAuthors,
      author_count: Number(work.author_count) || rawAuthors.length,
      author_ids: linkedAuthors,
      year,
      pub_date: publicationDate,
      cited_by_count: work.cited_by_count ?? work.citations,
      doi: safeHttpsUrl(doiUrl),
      oa_url: safeHttpsUrl(work.oa_url),
      has_abstract: hasAbstract,
      profile_row: true
    };
  });
  return normaliseRows(rows).map((row) => ({...row, authors_list: row.authors, authors: row.authors.join(", ")}));
}

// VD-34: copies each row with two_yr_mean_citedness (OpenAlex 2-yr mean citedness of its journal) from a
// journal_metrics.json payload, {journals: [{name, two_yr_mean_citedness, ...}]}. A missing name, a missing
// payload or a null value gives null, which sorts last.
export function attachJournalMetrics(rows, payload) {
  const byName = new Map();
  for (const item of payload && Array.isArray(payload.journals) ? payload.journals : []) {
    if (item && typeof item.name === "string") byName.set(item.name, item);
  }
  return (rows || []).map((row) => {
    const entry = byName.get(row.journal);
    const value = entry ? entry.two_yr_mean_citedness : null;
    return {...row, two_yr_mean_citedness: Number.isFinite(value) && value >= 0 ? value : null};
  });
}

// One decimal for the 2-yr mean citedness column; "" when there is no value.
export function citednessText(value) {
  return Number.isFinite(value) ? value.toFixed(1) : "";
}

// Resolve the table's plastic-related rows. Evidence can provide rows it has already normalized;
// other callers pass their payload loader to retain the default fetch/normalize/filter path.
export async function resolveWorksRows(initialRows, loader) {
  if (initialRows !== undefined) {
    if (!Array.isArray(initialRows)) {
      throw new TypeError("initialRows must be an array");
    }
    return initialRows.slice();
  }
  if (typeof loader !== "function") {
    throw new TypeError("loader must be a function when initialRows are omitted");
  }
  const payload = await loader("works_detail.json");
  return normaliseRows(payload).filter((row) => row.plastic_related === true);
}

// New works (owner 2026-11-29): a work is new when it was added to the map in the last `days` days.
// "Added" is the day the pipeline first saw the work (first_seen, the raw snapshot fetch time), not its
// publication date. Rows without a valid first_seen, and future dates, are not new.
export const NEW_WINDOW_DAYS = 14;
const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// Day number of the day a work was added (UTC calendar day of first_seen), or null.
export function addedDay(row) {
  const text = textOf(row && row.first_seen);
  return parseIsoDay(text.slice(0, 10));
}

export function isNewWork(row, today = new Date(), days = NEW_WINDOW_DAYS) {
  const added = addedDay(row);
  const todayDay = dayNumberOf(today);
  if (added === null || todayDay === null) return false;
  const age = todayDay - added;
  return age >= 0 && age <= days;
}

export function newRows(rows, today = new Date(), days = NEW_WINDOW_DAYS) {
  return (rows || []).filter((row) => isNewWork(row, today, days));
}

// "21 Nov 2026" for the day a work was added; "" when unknown.
export function addedLabel(row) {
  const day = addedDay(row);
  if (day === null) return "";
  const date = new Date(day * DAY_MS);
  return `${date.getUTCDate()} ${MONTH_NAMES[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
}

// Count of works added in the last `days` days from an {"YYYY-MM-DD": count} map (aggregates.json added_by_day).
export function countAddedByDay(byDay, today = new Date(), days = NEW_WINDOW_DAYS) {
  const todayDay = dayNumberOf(today);
  if (todayDay === null || !byDay || typeof byDay !== "object") return 0;
  let total = 0;
  for (const [day, count] of Object.entries(byDay)) {
    const n = parseIsoDay(day);
    const value = Number(count);
    if (n === null || !Number.isFinite(value) || value < 0) continue;
    const age = todayDay - n;
    if (age >= 0 && age <= days) total += Math.floor(value);
  }
  return total;
}

// The overview line: {text, linked}. Zero works gives the plain sentence and no link.
export function addedLine(count, days = NEW_WINDOW_DAYS) {
  const n = Math.max(0, Math.floor(Number(count)) || 0);
  if (n === 0) return {text: `No works added in the last ${days} days.`, linked: false, count: 0};
  return {text: `${n.toLocaleString("en-US")} ${n === 1 ? "work" : "works"} added in the last ${days} days.`, linked: true, count: n};
}

// filters: {q, minCites, oaOnly, newOnly}. q matches every whitespace-separated term
// against title, authors and journal. Blank or non-numeric minCites means no minimum.
export function filterRows(rows, filters = {}, today = new Date()) {
  const {q = "", minCites = null, oaOnly = false, newOnly = false, topic = null, fromYear = null, toYear = null} = filters || {};
  const terms = String(q ?? "").trim().toLowerCase().split(/\s+/).filter(Boolean);
  const min = minCites === null || minCites === undefined || String(minCites).trim() === "" ? NaN : Number(minCites);
  const hasMin = Number.isFinite(min);
  return (rows || []).filter((row) => {
    if (terms.length) {
      const authors = Array.isArray(row.authors) ? row.authors.join(" ") : String(row.authors || "");
      const haystack = [row.title, authors, row.journal].join(" ").toLowerCase();
      if (!terms.every((term) => haystack.includes(term))) return false;
    }
    if (hasMin && row.cited_by_count < min) return false;
    if (oaOnly && !row.is_oa) return false;
    if (newOnly && !isNewWork(row, today)) return false;
    if (topic && !allTags(row).includes(topic)) return false;
    const year = Number(row.year);
    if (fromYear !== null && fromYear !== "" && Number.isFinite(Number(fromYear)) && (!Number.isFinite(year) || year < Number(fromYear))) return false;
    if (toYear !== null && toYear !== "" && Number.isFinite(Number(toYear)) && (!Number.isFinite(year) || year > Number(toYear))) return false;
    return true;
  });
}

// Missing values always sort last, whatever the direction.
function compareValues(a, b, key, sign) {
  const va = sortValue(a, key);
  const vb = sortValue(b, key);
  if (va === null || vb === null) return (va === null) - (vb === null);
  const result = typeof va === "number" ? va - vb : va.localeCompare(vb, "en");
  return result * sign;
}

function sortValue(row, key) {
  if (key === "added") {
    const day = addedDay(row);
    return day === null ? null : day;
  }
  if (key === "year") return Number.isInteger(row.year) ? row.year : null;
  if (key === "cited_by_count") return Number.isFinite(row.cited_by_count) ? row.cited_by_count : null;
  if (key === "two_yr_mean_citedness") return Number.isFinite(row.two_yr_mean_citedness) ? row.two_yr_mean_citedness : null;
  const text = textOf(row[key]);
  return text ? text : null;
}

function compareRows(a, b, key, sign) {
  if (key !== "pub_date") return compareValues(a, b, key, sign);
  // Dated rows come first in both directions; undated rows are ordered by year, then last.
  const dayA = parseIsoDay(a.pub_date);
  const dayB = parseIsoDay(b.pub_date);
  if (dayA !== null && dayB !== null) return (dayA - dayB) * sign;
  if (dayA !== null || dayB !== null) return dayA !== null ? -1 : 1;
  return compareValues(a, b, "year", sign);
}

// Returns a new array. key defaults to pub_date; dir defaults to that key's default direction.
export function sortRows(rows, key = "pub_date", dir) {
  const sortKey = SORT_KEYS.includes(key) ? key : "pub_date";
  const direction = dir === "asc" || dir === "desc" ? dir : DEFAULT_DIRS[sortKey];
  const sign = direction === "asc" ? 1 : -1;
  return [...(rows || [])].sort((a, b) => {
    const primary = compareRows(a, b, sortKey, sign);
    if (primary) return primary;
    return a.title.localeCompare(b.title, "en") || a.work_id.localeCompare(b.work_id, "en");
  });
}

// Paging state for `total` rows. page is 1-based and clamped; start and end are 1-based (0 when empty).
export function pageInfo(total, page = 1, size = PAGE_SIZE) {
  const count = Math.max(0, Math.floor(Number(total)) || 0);
  const perPage = Math.max(1, Math.floor(Number(size)) || PAGE_SIZE);
  const pages = Math.max(1, Math.ceil(count / perPage));
  const current = Math.min(pages, Math.max(1, Math.floor(Number(page)) || 1));
  const start = count === 0 ? 0 : (current - 1) * perPage + 1;
  const end = Math.min(count, current * perPage);
  return {page: current, pages, size: perPage, total: count, start, end};
}

export function pageRows(rows, page = 1, size = PAGE_SIZE) {
  const list = rows || [];
  const info = pageInfo(list.length, page, size);
  if (info.total === 0) return [];
  return list.slice((info.page - 1) * info.size, info.page * info.size);
}

// "A, B, C et al. (27 authors)" when the byline is longer than max; otherwise the full list.
export function authorParts(row, max = 6) {
  const names = Array.isArray(row && row.authors_list) ? row.authors_list
    : Array.isArray(row && row.authors) ? row.authors
      : typeof (row && row.authors) === "string" ? row.authors.split(/,\s*/).filter(Boolean) : [];
  if (!names.length) return {names: [], more: ""};
  const total = Math.max(names.length, Number(row.author_count) || 0);
  const limit = Math.max(1, Math.floor(max));
  if (total <= limit && names.length <= limit) return {names, more: ""};
  return {names: names.slice(0, limit), more: `et al. (${total} authors)`};
}

export function authorLine(row, max = 6) {
  const {names, more} = authorParts(row, max);
  if (!names.length) return "";
  return more ? `${names.join(", ")} ${more}` : names.join(", ");
}

// name -> author_id from a region index.json authors list. A name shared by two different authors is
// left out, so a link never opens the wrong profile. Blank names and ids are skipped.
export function authorIdsByName(authors) {
  const byName = new Map();
  for (const author of Array.isArray(authors) ? authors : []) {
    const id = textOf(author && author.author_id);
    const name = textOf(author && author.name);
    if (!id || !name) continue;
    const prior = byName.get(name);
    byName.set(name, prior === undefined || prior === id ? id : null);
  }
  return new Map([...byName].filter(([, id]) => id !== null));
}

// Byline HTML. A name in idByName links to hrefFor(author_id); other names are plain text. With an
// empty map the result is the escaped authorLine text.
export function authorLineHtml(row, idByName, hrefFor, max = 6) {
  const {names, more} = authorParts(row, max);
  const shown = names.map((name) => {
    const id = idByName ? idByName.get(name) : undefined;
    return id ? `<a href="${escapeHtml(hrefFor(id))}">${escapeHtml(name)}</a>` : escapeHtml(name);
  });
  return [shown.join(", "), escapeHtml(more)].filter(Boolean).join(" ");
}

// Region rows never carry abstract text yet, so their wording says the abstract is not shown.
export function noAbstractText(slug) {
  return slug === "california" ? "No abstract available" : "Abstract not shown for this region yet.";
}

// ISO precision in table cells: full date, year-month, or year, otherwise a plain note.
export function dateLabel(row) {
  if (parseIsoDay(row && row.pub_date) !== null || isIsoMonth(row && row.pub_date)) return row.pub_date;
  return row && row.year ? String(row.year) : "Date not listed";
}

// Text cells that spreadsheet programs would read as formulas get a leading apostrophe.
function csvCell(value) {
  let text = value === null || value === undefined ? "" : String(value);
  if (typeof value === "string" && /^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function toCsv(rows) {
  const lines = [CSV_HEADER.join(",")];
  for (const row of rows || []) {
    const cells = [
      row.work_id,
      row.title,
      Array.isArray(row.authors) ? row.authors.join("; ") : row.authors || "",
      row.journal,
      row.pub_date,
      row.year,
      row.cited_by_count,
      row.doi,
      row.is_oa ? "yes" : "no",
      row.oa_url,
      allTags(row).join("; ")
    ];
    lines.push(cells.map(csvCell).join(","));
  }
  return `${lines.join("\r\n")}\r\n`;
}

// Clickable metadata (EV-TABLE tags). Matrix tags ("matrix:*") from facet_tags are one filter kind; every other
// topic tag from domain_tags or facet_tags is another. Study type is the work type; the journal is the journal.
export function isMatrixTag(tag) {
  return String(tag ?? "").startsWith("matrix:");
}

// The filters a row's tags and metadata can set: [{key, label}] in display order, without duplicates.
// key is a hash facet (topic, matrix, type or journal); label is the raw value the bundle indexes.
export function rowFilters(row) {
  const out = [];
  const seen = new Set();
  const add = (key, label) => {
    const id = `${key}\u0000${label}`;
    if (label && !seen.has(id)) {
      seen.add(id);
      out.push({key, label});
    }
  };
  for (const tag of allTags(row || {})) add(isMatrixTag(tag) ? "matrix" : "topic", textOf(tag));
  add("type", textOf(row && row.type));
  add("journal", textOf(row && row.journal));
  return out;
}
