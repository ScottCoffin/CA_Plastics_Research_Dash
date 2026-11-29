// Experts page (AT-5d): DOM wiring for the classic site's Experts tab. Pure helpers live in
// experts_model.js. Browsers read the vendored globals window.AtlasTopics, window.MiniSearch and
// window.AtlasExpert, which the side-effect imports below install.
import "./shared/vendor/minisearch-7.2.0.js";
import "./shared/topics.js";
import "./shared/expert_page.js";
import {icon} from "./shared/icons.js";
import {institutionTypeLabel} from "./shared/labels.js";
import {regionDataUrl, regionSlug, regionName, escapeHtml} from "./atlas.js";
import {abstractHtml, createRegionAbstractLoader} from "./region_abstracts.js";
import {
  EMPTY_MATCH_TEXT,
  DEFAULT_SORT,
  buildAuthorSearchIndex,
  buildLookups,
  csvText,
  defaultFilters,
  drawerContentHtml,
  expertCountText,
  expertRowHtml,
  filterAuthors,
  formatExpertHash,
  parseExpertHash,
  profileCorrectionUrl,
  resetFilters,
  rowHeightForWidth,
  searchAuthorIds,
  summarizeAuthor,
  virtualWindow
} from "./experts_model.js";

const $ = (id) => document.getElementById(id);
const FILTER_IDS = ["expert-search", "institution-type-filter", "institution-filter", "tag-filter", "year-from", "year-to", "ca-basis-filter", "oa-filter", "now-filter", "expert-sort", "early-filter"];
const OVERSCAN = 4;
const LOADING_HTML = '<p class="expert-state-message"><span class="expert-spinner" aria-hidden="true"></span>Loading authors…</p>';
const EMPTY_RESULTS_HTML = `<p class="expert-state-message">${EMPTY_MATCH_TEXT}</p><button id="expert-state-reset" class="atlas-btn atlas-btn--secondary" type="button">Reset filters</button>`;

const state = {
  data: null,
  filters: defaultFilters(),
  pendingAuthor: "",
  lastFilterSignature: "",
  drawerPrevious: null,
  lookups: null,
  summaries: null,
  rankSearch: null,
  filteredAuthors: [],
  rowHeight: 232
};
let controller = null;

function summaries() {
  if (!state.summaries) {
    state.lookups = buildLookups(state.data.index, state.data.institutions);
    state.summaries = state.data.index.authors.map((author) => summarizeAuthor(author, state.lookups.worksById, state.lookups.institutionsById));
  }
  return state.summaries;
}

// One MiniSearch index per loaded payload; null when MiniSearch is missing (substring fallback).
function rankedIdsFor(query) {
  if (!query || typeof window.MiniSearch !== "function") return null;
  const list = summaries();
  if (!state.rankSearch || state.rankSearch.source !== list) {
    state.rankSearch = {source: list, index: buildAuthorSearchIndex(window.MiniSearch, list), query: null, ids: null};
  }
  const memo = state.rankSearch;
  if (memo.query !== query) {
    memo.query = query;
    memo.ids = searchAuthorIds(memo.index, query);
  }
  return memo.ids;
}

function currentAuthors() {
  const query = state.filters.search.trim();
  return filterAuthors(summaries(), state.filters, rankedIdsFor(query));
}

function populateFilters() {
  const tags = new Set();
  state.data.index.works.forEach((work) => [...(work.domain_tags || []), ...(work.facet_tags || [])].forEach((tag) => tags.add(tag)));
  const types = new Set();
  const institutions = new Map();
  (state.data.institutions || []).forEach((institution) => {
    types.add(institution.atlas_type || "other");
    institutions.set(institution.inst_id, institution);
  });
  const topics = window.AtlasTopics;
  $("institution-type-filter").innerHTML = '<option value="">All institution types</option>' + [...types].sort((a, b) => institutionTypeLabel(a).localeCompare(institutionTypeLabel(b))).map((type) => `<option value="${escapeHtml(type)}">${escapeHtml(institutionTypeLabel(type))}</option>`).join("");
  $("institution-filter").innerHTML = '<option value="">All institutions</option>' + [...institutions.values()].sort((a, b) => String(a.name).localeCompare(String(b.name))).map((institution) => `<option value="${escapeHtml(institution.inst_id)}">${escapeHtml(institution.name)}</option>`).join("");
  const sortedTags = topics.sortTags([...tags]);
  const tagOption = (tag) => `<option value="${escapeHtml(tag)}">${escapeHtml(topics.label(tag))}</option>`;
  $("tag-filter").innerHTML = '<option value="">All tags</option>' + `<optgroup label="Research topics">${sortedTags.filter((tag) => !topics.isMatrix(tag)).map(tagOption).join("")}</optgroup><optgroup label="Matrices">${sortedTags.filter(topics.isMatrix).map(tagOption).join("")}</optgroup>`;
}

