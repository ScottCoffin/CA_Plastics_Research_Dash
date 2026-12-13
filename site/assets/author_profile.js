const SOURCE_KINDS = new Set(["gx3", "california", "region", "fallback"]);
const numberOrNull = (value) => value === null || value === undefined || value === "" || !Number.isFinite(Number(value)) ? null : Number(value);
const yearOrNull = (value) => {
  const year = numberOrNull(value);
  return Number.isInteger(year) && year >= 1000 && year <= 9999 ? year : null;
};
const list = (value) => Array.isArray(value) ? value : [];
const text = (value) => String(value ?? "").trim();
const escapeHtml = (value) => text(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
const distinctWorks = (works) => {
  const seen = new Set();
  return list(works).filter((work, index) => {
    if (!work || typeof work !== "object") return false;
    const id = text(work.work_id || work.id) || `row:${index}`;
    if (seen.has(id)) return false;
    seen.add(id);
    return true;
  });
};
const safeHttps = (value) => {
  if (typeof value !== "string" || !/^https:\/\/[^\s<>"'\\]+$/i.test(value) || /^https:\/\/[^/?#]*@/i.test(value)) return "";
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.hostname && !url.username && !url.password ? url.href : "";
  } catch {
    return "";
  }
};
// Topic chips use the shared taxonomy labels (site/assets/topics.js, window.AtlasTopics) when that script is
// loaded, so "matrix:marine" reads "Marine" as on every other page; the plain fallback keeps Node tests pure.
const labelFor = (tag) => {
  const shared = globalThis.AtlasTopics?.label;
  if (typeof shared === "function") return text(shared(text(tag)));
  return text(tag).replace(/^(?:topic:|domain:|matrix:)/i, "").replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
};
const formatCount = (value) => Number(value).toLocaleString("en-US");
// Years are never digit-grouped ("2011", not "2,011").
const formatStat = (label, value) => (/publication$/i.test(label) ? String(value) : formatCount(value));
const countNoun = (n, singular, plural = `${singular}s`) => `${formatCount(n)} ${n === 1 ? singular : plural}`;

function topicRows(works) {
  const tags = new Map();
  for (const work of works) {
    const workTags = new Set([...list(work.domain_tags), ...list(work.facet_tags), ...list(work.tags)].map(text).filter(Boolean));
    for (const key of workTags) {
      const old = tags.get(key);
      tags.set(key, {key, label: labelFor(key), count: (old?.count || 0) + 1});
    }
  }
  return [...tags.values()].sort((a, b) => b.count - a.count || a.label.localeCompare(b.label) || a.key.localeCompare(b.key));
}

function normaliseInstitutions(author) {
  const rows = new Map();
  const add = (item) => {
    if (!item || (typeof item !== "object" && typeof item !== "string")) return;
    const name = text(typeof item === "string" ? item : item.name);
    const id = text(typeof item === "object" ? item.id : "");
    if (!name && !id) return;
    const key = id || name;
    const existing = rows.get(key) || {id, name: name || id, years: new Set()};
    if (name) existing.name = name;
    for (const rawYear of list(item.years)) {
      const year = yearOrNull(rawYear);
      if (year !== null) existing.years.add(year);
    }
    rows.set(key, existing);
  };
  [...list(author.affiliation_history), ...list(author.institution_history), ...list(author.primary_affiliations)].forEach(add);
  return [...rows.values()].map(({id, name, years}) => ({id, name, years: [...years].sort((a, b) => a - b)}))
    // Timeline order: most recent affiliation first, then earliest start, then name.
    .sort((a, b) => (b.years.at(-1) ?? -Infinity) - (a.years.at(-1) ?? -Infinity) || (a.years[0] ?? Infinity) - (b.years[0] ?? Infinity) || a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
}

function normaliseFunders(author, profile) {
  const values = [...list(author.funders), ...list(profile.funders)];
  const names = values.map((value) => text(typeof value === "object" ? value.name || value.funder : value)).filter(Boolean);
  return [...new Set(names)].sort((a, b) => a.localeCompare(b));
}

function normaliseDatasets(author, profile) {
  const values = [...list(author.datasets), ...list(profile.datasets), ...list(profile.datasets?.items)];
  const rows = [];
  for (const source of values) {
    if (!source || typeof source !== "object") continue;
    const doi = text(source.doi);
    const doiMatch = doi.toLowerCase().match(/^(.*?)(?:\.v(\d+))?$/i);
    const title = text(source.title);
    const dataset = {
      title: title || "Untitled dataset",
      doi,
      url: safeHttps(source.url || (doi && /^10\.\d{4,9}\/\S+$/i.test(doi) ? `https://doi.org/${doi}` : "")),
      publisher: text(source.publisher),
      year: yearOrNull(source.year),
    };
    rows.push({
      dataset,
      doiFamily: doiMatch?.[1] ? doiMatch[1].toLowerCase() : "",
      doiVersion: doiMatch?.[2] ? Number(doiMatch[2]) : null,
      titleYear: title && title.toLowerCase().replace(/\s+/g, " ") !== "untitled dataset" && dataset.year !== null
        ? `${title.toLowerCase().replace(/\s+/g, " ")}\n${dataset.year}`
        : "",
    });
  }
  const preferredVersion = (candidate, existing) => {
    if (candidate.doiVersion === null) return true;
    if (existing.doiVersion === null) return false;
    return candidate.doiVersion > existing.doiVersion;
  };
  const hasDoiAndHttps = (row) => Boolean(row.dataset.doi && row.dataset.url);
  const unique = [];
  for (const row of rows) {
    const matches = [];
    for (let index = 0; index < unique.length; index += 1) {
      const existing = unique[index];
      if ((row.doiFamily && row.doiFamily === existing.doiFamily)
        || (row.titleYear && row.titleYear === existing.titleYear)) matches.push(index);
    }
    if (!matches.length) {
      unique.push(row);
      continue;
    }
    const first = matches[0];
    const existing = unique[first];
    const sameDoiFamily = row.doiFamily && matches.some((index) => unique[index].doiFamily === row.doiFamily);
    const familyExisting = sameDoiFamily ? unique[matches.find((index) => unique[index].doiFamily === row.doiFamily)] : existing;
    const selected = sameDoiFamily
      ? (preferredVersion(row, familyExisting) ? row : familyExisting)
      : (hasDoiAndHttps(row) && !hasDoiAndHttps(existing) ? row : existing);
    unique[first] = selected;
    for (let index = matches.length - 1; index > 0; index -= 1) unique.splice(matches[index], 1);
  }
  return unique.map(({dataset}) => dataset);
}

function normaliseCitations(author) {
  return list(author.citations_by_year).map((row) => ({
    year: yearOrNull(row?.year),
    all: numberOrNull(row?.all ?? row?.cited_by_count ?? row?.citations),
    plastic: numberOrNull(row?.plastic),
  })).filter((row) => row.year !== null && row.all !== null && row.all >= 0)
    .map((row) => ({...row, all: Math.floor(row.all), plastic: row.plastic === null ? null : Math.max(0, Math.floor(row.plastic))}))
    .sort((a, b) => a.year - b.year);
}

function normaliseCoauthors(works, ownId) {
  const byId = new Map();
  for (const work of works) {
    const authors = list(work.authors);
    const ids = list(work.author_ids);
    const names = list(work.author_names);
    const contributor = (value, fallbackId = "", fallbackName = "") => {
      if (value && typeof value === "object") return {
        id: value.author_id || value.id || value.author?.id || fallbackId,
        name: value.name || value.display_name || value.author?.display_name || value.author?.name || fallbackName,
      };
      return {id: fallbackId || value, name: fallbackName};
    };
    const authorsAsContributors = authors.map((author, index) => contributor(author, ids[index], names[index]));
    const contributors = [
      ...list(work.authorships).map((entry) => ({id: entry?.author_id || entry?.author?.id, name: entry?.name || entry?.author?.display_name || entry?.author?.name})),
      ...list(work.bylines).map((entry) => ({id: entry?.author_id || entry?.id, name: entry?.name || entry?.display_name})),
      ...authorsAsContributors,
      ...ids.map((id, index) => contributor(id, "", (typeof authors[index] === "string" ? authors[index] : "") || names[index])),
    ];
    const seen = new Set();
    for (const entry of contributors) {
      const id = text(entry.id).replace(/^https?:\/\/openalex\.org\//, "");
      const name = typeof entry.name === "string" ? text(entry.name) : "";
      if (!id || id === ownId) continue;
      if (seen.has(id)) {
        const existing = byId.get(id);
        if (existing && !existing.name && name) existing.name = name;
        continue;
      }
      seen.add(id);
      const old = byId.get(id) || {id, name, works: 0};
      if (!old.name && name) old.name = name;
      old.works += 1;
      byId.set(id, old);
    }
  }
  return [...byId.values()].map((item) => ({...item, name: item.name || item.id}))
    .sort((a, b) => b.works - a.works || a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
}

export function normaliseProfile(source, raw) {
  const descriptor = source && typeof source === "object" ? source : {};
  const kind = SOURCE_KINDS.has(descriptor.kind) ? descriptor.kind : "fallback";
  const primary = raw && typeof raw === "object" ? raw : {};
  const supplemental = descriptor.supplement && typeof descriptor.supplement === "object" ? descriptor.supplement : {};
  const author = {...(primary.author || {}), ...(supplemental.author || {})};
  const profile = {...(primary.profile || author.profile || {}), ...(supplemental.profile || supplemental.author?.profile || {})};
  const workRows = distinctWorks([...(list(primary.works)), ...(list(supplemental.works))]);
  const id = text(author.author_id || author.id).replace(/^https?:\/\/openalex\.org\//, "");
  const firstYear = yearOrNull(author.first_pub_year ?? author.first_year) ?? workRows.map((work) => yearOrNull(work.year)).filter((year) => year !== null).sort((a, b) => a - b)[0] ?? null;
  const lastYear = yearOrNull(author.last_pub_year ?? author.last_year) ?? workRows.map((work) => yearOrNull(work.year)).filter((year) => year !== null).sort((a, b) => b - a)[0] ?? null;
  const topics = topicRows(workRows);
  const openAlexUrl = /^A\d+$/.test(id) ? `https://openalex.org/${encodeURIComponent(id)}` : "";
  const orcid = safeHttps(author.orcid);
  const citationsByYear = normaliseCitations(author);
  return {
    id,
    name: text(author.name || author.display_name) || "Unnamed author",
    scope: text(descriptor.scope),
    scopeName: text(descriptor.scopeName),
    provenance: kind === "california" ? "California research corpus" : kind === "region" ? `${text(descriptor.scopeName) || "regional"} research corpus` : kind === "gx3" ? "global plastics corpus" : "published corpus",
    sourceKind: kind,
    // UX-29: California author files say when an author's latest affiliation is outside California.
    nowOutsideCa: kind === "california" && author.current_in_ca === false,
    lastCaYear: Number.isInteger(author.last_ca_year) ? author.last_ca_year : null,
    profileUrl: openAlexUrl,
    orcidUrl: orcid,
    stats: {
      corpusWorks: numberOrNull(author.work_count ?? author.works_count) ?? workRows.length,
      careerCitations: numberOrNull(author.cited_by_count ?? author.citations),
      hIndex: numberOrNull(author.h_index),
      firstYear,
      lastYear,
    },
    topics,
    institutions: normaliseInstitutions(author),
    funders: normaliseFunders(author, profile),
    datasets: normaliseDatasets(author, profile),
    works: workRows,
    citationsByYear,
    coauthors: normaliseCoauthors(workRows, id),
    photo: profile.photo || author.photo || null,
    bio: text(profile.biography || profile.bio),
    links: list(profile.links).map((link) => ({label: text(link?.label), url: safeHttps(link?.url)})).filter((link) => link.url),
  };
}

const section = (title, body, className) => `<section class="author-profile__section ${className}" aria-labelledby="${className}-title"><h2 id="${className}-title">${title}</h2>${body}</section>`;

export function renderHeader(model) {
  const name = escapeHtml(model?.name || "Unnamed author");
  const corpus = model?.stats?.corpusWorks;
  const corpusLine = corpus === null || corpus === undefined ? "Work count unavailable" : `${countNoun(corpus, "work")} in the ${escapeHtml(model.provenance || "published corpus")}`;
  const links = [];
  if (safeHttps(model?.profileUrl)) links.push(`<a href="${escapeHtml(safeHttps(model.profileUrl))}" rel="noreferrer">OpenAlex profile</a>`);
  if (safeHttps(model?.orcidUrl)) links.push(`<a href="${escapeHtml(safeHttps(model.orcidUrl))}" rel="noreferrer">ORCID profile</a>`);
  const photo = normalisePhoto(model?.photo);
  const figure = photo ? `<figure class="author-profile__photo"><img src="${escapeHtml(photo.url)}" alt="" width="120" height="120" loading="lazy" decoding="async"><figcaption>${photo.credit ? `Photo: ${escapeHtml(photo.credit)}` : "Photo"}${photo.license ? `, ${photo.licenseUrl ? `<a href="${escapeHtml(photo.licenseUrl)}" rel="noreferrer">${escapeHtml(photo.license)}</a>` : escapeHtml(photo.license)}` : ""}${photo.sourceUrl ? ` (<a href="${escapeHtml(photo.sourceUrl)}" rel="noreferrer">source</a>)` : ""}</figcaption></figure>` : "";
  const now = model?.nowOutsideCa ? `<p class="author-profile__now"><span class="author-profile__now-badge">Now outside California</span>${model.lastCaYear ? ` <span class="author-profile__now-year">· last California affiliation ${escapeHtml(model.lastCaYear)}</span>` : ""}</p>` : "";
  const bio = model?.bio ? `<p class="author-profile__bio">${escapeHtml(model.bio)}</p>` : "";
  const researcherLinks = list(model?.links).filter((link) => safeHttps(link?.url)).slice(0, 8);
  const linkList = researcherLinks.length ? `<ul class="author-profile__web" aria-label="Researcher links">${researcherLinks.map((link) => `<li><a href="${escapeHtml(safeHttps(link.url))}" rel="noreferrer">${escapeHtml(link.label || new URL(link.url).hostname)}</a></li>`).join("")}</ul>` : "";
  return `<header class="author-profile__header${figure ? " author-profile__header--photo" : ""}">${figure}<div class="author-profile__intro"><h1>${name}</h1><p class="author-profile__lede">${corpusLine}</p>${now}${links.length ? `<p class="author-profile__links">${links.join(' <span aria-hidden="true">·</span> ')}</p>` : ""}${bio}${linkList}</div></header>`;
}

// Photo shapes differ by source (GX-3: url/licence/source; California: thumb_url/license/source_url). HTTPS only.
function normalisePhoto(photo) {
  if (!photo || typeof photo !== "object") return null;
  const url = safeHttps(photo.thumb_url || photo.url);
  if (!url) return null;
  return {url, credit: text(photo.credit), license: text(photo.license || photo.licence),
    licenseUrl: safeHttps(photo.license_url || photo.licence_url), sourceUrl: safeHttps(photo.source_url || photo.source)};
}

export function renderStats(model) {
  const stats = model?.stats || {};
  const items = [
    ["Corpus works", stats.corpusWorks],
    ["Career citations", stats.careerCitations],
    ["h-index", stats.hIndex],
    ["First publication", stats.firstYear],
    ["Most recent publication", stats.lastYear],
  ].filter(([, value]) => value !== null && value !== undefined);
  return section("Career statistics", items.length ? `<dl class="author-profile__stats">${items.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(formatStat(label, value))}</dd></div>`).join("")}</dl>` : '<p class="author-profile__empty">Career statistics are not available in this snapshot.</p>', "author-profile__stats-section");
}

export function renderTopics(model) {
  const topics = list(model?.topics);
  const total = model?.stats?.corpusWorks ?? list(model?.works).length;
  const body = topics.length ? `<ul class="author-profile__topics">${topics.map((topic) => {
    const count = Math.max(0, Number(topic.count) || 0);
    const scale = Math.max(0.12, total ? count / total : 0);
    return `<li><button type="button" class="author-profile__topic" data-topic="${escapeHtml(topic.key)}" aria-pressed="false" style="--topic-share:${scale}"><span class="author-profile__topic-name">${escapeHtml(topic.label)}</span><span class="author-profile__topic-count">${formatCount(count)} / ${formatCount(total)} works</span></button></li>`;
  }).join("")}</ul>` : '<p class="author-profile__empty">No topics are recorded in this snapshot.</p>';
  return section("Research topics", body, "author-profile__topics-section");
}

function compactYears(years) {
  const values = [...new Set(list(years).map(yearOrNull).filter((year) => year !== null))].sort((a, b) => a - b);
  const ranges = [];
  for (let i = 0; i < values.length;) {
    let end = i;
    while (end + 1 < values.length && values[end + 1] === values[end] + 1) end += 1;
    ranges.push(end > i ? `${values[i]}–${values[end]}` : String(values[i]));
    i = end + 1;
  }
  return ranges.join(", ");
}

export function renderInstitutionTimeline(model) {
  const institutions = list(model?.institutions);
  const body = institutions.length ? `<ul class="author-profile__institutions">${institutions.map((item) => {
    const years = compactYears(item.years);
    return `<li><span class="author-profile__institution-name">${escapeHtml(item.name)}</span><span class="author-profile__institution-years">${years ? escapeHtml(years) : "Years not recorded"}</span></li>`;
  }).join("")}</ul><p class="author-profile__note">Years observed on publications; they do not imply continuous employment.</p>` : '<p class="author-profile__empty">No institution history is recorded in this snapshot.</p>';
  return section("Institution timeline", body, "author-profile__institutions-section");
}

export function renderFunders(model) {
  const funders = list(model?.funders);
  if (!funders.length) return "";
  const listHtml = (values) => `<ul class="author-profile__funders">${values.map((name) => `<li>${escapeHtml(name)}</li>`).join("")}</ul>`;
  const preview = funders.slice(0, 3).map(escapeHtml).join(", ");
  const body = `<details class="author-profile__disclosure"><summary>${formatCount(funders.length)} ${funders.length === 1 ? "funder" : "funders"} acknowledged in indexed works: ${preview}</summary>${listHtml(funders)}</details>`;
  return section("Acknowledged funders", body, "author-profile__funders-section");
}

export function renderDatasets(model) {
  const datasets = list(model?.datasets);
  const body = datasets.length ? `<details class="author-profile__disclosure"><summary>Datasets (${formatCount(datasets.length)})</summary><ul class="author-profile__datasets">${datasets.map((item) => {
    const url = safeHttps(item.url);
    const title = escapeHtml(item.title || "Untitled dataset");
    const facts = [item.publisher, item.year].filter((value) => value !== null && value !== undefined && text(value)).map(escapeHtml);
    return `<li><h3>${url ? `<a href="${escapeHtml(url)}" rel="noreferrer">${title}</a>` : title}</h3>${facts.length ? `<p>${facts.join(" · ")}</p>` : ""}</li>`;
  }).join("")}</ul></details>` : '<p class="author-profile__empty">No datasets are recorded in this snapshot.</p>';
  return section("Datasets", body, "author-profile__datasets-section");
}

export function renderCitationSeries(model) {
  const series = list(model?.citationsByYear).filter((row) => yearOrNull(row?.year) !== null && numberOrNull(row?.all) !== null)
    .map((row) => ({year: yearOrNull(row.year), all: Math.max(0, Number(row.all))})).sort((a, b) => a.year - b.year);
  if (!series.length) return section("Citations by year", '<p class="author-profile__empty">Yearly citation history is unavailable in this snapshot.</p>', "author-profile__citations-section");
  const width = 640;
  const height = 248;
  const left = 48;
  const right = 12;
  const top = 16;
  const bottom = 38;
  const plotHeight = height - top - bottom;
  const plotWidth = width - left - right;
  const peak = Math.max(1, ...series.map((row) => row.all));
  const band = plotWidth / series.length;
  const bars = series.map((row, index) => {
    const barHeight = plotHeight * row.all / peak;
    const barWidth = Math.max(2, band * 0.72);
    const x = left + index * band + (band - barWidth) / 2;
    const y = top + plotHeight - barHeight;
    return `<rect class="author-profile__citation-bar" x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${barWidth.toFixed(2)}" height="${barHeight.toFixed(2)}"><title>${row.year}: ${formatCount(row.all)} ${row.all === 1 ? "citation" : "citations"}</title></rect>${index % Math.max(1, Math.ceil(series.length / 12)) === 0 ? `<text x="${(x + barWidth / 2).toFixed(2)}" y="${height - 12}" text-anchor="middle">${row.year}</text>` : ""}`;
  }).join("");
  const summary = series.map((row) => `${row.year}: ${formatCount(row.all)}`).join("; ");
  const svg = `<svg class="author-profile__citation-chart" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="citation-chart-title citation-chart-desc"><title id="citation-chart-title">Citations received by year</title><desc id="citation-chart-desc">${escapeHtml(summary)}</desc><line class="author-profile__chart-grid" x1="${left}" x2="${width - right}" y1="${top + plotHeight / 2}" y2="${top + plotHeight / 2}"/><line class="author-profile__chart-axis" x1="${left}" x2="${width - right}" y1="${top + plotHeight}" y2="${top + plotHeight}"/>${bars}</svg>`;
  return section("Citations by year", `<div class="author-profile__chart-wrap">${svg}</div><p class="author-profile__note">Annual citations recorded by OpenAlex. ${escapeHtml(summary)}</p>`, "author-profile__citations-section");
}

function defaultAuthorHref(id, scope = "") {
  const base = new URL(globalThis.document?.baseURI || globalThis.location?.href || "https://plastiverse.live/");
  const prefix = "/CA_Plastics_Research_Dash/";
  const root = new URL(base.pathname.startsWith(prefix) ? prefix : "/", base);
  const url = new URL(`author#author=${encodeURIComponent(id)}`, root);
  if (scope) url.hash += `&scope=${encodeURIComponent(scope)}`;
  return url.href;
}

export function renderCoauthors(model, {authorHref} = {}) {
  const coauthors = list(model?.coauthors);
  const scope = text(model?.scope);
  const body = coauthors.length ? `<details class="author-profile__disclosure"><summary>Co-authors (${formatCount(coauthors.length)})</summary><ol class="author-profile__coauthors">${coauthors.map((item) => {
    const id = text(item.id);
    const href = /^A\d+$/.test(id) ? (authorHref || defaultAuthorHref)(id, scope) : "";
    const name = escapeHtml(item.name || id);
    return `<li><span>${href ? `<a href="${escapeHtml(href)}">${name}</a>` : name}</span><span>${countNoun(item.works, "shared work", "shared works")}</span></li>`;
  }).join("")}</ol></details>` : '<p class="author-profile__empty">No co-authors are recorded in this snapshot.</p>';
  return section("Co-authors", body, "author-profile__coauthors-section");
}

export async function mountAuthorProfile(root, {id, scope = "", load, mountWorks, onMounted, authorHref} = {}) {
  if (!root || typeof load !== "function") throw new TypeError("A root element and load function are required");
  root.innerHTML = '<p class="author-profile__state" role="status">Loading author profile…</p>';
  try {
    const result = await load(id, scope);
    if (!result || result.status === "not-found" || result.status === "suppressed") {
      const heading = globalThis.document?.getElementById("author-static-content") ? "h2" : "h1";
      root.innerHTML = `<div class="author-profile__state"><${heading}>Author not found</${heading}><p>This author is not in the published profile set.</p></div>`;
      return null;
    }
    if (result.status === "error") throw result.error || new Error("Author profile unavailable");
    const source = result.source || {kind: result.kind || "fallback", scope: result.scope || scope, supplement: result.supplement};
    const raw = result.raw || result.record || result;
    const model = normaliseProfile(source, raw);
    root.innerHTML = `<div class="author-profile">${renderHeader(model)}${renderStats(model)}${renderTopics(model)}${renderInstitutionTimeline(model)}${renderFunders(model)}${renderDatasets(model)}${renderCitationSeries(model)}${renderCoauthors(model, {authorHref})}<section class="author-profile__section author-profile__works-section" aria-labelledby="author-profile-works-title"><h2 id="author-profile-works-title">Works</h2><div class="author-profile__works"></div></section></div>`;
    const worksRoot = root.querySelector(".author-profile__works");
    const worksController = typeof mountWorks === "function" ? await mountWorks(worksRoot, model.works, model) : null;
    root.querySelectorAll("[data-topic]").forEach((button) => button.addEventListener("click", () => {
      const pressed = button.getAttribute("aria-pressed") !== "true";
      root.querySelectorAll("[data-topic]").forEach((chip) => chip.setAttribute("aria-pressed", "false"));
      button.setAttribute("aria-pressed", String(pressed));
      worksController?.setTopic?.(pressed ? button.dataset.topic : "");
    }));
    const staticFallback = globalThis.document?.getElementById("author-static-content");
    if (staticFallback) staticFallback.hidden = true;
    onMounted?.(model);
    return model;
  } catch {
    const hasStatic = Boolean(globalThis.document?.getElementById("author-static-content"));
    const heading = hasStatic ? "h2" : "h1";
    const detail = hasStatic ? "The static profile remains available below." : "Check your connection and try again.";
    root.innerHTML = `<div class="author-profile__state" role="alert"><${heading}>Author profile unavailable</${heading}><p>This profile could not be loaded. ${detail}</p><button type="button" data-author-retry>Retry loading</button></div>`;
    root.querySelector("[data-author-retry]")?.addEventListener("click", () => {
      void mountAuthorProfile(root, {id, scope, load, mountWorks, onMounted, authorHref});
    });
    return null;
  }
}
