// GX-4: load the public GX-3 record, optional scoped detail, and render the shared profile.
import {authorProfileHref, regionFileUrl, REGION_NAMES, REGION_SLUGS, siteRoot} from "./atlas.js";
import {loadAuthorPhotos} from "./author_photos.js";
import {mountWorksTable} from "./ev_table.js";
import {profileRowsFromWorks} from "./ev_table_model.js";
import {mountAuthorProfile} from "./shared/author_profile.js";
import "./shared/topics.js";

export const GX3_BASE_URL = "https://data.plastiverse.live/gx3/";
const SHARD_SCHEMA = "gx3-author-shard-v1";
const shardCache = new Map();

export async function authorShardPath(authorId, cryptoApi = globalThis.crypto) {
  const id = String(authorId ?? "").trim();
  if (!/^A\d+$/.test(id)) throw new TypeError("Invalid OpenAlex author ID");
  if (!cryptoApi?.subtle) throw new Error("SHA-256 is unavailable in this browser");
  const digest = await cryptoApi.subtle.digest("SHA-256", new TextEncoder().encode(id));
  const prefix = [...new Uint8Array(digest)].map((value) => value.toString(16).padStart(2, "0")).join("").slice(0, 3);
  const shard = (Number.parseInt(prefix, 16) % 4096).toString(16).padStart(3, "0");
  return `authors/${shard.slice(0, 2)}/${shard}.json`;
}

export function resolveGlobalAuthorBase(search = "", pageUrl = globalThis.location?.href || "https://plastiverse.live/author") {
  const params = new URLSearchParams(String(search).replace(/^\?/, ""));
  const override = params.get("gx3");
  if (!override) return GX3_BASE_URL;
  if (override.startsWith("//")) throw new TypeError("GX-3 override must use the official data host or a same-origin relative path");
  let base;
  try {
    const page = new URL(pageUrl);
    if (/^[a-z][a-z\d+.-]*:/i.test(override) || override.startsWith("//")) {
      base = new URL(override);
      if (base.origin !== "https://data.plastiverse.live" || !base.pathname.startsWith("/gx3/")) throw new TypeError("GX-3 override must use the official data host");
    } else {
      base = new URL(override, page);
      if (base.origin !== page.origin) throw new TypeError("GX-3 relative override must stay on this site");
    }
    if (!base.pathname.endsWith("/")) base.pathname += "/";
    return base.href;
  } catch (error) {
    if (error instanceof TypeError && error.message.startsWith("GX-3")) throw error;
    throw new TypeError("Invalid GX-3 base override");
  }
}

export async function fetchAuthorShard(authorId, {baseUrl = GX3_BASE_URL, fetchImpl = globalThis.fetch, cryptoApi = globalThis.crypto} = {}) {
  const path = await authorShardPath(authorId, cryptoApi);
  const url = new URL(path, baseUrl).href;
  const key = `${new URL(baseUrl).href}\n${path}`;
  if (shardCache.has(key)) return shardCache.get(key);
  const request = Promise.resolve().then(async () => {
    const response = await fetchImpl(url);
    if (response.status === 404) return null;
    if (!response.ok) throw new Error(`Author data request failed (${response.status})`);
    const payload = await response.json();
    if (payload?.schema !== SHARD_SCHEMA || !payload.authors || typeof payload.authors !== "object") throw new Error("Author data has an unsupported format");
    return payload.authors;
  });
  shardCache.set(key, request);
  try {
    return await request;
  } catch (error) {
    if (shardCache.get(key) === request) shardCache.delete(key);
    throw error;
  }
}

export async function loadGlobalAuthor(authorId, options = {}) {
  try {
    const authors = await fetchAuthorShard(authorId, options);
    const record = authors?.[String(authorId)];
    if (!record?.author || !Array.isArray(record.works)) return {status: "not-found"};
    return {status: "found", record};
  } catch (error) {
    return {status: "error", error};
  }
}

const recognisedHashKeys = new Set(["q", "from", "to", "topic", "sort"]);

