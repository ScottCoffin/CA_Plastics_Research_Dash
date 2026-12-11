// Publication table for the Evidence map (EV-TABLE). New works are flagged rows plus a filter chip (EM-SCOPE-2).
// Plain DOM; the filtering, sorting and paging rules live in ev_table_model.js.
// Topic, matrix and work-type tags and journal names are buttons that set a page filter (onFilter); the page
// owns the filter state and the URL hash, and passes back which filters are on (isFilterOn).
import "./shared/topics.js";
import {authorProfileHref, loadJson, regionSlug} from "./atlas.js";
import {workTypeLabel} from "./shared/labels.js";
import {
  DEFAULT_DIRS,
  SORT_KEYS,
  authorIdsByName,
  addedLabel,
  authorLineHtml,
  citednessText,
  dateLabel,
  escapeHtml,
  filterRows,
  isMatrixTag,
  isNewWork,
  noAbstractText,
  normaliseRows,
  pageInfo,
  pageRows,
  resolveWorksRows,
  rowFilters,
  sortRows,
  toCsv
} from "./ev_table_model.js";

const SORT_OPTIONS = [
  ["pub_date", "Published"],
  ["added", "Recently added"],
  ["year", "Year"],
  ["cited_by_count", "Citations"],
  ["title", "Title"],
  ["journal", "Journal"]
];
// VD-34: the journal metric column is opt-in (the Evidence map), so other tables keep their columns.
const METRIC_OPTION = ["two_yr_mean_citedness", "2-yr mean citedness (OpenAlex)"];
const METRIC_TIP = "Average citations received this year by the journal's works from the previous two years, "
  + "the open analogue of the impact factor.";
const COLUMN_COUNT = 6;
// Filter kinds as the names read in labels and announcements.
const KIND_NAMES = {topic: "topic", matrix: "matrix", type: "work type", journal: "journal"};

// Abstracts are a large file, so they load once, on the first "Abstract" expand, and are shared.
let abstractsPromise = null;

function loadAbstracts() {
  if (!abstractsPromise) {
    abstractsPromise = loadJson("work_text/abstracts.json")
      .then((payload) => (payload && payload.abstracts && typeof payload.abstracts === "object" ? payload.abstracts : {}))
      .catch(() => {
        abstractsPromise = null;
        return null;
      });
  }
  return abstractsPromise;
}

function topicApi() {
  return typeof window !== "undefined" ? window.AtlasTopics || null : null;
}

// The readable value of a filter: a topic or matrix name, a work type, or the journal itself.
function filterText(key, label) {
  if (key === "topic" || key === "matrix") {
    const api = topicApi();
    return api ? api.label(label) : label;
  }
  if (key === "type") return workTypeLabel(label);
  return label;
}

// A row tag as a button that sets (or, when on, clears) its page filter. The visible content is inner.
function tagButton(row, key, label, inner, ctx) {
  const on = ctx.isOn(key, label);
  return `<button type="button" class="ev-tag" data-filter-key="${key}" data-filter-label="${escapeHtml(label)}"`
    + ` data-work-id="${escapeHtml(row.work_id)}" aria-pressed="${on ? "true" : "false"}"`
    + ` aria-label="${escapeHtml(`Filter by ${KIND_NAMES[key]} ${filterText(key, label)}`)}">${inner}</button>`;
}

function topicChips(row, ctx) {
  const tags = [...new Set([...row.domain_tags, ...row.facet_tags])];
  const api = topicApi();
  const sorted = api ? api.sortTags(tags) : tags;
  return sorted.map((tag) => {
    const key = isMatrixTag(tag) ? "matrix" : "topic";
    const inner = api ? api.chip(tag) : escapeHtml(tag);
    return tagButton(row, key, tag, inner, ctx);
  }).join(" ");
}

function profileTopicRows(rows) {
  const counts = new Map();
  for (const row of rows || []) {
    for (const tag of new Set([...(row.domain_tags || []), ...(row.facet_tags || []), ...(row.tags || [])])) {
      if (typeof tag !== "string" || !tag) continue;
      counts.set(tag, (counts.get(tag) || 0) + 1);
    }
  }
  const api = topicApi();
  return [...counts].map(([key, count]) => ({key, count, label: api ? api.label(key) : key}))
    .sort((a, b) => b.count - a.count || (api ? api.order(a.key) - api.order(b.key) : a.label.localeCompare(b.label)) || a.label.localeCompare(b.label));
}

