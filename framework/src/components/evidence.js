// Evidence map shell (Add-on A2 §5, EM-5b): shared filter state in the URL hash, A1 bit-set facets
// (AT-4 engine) and distinct works only. The page lists plastic-related works only (selectionFor adds
// that facet). Every view below the filters follows them (owner 2026-11-12): trend panel, heatmap and
// publication table get the matching rows on each change; heatmap cells narrow the publication table
// (owner 2026-11-13); the pipeline flow is static. Related resources moved to their own page.
// Pure helpers live in evidence_model.js; this file owns the DOM.
import "./shared/facets.js";
import "./shared/topics.js";
import {regionFileUrl, formatCount, loadJson, regionSlug} from "./atlas.js";
import {ATLAS_REGIONS} from "./region_registry.js";
import {mountV3Flow} from "./v3_flow.js";
import {mountV4Trend} from "./v4_trend.js";
import {mountHeatmap} from "./ev_heatmap.js";
import {labelSummary} from "./ev_heatmap_model.js";
import {mountWorksTable} from "./ev_table.js";
import {
  bundlePath, createAggregateIndex, createDetailStore, createSharedDetailStore, loadAggregateEvidence,
  loadEvidenceCore, loadEvidenceTitles
} from "./evidence_scope.js";
import {attachJournalMetrics, isMatrixTag, normaliseRows} from "./ev_table_model.js";
import {
  JOURNAL_FACET,
  MATRIX_FACET,
  andBits,
  emptyState,
  formatHash,
  hasFacetLabel,
  journalBits,
  journalOptions,
  matchesJournalQuery,
  parseHash,
  sanitizeState,
  selectionFor,
  tallyJournals,
  toggleFacetLabel,
  valueBits
} from "./evidence_model.js";
import {sectorLabel, workTypeLabel} from "./shared/labels.js";

const $ = (id) => document.getElementById(id);
// evidenceUrl is the explicit-scope form of the former regionDataUrl(path) reader.
const app = {
  scope: null,
  index: null,
  known: null,
  yearLabels: [],
  state: emptyState(),
  rows: [],
  current: null,
  detail: null,
  detailStore: null,
  coreMode: false,
  titlesPromise: null,
  titlesPath: null,
  views: [],
  lastIds: [],
  heatIds: null,
  heatCount: null,
  heatLabels: [],
  total: 0,
  journalOf: new Map(),
  longGroups: [],
  matrixOf: new Map(),
  table: null,
  heatmap: null
};
const evidenceUrl = (path) => regionFileUrl(app.scope || regionSlug(), path);

// Facets shown as checkbox groups. Plastic relevance is not a choice here: the page always applies it.
// The institution facet stays valid in the hash but has no UI.
const FACET_UI = [
  {key: "topic", label: "Topic", name: (label) => window.AtlasTopics.label(label)},
  {key: "ca_led", label: "Led from California", names: {yes: "Yes", no: "No"}},
  {key: "sector", label: "Sector", name: sectorLabel},
  {key: "type", label: "Work type", name: workTypeLabel},
  {key: "oa", label: "Open access", names: {open: "Open access", closed: "Closed access"}}
];
// Keys the form owns: readControls rebuilds them from the controls and keeps every other key from the state.
const CONTROLLED = new Set([...FACET_UI.map((ui) => ui.key), JOURNAL_FACET]);

// GP-8: a region page (any registry slug but California) lists the works of its region. Those works have no
// relevance review, so they are listed as unscreened query hits (plastic_related null), and California-only
// views and facets are left out.
const isRegion = () => (app.scope || regionSlug()) !== "california";
const isAggregateScope = () => ["world", "continent"].includes(
  ATLAS_REGIONS.find((row) => row.slug === (app.scope || regionSlug()))?.kind
);
function listedWork(row) {
  return isRegion() ? row.plastic_related !== false : row.plastic_related === true;
}

function optionName(ui, label) {
  if (ui.name) return ui.name(label);
  return ui.names?.[label] ?? label;
}