function applyControls() {
  const f = state.filters;
  $("expert-search").value = f.search;
  $("institution-type-filter").value = f.institutionType;
  $("institution-filter").value = f.institution;
  $("tag-filter").value = f.tag;
  $("year-from").value = f.yearFrom;
  $("year-to").value = f.yearTo;
  $("ca-basis-filter").value = f.caBasis;
  $("oa-filter").value = f.oa;
  $("now-filter").value = f.now;
  $("expert-sort").value = f.sort;
  $("early-filter").checked = f.early;
}

function readHash() {
  const {filters, author} = parseExpertHash(window.location.hash);
  // Regional author pages expose only the regional work-count sort; California keeps its
  // plastics-citation default and the full California sort menu.
  state.filters = regionSlug() === "california" ? filters : {...filters, sort: "ca_works"};
  state.pendingAuthor = author;
}

function writeHash() {
  // Regions write their single regional sort; California keeps its full filter state.
  const hash = regionSlug() === "california" ? formatExpertHash(state.filters) : formatExpertHash({...state.filters, sort: DEFAULT_SORT});
  if (window.location.hash !== hash) window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}${hash}`);
}

function updateRowHeight() {
  // The older helper reserves 232 px per desktop row, which pushes useful results below the
  // first screen. Compact desktop cards fit in 144 px; narrow cards retain room to wrap.
  const height = Math.min(rowHeightForWidth(window.innerWidth), window.innerWidth >= 900 ? 124 : 224);
  const changed = height !== state.rowHeight;
  state.rowHeight = height;
  return changed;
}

const HIDDEN_FILTERS = ["institution", "now", "early", "yearFrom", "yearTo", "caBasis", "oa"];
const FILTER_LABELS = {
  search: "Search",
  tag: "Domain or matrix tag",
  institutionType: "Institution type",
  institution: "Institution",
  now: "Current affiliation",
  early: "Career stage",
  yearFrom: "From year",
  yearTo: "To year",
  caBasis: "CA basis",
  oa: "OA availability"
};

function filterValue(key) {
  const f = state.filters;
  if (key === "tag") return window.AtlasTopics.label(f.tag);
  if (key === "institutionType") return institutionTypeLabel(f.institutionType);
  if (key === "institution") return state.lookups?.institutionsById.get(f.institution)?.name || f.institution;
  if (key === "now") return ({ca: "In California now", outside: "Outside California now", unknown: "Unknown"})[f.now] || f.now;
  if (key === "early") return "Early career only";
  if (key === "caBasis") return ({"ca-led": "CA-led", "ca-sampled": "CA-sampled", both: "Both", "ca-affiliated": "CA-affiliated", none: "No CA basis"})[f.caBasis] || f.caBasis;
  if (key === "oa") return f.oa === "oa" ? "Has OA work" : "No OA work";
  return f[key];
}

function renderActiveFilters() {
  const active = Object.keys(FILTER_LABELS).filter((key) => key === "early" ? state.filters.early : Boolean(state.filters[key]));
  const count = $("expert-filter-count");
  const container = $("expert-active-filters");
  count.textContent = `${active.length} on`;
  container.innerHTML = active.map((key) => {
    const label = FILTER_LABELS[key];
    const value = filterValue(key);
    return `<span class="atlas-filter-chip"><span>${escapeHtml(label)}: ${escapeHtml(value)}</span><button type="button" data-filter="${key}" aria-label="Remove ${escapeHtml(label)} filter">${icon("x").outerHTML}</button></span>`;
  }).join("");
}

function openMoreFiltersWhenNeeded() {
  if (HIDDEN_FILTERS.some((key) => key === "early" ? state.filters.early : Boolean(state.filters[key]))) {
    $("expert-more-filters").open = true;
  }
}

// The state panel sits above the list: loading, load failure, or no matching experts.
function setStatePanel(html) {
  const panel = $("expert-state");
  panel.innerHTML = html;
  panel.hidden = !html;
}

function renderExperts() {
  const authors = currentAuthors();
  state.filteredAuthors = authors;
  updateRowHeight();
  openMoreFiltersWhenNeeded();
  renderActiveFilters();
  $("expert-count").textContent = expertCountText(authors.length, summaries().length);
  const empty = !authors.length;
  setStatePanel(empty ? EMPTY_RESULTS_HTML : "");
  $("expert-list").hidden = empty;
  $("expert-spacer").style.height = `${Math.max(authors.length * state.rowHeight, authors.length ? 1 : 0)}px`;
  renderVirtualRows();
}

function updateViews() {
  applyControls();
  renderExperts();
}

function renderVirtualRows() {
  const list = $("expert-list");
  const rows = $("expert-rows");
  if (!state.filteredAuthors.length) {
    rows.innerHTML = "";
    return;
  }
  const {start, end} = virtualWindow({scrollTop: list.scrollTop, clientHeight: list.clientHeight, rowHeight: state.rowHeight, count: state.filteredAuthors.length, overscan: OVERSCAN});
  rows.innerHTML = state.filteredAuthors.slice(start, end).map((author, offset) => expertRowHtml(author, start + offset, state.rowHeight, state.filters.sort)).join("");
  rows.querySelectorAll(".expert-card").forEach((card) => {
    card.classList.add("atlas-card");
    card.querySelector(".expert-card-actions .chip")?.classList.add("atlas-badge", "atlas-badge--muted");
  });
  fitExpertTopics(rows);
  rows.querySelectorAll(".expert-link, .topic-more").forEach((button) => button.addEventListener("click", () => openDrawer(button.dataset.authorId)));
}

// Shows at most two lines of chips; whatever does not fit collapses into a "+N more" button.
function fitExpertTopics(root) {
  root.querySelectorAll(".expert-topics").forEach((box) => {
    const chips = [...box.querySelectorAll(".topic-chip")];
    const more = box.querySelector(".topic-more");
    if (!more || !chips.length) return;
    const overflows = (element) => element.offsetTop + element.offsetHeight > box.clientHeight + 1;
    if (!overflows(chips[chips.length - 1])) return;
    more.hidden = false;
    let hidden = 0;
    while (hidden < chips.length - 1) {
      hidden += 1;
      chips[chips.length - hidden].hidden = true;
      more.textContent = `+${hidden} more`;
      if (!overflows(more)) break;
    }
    more.title = chips.slice(chips.length - hidden).map((chip) => chip.textContent.trim()).join(", ");
  });
}

// One abstracts loader per page (region), so every drawer shares a single request for the file.
let sharedAbstractLoader = null;
function regionAbstractLoader() {
  if (!sharedAbstractLoader) sharedAbstractLoader = createRegionAbstractLoader(fetch, {regionSlug: regionSlug(), url: regionDataUrl});
  return sharedAbstractLoader;
}

async function openDrawer(authorId) {
  state.drawerPrevious = document.activeElement;
  $("researcher-drawer").hidden = false;
  $("drawer-backdrop").hidden = false;
  $("drawer-issue-link").href = profileCorrectionUrl(authorId, authorId);
  $("drawer-content").innerHTML = '<p class="detail-meta">Loading researcher details…</p>';
  $("drawer-close").focus();
  try {
    const response = await fetch(regionDataUrl(`authors/${encodeURIComponent(authorId)}.json`), {cache: "no-cache"});
    if (!response.ok) throw new Error(`author detail returned HTTP ${response.status}`);
    const detail = await response.json();
    const all = summaries();
    const summary = all.find((item) => item.author_id === authorId) || {};
    const author = {...summary, ...(detail.author || {})};
    const works = detail.works || [];
    const expertsById = new Map(all.map((item) => [item.author_id, item]));
    $("drawer-title").textContent = author.name || "Researcher";
    $("drawer-issue-link").href = profileCorrectionUrl(author.name, author.author_id || authorId);
    const currentRegion = regionSlug();
    $("drawer-content").innerHTML = drawerContentHtml({author, works, authorId, profile: detail.profile, expertsById, institutionsById: state.lookups.institutionsById, histogramSvg: histogramSvg(), regionSlug: currentRegion, regionName: regionName(currentRegion)});
    applyDrawerComponents($("drawer-content"));
    const setAbstracts = (open) => $("drawer-content").querySelectorAll("details.work-abstract").forEach((node) => { node.open = open; });
    const expandButton = $("abstracts-expand");
    const collapseButton = $("abstracts-collapse");
    if (expandButton) expandButton.addEventListener("click", () => setAbstracts(true));
    if (collapseButton) collapseButton.addEventListener("click", () => setAbstracts(false));
    if (regionSlug() !== "california") {
      const loadRegionAbstract = regionAbstractLoader();
      $("drawer-content").querySelectorAll("details.work-abstract").forEach((section) => {
        section.addEventListener("toggle", async () => {
          if (!section.open || !section.hasAttribute("data-abstract-missing") || section.dataset.abstractLoading) return;
          section.dataset.abstractLoading = "true";
          const paragraph = section.querySelector(":scope > p");
          if (paragraph) paragraph.textContent = "Loading abstract…";
          try {
            const abstract = await loadRegionAbstract(section.dataset.workId);
            if (abstract === null) {
              if (paragraph) paragraph.textContent = "No abstract available";
              section.removeAttribute("data-abstract-missing");
            } else if (paragraph) {
              paragraph.outerHTML = abstractHtml(abstract);
              section.removeAttribute("data-abstract-missing");
            }
          } catch {
            if (paragraph) paragraph.textContent = "The abstract could not load.";
          } finally {
            delete section.dataset.abstractLoading;
          }
        });
      });
    }
    $("drawer-content").querySelectorAll(".coauthor-link").forEach((button) => button.addEventListener("click", () => openDrawer(button.dataset.authorId)));
  } catch (error) {
    $("drawer-content").innerHTML = `<p class="empty">${escapeHtml(error.message)}</p>`;
  }
}

function applyDrawerComponents(root) {
  const stats = root.querySelector(".drawer-stats");
  if (stats) {
    const wrapper = document.createElement("div");
    wrapper.className = "atlas-table-wrap";
    wrapper.tabIndex = 0;
    wrapper.setAttribute("aria-label", "Summary metrics table");
    const table = document.createElement("table");
    table.className = "atlas-table drawer-stats";
    table.setAttribute("aria-label", "Summary metrics");
    const body = document.createElement("tbody");
    stats.querySelectorAll(".drawer-stat").forEach((stat) => {
      const label = stat.querySelector("dt");
      const value = stat.querySelector("dd");
      if (!label || !value) return;
      const row = document.createElement("tr");
      const heading = document.createElement("th");
      heading.scope = "row";
      const cell = document.createElement("td");
      [...label.childNodes].forEach((node) => heading.append(node.cloneNode(true)));
      [...value.childNodes].forEach((node) => cell.append(node.cloneNode(true)));
      row.append(heading, cell);
      body.append(row);
    });
    table.append(body);
    wrapper.append(table);
    stats.replaceWith(wrapper);
  }
  root.querySelectorAll(".button-link").forEach((link) => link.classList.add("atlas-btn", "atlas-btn--primary"));
  root.querySelectorAll(".abstract-controls button").forEach((button) => button.classList.add("atlas-btn", "atlas-btn--secondary"));
  root.querySelectorAll(".coauthor-link").forEach((button) => button.classList.add("atlas-btn", "atlas-btn--ghost"));
  root.querySelectorAll(".drawer-section").forEach((section) => {
    section.classList.add("atlas-disclosure");
    section.querySelector(".drawer-section-body")?.classList.add("atlas-disclosure__body");
  });
  root.querySelectorAll(".work-abstract").forEach((section) => {
    section.classList.add("atlas-disclosure");
    section.querySelector(":scope > p")?.classList.add("atlas-disclosure__body");
  });
}

function histogramSvg() {
  const helpers = window.AtlasExpert;
  return helpers ? (rows, opts) => helpers.citationHistogramSvg(rows, opts) : null;
}

function openPendingAuthor() {
  const authorId = state.pendingAuthor;
  state.pendingAuthor = "";
  if (authorId && state.data) openDrawer(authorId);
}

function closeDrawer() {
  $("researcher-drawer").hidden = true;
  $("drawer-backdrop").hidden = true;
  if (state.drawerPrevious && typeof state.drawerPrevious.focus === "function") state.drawerPrevious.focus();
}

function onFilterChange() {
  state.filters = {
    ...state.filters,
    search: $("expert-search").value.trim(),
    institutionType: $("institution-type-filter").value,
    institution: $("institution-filter").value,
    tag: $("tag-filter").value,
    yearFrom: $("year-from").value,
    yearTo: $("year-to").value,
    caBasis: $("ca-basis-filter").value,
    oa: $("oa-filter").value,
    now: $("now-filter").value,
    sort: $("expert-sort").value,
    early: $("early-filter").checked
  };
  // "change" fires on blur after "input" already rendered; re-rendering then replaced the
  // rows between mousedown and mouseup, so the first click on an expert was lost.
  const f = state.filters;
  const signature = JSON.stringify([f.search, f.institutionType, f.institution, f.tag, f.yearFrom, f.yearTo, f.caBasis, f.oa, f.now, f.early, f.sort]);
  if (signature === state.lastFilterSignature) return;
  state.lastFilterSignature = signature;
  writeHash();
  renderExperts();
}

// Clears every filter and returns focus to the first one (the search box).
function resetAllFilters() {
  state.filters = resetFilters(state.filters);
  state.lastFilterSignature = "";
  writeHash();
  updateViews();
  $("expert-search").focus();
}

function removeActiveFilter(key) {
  if (!Object.hasOwn(FILTER_LABELS, key)) return;
  const fields = {search: "expert-search", tag: "tag-filter", institutionType: "institution-type-filter", institution: "institution-filter", now: "now-filter", early: "early-filter", yearFrom: "year-from", yearTo: "year-to", caBasis: "ca-basis-filter", oa: "oa-filter"};
  const cleared = key === "early" ? false : "";
  state.filters = {...state.filters, [key]: cleared};
  state.lastFilterSignature = "";
  writeHash();
  updateViews();
  $(fields[key]).focus();
}

function exportCsv() {
  if (!state.data) return;
  const blob = new Blob([csvText(currentAuthors())], {type: "text/csv;charset=utf-8"});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "ca-plastics-atlas-authors.csv";
  link.click();
  URL.revokeObjectURL(url);
}

// Region author lists (GP-2) have no California basis or current-affiliation data: hide those filters.
const REGION_ONLY_HIDDEN_FILTERS = ["ca-basis-filter", "now-filter"];
function hideRegionOnlyControls() {
  if (regionSlug() === "california") return;
  for (const id of REGION_ONLY_HIDDEN_FILTERS) {
    const field = $(id)?.closest(".atlas-field");
    if (field) field.hidden = true;
  }
}

async function loadData() {
  $("expert-count").textContent = "Loading authors…";
  $("expert-list").hidden = true;
  setStatePanel(LOADING_HTML);
  try {
    const [index, institutions] = await Promise.all(["index.json", "institutions.json"].map(async (path) => {
      const response = await fetch(regionDataUrl(path), {cache: "no-cache"});
      if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
      return response.json();
    }));
    if (!index || !Array.isArray(index.authors) || !Array.isArray(index.works)) throw new Error("index.json does not match the S3.1 contract");
    state.data = {index, institutions: (institutions && institutions.institutions) || []};
    state.summaries = null;
    state.rankSearch = null;
    populateFilters();
    hideRegionOnlyControls();
    updateViews();
    openPendingAuthor();
  } catch (error) {
    $("expert-count").textContent = "The static data could not be loaded.";
    $("expert-list").hidden = true;
    setStatePanel(`<p class="expert-state-message" role="alert">${escapeHtml(error.message)}. Run the site through a web server and rebuild the S3.1 data export.</p><button id="expert-retry" class="atlas-btn atlas-btn--secondary" type="button">Retry</button>`);
  }
}

function bindEvents(signal) {
  FILTER_IDS.forEach((id) => {
    $(id).addEventListener("input", onFilterChange, {signal});
    $(id).addEventListener("change", onFilterChange, {signal});
  });
  $("reset-filters").addEventListener("click", resetAllFilters, {signal});
  $("clear-all-filters").addEventListener("click", resetAllFilters, {signal});
  $("expert-active-filters").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-filter]");
    if (button) removeActiveFilter(button.dataset.filter);
  }, {signal});
  // The state panel is rebuilt on every change, so one delegated listener serves its buttons.
  $("expert-state").addEventListener("click", (event) => {
    if (event.target.closest("#expert-state-reset")) resetAllFilters();
    else if (event.target.closest("#expert-retry")) {
      $("expert-state").focus();
      loadData();
    }
  }, {signal});
  $("export-csv").addEventListener("click", exportCsv, {signal});
  $("drawer-close").addEventListener("click", closeDrawer, {signal});
  $("drawer-backdrop").addEventListener("click", closeDrawer, {signal});
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !$("researcher-drawer").hidden) closeDrawer();
  }, {signal});
  window.addEventListener("hashchange", () => {
    readHash();
    if (state.data) {
      updateViews();
      openPendingAuthor();
    }
  }, {signal});
  let resizeFrame = 0;
  window.addEventListener("resize", () => {
    if (resizeFrame) return;
    resizeFrame = window.requestAnimationFrame(() => {
      resizeFrame = 0;
      if (!state.data) return;
      if (updateRowHeight()) renderExperts();
      else renderVirtualRows();
    });
  }, {signal});
  $("expert-list").addEventListener("scroll", () => window.requestAnimationFrame(renderVirtualRows), {passive: true, signal});
}

// Called once from experts.md. Re-running (Framework re-renders the page) aborts the previous listeners.
export function mountExperts() {
  if (controller) controller.abort();
  controller = new AbortController();
  state.data = null;
  state.summaries = null;
  state.rankSearch = null;
  state.lastFilterSignature = "";
  readHash();
  bindEvents(controller.signal);
  loadData();
}
