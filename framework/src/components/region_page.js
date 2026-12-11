// Region pages (REG-1, docs/REGION_PAGES.md): one shared component renders every region from
// data/<slug>/region.json (schema region-v1). The front end never branches on the region. The page
// markup is static in framework/src/<slug>/index.md (header and root div); this module fills the
// root. Pure helpers are exported for the Node runtime test (tests/test_region_page.py).
import {authorProfileHref, escapeHtml, formatCount, regionFileUrl, regionSlug, siteRoot} from "./atlas.js";
import "./shared/topics.js";
import {loadRegistry, SMALL_SCOPE_WORKS} from "./scope_shell.js";
import {addedLine, countAddedByDay} from "./ev_table_model.js";

export const REGION_SCHEMA = "region-v1";
// Contract order of the six local sections (docs/REGION_PAGES.md).
export const SECTION_ORDER = ["funding", "monitoring", "policy", "research_networks", "local_terms", "geography"];
export const PLACEHOLDER_BADGE = "To be confirmed by a local researcher";
export const CONFIRMED_BADGE = "Confirmed by a local researcher";
const PARTIAL_NOTE = "Partial year: counts run to the date of the last fetch.";

const list = (value) => (Array.isArray(value) ? value : []);
const textOf = (value) => (Array.isArray(value) ? value.join(" ") : String(value ?? "")).trim();

// Text is rendered as written. Public wording is enforced on the data (scripts/check_public_text.py
// checks region.json), not rewritten here: a silent swap could alter real names.
export function publicText(value) {
  return String(value ?? "");
}