function buildFilterGroups(container, index) {
  for (const ui of FACET_UI) {
    if (ui.key === "ca_led" && isRegion()) continue;
    const labels = (index.facets[ui.key] || []).map((item) => item.label);
    // A facet with no options in the bundle gets no group, so the intro never lists a missing filter.
    if (!labels.length) continue;
    const fieldset = document.createElement("fieldset");
    fieldset.className = "ev-group";
    const legend = document.createElement("legend");
    legend.textContent = ui.label;
    fieldset.append(legend);
    labels.sort((a, b) => optionName(ui, a).localeCompare(optionName(ui, b)));
    for (const label of labels) {
      const row = document.createElement("label");
      row.className = "ev-option";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = label;
      const name = document.createElement("span");
      name.className = "ev-option-name";
      name.textContent = optionName(ui, label);
      if (ui.key === "topic") {
        const dot = document.createElement("span");
        dot.className = "topic-dot";
        dot.setAttribute("aria-hidden", "true");
        dot.style.background = window.AtlasTopics.cssFill(label);
        if (window.AtlasTopics.pattern(label) === "hatch") dot.classList.add("hatch");
        if (window.AtlasTopics.isAuxiliary(label)) dot.classList.add("auxiliary");
        name.prepend(dot);
      }
      const count = document.createElement("span");
      count.className = "ev-count";
      row.append(input, name, count);
      fieldset.append(row);
      app.rows.push({facet: ui.key, label, row, input, count});
    }
    // Long lists show their largest options and a toggle, so the filter column stays close to the heatmap.
    if (labels.length > LONG_GROUP) addLongGroupToggle(fieldset, ui.key, fieldset);
    container.append(fieldset);
  }
}

// Lists longer than LONG_GROUP show their LONG_GROUP_SHOWN largest options plus any ticked one, with a toggle.
const LONG_GROUP = 4;
const LONG_GROUP_SHOWN = 3;
function addLongGroupToggle(fieldset, facet, rowParent) {
  fieldset.classList.add("ev-group--long");
  fieldset.dataset.collapsed = "true";
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "ev-more";
  toggle.dataset.role = "group-toggle";
  toggle.setAttribute("aria-expanded", "false");
  toggle.addEventListener("click", () => {
    fieldset.dataset.collapsed = fieldset.dataset.collapsed === "true" ? "false" : "true";
    // Show more on a region's journal list builds the remaining rows first.
    if (facet === JOURNAL_FACET && fieldset.dataset.collapsed === "false" && ensureJournalRows(() => true)) render();
    applyLongGroup(app.longGroups.find((g) => g.fieldset === fieldset));
  });
  fieldset.append(toggle);
  app.longGroups.push({fieldset, facet, rowParent});
}

// Collapsed: the largest options plus ticked ones; expanded: every option. A journal search shows every match.
function applyLongGroup(group) {
  const {fieldset, facet, rowParent} = group;
  const rows = app.rows.filter((r) => r.facet === facet && r.row.parentElement === rowParent);
  const collapsed = fieldset.dataset.collapsed === "true";
  const query = facet === JOURNAL_FACET ? (fieldset.querySelector("[data-role='journal-search']")?.value ?? "").trim() : "";
  const ranked = [...rows].sort((a, b) => (b.n ?? 0) - (a.n ?? 0));
  const shown = new Set(ranked.slice(0, LONG_GROUP_SHOWN));
  for (const r of rows) {
    if (r.input.checked) r.row.hidden = false;
    else if (query) r.row.hidden = !matchesJournalQuery(r.label, query);
    else r.row.hidden = collapsed && !shown.has(r);
  }
  const toggle = fieldset.querySelector("[data-role='group-toggle']");
  // A region journal list counts every journal, built or not.
  const total = facet === JOURNAL_FACET && app.journals ? app.journals.options.length : rows.length;
  toggle.hidden = Boolean(query) || total <= LONG_GROUP_SHOWN;
  toggle.textContent = collapsed ? `Show more (${formatCount(total - LONG_GROUP_SHOWN)})` : "Show fewer";
  toggle.setAttribute("aria-expanded", collapsed ? "false" : "true");
}

// VD-34: the journal checklist, most works first, with a search box that only hides options. Each option is an
// app.rows entry (facet "journal"), so readControls, syncControls and the counts treat it like any other facet.
function buildJournalGroup(container, options) {
  const fieldset = document.createElement("fieldset");
  fieldset.className = "ev-group ev-journal-group";
  const legend = document.createElement("legend");
  legend.textContent = "Journal";
  const search = document.createElement("input");
  search.type = "search";
  search.className = "ev-journal-search";
  search.autocomplete = "off";
  search.placeholder = "Search journals";
  search.setAttribute("aria-label", "Search journals");
  search.dataset.role = "journal-search";
  const list = document.createElement("div");
  list.className = "ev-journal-list";
  list.setAttribute("role", "group");
  list.setAttribute("aria-label", "Journals, most works first");
  // A region scope can list thousands of journals (China: about 2,300, 9,300 DOM nodes), so it builds the
  // largest JOURNAL_INITIAL rows now and the rest only when a search, Show more or a shared link needs them.
  // California builds every row, as before.
  app.journals = {options, list, built: new Map()};
  const initial = isRegion() ? options.slice(0, JOURNAL_INITIAL) : options;
  for (const option of initial) buildJournalRow(option);
  fieldset.append(legend, search, list);
  // Like the other long lists, the journal list shows its 3 largest options (plus ticked ones) and a
  // Show more toggle, so the filter column stays short beside the heatmap (owner 2026-12-01).
  addLongGroupToggle(fieldset, JOURNAL_FACET, list);
  container.append(fieldset);
  search.addEventListener("input", filterJournalOptions);
}

