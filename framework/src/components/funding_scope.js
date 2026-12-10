import {globalDataUrl, regionDataUrl, escapeHtml} from "./atlas.js";
import {loadFederalCalls, renderFederalCalls} from "./federal_calls.js";

const CA_CAVEAT = "Awards as reported by each source (NIH RePORTER, NSF Awards, USAspending.gov, California Sea Grant, Ocean Protection Council). Amounts follow each source's own basis and are not comparable or additive across sources or fiscal years. Pass-through awards appear once, on their lowest-level record. Plastic relevance and topic tags are provisional rule-based labels. This is not a complete record of public funding.";
const US_CAVEAT = "National federal awards are a partial source-reported index, not a complete funding record. Coverage and geography vary by source. Amount bases are source-specific and must not be compared or added across sources or fiscal years. Relevance labels are provisional rules.";

export function nationalRowsForCountry(payload, country) {
  const rows = Array.isArray(payload?.rows) ? payload.rows : [];
  const sources = payload?.sources && typeof payload.sources === "object" ? payload.sources : {};
  const mapped = rows.filter((row) => row?.recipient_country === country && row?.plastic_related === true).map((row) => ({
    grant_key: row.id,
    source: row.source,
    title: row.title,
    pi_names: [],
    org: row.recipient,
    org_state: row.recipient_state,
    institution_type: row.institution_type || "unknown",
    start: row.start,
    end: row.end,
    fiscal_year: row.fiscal_year,
    amount: row.amount,
    currency: row.currency,
    amount_basis: row.amount_basis,
    funder: row.funder,
    funder_type: "federal",
    program: row.program,
    funder_chain: row.funder_chain || [],
    url: row.url,
    plastic_related: row.plastic_related,
    domain_tags: row.domain_tags || [],
    ca_led: null,
    sector: row.sector || "unknown",
    sector_detail: row.sector_detail || "",
    funder_agency: sources[row.source]?.name || row.source,
  }));
  const mappedSources = Object.fromEntries(Object.entries(sources).map(([key, info]) => {
    const award = mapped.find((row) => row.source === key);
    return [key, {...info, name: key === "nsf_awards" ? "NSF Awards" : info.name, funder_type: "federal", amount_basis: info.amount_basis || award?.amount_basis || "Each award's source-reported basis; see award record."}];
  }));
  return {
    schema_version: payload?.schema_version,
    generated_at: payload?.generated_at,
    caveat: payload?.caveat || US_CAVEAT,
    rows: mapped,
    sources: mappedSources,
    sector_labels: payload?.sector_labels && typeof payload.sector_labels === "object" ? payload.sector_labels : {unknown: "Unknown"},
    counts: {exported_rows: mapped.length},
  };
}

