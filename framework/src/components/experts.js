// Experts page (AT-5d): DOM wiring for the classic site's Experts tab. Pure helpers live in
// experts_model.js. Browsers read the vendored globals window.AtlasTopics, window.MiniSearch and
// window.AtlasExpert, which the side-effect imports below install.
import "./shared/vendor/minisearch-7.2.0.js";
import "./shared/topics.js";
import "./shared/expert_page.js";
import {icon} from "./shared/icons.js";
import {institutionTypeLabel} from "./shared/labels.js";
import {loadAuthorPhotos, withOpenPhoto} from "./author_photos.js";
import {createModalDrawer} from "./modal_drawer.js";
import {loadJson, regionFileUrl, regionSlug, regionName, escapeHtml} from "./atlas.js";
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
  hasNumericRisingPct,
  loadScopeSummary,
  needsAuthorDirectory,
  orderTopicWeights,
  pageStatusText,
  parseExpertHash,
  parseExpertPage,
  profileCorrectionUrl,
  resetFilters,
  rowHeightForWidth,
  scopedAuthorDirectory,
  scopedAuthorOrdinals,
  scopePager,
  scopePageSource,
  searchAuthorIds,
  summarizeAuthor,
  virtualWindow
} from "./experts_model.js";

const $ = (id) => document.getElementById(id);
const FILTER_IDS = ["expert-search", "institution-type-filter", "institution-filter", "tag-filter", "year-from", "year-to", "ca-basis-filter", "oa-filter", "now-filter", "expert-sort", "early-filter"];
const OVERSCAN = 4;
const LOADING_HTML = '<p class="expert-state-message"><span class="expert-spinner" aria-hidden="true"></span>Loading authors…</p>';
const EMPTY_RESULTS_HTML = `<p class="expert-state-message">${EMPTY_MATCH_TEXT}</p><button id="expert-state-reset" class="atlas-btn atlas-btn--secondary" type="button">Reset filters</button>`;
const CAREER_NOT_LOADED_HTML = '<p class="expert-state-message">Career start years are not loaded for this region yet.</p><button id="expert-state-reset" class="atlas-btn atlas-btn--secondary" type="button">Reset filters</button>';