const JOURNAL_INITIAL = 60;

// Builds one journal option row, in most-works-first order among the rows already built.
function buildJournalRow({label, count}) {
  const {options, list, built} = app.journals;
  if (built.has(label)) return;
  const row = document.createElement("label");
  row.className = "ev-option";
  const input = document.createElement("input");
  input.type = "checkbox";
  input.value = label;
  const name = document.createElement("span");
  name.className = "ev-option-name";
  name.textContent = label;
  const countEl = document.createElement("span");
  countEl.className = "ev-count";
  countEl.textContent = formatCount(count);
  row.append(input, name, countEl);
  const position = options.findIndex((option) => option.label === label);
  const next = options.slice(position + 1).find((option) => built.has(option.label));
  list.insertBefore(row, next ? built.get(next.label) : null);
  built.set(label, row);
  app.rows.push({facet: JOURNAL_FACET, label, row, input, count: countEl});
}

// Builds the journal rows matching keep(label) that are not built yet; true when any row was added.
function ensureJournalRows(keep) {
  if (!app.journals) return false;
  const before = app.journals.built.size;
  for (const option of app.journals.options) if (keep(option.label)) buildJournalRow(option);
  return app.journals.built.size > before;
}

// Writes the form's controls back into a state object; hidden facets keep their hash values.
function readControls() {
  const facets = {};
  for (const key of Object.keys(app.state.facets)) {
    if (!CONTROLLED.has(key)) facets[key] = app.state.facets[key];
  }
  for (const row of app.rows) {
    if (row.input.checked) (facets[row.facet] = facets[row.facet] || []).push(row.label);
  }
  return {
    facets,
    yearFrom: Number($("evidence-year-from").value),
    yearTo: Number($("evidence-year-to").value),
    q: $("evidence-search").value,
    // The New chip lives in the table toolbar, so the form keeps whatever the hash says.
    newOnly: app.state.newOnly === true
  };
}

function syncControls() {
  // A shared link can tick a journal whose row is not built yet.
  const ticked = new Set(app.state.facets[JOURNAL_FACET] || []);
  ensureJournalRows((label) => ticked.has(label));
  for (const row of app.rows) row.input.checked = (app.state.facets[row.facet] || []).includes(row.label);
  $("evidence-year-from").value = app.state.yearFrom ?? "";
  $("evidence-year-to").value = app.state.yearTo ?? "";
  $("evidence-search").value = app.state.q;
  filterJournalOptions();
}

// Works whose journal or matrix tag is set, as a bit-set over the bundle's works (undefined when none is set).
// skipJournal leaves the journal out (a journal's own count ignores the journal filter).
function attributeFilterBits({skipJournal = false} = {}) {
  const journals = app.state.facets[JOURNAL_FACET];
  const matrices = app.state.facets[MATRIX_FACET];
  const journalSet = !skipJournal && journals && journals.length
    ? journalBits(app.index.workIds, app.journalOf, journals, app.index.W)
    : undefined;
  const matrixSet = matrices && matrices.length
    ? valueBits(app.index.workIds, app.matrixOf, matrices, app.index.W)
    : undefined;
  return andBits(journalSet, matrixSet);
}

// Shows the journal options that match the search text. A ticked journal always stays visible.
function filterJournalOptions() {
  const query = ($("evidence-groups").querySelector("[data-role='journal-search']")?.value ?? "").trim();
  // New rows need their counts, which render() fills; render() also re-applies the long groups.
  if (query && ensureJournalRows((label) => matchesJournalQuery(label, query))) render();
  for (const group of app.longGroups) if (group.facet === JOURNAL_FACET) applyLongGroup(group);
}

// The one place state changes: sanitize, mirror into the hash, then redraw.
function setState(next, {sync = false} = {}) {
  app.state = sanitizeState(next, app.known);
  if (sync) syncControls();
  if (app.table) app.table.setNewOnly(app.state.newOnly === true);
  history.replaceState(null, "", `${location.pathname}${location.search}${formatHash(app.state)}`);
  render();
}

