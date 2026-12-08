// Browser-side OpenAlex lookups used by the research-update preference pickers.
import {parseOpenAlexId} from "./updates_model.js";

const API = "https://api.openalex.org";
const PREFIX = {authors: "A", institutions: "I", sources: "S"};
const LIMIT = 8;
const TIMEOUT_MS = 6000;

function requestOptions(fetcher, signal) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  const abort = () => controller.abort();
  if (signal) {
    if (signal.aborted) abort();
    else signal.addEventListener("abort", abort, {once: true});
  }
  return {
    // Native fetch throws "Illegal invocation" when called as a method of another object, so call it unbound.
    fetcher: (...args) => fetcher.call(globalThis, ...args),
    signal: controller.signal,
    done() {
      clearTimeout(timer);
      if (signal) signal.removeEventListener("abort", abort);
    },
  };
}

async function getJson(url, {fetch: fetcher = globalThis.fetch, signal} = {}) {
  const request = requestOptions(fetcher, signal);
  try {
    const response = await request.fetcher(url, {signal: request.signal, headers: {Accept: "application/json"}});
    if (!response.ok) throw new Error(`OpenAlex returned HTTP ${response.status}`);
    return await response.json();
  } finally {
    request.done();
  }
}

export async function searchEntities(kind, query, {fetch: fetcher = globalThis.fetch, signal} = {}) {
  const prefix = PREFIX[kind];
  const text = String(query ?? "").trim();
  if (!prefix || text.length < 2) return [];
  const params = new URLSearchParams({q: text});
  try {
    const data = await getJson(`${API}/autocomplete/${kind}?${params}`, {fetch: fetcher, signal});
    return (Array.isArray(data?.results) ? data.results : []).slice(0, LIMIT).flatMap((item) => {
      const id = parseOpenAlexId(item?.id, prefix);
      if (!id || !item?.display_name) return [];
      return [{id, name: String(item.display_name), hint: String(item.hint || ""), works: Number(item.works_count) || 0}];
    });
  } catch {
    return [];
  }
}

export async function sourceCitedness(id, {fetch: fetcher = globalThis.fetch, signal} = {}) {
  const sourceId = parseOpenAlexId(id, "S");
  if (!sourceId) return null;
  try {
    const params = new URLSearchParams({select: "id,display_name,host_organization_name,summary_stats"});
    const data = await getJson(`${API}/sources/${sourceId}?${params}`, {fetch: fetcher, signal});
    const rawValue = data?.summary_stats?.["2yr_mean_citedness"];
    if (rawValue == null) return null;
    const value = Number(rawValue);
    return Number.isFinite(value) ? value : null;
  } catch {
    return null;
  }
}

export async function resolveNames(kind, ids, {fetch: fetcher = globalThis.fetch, signal} = {}) {
  const prefix = PREFIX[kind];
  if (!prefix) return new Map();
  const normalized = [...new Set((ids || []).map((id) => parseOpenAlexId(id, prefix)).filter(Boolean))];
  if (!normalized.length) return new Map();
  const params = new URLSearchParams({
    filter: `ids.openalex:${normalized.join("|")}`,
    select: "id,display_name",
    "per-page": "50",
  });
  try {
    const data = await getJson(`${API}/${kind}?${params}`, {fetch: fetcher, signal});
    return new Map((Array.isArray(data?.results) ? data.results : []).flatMap((item) => {
      const id = parseOpenAlexId(item?.id, prefix);
      return id && item?.display_name ? [[id, String(item.display_name)]] : [];
    }));
  } catch {
    return new Map();
  }
}