const state = {
  data: null,
  scope: null,
  currentScope: regionSlug(),
  risingAvailable: false,
  page: 0,
  pageRequest: 0,
  drawerRequest: 0,
  institutionOptionsReady: false,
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
let updatePager = null;
let modal = null;

function summaries() {
  if (!state.summaries) {
    state.summaries = state.data.index.authors.map((author) => summarizeAuthor(author, state.lookups.worksById, state.lookups.institutionsById));
  }
  return state.summaries;
}

// One MiniSearch index per loaded payload; null when MiniSearch is missing (substring fallback).
function rankedIdsFor(query, list = summaries()) {
  if (!query || typeof window.MiniSearch !== "function") return null;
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

function authorDirectory() {
  const scope = state.scope;
  scope.directory ??= loadJson("views/authors_search.json", {
    url: (path) => regionFileUrl(scope.slug, path)
  }).then(async (pointer) => {
    if (pointer.schema !== "authors-search-pointer-v1" && !Array.isArray(pointer.partitions)) {
      return scopedAuthorDirectory(pointer);
    }
    const partitions = await Promise.all(pointer.partitions.map((partition) =>
      loadJson(partition.file, {url: (path) => regionFileUrl(scope.slug, path)})
    ));
    return scopedAuthorDirectory(partitions.flatMap((partition) => partition.rows || []));
  }).catch((error) => {
    scope.directory = null;
    throw error;
  });
  return scope.directory;
}

function aggregateAuthorIndex() {
  const scope = state.scope;
  scope.fullIndex ??= Promise.all(scope.index.partitions.map((partition) =>
    loadJson(partition.file, {url: (path) => regionFileUrl(scope.slug, path)})
  )).then((parts) => {
    const postings = {};
    const years = Array(scope.summary.count);
    for (const part of parts) {
      for (const [facet, values] of Object.entries(part.postings || {})) {
        postings[facet] ??= {};
        for (const [label, ordinals] of Object.entries(values)) {
          (postings[facet][label] ??= []).push(...ordinals.map((ordinal) => ordinal + part.start));
        }
      }
      (part.years || []).forEach((bounds, offset) => { years[part.start + offset] = bounds; });
    }
    return {...scope.index, postings, years};
  }).catch((error) => {
    scope.fullIndex = null;
    throw error;
  });
  return scope.fullIndex;
}

async function matchingOrdinals(filters) {
  const {summary, index} = state.scope;
  const query = filters.search.trim();
  const aggregateDefault = index.schema === "authors-index-pointer-v1" && summary.defaultSort === "work_count" && filters.sort === "ca_works";
  const needsIndex = Boolean(filters.tag || filters.institution || filters.institutionType || filters.yearFrom || filters.yearTo || filters.early || filters.caBasis || filters.oa || filters.now || (!aggregateDefault && filters.sort !== summary.defaultSort));
  const fullIndex = index.schema === "authors-index-pointer-v1"
    ? needsIndex ? await aggregateAuthorIndex() : index
    : index;
  const directory = query || (!aggregateDefault && needsAuthorDirectory(filters, summary.defaultSort))
    ? await authorDirectory()
    : null;
  const ranked = directory ? rankedIdsFor(query, directory.authors) : null;
  const normalizedFilters = aggregateDefault ? {...filters, sort: summary.defaultSort} : filters;
  return scopedAuthorOrdinals(summary, fullIndex, normalizedFilters, directory, ranked);
}

function prepareAuthor(row) {
  orderTopicWeights(row.topicWeights);
  orderTopicWeights(row.matrixWeights);
  return row;
}

function populateInstitutionOptions() {
  if (state.institutionOptionsReady || !state.data) return;
  const institutions = state.lookups.institutionsById;
  $("institution-filter").innerHTML = '<option value="">All institutions</option>' + [...institutions.values()].sort((a, b) => String(a.name).localeCompare(String(b.name))).map((institution) => `<option value="${escapeHtml(institution.inst_id)}">${escapeHtml(institution.name)}</option>`).join("");
  $("institution-filter").value = state.filters.institution;
  state.institutionOptionsReady = true;
}

function populateFilters() {
  const facets = state.scope?.summary.facetCounts;
  const facetValues = (value) => value && Array.isArray(value.values) ? value.values.map((item) => item.label) : Object.keys(value || {});
  const tags = facets ? facetValues(facets.tag) : state.data.index.works.flatMap((work) => [...(work.domain_tags || []), ...(work.facet_tags || [])]);
  const types = facets ? facetValues(facets.institutionType) : [...new Set(state.data.institutions.map((row) => row.atlas_type || "other"))];
  const topics = window.AtlasTopics;
  $("institution-type-filter").innerHTML = '<option value="">All institution types</option>' + types.sort((a, b) => institutionTypeLabel(a).localeCompare(institutionTypeLabel(b))).map((type) => `<option value="${escapeHtml(type)}">${escapeHtml(institutionTypeLabel(type))}</option>`).join("");
  const sortedTags = topics.sortTags(tags);
  const tagOption = (tag) => `<option value="${escapeHtml(tag)}">${escapeHtml(topics.label(tag))}</option>`;
  $("tag-filter").innerHTML = '<option value="">All tags</option>' + `<optgroup label="Research topics">${sortedTags.filter((tag) => !topics.isMatrix(tag)).map(tagOption).join("")}</optgroup><optgroup label="Matrices">${sortedTags.filter(topics.isMatrix).map(tagOption).join("")}</optgroup>`;
}

function applyControls() {
  const f = state.filters;
  if (f.institution || $("expert-more-filters").open) populateInstitutionOptions();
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
  state.filters = state.currentScope === "california" || !state.data || state.risingAvailable || filters.sort !== "rising"
    ? filters
    : {...filters, sort: DEFAULT_SORT};
  state.pendingAuthor = author;
  state.page = parseExpertPage(window.location.hash);
}

function writeHash() {
  // The page is written only once the Authors pages are loaded (the list has no page otherwise).
  const page = state.scope ? state.page : 0;
  const hash = formatExpertHash(state.filters, page);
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

function showExperts(authors, count, total) {
  state.filteredAuthors = authors;
  updateRowHeight();
  openMoreFiltersWhenNeeded();
  const size = state.scope?.summary.pageSize;
  const range = size && count ? ` · Showing ${(state.page * size + 1).toLocaleString()}–${Math.min((state.page + 1) * size, count).toLocaleString()} · ${pageStatusText(state.page, size, count)}` : "";
  $("expert-count").textContent = expertCountText(count, total) + range;
  updatePager(state.page, size ?? count, count);
  const empty = !authors.length;
  const careerUnavailable = state.filters.early && state.currentScope !== "california" &&
    // Paged scopes: the early facet count is the only career signal in the summary (no extra key, so
    // views without career data stay byte-identical).
    !(state.scope ? Number(state.scope.summary.facetCounts?.early?.["1"]) > 0 :
      state.data.index.authors.some((author) => typeof author.early_career === "boolean"));
  setStatePanel(empty ? careerUnavailable ? CAREER_NOT_LOADED_HTML : EMPTY_RESULTS_HTML : "");
  $("expert-list").hidden = empty;
  $("expert-list").scrollTop = 0;
  $("expert-spacer").style.height = `${Math.max(authors.length * state.rowHeight, authors.length ? 1 : 0)}px`;
  renderVirtualRows();
}

async function renderExperts() {
  if (!state.data) return;
  renderActiveFilters();
  if (!state.scope) {
    state.page = 0;
    const authors = currentAuthors();
    showExperts(authors, authors.length, summaries().length);
    return;
  }
  const {summary, pages} = state.scope;
  const {filters} = state;
  const request = ++state.pageRequest;
  const list = $("expert-list");
  list.setAttribute("aria-busy", "true");
  try {
    const ordinals = await matchingOrdinals(filters);
    if (request !== state.pageRequest) return;
    const page = Math.min(state.page, Math.max(0, Math.ceil(ordinals.length / summary.pageSize) - 1));
    state.page = page;
    updatePager(page, summary.pageSize, ordinals.length);
    const rows = await pages.rows(ordinals.slice(page * summary.pageSize, (page + 1) * summary.pageSize));
    updateRisingSortAvailability(rows);
    if (request === state.pageRequest) showExperts(rows.map(prepareAuthor), ordinals.length, summary.count);
  } catch (error) {
    if (request === state.pageRequest) showLoadFailure(error);
  } finally {
    if (request === state.pageRequest) list.removeAttribute("aria-busy");
  }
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
  rows.innerHTML = state.filteredAuthors.slice(start, end).map((author, offset) => expertRowHtml(author, start + offset, state.rowHeight, state.filters.sort, {isCalifornia: state.currentScope === "california"})).join("");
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
  if (!sharedAbstractLoader) sharedAbstractLoader = createRegionAbstractLoader(fetch, {
    regionSlug: state.currentScope,
    url: (path) => regionFileUrl(state.currentScope, path)
  });
  return sharedAbstractLoader;
}

async function openDrawer(authorId) {
  const request = ++state.drawerRequest;
  if ($("researcher-drawer").hidden) state.drawerPrevious = document.activeElement;
  $("researcher-drawer").hidden = false;
  $("drawer-backdrop").hidden = false;
  modal.open();
  try {
    $("drawer-issue-link").href = profileCorrectionUrl(authorId, authorId);
    $("drawer-content").innerHTML = '<p class="detail-meta">Loading researcher details…</p>';
    $("drawer-close").focus();
    const scoped = Boolean(state.scope);
    const aggregate = Boolean(state.scope?.aggregate);
    const detailRequest = aggregate ? Promise.resolve(null) : fetch(regionFileUrl(state.currentScope, `authors/${encodeURIComponent(authorId)}.json`), {cache: "no-cache"}).catch((error) => {
      if (scoped) return null;
      throw error;
    }).then((response) => {
      if (!response) return null;
      if (scoped && response.status === 404) return null;
      if (!response.ok) throw new Error(`author detail returned HTTP ${response.status}`);
      return response.json();
    });
    const directoryRequest = state.scope && !aggregate ? authorDirectory() : Promise.resolve(null);
    const [loadedDetail, directory] = await Promise.all([detailRequest, directoryRequest]);
    if (request !== state.drawerRequest) return;
    const all = directory ? null : aggregate ? [] : summaries();
    const expertsById = directory?.byId ?? new Map(all.map((item) => [item.author_id, item]));
    const entry = expertsById.get(authorId);
    let summary = state.filteredAuthors.find((item) => item.author_id === authorId) || entry || {};
    if (!loadedDetail && directory) {
      if (!entry) throw new Error("Author details are unavailable.");
      [summary] = await state.scope.pages.rows([entry.ordinal]);
      prepareAuthor(summary);
    }
    if (request !== state.drawerRequest) return;
    const detail = loadedDetail ?? {};
    const openPhotos = await loadAuthorPhotos();
    if (request !== state.drawerRequest) return;
    const author = {...summary, ...(detail.author || {})};
    const works = detail.works || [];
    $("drawer-title").textContent = author.name || "Researcher";
    $("drawer-issue-link").href = profileCorrectionUrl(author.name, author.author_id || authorId);
    const currentRegion = state.currentScope;
    $("drawer-content").innerHTML = drawerContentHtml({author, works, authorId, profile: withOpenPhoto(detail.profile, openPhotos[authorId]), expertsById, institutionsById: state.lookups.institutionsById, histogramSvg: histogramSvg(), regionSlug: currentRegion, regionName: regionName(currentRegion)});
    applyDrawerComponents($("drawer-content"));
    const setAbstracts = (open) => $("drawer-content").querySelectorAll("details.work-abstract").forEach((node) => { node.open = open; });
    const expandButton = $("abstracts-expand");
    const collapseButton = $("abstracts-collapse");
    if (expandButton) expandButton.addEventListener("click", () => setAbstracts(true));
    if (collapseButton) collapseButton.addEventListener("click", () => setAbstracts(false));
    if (state.currentScope !== "california") {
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
    if (request === state.drawerRequest) {
      closeDrawer();
      $("expert-state").textContent = error.message;
    }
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
  state.drawerRequest += 1;
  $("researcher-drawer").hidden = true;
  $("drawer-backdrop").hidden = true;
  modal?.close();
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
  state.page = 0;
  writeHash();
  renderExperts();
}

// Clears every filter and returns focus to the first one (the search box).
function resetAllFilters() {
  state.filters = resetFilters(state.filters);
  state.lastFilterSignature = "";
  state.page = 0;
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
  state.page = 0;
  writeHash();
  updateViews();
  $(fields[key]).focus();
}

async function exportCsv() {
  if (!state.data) return;
  const button = $("export-csv");
  button.disabled = true;
  try {
    let rows;
    if (state.scope) {
      const {pages, summary} = state.scope;
      const ordinals = await matchingOrdinals(state.filters);
      rows = [];
      const batchSize = summary.pageSize * 4;
      for (let start = 0; start < ordinals.length; start += batchSize) {
        const batch = await pages.rows(ordinals.slice(start, start + batchSize));
        rows.push(...batch.map(prepareAuthor));
      }
    } else {
      rows = currentAuthors();
    }
    const blob = new Blob([csvText(rows)], {type: "text/csv;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "ca-plastics-atlas-authors.csv";
    link.click();
    URL.revokeObjectURL(url);
  } catch {
    $("expert-count").textContent = "The filtered CSV could not be downloaded. Try again.";
  } finally {
    button.disabled = false;
  }
}

// Region author lists have no California basis or current-affiliation data.
const REGION_ONLY_HIDDEN_FILTERS = ["ca-basis-filter", "now-filter"];
function updateRisingSortAvailability(authors) {
  if (state.currentScope === "california") return;
  const select = $("expert-sort");
  let option = select.querySelector('option[value="rising"]');
  if (!option) {
    option = document.createElement("option");
    option.value = "rising";
    option.textContent = "Rising (percentile)";
    select.append(option);
  }
  if (hasNumericRisingPct(authors)) {
    state.risingAvailable = true;
  }
  option.disabled = !state.risingAvailable;
  if (!state.risingAvailable && state.filters.sort === "rising") {
    state.filters = {...state.filters, sort: DEFAULT_SORT};
    writeHash();
  }
}
function hideRegionOnlyControls() {
  if (state.currentScope === "california") return;
  for (const id of REGION_ONLY_HIDDEN_FILTERS) {
    const field = $(id)?.closest(".atlas-field");
    if (field) field.hidden = true;
  }
}

async function loadData(scope = regionSlug()) {
  const signal = controller.signal;
  state.pageRequest += 1;
  $("expert-count").textContent = "Loading authors…";
  $("expert-list").hidden = true;
  setStatePanel(LOADING_HTML);
  try {
    const summary = await loadScopeSummary("authors", scope);
    if (summary) {
      const pages = scopePageSource("authors", summary.pageSize, scope);
      const [index, firstPage] = await Promise.all([loadJson("views/authors_index.json", {url: (path) => regionFileUrl(scope, path)}), pages.page(0)]);
      if (signal.aborted) return;
      const aggregate = index.schema === "authors-index-pointer-v1";
      if (!aggregate && index.years.length !== summary.count) throw new Error("Authors summary and index are out of sync");
      if (aggregate && index.count !== summary.count) throw new Error("Authors summary and index are out of sync");
      const institutions = (index.institutions || []).map(([inst_id, name]) => ({inst_id, name}));
      state.scope = {summary, pages, index, slug: scope, aggregate};
      state.data = {institutions};
      state.lookups = buildLookups(null, institutions);
      updateRisingSortAvailability(firstPage);
      if (aggregate && state.filters.sort === DEFAULT_SORT) state.filters = {...state.filters, sort: "ca_works"};
    } else {
      const [index, institutions] = await Promise.all(["index.json", "institutions.json"].map((path) => loadJson(path, {url: (file) => regionFileUrl(scope, file)})));
      if (signal.aborted) return;
      if (!index || !Array.isArray(index.authors) || !Array.isArray(index.works)) throw new Error("index.json does not match the S3.1 contract");
      state.scope = null;
      state.data = {index, institutions: institutions.institutions || []};
      state.lookups = buildLookups(index, state.data.institutions);
      updateRisingSortAvailability(index.authors);
    }
    state.summaries = null;
    state.rankSearch = null;
    populateFilters();
    hideRegionOnlyControls();
    updateViews();
    openPendingAuthor();
  } catch (error) {
    if (!signal.aborted) showLoadFailure(error);
  }
}

function showLoadFailure(error) {
  $("expert-count").textContent = "The static data could not be loaded.";
  $("expert-list").hidden = true;
  // A failed page keeps the pager, so Retry can reload that page.
  if (!state.scope) updatePager(0, 0, 0);
  setStatePanel(`<p class="expert-state-message" role="alert">${escapeHtml(error.message)}.</p><button id="expert-retry" class="atlas-btn atlas-btn--secondary" type="button">Retry</button>`);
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
  $("expert-more-filters").addEventListener("toggle", (event) => {
    if (event.target.open) populateInstitutionOptions();
  }, {signal});
  // The state panel is rebuilt on every change, so one delegated listener serves its buttons.
  $("expert-state").addEventListener("click", (event) => {
    if (event.target.closest("#expert-state-reset")) resetAllFilters();
    else if (event.target.closest("#expert-retry")) {
      $("expert-state").focus();
      if (state.scope) renderExperts();
      else loadData(state.currentScope);
    }
  }, {signal});
  $("export-csv").addEventListener("click", exportCsv, {signal});
  $("drawer-close").addEventListener("click", closeDrawer, {signal});
  $("drawer-backdrop").addEventListener("click", closeDrawer, {signal});
  document.addEventListener("keydown", (event) => {
    if (!$("researcher-drawer").hidden) {
      if (event.key === "Escape") closeDrawer();
      else modal.keydown(event);
    }
  }, {signal});
  window.addEventListener("pagehide", () => modal?.close(), {signal});
  window.addEventListener("hashchange", () => {
    if (!$("researcher-drawer").hidden) closeDrawer();
    // The page comes from the hash, so Back and Forward restore it.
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
      if (updateRowHeight()) $("expert-spacer").style.height = `${state.filteredAuthors.length * state.rowHeight}px`;
      renderVirtualRows();
    });
  }, {signal});
  $("expert-list").addEventListener("scroll", () => window.requestAnimationFrame(renderVirtualRows), {passive: true, signal});
}

// Called once from experts.md. Re-running (Framework re-renders the page) aborts the previous listeners.
export function mountExperts(scope = regionSlug()) {
  modal?.close();
  if (controller) controller.abort();
  controller = new AbortController();
  modal = createModalDrawer($("researcher-drawer"), document, [$("drawer-backdrop")]);
  const drawer = $("researcher-drawer");
  const observer = new MutationObserver(() => {
    if (!drawer.isConnected) { modal?.close(); observer.disconnect(); }
  });
  observer.observe(document.body, {childList: true, subtree: true});
  controller.signal.addEventListener("abort", () => { modal?.close(); observer.disconnect(); }, {once: true});
  state.data = null;
  state.scope = null;
  state.currentScope = scope;
  state.risingAvailable = false;
  state.page = 0;
  state.drawerRequest += 1;
  state.institutionOptionsReady = false;
  state.summaries = null;
  state.rankSearch = null;
  state.lastFilterSignature = "";
  readHash();
  // Focus goes to the result count after a page change; the count is the polite live region.
  $("expert-count").tabIndex = -1;
  updatePager = scopePager($("expert-list"), "Author pages", (step) => {
    state.page = Math.max(0, state.page + step);
    writeHash();
    renderExperts().then(() => $("expert-count").focus());
  }, {id: "expert-pagination"});
  bindEvents(controller.signal);
  loadData(scope);
}