// Region scopes load titles only when someone searches them. Every path that sets a query (typing, blur,
// a shared link, the back button) comes through here; until the titles arrive the query is kept in the
// state and the page shows every work, then redraws with the current query.
function titleBits(query) {
  if (app.index.hasTitles) return app.index.searchBits(query);
  if (!app.titlesPromise) {
    showStatus("Loading titles for search…");
    app.titlesPromise = (app.aggregateReader
      ? app.aggregateReader.loadAllTitles()
      : loadEvidenceTitles(evidenceUrl(app.titlesPath), app.index.workIds))
      .then((titles) => {
        app.index.setTitles(titles);
        showStatus(`Loaded ${formatCount(app.index.N)} works.`);
        render();
      })
      .catch(() => {
        app.titlesPromise = null;
        showStatus("Could not load titles for search. Change the search to try again.");
      });
  }
  return undefined;
}

function render() {
  // Aggregate scopes bind their filters only after the background index exists.
  if (!app.index) return;
  // A region has no relevance review, so its works are not filtered by the plastic facet.
  const {sel, impossible} = selectionFor(app.state, app.yearLabels, {plastic: isRegion() ? null : undefined});
  const text = app.state.q ? titleBits(app.state.q) : undefined;
  // The journal and matrix filters are bit-sets over the bundle's works, so every count and list below respects them.
  const extra = andBits(text, attributeFilterBits());
  const result = impossible ? {total: 0, counts: {}} : app.index.counts(sel, extra);
  // A journal's count ignores the journal filter itself, as a facet's count ignores its own facet.
  const journals = impossible
    ? new Map()
    : tallyJournals(app.index.selectedIds(sel, andBits(text, attributeFilterBits({skipJournal: true}))), app.journalOf);
  for (const row of app.rows) {
    const count =
      row.facet === JOURNAL_FACET
        ? (journals.get(row.label) ?? 0)
        : (result.counts[`${row.facet}|${row.label}`] ?? 0);
    row.count.textContent = formatCount(count);
    row.n = count;
    row.row.classList.toggle("ev-zero", count === 0);
  }
  for (const group of app.longGroups) applyLongGroup(group);
  app.current = {sel, impossible, extra};
  app.total = result.total;
  renderHeadline();
  if (app.table) app.table.setActiveFilters(activeFilterList());
  notifyViews();
}

// Tag and journal filters set from the publication table; the table shows them as removable chips.
const TABLE_FILTER_KEYS = ["topic", MATRIX_FACET, "type", JOURNAL_FACET];
function activeFilterList() {
  return TABLE_FILTER_KEYS.flatMap((key) => (app.state.facets[key] || []).map((label) => ({key, label})));
}

// A tag, journal or chip press in the table: toggles that filter. The hash and the sidebar follow the state.
function onTableFilter({key, label}) {
  setState(toggleFacetLabel(app.state, key, label), {sync: true});
}
const isTableFilterOn = (key, label) => hasFacetLabel(app.state, key, label);

// The headline names the heatmap selection too, once one exists.
function renderHeadline() {
  const base = `${formatCount(app.total)} distinct works match`;
  $("evidence-count").textContent =
    app.heatCount === null
      ? base
      : `${base} · ${formatCount(app.heatCount)} in the heatmap selection (listed under Publications)`;
}

// Banner above the publication table: says what the table is narrowed to, and clears it.
function renderSelectionBanner() {
  const banner = $("ev-table-selection");
  banner.hidden = app.heatIds === null;
  if (app.heatIds === null) return;
  const works = app.heatCount === 1 ? "work" : "works";
  banner.querySelector(".ev-table-selection-text").textContent =
    `Showing ${formatCount(app.heatCount)} ${works} from your heatmap selection: ${labelSummary(app.heatLabels)}.`;
}

// Pushes the matching rows to every reactive view. Views mount asynchronously, so a view that
// mounts later gets the current rows from notifyViews() once it registers.
function notifyViews() {
  if (!app.current || !app.detail) return;
  const {sel, impossible, extra} = app.current;
  const ids = impossible ? [] : app.index.selectedIds(sel, extra);
  const rows = ids.map((id) => app.detail.get(id)).filter(Boolean);
  // The New chip narrows the table only, so it does not count as a page filter for the trend panel.
  const filtered = formatHash({...app.state, newOnly: false}) !== "";
  app.lastIds = ids;
  for (const view of app.views) {
    try {
      view({ids, rows, filtered});
    } catch (error) {
      console.error(error);
    }
  }
}

// The publication table shows the page-filtered works, narrowed to the heatmap selection when one exists.
// The headline and the banner follow the same selected works.
function applyTable() {
  const ids = app.heatIds ? app.lastIds.filter((id) => app.heatIds.has(id)) : app.lastIds;
  app.heatCount = app.heatIds ? ids.length : null;
  if (app.table) app.table.update(ids);
  renderHeadline();
  renderSelectionBanner();
}