export function parseAuthorRoute(hash = "", search = "") {
  const hashParams = new URLSearchParams(String(hash).replace(/^#/, ""));
  const query = new URLSearchParams(String(search).replace(/^\?/, ""));
  const id = String(hashParams.get("author") || query.get("author") || query.get("id") || "").trim();
  const rawScope = hashParams.get("scope") || query.get("scope") || "";
  return {id: /^A\d+$/.test(id) ? id : "", scope: REGION_SLUGS.includes(rawScope) ? rawScope : "",
    filters: Object.fromEntries([...hashParams].filter(([key]) => recognisedHashKeys.has(key)))};
}

async function getJson(url, fetchImpl = globalThis.fetch) {
  const response = await fetchImpl(url, {cache: "no-cache"});
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Author data request failed (${response.status})`);
  return response.json();
}

// Scoped (region) author fields win, except empty ones: a region file's `citations_by_year: []` or
// `h_index: null` must not hide the GX-3 values (live 2026-12-10: US profiles lost their histogram).
export function mergeAuthor(base = {}, over = {}) {
  const out = {...base};
  for (const [key, value] of Object.entries(over || {})) {
    const empty = value === null || value === undefined || value === "" || (Array.isArray(value) && value.length === 0);
    if (!empty || !(key in out)) out[key] = value;
  }
  return out;
}

export async function loadAuthorProfile(id, scope = "", options = {}) {
  const global = await loadGlobalAuthor(id, options);
  // A scoped page still renders from its own region file when the global shard is unreachable.
  if (global.status === "error" && !(scope && REGION_SLUGS.includes(scope))) return global;
  if (global.status === "error") global.record = null;
  let scoped = null;
  let supplement = null;
  if (scope && REGION_SLUGS.includes(scope)) {
    try {
      scoped = await getJson(regionFileUrl(scope, `authors/${encodeURIComponent(id)}.json`), options.fetchImpl);
      if (scope === "california") supplement = await getJson(regionFileUrl(scope, "expert_badges.json"), options.fetchImpl);
    } catch (error) { return {status: "error", error}; }
  }
  if (!global.record && !scoped) return global.status === "error" ? global : {status: "not-found"};
  const primary = scoped || global.record;
  const merged = global.record && scoped ? {
    author: mergeAuthor(global.record.author, scoped.author),
    works: [...(scoped.works || []), ...(global.record.works || [])]
  } : primary;
  return {status: "found", source: {kind: scoped ? scope === "california" ? "california" : "region" : "gx3", scope, scopeName: REGION_NAMES[scope] || "",
    supplement: supplement ? {author: {ca_supplement: supplement}} : undefined}, raw: merged};
}

export function mountGlobalAuthor(root = document.querySelector("#global-author")) {
  const route = parseAuthorRoute(location.hash, location.search);
  const state = root.querySelector("#global-author-state");
  const explore = new URL("explore", siteRoot()).href;
  if (!route.id) { state.innerHTML = `<p class="author-profile__state">Choose an author from <a href="${explore}">Explore</a>.</p>`; return; }
  const back = route.scope ? new URL(`${encodeURIComponent(route.scope)}/authors#author=${encodeURIComponent(route.id)}`, siteRoot()).href : explore;
  const backLabel = route.scope ? `${REGION_NAMES[route.scope] || route.scope} authors` : "Explore";
  const escapeText = (value) => String(value).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  root.insertAdjacentHTML("afterbegin", `<p class="author-profile__back"><a href="${escapeText(back)}">← Back to ${escapeText(backLabel)}</a></p>`);
  // Open-licence photos (author_photos.json) fill an empty photo slot only; a failure means no photo.
  const load = async (id, scope) => {
    const [result, photos] = await Promise.all([loadAuthorProfile(id, scope, {baseUrl: resolveGlobalAuthorBase(location.search)}), loadAuthorPhotos()]);
    const entry = photos?.[id];
    const author = result?.raw?.author;
    if (author && entry?.thumb_url && !author.photo && !author.profile?.photo) {
      author.photo = {thumb_url: entry.thumb_url, source_url: entry.source_url, credit: entry.credit, license: entry.license, license_url: entry.license_url};
    }
    return result;
  };
  const mountWorks = (container, works, model) => mountWorksTable(container, {
    hint: "Filter and sort this author's published works.", profileMode: true, initialRows: profileRowsFromWorks(works),
    topic: route.filters.topic || null,
    authorHref: (authorId) => authorProfileHref(authorId, route.scope),
    abstractLoader: async () => {
      const abstracts = Object.fromEntries(works.filter((work) => work.abstract).map((work) => [work.work_id || work.id, work.abstract]));
      if (route.scope && works.some((work) => !work.abstract)) {
        const regionPayload = await getJson(regionFileUrl(route.scope, "work_text/abstracts.json"));
        Object.assign(abstracts, regionPayload?.abstracts || {});
      }
      return {abstracts};
    }
  });
  void mountAuthorProfile(state, {id: route.id, scope: route.scope, load, mountWorks});
}
