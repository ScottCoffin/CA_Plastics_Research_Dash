import {globalDataUrl} from "./atlas.js";

const SOURCE_INFO = Object.freeze({
  grants_gov: {label: "Grants.gov", url: "https://www.grants.gov/"},
  epa_page: {label: "EPA research funding", url: "https://www.epa.gov/research-grants/research-funding-opportunities"},
  serdp: {label: "SERDP-ESTCP", url: "https://serdp-estcp.mil/workwithus/"},
});

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function httpsUrl(value) {
  try {
    const url = new URL(String(value));
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

function displayDate(value, fallback) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(value ?? ""))) return fallback;
  return escapeHtml(value);
}

function displayAmount(call) {
  const amount = Number(call.award_ceiling);
  if (call.award_ceiling == null || !Number.isFinite(amount)) return "";
  const currency = /^[A-Z]{3}$/.test(call.currency || "") ? call.currency : "USD";
  return `<dt>Award ceiling</dt><dd>${escapeHtml(new Intl.NumberFormat("en-US", {style: "currency", currency, maximumFractionDigits: 0}).format(amount))}</dd>`;
}

function statusLabel(status) {
  return status === "posted" || status === "open" ? "Open" : "Forecast";
}

function sortedCalls(calls) {
  return [...calls].sort((a, b) => {
    const aDate = /^\d{4}-\d{2}-\d{2}$/.test(a?.close_date || "") ? a.close_date : null;
    const bDate = /^\d{4}-\d{2}-\d{2}$/.test(b?.close_date || "") ? b.close_date : null;
    return (aDate === null) - (bDate === null) || (aDate || "").localeCompare(bDate || "") || String(a?.title || "").localeCompare(String(b?.title || ""));
  });
}

export function renderFederalCalls(payload) {
  if (payload?.schema !== "funding-calls-v1" || !Array.isArray(payload.calls)) {
    throw new TypeError("The federal funding calls feed has an unexpected format.");
  }
  const updated = displayDate(String(payload.generated_at || "").slice(0, 10), "date not available");
  if (!payload.calls.length) {
    return `<p class="upd-status" role="status">No open or forecast federal funding calls are listed right now. The feed was updated ${updated}.</p>`;
  }
  const rows = sortedCalls(payload.calls).map((call) => {
    const safeUrl = httpsUrl(call?.url);
    const title = escapeHtml(call?.title || "Untitled funding call");
    const linkedTitle = safeUrl
      ? `<a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${title}</a>`
      : title;
    const source = SOURCE_INFO[call?.source] || {label: call?.source || "Federal source", url: null};
    const sourceLabel = source.url
      ? `<a href="${escapeHtml(source.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.label)}</a>`
      : escapeHtml(source.label);
    const amount = displayAmount(call);
    return `<article class="upd-work"><h2>${linkedTitle}</h2><dl><dt>Agency</dt><dd>${escapeHtml(call?.agency || "Not listed")}</dd><dt>Call number</dt><dd>${escapeHtml(call?.number || "Not listed")}</dd><dt>Status</dt><dd>${statusLabel(call?.status)}</dd><dt>Closes</dt><dd>${displayDate(call?.close_date, "No close date listed")}</dd>${amount}<dt>Source</dt><dd>${sourceLabel}</dd><dt>First seen</dt><dd>${displayDate(call?.first_seen, "Date not listed")}</dd></dl></article>`;
  }).join("");
  return `<p class="upd-status" role="status">${payload.calls.length} call${payload.calls.length === 1 ? "" : "s"} listed. Feed updated ${updated}.</p><div class="federal-calls-list">${rows}</div>`;
}

export async function loadFederalCalls({fetchImpl = fetch, url = globalDataUrl("funding_calls.json")} = {}) {
  const response = await fetchImpl(url, {cache: "no-cache"});
  if (!response.ok) throw new Error(`Federal funding calls could not be loaded (${response.status}).`);
  const payload = await response.json();
  if (payload?.schema !== "funding-calls-v1" || !Array.isArray(payload.calls)) {
    throw new TypeError("The federal funding calls feed has an unexpected format.");
  }
  return payload;
}

export async function mountFederalCalls(container, options) {
  try {
    const payload = await loadFederalCalls(options);
    container.innerHTML = renderFederalCalls(payload);
    return payload;
  } catch {
    container.textContent = "Federal funding calls could not be loaded. Please try again later.";
    container.className = "upd-status";
    container.setAttribute("role", "status");
    return null;
  }
}