// VD-34: journal_metrics.json is optional. Without it the 2-yr mean citedness column is blank; the page still works.
function loadJournalMetrics() {
  // A region export has no journal metrics (no journal names in the partition), so it does not request the file.
  if (isRegion()) return Promise.resolve(null);
  return loadJson("journal_metrics.json", {optional: true}).catch(() => null);
}

let detailPromise = null;
function loadDetail() {
  if (!detailPromise) {
    detailPromise = loadJson("works_detail.json", {url: (path) => evidenceUrl(path)})
      .then((payload) => new Map(normaliseRows(payload).map((row) => [row.work_id, row])))
      .catch((error) => {
        detailPromise = null;
        throw error;
      });
  }
  return detailPromise;
}

function bindFilters() {
  const form = $("evidence-filters");
  let timer = 0;
  form.addEventListener("submit", (event) => event.preventDefault());
  form.addEventListener("change", () => setState(readControls()));
  form.addEventListener("input", (event) => {
    // The journal search only hides options; it is not part of the filter state.
    if (event.target.dataset?.role === "journal-search") return;
    clearTimeout(timer);
    timer = setTimeout(() => setState(readControls()), 150);
  });
  $("evidence-reset").addEventListener("click", () => {
    const search = $("evidence-groups").querySelector("[data-role='journal-search']");
    if (search) search.value = "";
    setState(emptyState(), {sync: true});
  });
  window.addEventListener("hashchange", () => setState(parseHash(location.hash), {sync: true}));
}

// A view section stays hidden until its container has content, so a failed view leaves no empty heading.
function settleSection(container, mounted) {
  const section = container.closest("section");
  section.hidden = true;
  return mounted.then(
    () => {
      section.hidden = !container.hasChildNodes();
    },
    () => {
      section.hidden = true;
    }
  );
}

function showStatus(text) {
  $("evidence-status").textContent = text;
}

function showPartitionStatus(message, failed = false) {
  const target = $("ev-table");
  let line = document.getElementById("ev-partition-status");
  if (!line) {
    line = document.createElement("p");
    line.id = "ev-partition-status";
    line.setAttribute("role", "status");
    target.before(line);
  }
  line.replaceChildren(message);
  line.hidden = !message;
  if (failed) {
    const retry = document.createElement("button");
    retry.type = "button";
    retry.textContent = "Try again";
    retry.addEventListener("click", () => app.startAggregateLoad());
    line.append(retry);
  }
}

function showFailed() {
  const retry = document.createElement("button");
  retry.type = "button";
  retry.textContent = "Retry";
  retry.addEventListener("click", () => loadBundle());
  $("evidence-status").replaceChildren("Could not load the evidence data. ", retry);
}

let bound = false;