function profileTopicButton(key, label, count, pressed, workId = "") {
  const api = topicApi();
  const hasCount = Number.isFinite(Number(count));
  const inner = api ? api.chip(key, hasCount ? count : undefined) : `${escapeHtml(label)}${hasCount ? ` <span class="topic-count">${count}</span>` : ""}`;
  return `<button type="button" class="ev-tag ev-profile-topic" data-filter-key="topic" data-filter-label="${escapeHtml(key)}"`
    + `${workId ? ` data-work-id="${escapeHtml(workId)}"` : ""} aria-pressed="${pressed ? "true" : "false"}"`
    + ` aria-label="${escapeHtml(`Filter by topic ${label}${hasCount ? ` (${count} works)` : ""}`)}">${inner}</button>`;
}

// The work type (the study type of the work) as a tag button; blank when the work has no type.
function typeTag(row, ctx) {
  if (!row.type) return "";
  return tagButton(row, "type", row.type, `<span class="ev-type-name">${escapeHtml(workTypeLabel(row.type))}</span>`, ctx);
}

function linkLinks(row) {
  const links = [];
  const title = row.title || "this work";
  if (row.doi) links.push(`<a href="${escapeHtml(row.doi)}" aria-label="${escapeHtml(`DOI for ${title}`)}">DOI</a>`);
  if (row.is_oa && row.oa_url) {
    links.push(`<a href="${escapeHtml(row.oa_url)}" aria-label="${escapeHtml(`Open access copy of ${title}`)}">Open access copy</a>`);
  }
  if (/^W\d+$/.test(row.work_id)) {
    links.push(`<a href="https://openalex.org/${row.work_id}" aria-label="${escapeHtml(`OpenAlex record for ${title}`)}">OpenAlex record</a>`);
  }
  return links.length ? `<div class="ev-links">${links.join("")}</div>` : "";
}

function abstractHtml(row, title) {
  if (!row.has_abstract) return `<p class="ev-no-abstract">${escapeHtml(noAbstractText(regionSlug()))}</p>`;
  return `<details class="ev-abstract" data-id="${escapeHtml(row.work_id)}">`
    + `<summary>Abstract<span class="ev-sr-only"> for ${escapeHtml(title)}</span></summary>`
    + `<p class="ev-abstract-text">Loading abstract…</p></details>`;
}

// Blank when OpenAlex has no value; the screen-reader text says so.
function citednessHtml(row) {
  const text = citednessText(row.two_yr_mean_citedness);
  return text ? escapeHtml(text) : `<span class="ev-none">&ndash;<span class="ev-sr-only"> no value</span></span>`;
}

// Author profile targets, the same ones the Authors page uses: the California Authors page opens the author's
// drawer; every other region links to the global author profile.
function authorHref(authorId) {
  return authorProfileHref(authorId, regionSlug());
}

// Resolves to the name -> author_id map from the region index. A name shared by two different authors is left
// out. A failed index load leaves the names unlinked and the table still loads.
// The fields a region scope's detail shards and works_detail.json supply; the core owns the rest.
const DETAIL_FIELDS = ["title", "authors", "doi", "oa_url"];

function authorIdsReady() {
  return loadJson("index.json", {optional: true})
    .then((payload) => authorIdsByName(payload && payload.authors))
    .catch(() => new Map());
}

