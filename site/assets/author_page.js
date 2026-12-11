import {mountAuthorProfile as mountProfile} from "./author_profile.js";

export const GX3_BASE_URL = "https://data.plastiverse.live/gx3/";
const SHARD_SCHEMA = "gx3-author-shard-v1";
const shardCache = new Map();
let authorPhotosPromise = null;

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
    if (/^[a-z][a-z\d+.-]*:/i.test(override)) {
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
    if (record?.author && Array.isArray(record.works)) return {status: "found", record, kind: "gx3"};
    const fallbackAuthors = await fetchAuthorShard(authorId, {
      ...options,
      baseUrl: new URL("fallback/", options.baseUrl || GX3_BASE_URL).href
    });
    const fallbackRecord = fallbackAuthors?.[String(authorId)];
    if (fallbackRecord?.author && Array.isArray(fallbackRecord.works)) return {status: "found", record: fallbackRecord, kind: "gx3", thin: true};
    return {status: "not-found"};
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
  return {id: /^A\d+$/.test(id) ? id : "", scope: rawScope,
    filters: Object.fromEntries([...hashParams].filter(([key]) => recognisedHashKeys.has(key)))};
}

async function getJson(url, fetchImpl = globalThis.fetch) {
  const response = await fetchImpl(url, {cache: "no-cache"});
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Author data request failed (${response.status})`);
  return response.json();
}

export function mergeAuthor(base = {}, over = {}) {
  const out = {...base};
  for (const [key, value] of Object.entries(over || {})) {
    const empty = value === null || value === undefined || value === "" || (Array.isArray(value) && value.length === 0);
    if (!empty || !(key in out)) out[key] = value;
  }
  return out;
}

function rootUrl() {
  const page = new URL(globalThis.location?.href || "https://plastiverse.live/");
  const prefix = "/CA_Plastics_Research_Dash/";
  return new URL(page.pathname.startsWith(prefix) ? prefix : "/", page);
}

function authorShellHref(authorId, scope = "") {
  const url = new URL(`author#author=${encodeURIComponent(authorId)}`, rootUrl());
  if (scope) url.hash += `&scope=${encodeURIComponent(scope)}`;
  return url.href;
}

function regionUrl(scope, file, registryEntry) {
  const root = rootUrl();
  const folder = registryEntry.hostingTier === "pages"
    ? new URL(`data/${encodeURIComponent(scope)}/`, root)
    : new URL(`${encodeURIComponent(scope)}/`, "https://data.plastiverse.live/regions/");
  return new URL(file, folder).href;
}

async function regionRegistry(fetchImpl) {
  const payload = await getJson(new URL("data/global/regions.json", rootUrl()).href, fetchImpl);
  if (!payload || payload.schema_version !== "regions-v1" || !Array.isArray(payload.regions)) return [];
  return payload.regions.filter((entry) => typeof entry?.slug === "string" && /^[a-z0-9-]+$/.test(entry.slug));
}

export async function loadAuthorProfile(id, scope = "", options = {}) {
  const baseUrl = options.baseUrl || resolveGlobalAuthorBase(globalThis.location?.search || "");
  const global = await loadGlobalAuthor(id, {...options, baseUrl});
  const fetchImpl = options.fetchImpl || globalThis.fetch;
  const registry = scope ? options.registry || await regionRegistry(fetchImpl) : [];
  const scopeEntry = registry.find((entry) => entry.slug === scope);
  if (scope && !scopeEntry) scope = "";
  if (global.status === "error" && !scopeEntry) return global;
  if (global.status === "error") global.record = null;
  let scoped = null;
  let supplement = null;
  if (scopeEntry) {
    try {
      scoped = await getJson(regionUrl(scope, `authors/${encodeURIComponent(id)}.json`, scopeEntry), fetchImpl);
      if (scope === "california") supplement = await getJson(regionUrl(scope, "expert_badges.json", scopeEntry), fetchImpl);
    } catch (error) { return {status: "error", error}; }
  }
  if (!global.record && !scoped) return global.status === "error" ? global : {status: "not-found"};
  const primary = scoped || global.record;
  const raw = global.record && scoped ? {
    author: mergeAuthor(global.record.author, scoped.author),
    works: [...(scoped.works || []), ...(global.record.works || [])]
  } : primary;
  const photos = await loadAuthorPhotos(fetchImpl);
  const author = raw?.author;
  if (author && !author.photo && !author.profile?.photo) {
    const photo = photos?.[id];
    if (photo?.thumb_url) author.photo = {
      thumb_url: photo.thumb_url, source_url: photo.source_url, credit: photo.credit,
      license: photo.license, license_url: photo.license_url
    };
  }
  return {status: "found", thin: Boolean(global.thin || global.record?.author?.thin), source: {
    kind: scoped ? scope === "california" ? "california" : "region" : global.kind || "gx3",
    scope: scoped ? scope : "",
    scopeName: scoped ? scopeEntry?.name || "" : "",
    supplement: supplement ? {author: {ca_supplement: supplement}} : undefined
  }, raw};
}