// Loads the bundle and wires the controls once. A failed load shows a retry button; a retry re-runs this.
async function loadBundle() {
  showStatus("Loading the evidence bundle…");
  let index;
  let detail = null;
  try {
    if (isAggregateScope()) {
      const opened = await loadAggregateEvidence(evidenceUrl(""));
      const reader = createAggregateIndex({base: evidenceUrl(""), manifest: opened.manifest, facetCounts: opened.facetCounts, lists: opened.core.lists});
      app.aggregateReader = reader;
      app.noMatrixTags = !(opened.core.lists?.tag || []).some(isMatrixTag);
      app.coreMode = true;
      const rankMap = new Map();
      app.aggregateRankMap = rankMap;
      app.detailStore = createSharedDetailStore({
        scopeBase: evidenceUrl(""), sharedBase: regionFileUrl(app.scope || regionSlug(), "../_shared/"),
        initialRows: opened.firstDetail.rows, generation: opened.manifest.generation,
        rankOf: rankMap, pageSize: opened.core.detailPageSize,
        loadAllTitles: () => reader.loadAllTitles(), loadCoreRows: () => reader.materialize()
      });
      detail = new Map(opened.firstDetail.rows.map((row) => [row.work_id, row]));
      app.detail = detail;
      showStatus(`Loaded ${formatCount(opened.manifest.count)} works.`);
      setAggregateFiltersLoading(true);
      paintAggregateOpening(opened);
      await app.table.ready;
      // Older snapshots keep their original loading path.
      app.startAggregateLoad = () => {
        if (app.materializationPromise) return app.materializationPromise;
        setAggregateFiltersLoading(true);
        showPartitionStatus("Loading publications…");
        app.materializationPromise = reader.materialize();
        app.detailStore.setMaterializedRows(app.materializationPromise);
        void app.materializationPromise.then(async (sparseIndex) => {
          app.index = sparseIndex;
          for (const [id, rank] of sparseIndex.rankOf) rankMap.set(id, rank);
          app.known = Object.fromEntries(Object.keys(sparseIndex.facets).map((key) => [key, new Set(sparseIndex.facets[key].map((item) => item.label))]));
          app.yearLabels = (sparseIndex.facets.year || []).map((item) => item.label);
          const journalValues = sparseIndex.facets.journal || [];
          const journals = journalValues.map(({label, count}) => ({label, count})).sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
          app.journalOf = new Map();
          for (const option of journals) for (const ordinal of sparseIndex.postings.journal.get(option.label) || []) app.journalOf.set(sparseIndex.workIds[ordinal], option.label);
          app.known[JOURNAL_FACET] = new Set(journals.map((item) => item.label));
          app.matrixOf = new Map([...sparseIndex.coreRows].map(([id, row]) => [id, row.facet_tags.filter(isMatrixTag)]));
          for (const row of app.aggregateOpeningRows || []) {
            const coreRow = sparseIndex.coreRows.get(row.work_id);
            if (coreRow?.year != null) row.year = coreRow.year;
            if (coreRow?.pub_date) Object.assign(row, {pub_date: coreRow.pub_date, publication_date: coreRow.publication_date || coreRow.pub_date});
          }
          app.detail = new Map([...sparseIndex.coreRows].map(([id, row]) => [id, {...row, ...app.detailStore.get(id)}]));
          if (app.table) {
            const rows = [...sparseIndex.coreRows.values()].map((row) => ({...row, ...app.detailStore.get(row.work_id)}));
            $("ev-table").replaceChildren();
            app.table = mountAggregateTable(normaliseRows(rows));
            await app.table.ready;
            if (app.lastIds.length) app.table.update(app.lastIds);
          }
          const matrixLabels = [...sparseIndex.coreRows.values()].flatMap((row) => row.facet_tags.filter(isMatrixTag));
          app.known[MATRIX_FACET] = new Set([...(sparseIndex.facets.matrix || []).map((item) => item.label), ...matrixLabels]);
          if (!bound) {
            buildFilterGroups($("evidence-groups"), sparseIndex);
            if (journals.length) buildJournalGroup($("evidence-groups"), journals);
            bindFilters();
            bound = true;
          }
          setAggregateFiltersLoading(false);
          app.state = sanitizeState(parseHash(location.hash), app.known);
          const typedSearch = $("evidence-search").value.trim();
          if (typedSearch) app.state.q = typedSearch;
          for (const [key, id] of [["yearFrom", "evidence-year-from"], ["yearTo", "evidence-year-to"]]) {
            if ($(id).value) app.state[key] = Number($(id).value);
          }
          setState(app.state, {sync: true});
          await mountViews(sparseIndex);
          showPartitionStatus("");
        }).catch((error) => {
          console.error("evidence partitions:", error);
          app.materializationPromise = null;
          viewsMounted = false; // so that Try again mounts them
          showPartitionStatus("Could not load publications. ", true);
          setAggregateFiltersFailure();
        });
        return app.materializationPromise;
      };
      if (opened.heatmap) {
        app.heatmap = mountHeatmap($("ev-heatmap"), {onSelect: (selected) => {
          if (selected) app.startAggregateLoad();
        }});
        app.heatmap.updateSummary(opened.heatmap);
        if (app.noMatrixTags) app.heatmap.timeOnly();
        $("ev-heatmap").closest("section").hidden = false;
        const tableSection = $("ev-table").closest("section");
        const observer = new IntersectionObserver((entries) => {
          if (entries.some((entry) => entry.isIntersecting)) {
            observer.disconnect();
            app.startAggregateLoad();
          }
        }, {rootMargin: "0px"});
        observer.observe(tableSection);
        $("evidence-filters").addEventListener("input", () => app.startAggregateLoad(), {once: true});
        $("evidence-filters").addEventListener("change", () => app.startAggregateLoad(), {once: true});
        offerAggregateFilters();
        if (location.hash) app.startAggregateLoad();
      } else app.startAggregateLoad();
      return;
    } else if (isRegion()) {
      try {
        const core = await loadEvidenceCore(evidenceUrl("views/evidence_core.json"));
        index = await window.AtlasFacets.BitmaskIndex.load(evidenceUrl(bundlePath(core.bundleVersion)), {
          works: {work_ids: core.workIds, years: core.years, titles: null}
        });
        app.titlesPath = `${bundlePath(core.bundleVersion)}titles.json`;
        detail = core.rows;
        app.coreMode = true;
        app.detailStore = createDetailStore(
          (page) => evidenceUrl(`views/evidence_detail/${page}.json`) + (core.generation ? `?v=${core.generation}` : ""),
          {loadAll: evidenceUrl("works_detail.json"), rankOf: core.rankOf, pageSize: core.pageSize}
        );
      } catch {
        [index, detail] = await Promise.all([
          window.AtlasFacets.BitmaskIndex.load(evidenceUrl("bundle/")),
          loadDetail().catch(() => null)
        ]);
        app.coreMode = false;
        app.detailStore = null;
      }
    } else {
      [index, detail] = await Promise.all([
        window.AtlasFacets.BitmaskIndex.load(evidenceUrl("bundle/")),
        loadDetail().catch(() => null)
      ]);
    }
  } catch {
    showFailed();
    return;
  }
  app.index = index;
  app.known = Object.fromEntries(
    Object.keys(index.facets).map((key) => [key, new Set(index.facets[key].map((item) => item.label))])
  );
  app.yearLabels = (index.facets.year || []).map((item) => item.label);
  // VD-34: journal options come from the plastic-related rows, most works first. The filter's labels must be
  // known before the hash is read, so a shared link with journal=... keeps its journals.
  const plasticRows = detail ? [...detail.values()].filter(listedWork) : [];
  const journals = journalOptions(plasticRows);
  app.journalOf = detail ? new Map([...detail].map(([id, row]) => [id, row.journal])) : new Map();
  app.known[JOURNAL_FACET] = new Set(journals.map((item) => item.label));
  // Matrix tags come from the works' facet_tags; the table's matrix buttons set these labels.
  const matrixTags = (row) => row.facet_tags.filter(isMatrixTag);
  app.matrixOf = detail ? new Map([...detail].map(([id, row]) => [id, matrixTags(row)])) : new Map();
  app.known[MATRIX_FACET] = new Set(plasticRows.flatMap(matrixTags));
  if (!bound) {
    buildFilterGroups($("evidence-groups"), index);
    if (journals.length) buildJournalGroup($("evidence-groups"), journals);
    bindFilters();
    bound = true;
  }
  app.detail = detail;
  app.state = sanitizeState(parseHash(location.hash), app.known);
  setState(app.state, {sync: true});
  showStatus(`Loaded ${formatCount(index.N)} works.`);
  await mountViews(index);
}