// Only http(s) links are rendered (region.yml is hand-written; no javascript: or relative targets).
export function safeUrl(url) {
  const value = typeof url === "string" ? url.trim() : "";
  return /^https?:\/\/[^\s"<>]+$/i.test(value) ? value : null;
}

// OpenAlex author ids ("A123...") link to the public author page; anything else gets no link.
export function openalexAuthorUrl(id) {
  const value = String(id ?? "").trim();
  if (/^https:\/\/openalex\.org\/A\d+$/.test(value)) return value;
  return /^A\d+$/.test(value) ? `https://openalex.org/${value}` : null;
}

// Badge for an item or section: only a confirmed status is shown as confirmed.
export function badgeText(status) {
  return status === "confirmed" ? CONFIRMED_BADGE : PLACEHOLDER_BADGE;
}

// works_by_year -> complete years (ascending) and the partial year, if any (same shape as countries.json).
export function yearSeries(entries) {
  const rows = [];
  let partial = null;
  for (const entry of list(entries)) {
    const year = Number(entry?.year);
    const count = Number(entry?.count);
    if (!Number.isInteger(year) || !Number.isFinite(count)) continue;
    if (entry.partial) partial = {year, count, partial: true};
    else rows.push({year, count});
  }
  rows.sort((a, b) => a.year - b.year);
  return {rows, partial};
}

// Validated view model for a region-v1 payload, or null when the schema does not match.
export function normalizeRegion(payload) {
  if (payload?.schema_version !== REGION_SCHEMA || typeof payload.name !== "string") return null;
  const stats = payload.stats && typeof payload.stats === "object" ? payload.stats : {};
  const sections = list(payload.sections)
    .filter((section) => SECTION_ORDER.includes(section?.id))
    .sort((a, b) => SECTION_ORDER.indexOf(a.id) - SECTION_ORDER.indexOf(b.id));
  const scope = payload.what_this_is_and_is_not && typeof payload.what_this_is_and_is_not === "object"
    ? payload.what_this_is_and_is_not : {};
  return {
    name: publicText(payload.name),
    kind: payload.kind === "world" || payload.kind === "continent" ? payload.kind : null,
    parent: typeof payload.parent === "string" ? payload.parent : null,
    is: publicText(textOf(scope.is)),
    isNot: publicText(textOf(scope.is_not)),
    worksTotal: Number(stats.works_total) || 0,
    // Per-day counts of works added to the map ({"YYYY-MM-DD": n}); null when the export carries none.
    addedByDay: payload.added_by_day && typeof payload.added_by_day === "object" ? payload.added_by_day : null,
    firstYear: stats.first_year ?? null,
    lastCompleteYear: stats.last_complete_year ?? null,
    worksWithPmid: Number(stats.works_with_pmid) || 0,
    years: yearSeries(payload.works_by_year),
    topics: list(payload.top_topics),
    institutions: list(payload.top_institutions),
    researchers: list(payload.top_researchers),
    partners: list(payload.partner_countries),
    sections,
  };
}

// Bar widths are percentages of the largest count (0 to 100, rounded).
export function barPercent(count, max) {
  return max > 0 ? Math.round((Math.max(0, count) / max) * 100) : 0;
}

// Keep axis labels inside the viewBox. The y-axis uses a monospaced face, so its widest label
// can be measured from the formatted maximum; the last year needs half a label plus breathing room.
export function worksChartMargins(series) {
  const all = [...list(series?.rows), ...(series?.partial ? [series.partial] : [])];
  const max = Math.max(1, ...all.map((d) => Number(d?.count) || 0));
  const maxLabelWidth = formatCount(max).length * 7.2;
  const yearLabelWidth = Math.max(4, ...all.map((d) => String(d?.year ?? "").length)) * 7.2;
  return {
    left: Math.ceil(maxLabelWidth + 12),
    right: Math.ceil(yearLabelWidth / 2 + 4),
  };
}

// ---- markup ----------------------------------------------------------------------------------

const VIEW_TOGGLE = (group, chart, table, chartLabel = "Chart", tableLabel = "Table") =>
  `<div class="rg-view" data-view-group="${group}">` +
  `<div class="rg-toggle" role="group" aria-label="Show as">` +
  `<button type="button" data-view="chart" aria-pressed="true">${chartLabel}</button>` +
  `<button type="button" data-view="table" aria-pressed="false">${tableLabel}</button></div>` +
  `<div data-panel="chart">${chart}</div><div data-panel="table" hidden>${table}</div></div>`;

function tableHtml(caption, head, rows) {
  const body = rows.map((row) => `<tr>${row.map((cell) => `<td>${escapeHtml(cell)}</td>`).join("")}</tr>`).join("");
  return `<div class="rg-table-wrap" role="region" aria-label="${escapeHtml(caption)}" tabindex="0">` +
    `<table><caption class="rg-sr">${escapeHtml(caption)}</caption>` +
    `<thead><tr>${head.map((h) => `<th scope="col">${escapeHtml(h)}</th>`).join("")}</tr></thead>` +
    `<tbody>${body}</tbody></table></div>`;
}

// Works per year as an SVG column chart; the partial year is hatched. viewBox keeps 320 px legible.
export function worksChartSvg(series, name) {
  const all = [...series.rows, ...(series.partial ? [series.partial] : [])];
  if (!all.length) return `<p class="rg-state">No yearly counts yet.</p>`;
  const W = 360, H = 220, T = 12, B = 26;
  const {left: L, right: R} = worksChartMargins(series);
  const plotW = W - L - R, plotH = H - T - B;
  const max = Math.max(1, ...all.map((d) => d.count));
  const slot = plotW / all.length;
  const barW = Math.max(2, slot * 0.72);
  const step = Math.max(1, Math.ceil(all.length / 6));
  const bars = all.map((d, i) => {
    const h = (plotH * d.count) / max;
    const x = L + i * slot + (slot - barW) / 2;
    const title = `${d.year}: ${formatCount(d.count)}${d.partial ? " (partial year)" : ""}`;
    return `<rect class="rg-bar${d.partial ? " rg-bar-partial" : ""}" x="${x.toFixed(1)}" y="${(T + plotH - h).toFixed(1)}" ` +
      `width="${barW.toFixed(1)}" height="${h.toFixed(1)}"><title>${escapeHtml(title)}</title></rect>`;
  });
  // The last year is always labelled; a stepped label within a few slots of it would overlap it.
  const lastIndex = all.length - 1;
  const gap = Math.ceil(36 / slot);
  const labels = all.map((d, i) => (i === lastIndex || (i % step === 0 && lastIndex - i >= gap)
    ? `<text class="rg-axis" x="${(L + i * slot + slot / 2).toFixed(1)}" y="${H - 8}" text-anchor="middle">${d.year}</text>` : ""));
  const first = all[0].year, last = all[all.length - 1].year;
  return `<svg class="rg-chart" viewBox="0 0 ${W} ${H}" role="img" ` +
    `aria-label="${escapeHtml(`Works per year for ${name}, ${first} to ${last}. Table alternative follows.`)}">` +
    `<defs><pattern id="rg-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">` +
    `<rect class="rg-hatch-bg" width="6" height="6"/><line class="rg-hatch-line" x1="0" y1="0" x2="0" y2="6"/></pattern></defs>` +
    `<line class="rg-axis-line" x1="${L}" x2="${W - R}" y1="${T + plotH}" y2="${T + plotH}"/>` +
    `<text class="rg-axis" x="${L - 6}" y="${T + plotH}" text-anchor="end">0</text>` +
    `<text class="rg-axis" x="${L - 6}" y="${T + 8}" text-anchor="end">${formatCount(max)}</text>` +
    bars.join("") + labels.join("") + `</svg>`;
}

function barListHtml(rows, nameOf, countOf, hrefOf = null) {
  const max = Math.max(0, ...rows.map(countOf));
  return `<ol class="rg-bars">` + rows.map((row) => {
    const count = countOf(row);
    const name = nameOf(row);
    const href = hrefOf?.(row);
    const label = href ? `<a href="${escapeHtml(href)}">${escapeHtml(name)}</a>` : escapeHtml(name);
    return `<li><span class="rg-bar-label">${label}</span>` +
      `<span class="rg-bar-track" aria-hidden="true"><span class="rg-bar-fill" style="width:${barPercent(count, max)}%"></span></span>` +
      `<span class="rg-bar-value">${escapeHtml(formatCount(count))}</span></li>`;
  }).join("") + `</ol>`;
}

// Evidence reads filter state from the URL hash (evidence_model.formatHash).
export function evidenceTagHref(tag) {
  return `./evidence#topic=${encodeURIComponent(String(tag ?? ""))}`;
}

function sectionHtml(section, ambassadorsHref) {
  const id = String(section.id);
  const title = escapeHtml(publicText(section.title || id));
  const items = list(section.items);
  const itemsHtml = items.length
    ? `<ul class="rg-items">` + items.map((item) => {
      const url = safeUrl(item?.url);
      const name = escapeHtml(publicText(item?.name || "Untitled"));
      const label = url ? `<a href="${escapeHtml(url)}" rel="noreferrer">${name}</a>` : name;
      const note = item?.note ? `<p class="rg-note">${escapeHtml(publicText(item.note))}</p>` : "";
      const kind = item?.kind ? `<p class="rg-kind">${escapeHtml(publicText(item.kind))}</p>` : "";
      return `<li class="rg-item"><p class="rg-item-name">${label}</p>${kind}` +
        `<p><span class="rg-badge${item?.status === "confirmed" ? " rg-badge-ok" : ""}">${badgeText(item?.status)}</span></p>${note}</li>`;
    }).join("") + `</ul>`
    : `<p class="rg-state">No candidates listed yet.</p>`;
  const needs = section.needs ? `<p class="rg-needs"><b>To confirm:</b> ${escapeHtml(publicText(section.needs))}</p>` : "";
  return `<section class="rg-block rg-section" id="${escapeHtml(id)}" aria-labelledby="rg-sec-${escapeHtml(id)}">` +
    `<h2 id="rg-sec-${escapeHtml(id)}">${title}</h2>` +
    `<p><span class="rg-badge${section.status === "confirmed" ? " rg-badge-ok" : ""}">${badgeText(section.status)}</span></p>` +
    (section.summary ? `<p class="rg-lede">${escapeHtml(publicText(section.summary))}</p>` : "") +
    itemsHtml + needs +
    `<p><a class="rg-link" href="${ambassadorsHref}">Help confirm this section</a></p></section>`;
}

// The whole page body for one region (the static header and footer live in the Framework page).
// knownIds: the inst_ids in the region's institutions.json (GP-5). A listed institution links to its
// institution page when it is there; otherwise it keeps its ROR link. null means no institution pages.
// One line under the title: works added in the last 14 days, linking to the evidence table with the New chip on.
// Empty when the region export has no added-date data, so the page never claims a count it does not have.
export function addedLineHtml(model, today = new Date()) {
  if (!model.addedByDay) return "";
  const line = addedLine(countAddedByDay(model.addedByDay, today));
  if (!line.linked) return `<p class="rg-added">${escapeHtml(line.text)}</p>`;
  return `<p class="rg-added">${escapeHtml(line.text)} <a href="./evidence#new=1">Show them</a></p>`;
}

// ---- scope overview parts (EM-SCOPE-3) --------------------------------------------------------

const METHODS_HREF = "../methods#region-assignment";
// The global author profile (GX-4), the same page the California Authors list opens.
const authorProfileUrl = (id) => authorProfileHref(id, regionSlug());

// "About this place's data": coverage, local partners and ambassadors, known gaps. Computed from
// region.json only, so it never claims more than the export holds.
export function aboutPanelHtml(model, ambassadorsHref) {
  const sections = list(model.sections);
  const filled = sections.filter((s) => s.status === "confirmed" || list(s.items).length);
  const empty = sections.filter((s) => !list(s.items).length).map((s) => String(s.title || s.id).toLowerCase());
  const years = model.firstYear && model.lastCompleteYear ? ` Complete years ${model.firstYear}-${model.lastCompleteYear}.` : "";
  const gaps = [
    `<li>Relevance screening has not run for this place, so some works may be off topic. Counts show volume, not strength.</li>`,
    empty.length ? `<li>No local items yet for ${escapeHtml(empty.join(", "))}.</li>` : "",
    `<li>Names come from OpenAlex; some authors and institutions may be merged or split. <a href="mailto:theplastiverse@gmail.com?subject=Atlas%20data%20correction" rel="external">Report a correction</a>.</li>`,
  ].join("");
  const aggregate = model.kind === "world" || model.kind === "continent";
  const local = !aggregate && sections.length
    ? `<details class="rg-local-details"><summary>Local sections (${filled.length} with entries, ${sections.length - filled.length} to confirm)</summary><div class="rg-local" aria-label="Local sections">${sections.map((s) => sectionHtml(s, ambassadorsHref)).join("")}</div></details>` : "";
  const coverage = model.kind === "continent"
    ? `A continent view of the global set of published plastics research. Each count is an unscreened query hit: an OpenAlex work that matched the plastics search, counted once for each continent where its authors' institutions are. Nothing has been checked for relevance.`
    : model.kind === "world"
      ? `The whole evidence map: every published plastics research work in the global set. Each count is an unscreened query hit: an OpenAlex work that matched the plastics search. Nothing has been checked for relevance.`
      : model.is || `Works with at least one author affiliated with an institution in ${model.name}.`;
  return `<section class="rg-block rg-about" id="about-data" aria-labelledby="rg-about-h"><h2 id="rg-about-h">About this place's data</h2><dl class="rg-kv">` +
    `<div><dt>Coverage</dt><dd>${escapeHtml(coverage)}${aggregate ? "" : escapeHtml(years)}${aggregate ? "" : ` <a href="${METHODS_HREF}">How places are assigned</a>.`}</dd></div>` +
    (aggregate ? "" : `<div><dt>Local partners and ambassadors</dt><dd>No ambassador or local partner is listed yet. <a href="${ambassadorsHref}">Help build this page</a> (about a minute).</dd></div>`) +
    `<div><dt>Known gaps</dt><dd><ul>${gaps}</ul></dd></div></dl>${local}` +
    `<p><b>Figures are unscreened search hits from OpenAlex.</b></p>` + (model.isNot ? `<p class="rg-note">${escapeHtml(model.isNot)}</p>` : "") + `</section>`;
}

// Small scopes (D2, under 50 works): every work and author on the Overview. works: works_detail rows,
// authors: index.json authors, both optional. Tags come from the shared topic chips; names link on.
// FUNDING-PARITY: a small scope has no tabs, so its Overview lists the funders its works acknowledge
// (funding_works.json, OpenAlex) and links the full funding view. Returns [{name, works}], most first.
export function smallScopeFunders(payload) {
  const funders = list(payload?.funders);
  const counts = new Map();
  for (const row of list(payload?.works)) {
    for (const index of list(row?.[2])) {
      const name = Array.isArray(funders[index]) ? String(funders[index][1] || funders[index][0] || "") : "";
      if (name) counts.set(name, (counts.get(name) || 0) + 1);
    }
  }
  return [...counts].map(([name, works]) => ({name, works})).sort((a, b) => b.works - a.works || a.name.localeCompare(b.name));
}

function smallFundersHtml(model, funders) {
  if (!funders.length) return "";
  const items = funders.slice(0, 25).map((f) => `<li><span class="rg-list-name">${escapeHtml(f.name)}</span><span class="rg-note">${escapeHtml(formatCount(f.works))} ${f.works === 1 ? "work" : "works"}</span></li>`).join("");
  return `<section class="rg-block" id="funders" aria-labelledby="rg-funders-h"><h2 id="rg-funders-h">Funders acknowledged</h2>` +
    `<p class="rg-note">Funders named in these works' funding statements, as OpenAlex records them. These are acknowledgements, not award records. <a href="./funding">Open the funding view</a>.</p>` +
    `<ol class="rg-list">${items}</ol></section>`;
}

export function smallScopeHtml(model, works = [], authors = [], funders = []) {
  const topics = typeof window !== "undefined" ? window.AtlasTopics : null;
  const sorted = [...works].sort((a, b) => (b.cited_by_count || 0) - (a.cited_by_count || 0));
  const byName = new Map(list(authors).map((a) => [a.name, a.author_id]));
  const workItems = sorted.map((w) => {
    const tags = [...list(w.domain_tags), ...list(w.facet_tags)];
    const chips = topics && tags.length ? `<div class="topic-chips">${topics.sortTags(tags).map((t) => topics.chip(t)).join("")}</div>` : "";
    const names = list(w.authors).map((n) => (byName.has(n) ? `<a href="${escapeHtml(authorProfileUrl(byName.get(n)))}">${escapeHtml(n)}</a>` : escapeHtml(n))).join(", ");
    const title = w.doi ? `<a href="${escapeHtml(w.doi)}" rel="noreferrer">${escapeHtml(w.title || "Untitled work")}</a>` : escapeHtml(w.title || "Untitled work");
    return `<li class="rg-work"><h3>${title}</h3>${names ? `<p>${names}</p>` : ""}<p class="rg-note">${escapeHtml(w.journal || "Journal not listed")} · ${escapeHtml(w.year || "Year unavailable")} · cited by ${escapeHtml(formatCount(w.cited_by_count || 0))}${w.is_oa ? " · open access" : ""}</p>${chips}</li>`;
  }).join("");
  const authorRows = list(authors).slice(0, 50).map((a) => `<li><span class="rg-list-name">${a.author_id ? `<a href="${escapeHtml(authorProfileUrl(a.author_id))}">${escapeHtml(a.name || "Unnamed author")}</a>` : escapeHtml(a.name || "Unnamed author")}</span><span class="rg-list-count">${escapeHtml(formatCount(a.work_count ?? a.ca_works_count ?? 0))} works</span></li>`).join("");
  return `<section class="rg-block" id="works" aria-labelledby="rg-works-h"><h2 id="rg-works-h">Works (${escapeHtml(formatCount(sorted.length || model.worksTotal))})</h2>` +
    `<p class="rg-note">Every work found for ${escapeHtml(model.name)}, most cited first. This scope has no tabs because they would be nearly empty.</p>` +
    (workItems ? `<ul class="rg-worklist">${workItems}</ul>` : `<p class="rg-state">The works list is unavailable right now.</p>`) + `</section>` +
    (authorRows ? `<section class="rg-block" id="authors" aria-labelledby="rg-authors-h"><h2 id="rg-authors-h">Authors</h2><ol class="rg-list">${authorRows}</ol></section>` : "") +
    smallFundersHtml(model, list(funders));
}

export function renderRegion(model, ambassadorsHref, knownIds = null, today = new Date(), extras = {}, scope = regionSlug()) {
  const aggregate = model.kind === "world" || model.kind === "continent";
  const lead = model.kind === "continent"
    ? `A continent view of the global set of published plastics research. Each count is an unscreened query hit: an OpenAlex work that matched the plastics search, counted once for each continent where its authors' institutions are. Nothing has been checked for relevance.`
    : model.kind === "world"
      ? `The whole evidence map: every published plastics research work in the global set. Each count is an unscreened query hit: an OpenAlex work that matched the plastics search. Nothing has been checked for relevance.`
      : model.is;
  const years = model.years;
  const lastYear = years.partial ? years.partial.year : model.lastCompleteYear;
  const yearRows = [...years.rows, ...(years.partial ? [years.partial] : [])];
  const topics = model.topics.slice(0, 10);
  const institutions = model.institutions.slice(0, 15);
  const researchers = model.researchers.slice(0, 15);
  const partners = model.partners.slice(0, 10);
  const yearTable = tableHtml(`Works per year, ${model.name}`, ["Year", "Works", "Note"],
    yearRows.map((d) => [String(d.year), formatCount(d.count), d.partial ? "Partial year" : ""]));
  const topicRows = topics.map((t) => {
    const name = publicText(t.name || t.id || "");
    const topic = aggregate
      ? `<a href="${escapeHtml(evidenceTagHref(t.id || t.name || ""))}">${escapeHtml(name)}</a>`
      : escapeHtml(name);
    return `<tr><td>${topic}</td><td>${escapeHtml(formatCount(t.count))}</td></tr>`;
  }).join("");
  const topicTable = `<div class="rg-table-wrap" role="region" aria-label="Top topics, ${escapeHtml(model.name)}" tabindex="0">` +
    `<table><caption class="rg-sr">Top topics, ${escapeHtml(model.name)}</caption><thead><tr><th scope="col">Topic</th><th scope="col">Works</th></tr></thead><tbody>${topicRows}</tbody></table></div>`;
  // California's established empty-state output stays byte-for-byte unchanged; generated region
  // pages get the richer fetch-backed invitation from region_notes.js.
  const emptyNote = model.worksTotal === 0 && scope === "california"
    ? `<p class="rg-state" role="status">No works for this region in the current search yet.</p>` : "";
  const instList = (institutions.length ? `<ol class="rg-list">` + institutions.map((i) => {
    const ror = safeUrl(i.ror);
    const name = escapeHtml(publicText(i.name || "Unnamed institution"));
    const id = String(i.id ?? "");
    const page = (aggregate || knownIds?.has(id)) && id ? `./institution#inst=${encodeURIComponent(id)}` : "";
    const link = page ? `<a href="${escapeHtml(page)}">${name}</a>` : ror ? `<a href="${escapeHtml(ror)}" rel="noreferrer">${name}</a>` : name;
    return `<li><span class="rg-list-name">${link}</span>` +
      `<span class="rg-list-meta">${escapeHtml(publicText(i.type || ""))}</span>` +
      `<span class="rg-list-count">${escapeHtml(formatCount(i.works))} works</span></li>`;
  }).join("") + `</ol>` : `<p class="rg-state">No institutions listed yet.</p>`)
    + (knownIds ? `<p class="rg-state"><a href="./institutions">See all institutions</a></p>` : "");
  const authorList = researchers.length ? `<ol class="rg-list">` + researchers.map((r) => {
    const url = openalexAuthorUrl(r.id);
    const name = escapeHtml(publicText(r.name || "Unnamed author"));
    // Region authors with an author file (two or more region works, GP-2) link to the region profile.
    const profile = r.id && /^A\d+$/.test(String(r.id)) ? authorProfileUrl(r.id) : "";
    const link = profile ? `<a href="${escapeHtml(profile)}">${name}</a>` : url ? `<a href="${escapeHtml(url)}" rel="noreferrer">${name}</a>` : name;
    return `<li><span class="rg-list-name">${link}</span>` +
      `<span class="rg-list-count">${escapeHtml(formatCount(r.works))} works</span></li>`;
  }).join("") + `</ol>` : `<p class="rg-state">No authors listed yet.</p>`;
  const partnerList = partners.length ? `<ol class="rg-list">` + partners.map((p) =>
    `<li><span class="rg-list-name">${escapeHtml(publicText(p.name || p.iso || ""))}</span>` +
    `<span class="rg-list-count">${escapeHtml(formatCount(p.works))} works</span></li>`).join("") + `</ol>`
    : `<p class="rg-state">No partner countries listed yet.</p>`;
  // Reference regions with a collaboration network (GP-3) link to it from the researchers list.
  const networkLink = `<p class="rg-state"><a href="./authors">All ${extras.counts?.authors != null ? `${escapeHtml(formatCount(extras.counts.authors))} ` : ""}authors</a> · <a href="./network">Collaboration network</a> · <a href="./topics">Topics</a></p>`;
  const scopeNote = [model.is, model.isNot].filter(Boolean).map((t) => `<p>${escapeHtml(t)}</p>`).join("");
  const partialNote = years.partial ? `<p class="rg-note">${escapeHtml(PARTIAL_NOTE)} (${years.partial.year} so far.)</p>` : "";

  return `<section class="rg-hero" aria-labelledby="rg-title">` +
    `<p class="rg-eyebrow">${escapeHtml(extras.small ? "Small scope: one page" : "Evidence map")}${extras.continent ? ` · ${escapeHtml(extras.continent)}` : ""}</p>` +
    `<h1 id="rg-title">${escapeHtml(model.name)}</h1>` +
    (lead ? `<p class="rg-lede">${escapeHtml(lead)}</p>` : "") +
    addedLineHtml(model, today) +
    (aggregate ? "" : `<p><a class="rg-cta" href="${ambassadorsHref}">Help build this page</a></p>`) + `</section>` +
    emptyNote +
    `<section class="rg-stats" aria-label="Summary"><dl class="rg-stat-grid">` +
    `<div class="rg-stat"><dt>Works</dt><dd>${escapeHtml(formatCount(model.worksTotal))}</dd></div>` +
    (extras.counts?.authors != null ? `<div class="rg-stat"><dt>Authors</dt><dd>${escapeHtml(formatCount(extras.counts.authors))}</dd></div>` : "") +
    (extras.counts?.institutions != null ? `<div class="rg-stat"><dt>Institutions</dt><dd>${escapeHtml(formatCount(extras.counts.institutions))}</dd></div>` : "") +
    `<div class="rg-stat"><dt>Years covered</dt><dd>${escapeHtml(model.firstYear ?? "Unavailable")}${lastYear && lastYear !== model.firstYear ? `-${escapeHtml(lastYear)}` : ""}</dd><dd class="rg-sub">${escapeHtml(formatCount(model.worksWithPmid))} also in PubMed</dd></div>` +
    `</dl><p class="rg-note"><a href="${METHODS_HREF}">How we count this</a>: what counts as a work here, and how places are assigned.</p></section>` +
    `<section class="rg-block" aria-labelledby="rg-years-h"><h2 id="rg-years-h">Works per year</h2>` +
    VIEW_TOGGLE("years", worksChartSvg(years, model.name), yearTable) + partialNote + `</section>` +
    `<section class="rg-block" aria-labelledby="rg-topics-h"><h2 id="rg-topics-h">Top topics</h2>` +
    VIEW_TOGGLE("topics", topics.length ? barListHtml(topics, (t) => publicText(t.name || t.id || ""), (t) => Number(t.count) || 0, aggregate ? (t) => evidenceTagHref(t.id || t.name || "") : null) : `<p class="rg-state">No topics yet.</p>`, topicTable) +
    `</section>` +
    `<section class="rg-block" aria-labelledby="rg-inst-h"><h2 id="rg-inst-h">Top institutions</h2>${instList}</section>` +
    (extras.small ? "" : `<section class="rg-block" aria-labelledby="rg-res-h"><h2 id="rg-res-h">Top authors</h2>` +
    `<p class="rg-note">Public author names from OpenAlex, ranked by works in this ${aggregate ? "scope" : "region"}. Each name links to the author's profile.</p>${authorList}${networkLink}</section>`) +
    `<section class="rg-block" aria-labelledby="rg-part-h"><h2 id="rg-part-h">${model.kind === "world" ? "Top countries" : "Partner countries"}</h2>` +
    `<p class="rg-note">${model.kind === "continent" ? `Countries outside ${escapeHtml(model.name)} most often on the same works.` : model.kind === "world" ? "Countries with the most works." : "Countries most often on the same works."}</p>${partnerList}</section>` +
    (extras.small ? smallScopeHtml(model, extras.small.works, extras.small.authors, extras.small.funders) : "") +
    aboutPanelHtml(model, ambassadorsHref);
}

const LOADING = `<p class="rg-state" role="status">Loading the region…</p>`;
const FAILED = `<p class="rg-state rg-state-error" role="alert">This view's data could not be loaded. Try again.</p><button class="atlas-btn atlas-btn--secondary" type="button" data-region-retry>Retry</button>`;

// Delegated handler for the Chart/Table toggles (one group per chart).
export function onToggle(event) {
  const button = event.target.closest?.("[data-view]");
  const group = button?.closest("[data-view-group]");
  if (!group) return;
  for (const b of group.querySelectorAll(":scope > .rg-toggle [data-view]")) b.setAttribute("aria-pressed", String(b === button));
  for (const panel of group.querySelectorAll(":scope > [data-panel]")) panel.hidden = panel.dataset.panel !== button.dataset.view;
}

// The inst_ids of the region's institution pages, or null when the region has no institutions.json.
async function regionInstitutionIds(slug) {
  try {
    const response = await fetch(regionFileUrl(slug, "institutions.json"), {cache: "no-cache"});
    if (!response.ok) return null;
    const payload = await response.json();
    return new Set(list(payload?.institutions).map((row) => String(row.inst_id ?? "")));
  } catch {
    return null;
  }
}

export async function mountRegion(root, slug, {loadInstitutionIds = true} = {}) {
  root.innerHTML = LOADING;
  root.onclick = (event) => {
    if (event.target.closest?.("[data-region-retry]")) mountRegion(root, slug, {loadInstitutionIds});
    else onToggle(event);
  };
  let model = null;
  try {
    const response = await fetch(regionFileUrl(slug, "region.json"), {cache: "no-cache"});
    if (!response.ok) throw new Error(`region.json returned HTTP ${response.status}`);
    model = normalizeRegion(await response.json());
    if (!model) throw new Error("region.json does not match region-v1");
  } catch (error) {
    console.error("region:", error);
    root.innerHTML = FAILED;
    return;
  }
  const ambassadorsHref = new URL("ambassadors", siteRoot()).href;
  const aggregate = model.kind === "world" || model.kind === "continent";
  const [knownIds, registry] = await Promise.all([
    loadInstitutionIds && !aggregate ? regionInstitutionIds(slug) : Promise.resolve(null),
    loadRegistry().catch(() => []),
  ]);
  const entry = registry.find((r) => r.slug === slug) || null;
  const extras = {
    counts: {authors: entry?.authors ?? null, institutions: entry?.institutions ?? null},
    continent: entry && entry.continent !== "Other" ? entry.continent : "",
  };
  // D2: under 50 works the Overview carries the works and authors itself. Both files are small then.
  if (!aggregate && model.worksTotal > 0 && model.worksTotal < SMALL_SCOPE_WORKS) {
    const [works, index, funding] = await Promise.all([fetchOptional(slug, "works_detail.json"), fetchOptional(slug, "index.json"), fetchOptional(slug, "funding_works.json")]);
    extras.small = {works: list(works?.works), authors: list(index?.authors), funders: smallScopeFunders(funding)};
    // Authors with one work have no profile file; list their names from the works so no author is missing.
    const known = new Set(extras.small.authors.map((x) => x.name));
    const counts = new Map();
    for (const w of extras.small.works) for (const n of list(w.authors)) if (!known.has(n)) counts.set(n, (counts.get(n) || 0) + 1);
    extras.small.authors = [...extras.small.authors, ...[...counts].map(([name, count]) => ({name, author_id: null, work_count: count}))];
    if (extras.small.authors.length) extras.counts.authors = extras.small.authors.length;
  }
  root.innerHTML = renderRegion(model, ambassadorsHref, knownIds, new Date(), extras, slug);
}

async function fetchOptional(slug, file) {
  try {
    const response = await fetch(regionFileUrl(slug, file), {cache: "no-cache"});
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}
