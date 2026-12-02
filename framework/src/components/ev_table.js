// Publication table for the Evidence map (EV-TABLE). New works are flagged rows plus a filter chip (EM-SCOPE-2).
// Plain DOM; the filtering, sorting and paging rules live in ev_table_model.js.
// Topic, matrix and work-type tags and journal names are buttons that set a page filter (onFilter); the page
// owns the filter state and the URL hash, and passes back which filters are on (isFilterOn).
import "./shared/topics.js";
import {loadJson, pageUrl, regionSlug, siteRoot} from "./atlas.js";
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
  const id = encodeURIComponent(authorId);
  if (regionSlug() === "california") return pageUrl(`authors#author=${id}`);
  return new URL(`author#author=${id}`, siteRoot()).href;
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
function rowHtml(row, isNew, metricsColumn, ctx, pendingDetail = false) {
  const title = pendingDetail ? "Loading…" : row.title || "Untitled work";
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

function shellHtml(hint = DEFAULT_HINT, metricsColumn = false) {
  const options = metricsColumn ? [...SORT_OPTIONS, METRIC_OPTION] : SORT_OPTIONS;
  const sortOptions = options.map(([key, label]) => `<option value="${key}">${label}</option>`).join("");
  const header = (key, label, cls = "") => `<th scope="col"${cls ? ` class="${cls}"` : ""}>`
    + `<button type="button" class="ev-sort" data-sort="${key}">${label}</button></th>`;
  return (hint ? `<p class="ev-hint">${escapeHtml(hint)}</p>` : "")
    + `<div class="ev-table-tools">`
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
    + `</div>`
    + `<div class="ev-active-filters" data-role="active" role="group" aria-label="Tag and journal filters" hidden></div>`
    + `<p class="ev-status" data-role="status" aria-live="polite" tabindex="-1">Loading works…</p>`
    + `<div class="ev-table-scroll"><table class="ev-works">`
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
    detail = null
  } = {}
) {
  container.classList.add("ev-table-root");
  container.innerHTML = shellHtml(hint, metricsColumn);
  const columnCount = metricsColumn ? COLUMN_COUNT + 1 : COLUMN_COUNT;
  const q = (role) => container.querySelector(`[data-role="${role}"]`);
  const el = {
    tools: container.querySelector(".ev-table-tools"),
    q: q("q"),
    min: q("min"),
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
    range: q("range")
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
    announcing: false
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
    minCites: el.min.value,
    oaOnly: el.oa.checked,
    newOnly: withNew && state.newOnly
  });

  const baseRows = () => (state.ids ? state.rows.filter((row) => state.ids.has(row.work_id)) : state.rows);
  // A detail-store table sorts the core rows (no titles, so same-day ties fall to work id) until every
  // title is loaded; rows then keep their places while their shards arrive. Display merges the details.
  const visibleRows = () => {
    const rows = detail && !allDetailsLoaded ? baseRows() : baseRows().map(mergedRow);
    return sortRows(filterRows(rows, filters(), today), state.sortKey, state.sortDir);
  };
  const ctx = {authorIds: state.authorIds, isOn: (key, label) => isFilterOn(key, label) === true};

  // The chip counts new works under every other filter, so it says how many a click would show.
  function syncNewChip() {
    const count = filterRows(baseRows(), filters(false), today).filter((row) => isNewWork(row, today)).length;
    el.newChip.textContent = `New (${count})`;
    el.newChip.setAttribute("aria-pressed", String(state.newOnly));
    el.newChip.classList.toggle("is-on", state.newOnly);
  }

  function fillAbstract(details) {
    const target = details.querySelector(".ev-abstract-text");
    const id = details.dataset.id;
    target.textContent = "Loading abstract…";
    loadAbstracts().then((abstracts) => {
      if (!details.open || !details.isConnected) return;
      if (abstracts === null) {
        target.textContent = "Abstract unavailable right now.";
        return;
      }
      const text = Object.prototype.hasOwnProperty.call(abstracts, id) ? abstracts[id] : "";
      target.textContent = typeof text === "string" && text.trim() ? text.trim() : noAbstractText(regionSlug());
    });
  }

  function syncSortControls() {
    el.sort.value = state.sortKey;
    el.dir.textContent = state.sortDir === "asc" ? "Ascending" : "Descending";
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
      ? items.map((row) => rowHtml(mergedRow(row), isNewWork(row, today), metricsColumn, ctx, isPending(row))).join("")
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
  const filterChanged = () => {
    state.note = "";
    if (el.q.value.trim()) ensureAllDetails(resetAndRender);
    else resetAndRender();
  };
  el.q.addEventListener("input", filterChanged);
  el.min.addEventListener("input", filterChanged);
  el.oa.addEventListener("change", filterChanged);
  el.sort.addEventListener("change", () => {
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
  el.dir.addEventListener("click", () => {
    state.note = "";
    state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
    resetAndRender();
  });
  el.csv.addEventListener("click", () => ensureAllDetails(downloadCsv));
  el.newChip.addEventListener("click", () => {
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
    if (button) pressFilter(button.dataset.filterKey, button.dataset.filterLabel, button.dataset.workId);
  });
  el.active.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-filter-key]");
    if (button) pressFilter(button.dataset.filterKey, button.dataset.filterLabel, "");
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
  const ready = Promise.all([resolveWorksRows(initialRows, loadJson), detail ? detail.authorIds : authorIdsReady()])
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
      setActiveFilters(list);
    },
    update(workIds) {
      if (!state.announcing) state.note = "";
      state.ids = workIds === null || workIds === undefined ? null : new Set(Array.from(workIds, String));
      resetAndRender();
    }
  };
}