function setAggregateFiltersLoading(loading) {
  const groups = $("evidence-groups");
  let note = groups.querySelector("[data-role='aggregate-filter-status']");
  if (!note) {
    note = document.createElement("p");
    note.dataset.role = "aggregate-filter-status";
    groups.prepend(note);
  }
  note.textContent = loading ? "Loading filters…" : "";
  note.hidden = !loading;
  groups.querySelectorAll("input, button").forEach((control) => { control.disabled = loading; });
}

// The counts come first; the full filter lists are a larger download, so the reader asks for them.
function offerAggregateFilters() {
  const note = $("evidence-groups").querySelector("[data-role='aggregate-filter-status']");
  if (!note) return;
  const show = document.createElement("button");
  show.type = "button";
  show.className = "atlas-btn atlas-btn--secondary";
  show.textContent = "Show all filters";
  show.addEventListener("click", () => app.startAggregateLoad());
  note.replaceChildren(show);
  note.hidden = false;
}

function setAggregateFiltersFailure() {
  setAggregateFiltersLoading(false);
  const groups = $("evidence-groups");
  groups.querySelectorAll("input, button").forEach((control) => { control.disabled = true; });
  const note = groups.querySelector("[data-role='aggregate-filter-status']");
  if (note) { note.hidden = false; note.textContent = "Could not load the evidence filters."; }
}

function paintAggregateOpening(opened) {
  const years = opened.facetCounts.facets.year?.values || [];
  const trend = $("ev-v4");
  if (trend && years.length) {
    const sorted = [...years].filter((row) => /^\d{4}$/.test(String(row.label))).sort((a, b) => Number(a.label) - Number(b.label));
    const max = Math.max(1, ...sorted.map((row) => row.count));
    trend.innerHTML = `<p>Works per year</p><div class="ev-year-trend">${sorted.map((row) =>
      `<span title="${row.label}: ${formatCount(row.count)} works" style="height:${Math.max(2, 100 * row.count / max)}%"><b>${row.label}</b></span>`
    ).join("")}</div>`;
    trend.closest("section").hidden = false;
  }
  const rows = normaliseRows(opened.firstDetail.rows).filter(listedWork);
  app.aggregateOpeningRows = rows;
  if (!app.table) app.table = mountAggregateTable(rows);
}

function mountAggregateTable(rows) {
  return mountWorksTable($("ev-table"), {
    initialRows: rows, detail: app.detailStore, metricsColumn: false,
    newOnly: app.state.newOnly === true, onFilter: ({key, label}) => { if (app.index) onTableFilter({key, label}); },
    isFilterOn: (key, label) => hasFacetLabel(app.state, key, label), onNewChange: () => {}
  });
}

