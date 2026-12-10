// GX-4: fetch one public GX-3 author shard and render its profile with the shared expert drawer.
import {drawerContentHtml, safeOrcidUrl} from "./experts_model.js";
import {loadAuthorPhotos, withOpenPhoto} from "./author_photos.js";
import "./shared/topics.js";
import "./shared/expert_page.js";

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

const text = (value) => String(value ?? "").trim();
const esc = (value) => window.AtlasExpert.escapeHtml(value);
const count = new Intl.NumberFormat("en-US");
const unnamedInstitution = "an institution without a name in OpenAlex";

function institutionName(item) {
  const name = text(typeof item === "string" ? item : item?.name);
  return /^(?:https?:\/\/openalex\.org\/)?I\d+$/i.test(name) ? "" : name;
}

function countryNames(codes) {
  const regionNames = new Intl.DisplayNames(["en"], {type: "region"});
  return [...new Set((Array.isArray(codes) ? codes : []).map(text).filter((code) => /^[A-Z]{2}$/.test(code) && code !== "ZZ").map((code) => regionNames.of(code)))].sort((a, b) => a.localeCompare(b));
}

export function renderGlobalAuthor(record, authorId, openPhotos = {}) {
  const author = {...record.author, author_id: record.author.author_id || authorId};
  const works = record.works;
  const affiliations = [...(author.affiliation_history || []), ...(author.primary_affiliations || [])];
  const institutionsById = new Map();
  const names = new Set();
  for (const item of affiliations) {
    const name = institutionName(item);
    if (!name) continue;
    if (item.id) institutionsById.set(item.id, {name});
    else names.add(name);
  }
  for (const {name} of institutionsById.values()) names.add(name);
  const institutionNames = [...names].sort((a, b) => a.localeCompare(b));
  const institutionSummary = institutionNames.join(", ") || (affiliations.length || author.institution_ids?.length
    ? "An institution without a name in OpenAlex" : "No institutions recorded.");
  author.primary_affiliations = (author.primary_affiliations || []).map(institutionName).filter(Boolean);
  const topics = [...new Set([...(author.top_topics || []), ...(author.domain_tags || [])]
    .map(text).filter(Boolean).map(window.AtlasTopics.label))];
  const countries = countryNames(author.countries);
  const extra = author.profile || {};
  const photo = author.photo || {};
  const baseProfile = {
    bio: extra.biography || "",
    links: extra.links || [],
    keywords: extra.keywords || [],
    photo: photo.url ? {thumb_url: photo.url, license: photo.licence, credit: photo.credit, source_url: photo.source} : undefined,
    datasets: author.datasets || [],
    funders: author.funders || [],
  };
  const profile = withOpenPhoto(baseProfile, openPhotos[author.author_id]);
  const detail = drawerContentHtml({
    author, works, authorId: author.author_id, profile, expertsById: new Map(),
    institutionsById, histogramSvg: window.AtlasExpert.citationHistogramSvg,
    regionSlug: "global", regionName: "global plastics query", showDrawerActions: false, unnamedInstitution
  });
  const chips = topics.length ? `<ul class="ga-chips" aria-label="Research topics">${topics.map((topic) => `<li>${esc(topic)}</li>`).join("")}</ul>` : "<p>No topics recorded.</p>";
  const orcidUrl = safeOrcidUrl(author.orcid);
  return `<header class="atlas-page-head ga-head"><p class="atlas-page-head__eyebrow">Global author profile</p><h1>${esc(author.name || "Unnamed author")}</h1><p class="atlas-page-head__lead">${count.format(Number(author.work_count) || works.length)} works matching the plastics query · <a href="https://openalex.org/${encodeURIComponent(author.author_id)}" rel="noreferrer">OpenAlex profile</a>${orcidUrl ? ` · <a href="${esc(orcidUrl)}" rel="noreferrer">ORCID</a>` : ""}</p></header>
  <section class="ga-summary" aria-label="Research profile"><div><h2>Topics</h2>${chips}</div><div><h2>Countries</h2><p>${countries.length ? countries.map(esc).join(", ") : "No countries recorded."}</p></div><div><h2>Institutions</h2><p>${esc(institutionSummary)}</p></div></section>
  <section class="ga-detail" aria-label="Author works and career metrics">${detail}</section>`;
}

export function mountGlobalAuthor(root = document.querySelector("#global-author")) {
  const id = new URLSearchParams(location.hash.slice(1)).get("author") || new URLSearchParams(location.search).get("author") || "";
  const state = root.querySelector("#global-author-state");
  if (!/^A\d+$/.test(id)) {
    state.innerHTML = '<p class="ga-state">Choose an author from <a href="./explore">Explore</a>.</p>';
    return;
  }
  const query = () => {
    state.innerHTML = '<p class="ga-state" role="status">Loading author profile…</p>';
    Promise.all([loadGlobalAuthor(id, {baseUrl: resolveGlobalAuthorBase(location.search)}), loadAuthorPhotos()]).then(([result, openPhotos]) => {
      if (result.status === "found") {
        state.innerHTML = renderGlobalAuthor(result.record, id, openPhotos);
        state.querySelector("#abstracts-expand")?.addEventListener("click", () => state.querySelectorAll(".work-abstract").forEach((node) => { node.open = true; }));
        state.querySelector("#abstracts-collapse")?.addEventListener("click", () => state.querySelectorAll(".work-abstract").forEach((node) => { node.open = false; }));
      } else if (result.status === "not-found") {
        state.innerHTML = '<div class="ga-state"><h1>Author not found</h1><p>This author is not in the published global profile set.</p><a class="atlas-btn atlas-btn--primary" href="./explore">Explore authors</a></div>';
      } else {
        state.innerHTML = `<div class="ga-state" role="alert"><h1>Author profile unavailable</h1><p>We could not load this profile. Check your connection and try again.</p><button class="atlas-btn atlas-btn--primary" type="button" id="global-author-retry">Retry</button></div>`;
        state.querySelector("#global-author-retry").addEventListener("click", query);
      }
    });
  };
  query();
}