function loadAuthorPhotos(fetchImpl = globalThis.fetch) {
  if (!authorPhotosPromise) {
    authorPhotosPromise = Promise.resolve().then(async () => {
      const response = await fetchImpl(new URL("data/global/author_photos.json", rootUrl()).href, {cache: "no-cache"});
      if (!response.ok) return {};
      const payload = await response.json();
      return payload?.authors && typeof payload.authors === "object" ? payload.authors : {};
    }).catch(() => ({}));
  }
  return authorPhotosPromise;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[char]));
}

function authorFollowHtml(id) {
  if (!/^A\d+$/.test(String(id))) return "";
  const url = new URL("updates", rootUrl());
  url.searchParams.append("author", id);
  return `<p class="ga-updates">Get new work from this author by email. <a class="atlas-btn" href="${escapeHtml(url.href)}">Follow this author</a></p>`;
}

export function authorWorksOptions(works, model, filters = {}, {registry, fetchImpl = globalThis.fetch} = {}) {
  const scope = model?.scope || "";
  const abstractRows = works.filter((work) => work.abstract);
  const syncTopic = (event) => {
    if (event?.key !== "topic" && event?.key !== "clear") return;
    const topic = event.key === "topic" ? String(event.label || "") : "";
    if (topic) filters.topic = topic;
    else delete filters.topic;
    const params = new URLSearchParams(String(globalThis.location?.hash || "").replace(/^#/, ""));
    if (topic) params.set("topic", topic);
    else params.delete("topic");
    if (globalThis.history?.replaceState && globalThis.location) {
      globalThis.history.replaceState(null, "", `${globalThis.location.pathname || ""}${globalThis.location.search || ""}${params.size ? `#${params}` : ""}`);
    }
    globalThis.document?.querySelectorAll?.(".author-profile [data-topic]").forEach((button) => {
      button.setAttribute("aria-pressed", String(Boolean(topic) && button.dataset.topic === topic));
    });
  };
  return {
    hint: "Filter and sort this author's published works.", profileMode: true,
    initialRows: works,
    topic: filters.topic || null,
    filters,
    onFilter: syncTopic,
    isFilterOn: (key, label) => key === "topic" && filters.topic === label,
    authorHref: (authorId) => authorShellHref(authorId, scope),
    abstractLoader: async () => {
      const abstracts = Object.fromEntries(abstractRows.map((work) => [work.work_id || work.id, work.abstract]));
      if (scope && works.some((work) => !work.abstract)) {
        try {
          const entries = registry || await regionRegistry(fetchImpl);
          const entry = entries.find((item) => item.slug === scope);
          if (entry) {
            const payload = await getJson(regionUrl(scope, "work_text/abstracts.json", entry), fetchImpl);
            Object.assign(abstracts, payload?.abstracts || {});
          }
        } catch { /* Keep abstracts already present on the global works. */ }
      }
      return {abstracts};
    }
  };
}

export async function mountAuthorProfile(root, {id, scope = "", load = loadAuthorProfile, mountWorks, filters, registry, fetchImpl} = {}) {
  const tableUrl = root?.dataset?.worksTable;
  const routeFilters = filters || Object.fromEntries([...new URLSearchParams(String(globalThis.location?.hash || "").replace(/^#/, ""))]
    .filter(([key]) => recognisedHashKeys.has(key)));
  const loadWorksTable = mountWorks || (async (container, works, model) => {
    if (!tableUrl) throw new Error("The published works table is unavailable");
    const table = await import(new URL(tableUrl, globalThis.location.href).href);
    const initialRows = table.profileRowsFromWorks(works);
    const controller = await table.mountWorksTable(container, {...authorWorksOptions(initialRows, model, routeFilters, {registry, fetchImpl}), initialRows});
    const caption = container.querySelector("caption");
    if (caption) caption.textContent = "Published works by this author";
    return controller;
  });
  const fallback = document.getElementById("author-static-content");
  const onMounted = (model) => {
    if (fallback) fallback.hidden = true;
    const back = root.parentElement?.querySelector("[data-author-profile-back]");
    if (back) {
      const link = back.querySelector("a");
      if (model.scope) {
        const label = model.scopeName || model.scope;
        link.href = new URL(`${encodeURIComponent(model.scope)}/authors#author=${encodeURIComponent(id)}`, rootUrl()).href;
        link.textContent = `← Back to ${label} authors`;
      } else {
        link.href = new URL("explore", rootUrl()).href;
        link.textContent = "← Back to Explore";
      }
      back.hidden = false;
    }
  };
  const model = await mountProfile(root, {id, scope, load, authorHref: authorShellHref, mountWorks: async (container, works, authorModel) => {
    const options = authorWorksOptions(works, authorModel, routeFilters, {registry, fetchImpl});
    if (mountWorks) return mountWorks(container, works, authorModel, options);
    return loadWorksTable(container, works, authorModel);
  }, onMounted: (authorModel) => {
    onMounted(authorModel);
    if (!globalThis.document?.querySelector?.("#author-redirect-link")) {
      const follow = authorFollowHtml(id);
      if (follow) root.insertAdjacentHTML?.("afterend", follow);
    }
  }});
  if (root) root.hidden = false;
  return model;
}

export function redirectLegacyAuthor({hash = "", search = "", registry = [], base = "/"} = {}) {
  const route = parseAuthorRoute(hash, search);
  const entry = registry.find((item) => item.slug === route.scope);
  if (!route.id) return {id: "", target: "", fallback: new URL("explore", base).href};
  const target = new URL(`authors/${encodeURIComponent(route.id)}/`, base);
  if (entry) target.searchParams.set("scope", entry.slug);
  for (const key of recognisedHashKeys) if (route.filters[key]) target.hash = `${target.hash ? target.hash.slice(1) + "&" : ""}${key}=${encodeURIComponent(route.filters[key])}`;
  return {id: route.id, target: target.href, fallback: target.href};
}

export async function redirectLegacyShell({
  location = globalThis.location,
  fetchImpl = globalThis.fetch,
  documentImpl = globalThis.document,
  mount = mountAuthorProfile,
  loadRegistry = regionRegistry,
} = {}) {
  const registry = await loadRegistry(fetchImpl).catch(() => []);
  const page = new URL(location?.href || rootUrl().href);
  const result = redirectLegacyAuthor({hash: location?.hash, search: location?.search, registry, base: rootUrl().href});
  const link = documentImpl?.querySelector("#author-redirect-link");
  const message = documentImpl?.querySelector("#author-redirect-message");
  const root = documentImpl?.querySelector("[data-author-profile]");
  if (link) link.href = result.fallback;
  if (!result.id) {
    if (message) message.textContent = "This author link is invalid. Continue to Explore to find a profile.";
    return result;
  }

  // Probe only the canonical document URL. Query and hash state belong to the
  // navigation target, and must not affect whether its static page exists.
  const canonical = new URL(result.target);
  canonical.search = "";
  canonical.hash = "";
  if (canonical.origin !== page.origin) throw new TypeError("Canonical author page must be same-origin");
  let response;
  try {
    response = await fetchImpl(canonical.href, {method: "HEAD", cache: "no-cache"});
    if (response.status === 405 || response.status === 501) {
      response = await fetchImpl(canonical.href, {method: "GET", cache: "no-cache"});
    }
  } catch {
    response = null;
  }
  if (response?.status === 200) {
    if (message) message.textContent = "Opening the canonical author profile…";
    if (location?.replace) location.replace(result.target);
    return result;
  }

  if (root) {
    const route = parseAuthorRoute(location?.hash, location?.search);
    root.dataset.authorId = result.id;
    root.hidden = true;
    if (message) message.textContent = "Loading this author profile…";
    const scope = registry.some((entry) => entry.slug === route.scope) ? route.scope : "";
    const model = await mount(root, {id: result.id, scope});
    const redirectBox = documentImpl?.querySelector(".author-redirect");
    if (model && redirectBox) redirectBox.hidden = true;
    if (message) message.textContent = model ? "Author profile loaded." : "The author profile could not be loaded.";
  } else if (message) {
    message.textContent = "The author profile could not be loaded. Continue to Explore to find another profile.";
  }
  return result;
}

if (typeof document !== "undefined") {
  const root = document.querySelector("[data-author-profile]");
  if (document.querySelector("#author-redirect-link")) void redirectLegacyShell();
  else if (root) {
    const scope = new URL(globalThis.location.href).searchParams.get("scope") || "";
    void mountAuthorProfile(root, {id: root.dataset.authorId || "", scope});
  }
}