async function loadCaAwards() {
  const response = await fetch(regionDataUrl("grants.json"), {cache: "no-cache"});
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function loadUsAwards() {
  const response = await fetch(globalDataUrl("funding_awards.json"), {cache: "no-cache"});
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return nationalRowsForCountry(await response.json(), "US");
}

async function loadCaCalls() {
  const response = await fetch(regionDataUrl("open_calls.json"), {cache: "no-cache"});
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

const CA_CALLS = {
  load: loadCaCalls,
  render: (payload) => {
    const calls = Array.isArray(payload.calls) ? payload.calls : [];
    return calls.length ? `<ul class="open-calls-list" aria-label="Open plastic-related funding calls">${calls.map((call) => {
      const title = call.url ? `<a href="${escapeHtml(call.url)}" target="_blank" rel="noreferrer">${escapeHtml(call.title)}</a>` : escapeHtml(call.title);
      return `<li>${title}<br><small>${escapeHtml(call.agency)} · Deadline: ${escapeHtml(call.deadline)} · Status: ${escapeHtml(call.status)}</small></li>`;
    }).join("")}</ul>` : '<p class="empty">No open plastic-related calls right now</p>';
  },
  status: (payload) => {
    const count = Array.isArray(payload.calls) ? payload.calls.length : 0;
    return `${count} open ${count === 1 ? "call" : "calls"} in the latest snapshot`;
  },
  heading: "Open funding calls",
  error: '<p class="empty">Open calls could not be loaded right now.</p>',
  note: 'Source: California Grants Portal (public domain), refreshed daily; calls are opportunities, not awards. <a href="https://data.ca.gov/dataset/california-grants-portal" target="_blank" rel="noreferrer">Dataset</a>',
};

const US_CALLS = {
  load: () => loadFederalCalls(),
  render: renderFederalCalls,
  status: () => "",
  heading: "Open federal funding calls",
  error: '<p class="empty">Federal funding calls could not be loaded. Please try again later.</p>',
  note: "Federal calls across the United States.",
};

const CONFIGS = {
  california: {
    slug: "california", name: "California", title: "Funding", hasAwards: true,
    lead: "Public awards from federal, state and other funders, as each source reports them. Use the filters to narrow the list, click heatmap cells to narrow it further, or switch any chart to its table.",
    loadAwards: loadCaAwards, caveat: CA_CAVEAT,
    csvFilename: "ca_plastics_awards_filtered.csv",
    sourceLabel: (key) => ({nih_reporter: "NIH RePORTER", nsf_awards: "NSF Awards", usaspending: "USAspending.gov", ca_sea_grant: "California Sea Grant", opc_council: "Ocean Protection Council"}[key] || key),
    geography: {key: "ca", id: "grants-ca-led", label: "Led from California", kpi: "California-led", options: [["yes", "Yes"], ["no", "No"], ["unknown", "Unknown"]], matches: (row, value) => (row.ca_led === true ? "yes" : row.ca_led === false ? "no" : "unknown") === value, value: (row) => row.ca_led === true ? "Yes" : row.ca_led === false ? "No" : "Unknown"},
    calls: CA_CALLS, onwardLinks: [{href: "../funding", label: "Federal calls across the United States"}],
  },
  "united-states": {
    slug: "united-states", name: "United States", title: "Funding in United States", hasAwards: true,
    lead: "Federal awards from NIH RePORTER, NSF Awards and USAspending.gov to recipients in the United States, as each source reports them. Use the filters to narrow the list, click heatmap cells to narrow it further, or switch any chart to its table.",
    loadAwards: loadUsAwards, caveat: US_CAVEAT, hiddenFilters: ["grants-institution-type"],
    csvFilename: "united_states_plastics_awards_filtered.csv",
    sourceLabel: (key, info) => info.name || key,
    geography: {key: "state", id: "grants-recipient-state", label: "Recipient state", kpi: "Recipient state reported", note: "share of awards with a reported recipient state", options: [], matches: (row, value) => String(row.org_state || "").toUpperCase() === value, value: (row) => row.org_state || "Not reported"},
    calls: US_CALLS, onwardLinks: [{href: "../california/funding", label: "California awards and funding calls"}],
  },
};

export function fundingScopeConfig(slug) {
  return CONFIGS[slug] || {slug, name: slug || "this region", title: `Funding in ${slug || "this region"}`, hasAwards: false, loadAwards: null, caveat: "", geography: null, calls: null, onwardLinks: [], csvFilename: "", sourceLabel: () => ""};
}

const knownFilterValue = (value) => value !== null && value !== undefined && String(value).trim() !== "" && String(value).trim().toLowerCase() !== "unknown";

export function fundingFilterVisibility(rows, config) {
  const fields = {
    "grants-sector": (row) => row.sector,
    "grants-agency": (row) => row.funder_agency,
    "grants-funder-type": (row) => row.funder_type,
    "grants-funder": (row) => row.funder,
    "grants-program": (row) => row.program,
    "grants-institution-type": (row) => row.institution_type,
    "grants-tag": (row) => row.domain_tags || [],
  };
  if (config.geography?.key === "state") fields[config.geography.id] = (row) => row.org_state;
  const hidden = new Set();
  for (const [id, getValues] of Object.entries(fields)) {
    const values = new Set();
    for (const row of rows || []) {
      const candidates = getValues(row);
      for (const value of Array.isArray(candidates) ? candidates : [candidates]) {
        if (knownFilterValue(value)) values.add(String(value).trim());
      }
    }
    if (values.size < 2) hidden.add(id);
  }
  // A scope can hide a filter whose categories do not fit it (US: the institution types are California systems).
  for (const id of config.hiddenFilters || []) hidden.add(id);
  return hidden;
}

function geographyControl(config) {
  const geo = config.geography;
  const options = geo.options.length ? geo.options : [...new Set(config._rows.map((row) => String(row.org_state || "").toUpperCase()).filter(Boolean))].sort().map((state) => [state, state]);
  return `<div class="atlas-field grants-field"><label class="atlas-label" for="${geo.id}">${geo.label}</label><select id="${geo.id}" class="atlas-select"><option value="">Any</option>${options.map(([value, label]) => `<option value="${escapeHtml(value)}">${escapeHtml(label)}</option>`).join("")}</select></div>`;
}

// The shared full-page shell; all historic California element IDs and control defaults are retained.
export function renderFundingMarkup(slug) {
  const config = fundingScopeConfig(slug);
  if (!config.hasAwards) return `<header class="atlas-page-head"><p class="atlas-page-head__eyebrow">Funding</p><h1>${escapeHtml(config.title)}</h1><p class="atlas-page-head__lead">Funding sources and opportunities related to ${escapeHtml(config.name)}.</p></header><p class="data-note">Interactive award data is not available for this region yet.</p><section id="scope-module-content" aria-label="Funding sources"></section>`;
  const geoField = geographyControl({...config, _rows: []});
  const finalGeoField = slug === "united-states" ? `<div class="atlas-field grants-field"><label class="atlas-label" for="grants-recipient-state">Recipient state</label><select id="grants-recipient-state" class="atlas-select"></select></div>` : geoField;
  const caveat = escapeHtml(config.caveat);
  const callNote = config.calls.note.startsWith("Source:") ? config.calls.note : escapeHtml(config.calls.note);
  const callsHeading = config.calls.heading;
  const onward = config.onwardLinks.map((link) => `<p class="data-note"><a href="${escapeHtml(link.href)}">${escapeHtml(link.label)}</a></p>`).join("");
  return `<div id="funding-root">
<header class="atlas-page-head funding-page-head"><p class="atlas-page-head__eyebrow"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-coins"></use></svg>Data</p><h1>${escapeHtml(config.title)}</h1><p class="atlas-page-head__lead">${escapeHtml(config.lead)}</p></header>
<div id="grants-basis-caution" class="atlas-callout atlas-callout--caution"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-alert"></use></svg><p>${caveat}</p></div>
<div class="atlas-callout atlas-callout--info" role="note"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-info"></use></svg><p class="data-note volume-caption">Award counts show volume, not strength: more awards do not mean larger or better research programmes.</p></div>
<section class="atlas-filters" aria-labelledby="grants-filters-heading"><div class="atlas-filters__head"><h2 id="grants-filters-heading">Filters</h2><span id="grants-filter-count" class="atlas-filters__count" aria-live="polite">0 on</span><button id="grants-reset" class="atlas-btn atlas-btn--ghost" type="button">Clear all</button></div>
<form id="grants-filters" class="atlas-filters__body" aria-label="Filter awards"><div class="atlas-filters__grid grants-primary-filters">
<div class="atlas-field grants-field"><label class="atlas-label" for="grants-search">Search awards</label><div class="atlas-search"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-search"></use></svg><input id="grants-search" class="atlas-input" type="search" autocomplete="off" placeholder="Title, recipient, PI, program, funder"></div></div>
<div class="atlas-field grants-field"><label class="atlas-label" for="grants-agency">Funder agency</label><select id="grants-agency" class="atlas-select"></select></div><div class="atlas-field grants-field"><label class="atlas-label" for="grants-tag">Topic tag</label><select id="grants-tag" class="atlas-select"></select></div>
<div class="atlas-field grants-field"><label class="atlas-label" for="grants-year-from">Fiscal year from</label><input id="grants-year-from" class="atlas-input" type="number" inputmode="numeric" min="1900" max="2100" step="1"></div><div class="atlas-field grants-field"><label class="atlas-label" for="grants-year-to">Fiscal year to</label><input id="grants-year-to" class="atlas-input" type="number" inputmode="numeric" min="1900" max="2100" step="1"></div></div>
<details id="grants-more-filters" class="atlas-filters__more"><summary>More filters <span>(9)</span></summary><div class="atlas-filters__grid grants-more-grid">
<div class="atlas-field grants-field"><label class="atlas-label" for="grants-sector">Recipient sector</label><select id="grants-sector" class="atlas-select"></select></div><div class="atlas-field grants-field"><label class="atlas-label" for="grants-funder-type">Funder type</label><select id="grants-funder-type" class="atlas-select"><option value="">All funder types</option><option value="federal">Federal</option><option value="state">State</option><option value="other">Other</option></select></div>
<div class="atlas-field grants-field"><label class="atlas-label" for="grants-funder">Funder</label><select id="grants-funder" class="atlas-select"></select></div><div class="atlas-field grants-field"><label class="atlas-label" for="grants-program">Program</label><select id="grants-program" class="atlas-select"></select></div>
<div class="atlas-field grants-field"><label class="atlas-label" for="grants-amount-min">Amount at least (USD)</label><input id="grants-amount-min" class="atlas-input" type="number" inputmode="numeric" min="0" step="1000"></div><div class="atlas-field grants-field"><label class="atlas-label" for="grants-amount-max">Amount at most (USD)</label><input id="grants-amount-max" class="atlas-input" type="number" inputmode="numeric" min="0" step="1000"></div>
<div class="atlas-field grants-field"><label class="atlas-label" for="grants-institution-type">Recipient institution type</label><select id="grants-institution-type" class="atlas-select"></select></div>${finalGeoField}<div class="atlas-field grants-field grants-check"><input id="grants-plastic" class="atlas-check" type="checkbox" checked><label for="grants-plastic">Provisional plastic relevance only (true or unknown)</label></div></div></details></form><div id="grants-chips" class="atlas-active-filters" aria-label="Active filters" aria-live="polite"></div></section>
<div class="atlas-result-line"><p id="grants-status" role="status" aria-live="polite"></p><button id="grants-csv" class="atlas-btn atlas-btn--secondary" type="button"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-download"></use></svg> Download filtered CSV</button></div><div id="grants-viz" class="grants-viz"></div>
<section class="grants-list" aria-label="Award list"><div id="grants-table" class="grants-table-wrap" tabindex="0" role="region" aria-label="Awards table, scrollable"></div><nav class="grants-pager" aria-label="Award table pages"><button id="grants-prev" class="atlas-btn atlas-btn--secondary" type="button">Previous</button><span id="grants-page"></span><button id="grants-next" class="atlas-btn atlas-btn--secondary" type="button">Next</button><label for="grants-page-size">Rows per page (default 50) <select id="grants-page-size" class="atlas-select"><option value="25">25</option><option value="50" selected>50</option><option value="100">100</option></select></label></nav></section>
<section aria-labelledby="grants-basis-heading" class="grants-basis"><h2 id="grants-basis-heading">Amount basis by source</h2><div id="grants-basis" role="region" aria-label="Amount basis by source table, horizontally scrollable" tabindex="0"></div></section>
<section aria-labelledby="open-calls-heading" class="open-calls"><h2 id="open-calls-heading">${escapeHtml(callsHeading)}</h2><p class="data-note">${callNote}</p>${onward}<p id="open-calls-status" class="result-count" role="status" aria-live="polite"></p><div id="open-calls"></div></section></div>`;
}
