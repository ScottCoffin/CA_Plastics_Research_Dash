// Publication table for the Evidence map (EV-TABLE). New works are flagged rows plus a filter chip (EM-SCOPE-2).
// Plain DOM; the filtering, sorting and paging rules live in ev_table_model.js.
import "./shared/topics.js";
import {loadJson, pageUrl, regionSlug} from "./atlas.js";
import {
  DEFAULT_DIRS,
  authorIdsByName,
  addedLabel,
  authorLineHtml,
  citednessText,
  dateLabel,
  escapeHtml,
  filterRows,
  isNewWork,
  noAbstractText,
  normaliseRows,
  pageInfo,
  pageRows,
  resolveWorksRows,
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

function topicChips(row) {
  const tags = [...row.domain_tags, ...row.facet_tags];
  const api = topicApi();
  if (!api) return tags.map((tag) => escapeHtml(tag)).join(" ");
  return api.sortTags(tags).map((tag) => api.chip(tag)).join(" ");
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

// Region pages link author names to their profile (expert.html) when the region index lists the author.
function expertHref(authorId) {
  return pageUrl(`expert.html#author=${encodeURIComponent(authorId)}`);
}

// Resolves to the name -> author_id map. California keeps plain names; a failed index load leaves them
// unlinked and the table still loads.
function authorIdsReady() {
  if (regionSlug() === "california") return Promise.resolve(new Map());
  return loadJson("index.json", {optional: true})
    .then((payload) => authorIdsByName(payload && payload.authors))
    .catch(() => new Map());
}

function rowHtml(row, isNew, metricsColumn = false, authorIds = null) {
  const title = row.title || "Untitled work";
  const added = addedLabel(row);
  const badge = isNew
    ? ` <span class="ev-badge"${added ? ` title="Added ${escapeHtml(added)}"` : ""}>New`
      + `${added ? `<span class="ev-sr-only"> added ${escapeHtml(added)}</span>` : ""}</span>`
    : "";
  const journal = row.journal ? escapeHtml(row.journal) : "";
  return `<tr>`
    + `<td>${escapeHtml(dateLabel(row))}</td>`
    + `<td><span class="ev-title">${escapeHtml(title)}</span>${badge}`
    + `<div class="ev-authors">${authorLineHtml(row, authorIds, expertHref)}</div>${abstractHtml(row, title)}</td>`
    + `<td>${journal}</td>`
    + `<td><div class="topic-chips">${topicChips(row)}</div></td>`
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
    + `<label class="ev-field"><span>Sort by</span><select data-role="sort">${sortOptions}</select></label>`
    + `<button type="button" class="ev-btn" data-role="dir">Descending</button>`
    + `<button type="button" class="ev-btn" data-role="csv">Download CSV</button>`
    + `</div>`
    + `<p class="ev-status" data-role="status" aria-live="polite">Loading works…</p>`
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
export function mountWorksTable(
  container,
  {today = new Date(), hint = DEFAULT_HINT, initialRows, metricsColumn = false, newOnly = false, onNewChange = null} = {}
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
    status: q("status"),
    rows: q("rows"),
    prev: q("prev"),
    next: q("next"),
    range: q("range")
  };
  const state = {loaded: false, rows: [], ids: null, authorIds: new Map(), sortKey: "pub_date", sortDir: DEFAULT_DIRS.pub_date, page: 1};
  const openIds = new Set();

  state.newOnly = newOnly === true;

  const filters = (withNew = true) => ({
    q: el.q.value,
    minCites: el.min.value,
    oaOnly: el.oa.checked,
    newOnly: withNew && state.newOnly
  });

  const baseRows = () => (state.ids ? state.rows.filter((row) => state.ids.has(row.work_id)) : state.rows);
  const visibleRows = () => sortRows(filterRows(baseRows(), filters(), today), state.sortKey, state.sortDir);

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

  function render() {
    if (!state.loaded) return;
    const all = visibleRows();
    const info = pageInfo(all.length, state.page);
    state.page = info.page;
    const items = pageRows(all, info.page);
    el.rows.innerHTML = items.length
      ? items.map((row) => rowHtml(row, isNewWork(row, today), metricsColumn, state.authorIds)).join("")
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
    el.status.textContent = info.total
      ? `${info.total} ${info.total === 1 ? "work matches" : "works match"} the current filters.`
      : "";
    el.prev.disabled = info.page <= 1;
    el.next.disabled = info.page >= info.pages;
    syncSortControls();
    syncNewChip();
  }

  function resetAndRender() {
    state.page = 1;
    render();
  }

  function setSort(key) {
    if (state.sortKey === key) {
      state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
    } else {
      state.sortKey = key;
      state.sortDir = DEFAULT_DIRS[key];
    }
    resetAndRender();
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

  el.tools.addEventListener("input", resetAndRender);
  el.tools.addEventListener("change", resetAndRender);
  el.sort.addEventListener("change", () => {
    state.sortKey = el.sort.value;
    state.sortDir = DEFAULT_DIRS[state.sortKey];
    resetAndRender();
  });
  el.dir.addEventListener("click", () => {
    state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
    resetAndRender();
  });
  el.csv.addEventListener("click", downloadCsv);
  el.newChip.addEventListener("click", () => {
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
  container.querySelectorAll("th .ev-sort").forEach((button) => {
    button.addEventListener("click", () => setSort(button.dataset.sort));
  });

  const setLoadedRows = (rows) => {
    state.rows = rows;
    state.loaded = true;
    el.status.textContent = "";
    render();
  };
  const ready = Promise.all([resolveWorksRows(initialRows, loadJson), authorIdsReady()])
    .then(([rows, authorIds]) => {
      state.authorIds = authorIds;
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
    update(workIds) {
      state.ids = workIds === null || workIds === undefined ? null : new Set(Array.from(workIds, String));
      resetAndRender();
    }
  };
}