// The banner's text is filled by applyTable; its one button clears the heatmap selection.
function mountSelectionBanner(heatmap) {
  const banner = $("ev-table-selection");
  const text = document.createElement("span");
  text.className = "ev-table-selection-text";
  const clear = document.createElement("button");
  clear.type = "button";
  clear.textContent = "Clear heatmap selection";
  clear.addEventListener("click", () => {
    heatmap.clear();
    // The banner hides on clear, so keep keyboard focus on the heatmap heading instead.
    $("ev-heatmap-heading").focus({preventScroll: true});
  });
  banner.replaceChildren(text, clear);
}

let viewsMounted = false;
// Trend panel, heatmap and publication table (new works are flagged rows and the table's New chip).
async function mountViews(index) {
  if (viewsMounted) return;
  viewsMounted = true;
  let detail;
  let journals;
  try {
    if (app.coreMode) [detail, journals] = [app.detail, null];
    else [detail, journals] = await Promise.all([loadDetail(), loadJournalMetrics()]);
  } catch {
    $("ev-table").textContent = "Could not load the publication details.";
    if (isRegion()) return;
    const trendPromise = mountV4Trend($("ev-v4"), index);
    settleSection($("ev-v4"), trendPromise);
    return;
  }
  app.detail = detail;
  const plasticWorks = [...detail.values()].filter(listedWork);
  // The trend's California share is not meaningful for a region, so a region page keeps the panel hidden.
  const trendPromise = isRegion() ? Promise.resolve(null) : mountV4Trend($("ev-v4"), index, plasticWorks);
  if (!isRegion()) settleSection($("ev-v4"), trendPromise);
  const onHeatSelect = (ids) => {
    app.heatIds = ids ? new Set(ids) : null;
    app.heatLabels = app.heatIds && app.heatmap ? app.heatmap.describe() : [];
    applyTable();
  };
  if (!app.heatmap) app.heatmap = mountHeatmap($("ev-heatmap"), {onSelect: onHeatSelect});
  else app.heatmap.setOnSelect(onHeatSelect);
  mountSelectionBanner(app.heatmap);
  if (app.noMatrixTags) app.heatmap.timeOnly();
  $("ev-heatmap").closest("section").hidden = false;
  if (!app.table) app.table = mountWorksTable($("ev-table"), {
    initialRows: attachJournalMetrics(plasticWorks, journals),
    detail: app.detailStore,
    metricsColumn: !isRegion(),
    newOnly: app.state.newOnly === true,
    onFilter: onTableFilter,
    isFilterOn: isTableFilterOn,
    // The chip is a table filter, so only the hash changes; nothing else needs a redraw.
    onNewChange: (on) => {
      const next = {...app.state};
      if (on) next.newOnly = true;
      else delete next.newOnly;
      app.state = sanitizeState(next, app.known);
      history.replaceState(null, "", `${location.pathname}${location.search}${formatHash(app.state)}`);
    }
  });
  app.table.setActiveFilters(activeFilterList());
  app.views.push(({rows}) => app.heatmap.update(rows), () => applyTable());
  notifyViews();
  try {
    const trend = await trendPromise;
    if (trend && typeof trend.update === "function") {
      app.views.push(({rows, filtered}) => trend.update(rows, {filtered}));
      if (formatHash(app.state) !== "") {
        trend.update(app.lastIds.map((id) => app.detail.get(id)).filter(Boolean), {filtered: true});
      }
    }
  } catch {
    // settleSection already hid the trend section.
  }
}

// Chart/Table controls on the chart cards. A click sets data-view on the card and moves aria-pressed; evidence.css
// shows the matching pane. The mode lives on the card, not in the pane, because the chart panes are rebuilt on
// every filter change and would otherwise reset to the chart.
function wireChartViews() {
  for (const group of document.querySelectorAll("#evidence-root .atlas-chart > .atlas-chart__head .atlas-segmented")) {
    group.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-view]");
      if (!button || !group.contains(button)) return;
      group.closest(".atlas-chart").dataset.view = button.dataset.view;
      for (const other of group.querySelectorAll("button[data-view]")) {
        other.setAttribute("aria-pressed", String(other === button));
      }
    });
  }
}

export async function mountEvidence(scope = regionSlug()) {
  app.scope = scope;
  wireChartViews();
  // V-3 (EM-6) needs only the methods card export, so it renders independently of the bundle.
  // The pipeline flow is the California methods card; a region page has no flow section.
  if (!isRegion()) mountV3Flow($("ev-v3"));
  await loadBundle();
}