// ctx: {authorIds, isOn(key, label)} from the mounted table.
function profileAuthorLine(row, authorHrefFor) {
  const ids = Array.isArray(row.author_ids) ? row.author_ids : [];
  const names = Array.isArray(row.authors_list) ? row.authors_list
    : Array.isArray(row.authors) ? row.authors
      : typeof row.authors === "string" ? row.authors.split(/,\s*/).filter(Boolean) : [];
  return names.map((name, index) => {
    const author = ids.find((item) => item.name === name) || ids[index];
    if (!author || !author.id) return escapeHtml(name);
    const href = String((typeof authorHrefFor === "function" ? authorHrefFor(author.id) : "") || "");
    try {
      const parsed = new URL(href, "https://plastiverse.live/");
      if (parsed.protocol === "https:" && ((href.startsWith("/") && !href.startsWith("//")) || /^https:\/\//i.test(href))) {
        return `<a href="${escapeHtml(href)}">${escapeHtml(name)}</a>`;
      }
    } catch (_error) { /* Invalid callback URLs remain plain text. */ }
    return escapeHtml(name);
  }).join(", ");
}

function rowHtml(row, isNew, metricsColumn, ctx, pendingDetail = false, profileMode = false, authorHrefFor = authorHref) {
  const title = pendingDetail ? "Loading…" : row.title || "Untitled work";
  if (profileMode || row.profile_row) {
    const authors = profileAuthorLine(row, authorHrefFor);
    const tags = [...new Set([...(row.domain_tags || []), ...(row.facet_tags || []), ...(row.tags || [])])];
    const api = topicApi();
    const topicTags = (api ? api.sortTags(tags) : tags).map((tag) => profileTopicButton(tag, api ? api.label(tag) : tag, undefined, ctx.isOn("topic", tag), row.work_id)).join(" ");
    const meta = [row.year || "Date not listed", row.journal ? `Source: ${row.journal}` : "", `${row.cited_by_count.toLocaleString("en-US")} citations`]
      .filter(Boolean).map(escapeHtml).join(" · ");
    return `<tr class="ev-profile-work"><td colspan="${metricsColumn ? 7 : 6}">`
      + `${row.doi ? `<a class="ev-profile-title" href="${escapeHtml(row.doi)}" rel="noopener">${escapeHtml(title)}</a>` : `<span class="ev-profile-title">${escapeHtml(title)}</span>`}`
      + `<div class="ev-profile-meta">${meta}</div>`
      + (authors ? `<div class="ev-profile-authors">${authors}</div>` : "")
      + (topicTags ? `<div class="ev-profile-row-topics" aria-label="Work topics">${topicTags}</div>` : "")
      + (row.has_abstract ? abstractHtml(row, title) : `<p class="ev-no-abstract">No abstract available.</p>`)
      + `${linkLinks(row)}</td></tr>`;
  }
  const added = addedLabel(row);
  const badge = isNew
    ? ` <span class="ev-badge"${added ? ` title="Added ${escapeHtml(added)}"` : ""}>New`
      + `${added ? `<span class="ev-sr-only"> added ${escapeHtml(added)}</span>` : ""}</span>`
    : "";
  const journal = row.journal ? tagButton(row, "journal", row.journal, escapeHtml(row.journal), ctx) : "";
  return `<tr>`
    + `<td>${escapeHtml(dateLabel(row))}</td>`
    + `<td><span class="ev-title">${escapeHtml(title)}</span>${badge}`
    + `<div class="ev-authors">${authorLineHtml(row, ctx.authorIds, authorHref)}</div>${abstractHtml(row, title)}</td>`
    + `<td>${journal}</td>`
    + `<td><div class="topic-chips">${typeTag(row, ctx)}${topicChips(row, ctx)}</div></td>`
    + `<td class="num">${row.cited_by_count.toLocaleString("en-US")}</td>`
    + (metricsColumn ? `<td class="num">${citednessHtml(row)}</td>` : "")
    + `<td>${linkLinks(row)}</td>`
    + `</tr>`;
}

const DEFAULT_HINT = "Select heatmap cells or topic names to narrow this table.";

// The metric header: a sort button, and a link to the glossary entry that carries the definition.
function metricHeaderHtml() {
  const label = METRIC_OPTION[1];
  return `<th scope="col" class="num"><button type="button" class="ev-sort" data-sort="${METRIC_OPTION[0]}">${label}</button>`
    + `<a class="ev-col-help" href="./glossary#two-year-mean-citedness" data-atlas-tip="${escapeHtml(METRIC_TIP)}"`
    + ` aria-label="${escapeHtml(`Glossary: 2-yr mean citedness. ${METRIC_TIP}`)}">?</a></th>`;
}

function shellHtml(hint = DEFAULT_HINT, metricsColumn = false, profileMode = false) {
  const options = metricsColumn ? [...SORT_OPTIONS, METRIC_OPTION] : SORT_OPTIONS;
  const sortOptions = options.map(([key, label]) => `<option value="${key}">${label}</option>`).join("");
  const header = (key, label, cls = "") => `<th scope="col"${cls ? ` class="${cls}"` : ""}>`
    + `<button type="button" class="ev-sort" data-sort="${key}">${label}</button></th>`;
  return (hint ? `<p class="ev-hint">${escapeHtml(hint)}</p>` : "")
    + (profileMode ? `<div class="ev-profile-tools">`
      + `<label class="ev-field ev-field-search"><span>Search works</span><input type="search" data-role="q" autocomplete="off" placeholder="Title, author or journal"></label>`
      + `<label class="ev-field"><span>From year</span><input type="number" min="0" step="1" inputmode="numeric" data-role="from"></label>`
      + `<label class="ev-field"><span>To year</span><input type="number" min="0" step="1" inputmode="numeric" data-role="to"></label>`
      + `<label class="ev-field"><span>Sort works</span><select data-role="sort" autocomplete="off"><option value="newest">Newest</option><option value="oldest">Oldest</option><option value="citations">Citations</option><option value="title">Title</option></select></label>`
      + `<button type="button" class="ev-btn" data-role="clear">Clear all</button></div>` : "")
    + (profileMode ? `<div class="ev-profile-topic-filters" data-role="topic-filters" role="group" aria-label="Filter works by topic"><span>Topics</span></div>` : "")
    + (profileMode ? "" : `<div class="ev-table-tools">`
    + `<label class="ev-field ev-field-search"><span>Search</span>`
    + `<input type="search" data-role="q" autocomplete="off" placeholder="Title, author or journal"></label>`
    + `<label class="ev-field"><span>Minimum citations</span>`
    + `<input type="number" min="0" step="1" inputmode="numeric" data-role="min"></label>`
    + `<label class="ev-check"><input type="checkbox" data-role="oa"> Open access only</label>`
    + `<button type="button" class="ev-chip" data-role="new" aria-pressed="false"`
    + ` title="Works added to the map in the last 14 days">New (0)</button>`
    + `<label class="ev-field"><span>Sort by</span><select data-role="sort" autocomplete="off">${sortOptions}</select></label>`
    + `<button type="button" class="ev-btn" data-role="dir">Descending</button>`
    + `<button type="button" class="ev-btn" data-role="csv">Download CSV</button>`
    + `</div>`)
    + `<div class="ev-active-filters" data-role="active" role="group" aria-label="Tag and journal filters" hidden></div>`
    + `<p class="ev-status" data-role="status" aria-live="polite" tabindex="-1">Loading works…</p>`
    + `<div class="ev-table-scroll${profileMode ? " ev-profile-scroll" : ""}"><table class="ev-works${profileMode ? " ev-profile-works" : ""}">`
    + `<caption>${regionSlug() === "california" ? "Published works with a California author" : "Works found by the Atlas search"}</caption>`
    + `<thead><tr>${header("pub_date", "Published")}${header("title", "Title")}${header("journal", "Journal")}`
    + `<th scope="col">Topics</th>${header("cited_by_count", "Citations", "num")}`
    + `${metricsColumn ? metricHeaderHtml() : ""}<th scope="col">Links</th></tr></thead>`
    + `<tbody data-role="rows"></tbody></table></div>`
    + `<nav class="ev-pager" aria-label="Works pages"><button type="button" class="ev-btn" data-role="prev">Previous</button>`
    + `<span data-role="range" aria-live="off"></span>`
    + `<button type="button" class="ev-btn" data-role="next">Next</button></nav>`;
}

// Mounts the table into container. Resolves once rows are ready (never rejects; a load failure is
// shown inside the table). Supply initialRows to reuse normalized plastic-related rows already in
// memory; otherwise the table loads and normalizes its own works_detail.json payload. update(ids)
// limits the table to those work_ids; null shows all.
// hint: the line above the controls (default: the Evidence map heatmap hint; "" for none).
// metricsColumn: adds the 2-yr mean citedness column and sort (rows then need two_yr_mean_citedness).
// onFilter({key, label}) is called when a tag, journal or active-filter chip is pressed; the page toggles it.
// isFilterOn(key, label) tells the table whether that filter is on (aria-pressed).
export function mountWorksTable(
  container,
  {
    today = new Date(),
    hint = DEFAULT_HINT,
    initialRows,
    metricsColumn = false,
    newOnly = false,
    onNewChange = null,
    onFilter = null,
    isFilterOn = () => false,
    detail = null,
    abstractLoader = null,
    authorHref: authorHrefOption = authorHref,
    profileMode = false,
    topic = null
  } = {}
) {
  profileMode = profileMode || (Array.isArray(initialRows) && initialRows.some((row) => row && row.profile_row === true));
  container.classList.add("ev-table-root");
  container.innerHTML = shellHtml(hint, metricsColumn, profileMode);
  const columnCount = metricsColumn ? COLUMN_COUNT + 1 : COLUMN_COUNT;
  const q = (role) => container.querySelector(`[data-role="${role}"]`);
  const el = {
    tools: container.querySelector(".ev-table-tools"),
    q: q("q"),
    min: q("min"),
    from: q("from"),
    to: q("to"),
    clear: q("clear"),
    oa: q("oa"),
    newChip: q("new"),
    sort: q("sort"),
    dir: q("dir"),
    csv: q("csv"),
    active: q("active"),
    status: q("status"),
    rows: q("rows"),
    prev: q("prev"),
    next: q("next"),
    range: q("range"),
    topicFilters: q("topic-filters")
  };
  const state = {
    loaded: false,
    rows: [],
    ids: null,
    authorIds: new Map(),
    sortKey: "pub_date",
    sortDir: DEFAULT_DIRS.pub_date,
    page: 1,
    // Announcement for the last tag click ("Filtered by X."), shown in the status line until the next change.
    note: "",
    announcing: false,
    topic: topic || null
  };
  const openIds = new Set();
  let allDetailsPromise = null;
  let allDetailsLoaded = false;
  let renderVersion = 0;
  // Where focus goes after a tag click re-renders the table: {key, label, workId} of the pressed control.
  let pendingFocus = null;

  state.newOnly = newOnly === true;

  const filters = (withNew = true) => ({
    q: el.q.value,
    minCites: el.min ? el.min.value : "",
    oaOnly: el.oa ? el.oa.checked : false,
    newOnly: withNew && state.newOnly,
    topic: state.topic,
    fromYear: el.from ? el.from.value : null,
    toYear: el.to ? el.to.value : null
  });

  const baseRows = () => (state.ids ? state.rows.filter((row) => state.ids.has(row.work_id)) : state.rows);
  // A detail-store table sorts the core rows (no titles, so same-day ties fall to work id) until every
  // title is loaded; rows then keep their places while their shards arrive. Display merges the details.
  const visibleRows = () => {
    const rows = detail && !allDetailsLoaded ? baseRows() : baseRows().map(mergedRow);
    return sortRows(filterRows(rows, filters(), today), state.sortKey, state.sortDir);
  };
  const ctx = {authorIds: state.authorIds, isOn: (key, label) => profileMode && key === "topic" ? state.topic === label : isFilterOn(key, label) === true};
  let externalFilters = [];

  function syncProfileFilters() {
    if (!profileMode) return;
    const filters = [...externalFilters];
    if (state.topic) filters.unshift({key: "topic", label: state.topic, profile: true});
    if (el.from.value || el.to.value) filters.push({key: "year", label: `${el.from.value || "Any"}–${el.to.value || "Any"}`, profile: true});
    if (el.q.value.trim()) filters.push({key: "text", label: el.q.value.trim(), profile: true});
    el.active.replaceChildren();
    el.active.hidden = filters.length === 0;
    for (const {key, label, profile = false} of filters) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "ev-active-filter";
      button.dataset.filterKey = key;
      button.dataset.filterLabel = label;
      if (profile) button.dataset.profileFilter = "true";
      button.setAttribute("aria-label", `Remove ${key} filter ${label}`);
      button.textContent = `${key === "year" ? "Year" : key === "text" ? "Text" : "Topic"}: ${label} ×`;
      el.active.append(button);
    }
  }

  // The chip counts new works under every other filter, so it says how many a click would show.
  function syncNewChip() {
    if (!el.newChip) return;
    const count = filterRows(baseRows(), filters(false), today).filter((row) => isNewWork(row, today)).length;
    el.newChip.textContent = `New (${count})`;
    el.newChip.setAttribute("aria-pressed", String(state.newOnly));
    el.newChip.classList.toggle("is-on", state.newOnly);
  }

  function fillAbstract(details) {
    const target = details.querySelector(".ev-abstract-text");
    const id = details.dataset.id;
    target.textContent = "Loading abstract…";
    const load = typeof abstractLoader === "function" ? abstractLoader : loadAbstracts;
    Promise.resolve().then(load).then((payload) => {
      if (!details.open || !details.isConnected) return;
      if (payload === null) {
        target.textContent = "Abstract unavailable right now.";
        return;
      }
      const abstracts = payload && payload.abstracts && typeof payload.abstracts === "object" ? payload.abstracts : payload;
      const text = abstracts && Object.prototype.hasOwnProperty.call(abstracts, id) ? abstracts[id] : "";
      target.textContent = typeof text === "string" && text.trim() ? text.trim() : profileMode ? "No abstract available." : noAbstractText(regionSlug());
    }).catch(() => {
      if (details.open && details.isConnected) target.textContent = "Abstract unavailable right now.";
    });
  }

  function syncSortControls() {
    el.sort.value = profileMode
      ? state.sortKey === "cited_by_count" ? "citations" : state.sortKey === "title" ? "title" : state.sortDir === "asc" ? "oldest" : "newest"
      : state.sortKey;
    if (el.dir) el.dir.textContent = state.sortDir === "asc" ? "Ascending" : "Descending";
    container.querySelectorAll("th[scope='col'] .ev-sort").forEach((button) => {
      const active = button.dataset.sort === state.sortKey;
      button.parentElement.setAttribute("aria-sort", active ? (state.sortDir === "asc" ? "ascending" : "descending") : "none");
    });
  }

  // Puts focus back on the control the user pressed: the same tag in the same row, else the matching
  // toolbar chip, else the status line.
  function restoreFocus() {
    if (!pendingFocus) return;
    const {key, label, workId} = pendingFocus;
    pendingFocus = null;
    const selector = (extra = "") => `[data-filter-key="${key}"][data-filter-label="${CSS.escape(label)}"]${extra}`;
    const target = el.rows.querySelector(selector(`[data-work-id="${CSS.escape(workId)}"]`))
      || el.rows.querySelector(selector())
      || el.active.querySelector(selector());
    (target || el.status).focus();
  }

  // Toolbar chips for the active tag and journal filters, each one removes its filter.
  function setActiveFilters(list = []) {
    const items = Array.isArray(list) ? list : [];
    el.active.replaceChildren();
    el.active.hidden = items.length === 0;
    for (const {key, label} of items) {
      const text = filterText(key, label);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "ev-active-filter";
      button.dataset.filterKey = key;
      button.dataset.filterLabel = label;
      button.setAttribute("aria-label", `Remove ${KIND_NAMES[key]} filter ${text}`);
      button.textContent = `${KIND_NAMES[key].charAt(0).toUpperCase()}${KIND_NAMES[key].slice(1)}: ${text} `;
      const cross = document.createElement("span");
      cross.setAttribute("aria-hidden", "true");
      cross.textContent = "×";
      button.append(cross);
      el.active.append(button);
    }
  }

  function isPending(row) {
    return Boolean(detail && !detail.get(row.work_id) && !detail.isMissing(row.work_id));
  }

  // Only the fields the detail files own are merged; every other field stays the core's, so a detail
  // file from another build cannot change counts, dates or tags the filters and heatmap use.
  function mergedRow(row) {
    const extra = detail && detail.get(row.work_id);
    if (!extra) return row;
    const owned = {};
    for (const key of DETAIL_FIELDS) if (extra[key] !== undefined) owned[key] = extra[key];
    return normaliseRows([{...row, ...owned}])[0] || row;
  }

  function render() {
    if (!state.loaded) return;
    const version = ++renderVersion;
    const all = visibleRows();
    const info = pageInfo(all.length, state.page);
    state.page = info.page;
    const items = pageRows(all, info.page);
    el.rows.innerHTML = items.length
      ? items.map((row) => rowHtml(mergedRow(row), isNewWork(row, today), metricsColumn, ctx, isPending(row), profileMode, authorHrefOption)).join("")
      : `<tr><td class="ev-empty" colspan="${columnCount}">No works match these filters.</td></tr>`;
    el.rows.querySelectorAll("details.ev-abstract").forEach((details) => {
      details.addEventListener("toggle", () => {
        if (details.open) {
          openIds.add(details.dataset.id);
          fillAbstract(details);
        } else {
          openIds.delete(details.dataset.id);
        }
      });
      if (openIds.has(details.dataset.id)) details.open = true;
    });
    el.range.textContent = info.total ? `Showing ${info.start}–${info.end} of ${info.total}` : "Showing 0 of 0";
    const count = info.total
      ? `${info.total} ${info.total === 1 ? "work matches" : "works match"} the current filters.`
      : "";
    el.status.textContent = state.note ? `${state.note} ${count}`.trim() : count;
    syncProfileFilters();
    if (profileMode && el.topicFilters) {
      const topicRows = profileTopicRows(state.rows);
      el.topicFilters.replaceChildren();
      const label = document.createElement("span");
      label.textContent = "Topics";
      el.topicFilters.append(label);
      for (const topic of topicRows) {
        const holder = document.createElement("span");
        holder.innerHTML = profileTopicButton(topic.key, topic.label, topic.count, state.topic === topic.key);
        el.topicFilters.append(holder.firstElementChild);
      }
    }
    el.prev.disabled = info.page <= 1;
    el.next.disabled = info.page >= info.pages;
    syncSortControls();
    syncNewChip();
    if (detail && items.some((row) => !detail.isSettled(row.work_id))) {
      detail.need(items.map((row) => row.work_id)).then(() => {
        if (version === renderVersion) render();
      }).catch(() => {
        if (version !== renderVersion) return;
        const retry = document.createElement("button");
        retry.type = "button";
        retry.textContent = "Retry";
        retry.addEventListener("click", () => render());
        el.status.replaceChildren("Some publication details could not load. ", retry);
      });
    }
  }

  function ensureAllDetails(action) {
    if (!detail) return action();
    if (allDetailsLoaded) return action();
    if (!allDetailsPromise) {
      el.status.textContent = "Loading all titles…";
      allDetailsPromise = detail.loadAll().then(() => {
        allDetailsLoaded = true;
      }).catch(() => {
        allDetailsPromise = null;
        el.status.textContent = "All publication details could not load. Try again.";
      });
    }
    allDetailsPromise.then(() => {
      if (allDetailsLoaded) action();
    });
  }

  function resetAndRender() {
    state.page = 1;
    render();
  }

  function setProfileTopic(key) {
    const next = key === null || key === undefined || key === "" ? null : String(key);
    if (next === state.topic) return;
    state.note = next ? `Filtered by ${filterText("topic", next)}.` : "";
    state.topic = next;
    resetAndRender();
    if (profileMode && onFilter) onFilter({key: "topic", label: state.topic});
  }

  // Title sort needs every title, so a detail-store table loads them first; applySort never re-enters.
  function setSort(key) {
    if (key === "title") ensureAllDetails(() => applySort(key));
    else applySort(key);
  }

  function applySort(key) {
    state.note = "";
    if (state.sortKey === key) {
      state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
    } else {
      state.sortKey = key;
      state.sortDir = DEFAULT_DIRS[key];
    }
    resetAndRender();
  }

  // A tag, journal or chip press: announce the change, then let the page toggle the filter. The page redraws
  // the table through update(), which keeps the announcement.
  function pressFilter(key, label, workId) {
    const on = ctx.isOn(key, label);
    const text = filterText(key, label);
    state.note = on ? `Removed filter ${text}.` : `Filtered by ${text}.`;
    pendingFocus = {key, label, workId};
    if (onFilter) {
      state.announcing = true;
      try {
        onFilter({key, label});
      } finally {
        state.announcing = false;
      }
    }
    // The page may redraw the table more than once while it applies the filter, so focus moves last.
    restoreFocus();
  }

  function downloadCsv() {
    const doc = container.ownerDocument;
    const blob = new Blob(["\ufeff", toCsv(visibleRows())], {type: "text/csv;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const link = doc.createElement("a");
    link.href = url;
    link.download = regionSlug() === "california" ? "ca-plastics-works.csv" : `${regionSlug()}-works.csv`;
    doc.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // Typing and the table's own filter controls end any announcement. These are bound per control: a
  // toolbar-wide "input" listener also fires for the sort <select>, re-renders before the sort state is
  // updated, and snaps the select back to the old sort (EV-TABLE sort bug).
  const filterChanged = (event) => {
    state.note = "";
    if (el.q.value.trim()) ensureAllDetails(resetAndRender);
    else resetAndRender();
    if (profileMode && onFilter) {
      const key = event.currentTarget === el.from || event.currentTarget === el.to ? "year" : "text";
      onFilter(key === "year"
        ? {key, fromYear: el.from.value || null, toYear: el.to.value || null}
        : {key, label: el.q.value.trim() || null});
    }
  };
  el.q.addEventListener("input", filterChanged);
  if (el.from) el.from.addEventListener("input", filterChanged);
  if (el.to) el.to.addEventListener("input", filterChanged);
  if (el.min) el.min.addEventListener("input", filterChanged);
  if (el.oa) el.oa.addEventListener("change", filterChanged);
  el.sort.addEventListener("change", () => {
    if (profileMode) {
      const value = el.sort.value;
      state.sortKey = value === "citations" ? "cited_by_count" : value === "title" ? "title" : "pub_date";
      state.sortDir = value === "oldest" || value === "title" ? "asc" : "desc";
      resetAndRender();
      return;
    }
    if (el.sort.value === "title") return ensureAllDetails(() => {
      state.note = "";
      state.sortKey = "title";
      state.sortDir = DEFAULT_DIRS.title;
      resetAndRender();
    });
    state.note = "";
    state.sortKey = SORT_KEYS.includes(el.sort.value) ? el.sort.value : "pub_date";
    state.sortDir = DEFAULT_DIRS[state.sortKey];
    resetAndRender();
  });
  if (el.dir) el.dir.addEventListener("click", () => {
    state.note = "";
    state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
    resetAndRender();
  });
  if (el.csv) el.csv.addEventListener("click", () => ensureAllDetails(downloadCsv));
  if (el.clear) el.clear.addEventListener("click", () => {
    el.q.value = "";
    el.from.value = "";
    el.to.value = "";
    state.topic = null;
    externalFilters = [];
    state.note = "";
    resetAndRender();
    if (onFilter) onFilter({key: "clear", label: null});
  });
  if (el.newChip) el.newChip.addEventListener("click", () => {
    state.note = "";
    state.newOnly = !state.newOnly;
    resetAndRender();
    if (onNewChange) onNewChange(state.newOnly);
  });
  el.prev.addEventListener("click", () => {
    state.page -= 1;
    render();
  });
  el.next.addEventListener("click", () => {
    state.page += 1;
    render();
  });
  // Tag and journal buttons in the rows, and the removable chips in the toolbar.
  el.rows.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-filter-key]");
    if (!button) return;
    if (profileMode && button.dataset.filterKey === "topic") {
      pendingFocus = {key: "topic", label: button.dataset.filterLabel, workId: button.dataset.workId || ""};
      setProfileTopic(button.dataset.filterLabel === state.topic ? null : button.dataset.filterLabel);
      restoreFocus();
      return;
    }
    pressFilter(button.dataset.filterKey, button.dataset.filterLabel, button.dataset.workId);
  });
  el.topicFilters?.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-filter-key='topic']");
    if (button) {
      pendingFocus = {key: "topic", label: button.dataset.filterLabel, workId: ""};
      setProfileTopic(button.dataset.filterLabel === state.topic ? null : button.dataset.filterLabel);
      restoreFocus();
    }
  });
  el.active.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-filter-key]");
    if (!button) return;
    if (button.dataset.profileFilter === "true") {
      const {filterKey, filterLabel} = button.dataset;
      if (filterKey === "topic") state.topic = null;
      if (filterKey === "year") { el.from.value = ""; el.to.value = ""; }
      if (filterKey === "text") el.q.value = "";
      state.note = "";
      resetAndRender();
      if (onFilter) onFilter({key: filterKey, label: null, removed: filterLabel});
      return;
    }
    pressFilter(button.dataset.filterKey, button.dataset.filterLabel, "");
  });
  container.querySelectorAll("th .ev-sort").forEach((button) => {
    button.addEventListener("click", () => setSort(button.dataset.sort));
  });

  const setLoadedRows = (rows) => {
    state.rows = rows;
    state.loaded = true;
    el.status.textContent = "";
    render();
  };
  // With a detail store (region scopes) the author links arrive inside the detail shards, so the region's
  // large index.json is never needed; the store's map fills as shards load.
  const ready = Promise.all([resolveWorksRows(initialRows, loadJson),
    profileMode ? Promise.resolve(new Map()) : detail ? detail.authorIds : authorIdsReady()])
    .then(([rows, authorIds]) => {
      state.authorIds = authorIds;
      ctx.authorIds = authorIds;
      setLoadedRows(rows);
    })
    .catch(() => {
      el.status.textContent = "The works list is unavailable right now.";
      el.rows.innerHTML = "";
    });

  return {
    ready,
    // Sets the New chip from outside (URL hash). Does not call onNewChange.
    setNewOnly(on) {
      const next = on === true;
      if (next === state.newOnly) return;
      state.newOnly = next;
      resetAndRender();
    },
    // The removable chips above the table: [{key, label}] for each active tag or journal filter.
    setActiveFilters(list) {
      if (profileMode) {
        externalFilters = Array.isArray(list) ? list : [];
        syncProfileFilters();
      } else setActiveFilters(list);
    },
    setTopic(key) {
      setProfileTopic(key);
    },
    update(workIds) {
      if (!state.announcing) state.note = "";
      state.ids = workIds === null || workIds === undefined ? null : new Set(Array.from(workIds, String));
      resetAndRender();
    }
  };
}
