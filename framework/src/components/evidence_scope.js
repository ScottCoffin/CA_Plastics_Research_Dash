const CORE_SCHEMA = "evidence-core-v1";
const DETAIL_SCHEMA = "evidence-detail-v1";
const DEFAULT_PAGE_SIZE = 100;
// The core's immutable bundle folder: bit-sets and titles from the same build as the core.
export const bundlePath = (version) => `views/evidence_bundle/${version}/`;

const MANIFEST_SCHEMA = "evidence-core-manifest-v1";
const FACET_COUNTS_SCHEMA = "evidence-facet-counts-v1";
const SHARED_MAP_SCHEMA = "shared-works-map-v1";

export function validateAggregateEvidence(manifest, core, facetCounts, detail) {
  if (!manifest || manifest.schema !== MANIFEST_SCHEMA || !Number.isInteger(manifest.count) || manifest.count < 0
      || !Number.isInteger(manifest.partitionSize) || manifest.partitionSize < 1
      || !Array.isArray(manifest.partitions) || typeof manifest.generation !== "string"
      || typeof manifest.bundleVersion !== "string" || !/^[0-9a-f]{16}$/.test(manifest.bundleVersion)) {
    throw new Error("invalid evidence-core-manifest-v1 payload");
  }
  let next = 0;
  for (const part of manifest.partitions) {
    if (!part || part.start !== next || !Number.isInteger(part.end) || part.end <= part.start
        || part.end > manifest.count || typeof part.file !== "string") throw new Error("invalid evidence partition ranges");
    next = part.end;
  }
  if (next !== manifest.count && manifest.count !== 0) throw new Error("incomplete evidence partition ranges");
  if (!core || core.schema !== CORE_SCHEMA || core.count !== manifest.count
      || core.generation !== manifest.generation || core.bundleVersion !== manifest.bundleVersion
      || core.detailPageSize !== DEFAULT_PAGE_SIZE
      || core.detailPages !== Math.max(1, Math.ceil(manifest.count / DEFAULT_PAGE_SIZE))) {
    throw new Error("evidence core pointer does not match manifest");
  }
  if (!facetCounts || facetCounts.schema !== FACET_COUNTS_SCHEMA || !facetCounts.facets
      || typeof facetCounts.facets !== "object") throw new Error("invalid evidence-facet-counts-v1 payload");
  if (!detail || detail.schema !== DETAIL_SCHEMA || detail.page !== 1 || !Array.isArray(detail.rows)
      || detail.rows.length > DEFAULT_PAGE_SIZE || (manifest.count && !detail.rows.length)) {
    throw new Error("invalid first evidence detail page");
  }
  return true;
}

export function decodePostingLeb128(encoded, start = 0, end = Infinity) {
  if (typeof encoded !== "string" || !Number.isInteger(start) || start < 0) throw new Error("invalid posting");
  let bytes;
  try { bytes = Uint8Array.from(atob(encoded), (char) => char.charCodeAt(0)); }
  catch { throw new Error("invalid posting base64"); }
  const ordinals = [];
  let delta = 0, shift = 0, last = 0;
  for (const byte of bytes) {
    delta |= (byte & 127) << shift;
    if (byte & 128) {
      shift += 7;
      if (shift > 28) throw new Error("posting LEB128 integer is too large");
    } else {
      last += delta;
      const ordinal = start + last;
      if (!Number.isSafeInteger(ordinal) || ordinal < start || ordinal >= end) throw new Error("posting ordinal is outside its partition");
      if (ordinals.length && ordinal <= ordinals.at(-1)) throw new Error("posting ordinals are not increasing");
      ordinals.push(ordinal);
      delta = 0; shift = 0;
    }
  }
  if (shift !== 0 || delta !== 0) throw new Error("truncated posting LEB128 value");
  return ordinals;
}

// Sparse aggregate equivalent of the public BitmaskIndex interface. Facet memberships stay as
// sorted global ordinal lists; only returned selection/search masks are dense bitsets.
export class SparseFacetIndex {
  constructor({manifest, facetManifest, facetCounts, partitions, titles = null, lists = {}}) {
    this.N = manifest.count;
    this.W = Math.ceil(this.N / 32);
    this.workIds = Array(this.N);
    this.facets = {};
    this.ids = {};
    this.plan = [];
    this.postings = {};
    this.coreRows = new Map();
    this.titles = null;
    this.hasTitles = false;
    this.facetCounts = facetCounts;
    const countsByFacet = facetCounts?.facets || {};
    for (const [facet, rows] of Object.entries(facetManifest.values || {})) {
      if (!Array.isArray(rows) || rows.length <= 1) continue;
      const values = rows.map(({label, id}) => ({label, id, count: countsByFacet[facet]?.values?.find((row) => row.label === label)?.count ?? 0}));
      this.facets[facet] = values;
      this.ids[facet] = new Map(values.map(({label, id}) => [label, id]));
      this.postings[facet] = new Map(values.map(({label}) => [label, []]));
    }
    for (const part of partitions) {
      const core = part.core || part;
      const facetPart = part.facets;
      for (let local = 0; local < core.work_id.length; local++) this.workIds[core.start + local] = core.work_id[local];
      for (let local = 0; local < core.work_id.length; local++) {
        const journalIndex = core.journal?.[local];
        const tagLabels = (indexes) => (indexes || []).map((index) => lists.tag?.[index]).filter(Boolean);
        const date = core.pub_date?.[local];
        const publicationDate = Number.isInteger(date) && date >= 10000101 && date <= 99991231
          ? `${String(date).slice(0, 4)}-${String(date).slice(4, 6)}-${String(date).slice(6, 8)}` : "";
        this.coreRows.set(core.work_id[local], {
          work_id: core.work_id[local], rank: core.rank?.[local],
          year: Number.isInteger(core.year?.[local]) && core.year[local] > 0 ? core.year[local] : null,
          pub_date: publicationDate, publication_date: publicationDate,
          journal: Number.isInteger(journalIndex) && journalIndex >= 0 ? lists.journal?.[journalIndex] || "" : "",
          domain_tags: tagLabels(core.domain_tags?.[local]), facet_tags: tagLabels(core.facet_tags?.[local])
        });
      }
      for (const [facet, byId] of Object.entries(facetPart.postings || {})) {
        const tables = facetManifest.values[facet] || [];
        const labels = new Map(tables.map((row) => [String(row.id), row.label]));
        for (const [id, encoded] of Object.entries(byId)) {
          const label = labels.get(id);
          if (!this.postings[facet]?.has(label)) continue;
          this.postings[facet].get(label).push(...decodePostingLeb128(encoded, facetPart.start, facetPart.end));
        }
      }
    }
    let planOffset = 0;
    for (const [facet, values] of Object.entries(this.facets)) {
      const items = values.map(({label, id}) => {
        const ordinals = Int32Array.from(this.postings[facet].get(label));
        this.postings[facet].set(label, ordinals);
        const value = values.find((item) => item.label === label);
        value.count = ordinals.length;
        return {label, off: planOffset++ * this.W};
      });
      this.plan.push({facet, items});
    }
    this.rankOf = new Map();
    for (const part of partitions) {
      const core = part.core || part;
      core.work_id.forEach((id, i) => this.rankOf.set(id, core.rank[i]));
    }
    if (titles) this.setTitles(titles);
  }

  _selected(sel, exclude = null) {
    const active = [];
    for (const [facet, labels] of Object.entries(sel || {})) {
      if (facet === exclude || !labels?.length) continue;
      if (!this.ids[facet]) throw new Error(`unknown facet: ${facet}`);
      const lists = labels.map((label) => {
        const list = this.postings[facet].get(label);
        if (!list) throw new Error(`unknown label: ${facet}|${label}`);
        return list;
      });
      active.push(lists.length === 1 ? lists[0] : unionSorted(lists));
    }
    return active;
  }

  _matches(ordinal, active, extraBits) {
    return (!extraBits || Boolean(extraBits[ordinal >>> 5] & ((1 << (ordinal & 31)) >>> 0)))
      && active.every((list) => hasOrdinal(list, ordinal));
  }

  counts(sel, extraBits) {
    if (extraBits && extraBits.length !== this.W) throw new Error("extra bit-set has the wrong length");
    const all = this._selected(sel);
    let total = 0;
    for (let i = 0; i < this.N; i++) if (this._matches(i, all, extraBits)) total++;
    const counts = {};
    for (const {facet, items} of this.plan) {
      const other = this._selected(sel, facet);
      for (const {label} of items) {
        let count = 0;
        for (const ordinal of this.postings[facet].get(label)) if (this._matches(ordinal, other, extraBits)) count++;
        counts[`${facet}|${label}`] = count;
      }
    }
    return {total, counts};
  }

  selectedIds(sel, extraBits) {
    if (extraBits && extraBits.length !== this.W) throw new Error("extra bit-set has the wrong length");
    const active = this._selected(sel);
    const selected = new Uint32Array(this.W);
    for (let i = 0; i < this.N; i++) if (this._matches(i, active, extraBits)) selected[i >>> 5] |= (1 << (i & 31)) >>> 0;
    const ids = [];
    for (let i = 0; i < this.N; i++) if (selected[i >>> 5] & ((1 << (i & 31)) >>> 0)) ids.push(this.workIds[i]);
    return ids;
  }

  setTitles(titles) {
    if (!Array.isArray(titles) || titles.length !== this.N) throw new Error("titles length must match evidence count");
    this.titles = titles.map((title) => String(title || "").toLowerCase());
    this.hasTitles = true;
  }

  searchBits(query) {
    if (!this.hasTitles) throw new Error("titles are not loaded");
    const tokens = String(query ?? "").toLowerCase().split(/\s+/).filter(Boolean);
    const bits = new Uint32Array(this.W);
    for (let i = 0; i < this.N; i++) if (tokens.every((token) => this.titles[i].includes(token))) bits[i >>> 5] |= (1 << (i & 31)) >>> 0;
    return bits;
  }

  rankedSearchBits(query, opts) {
    const text = String(query ?? "").trim();
    if (!text || typeof MiniSearch !== "function") return this.searchBits(query);
    if (!this.hasTitles) throw new Error("titles are not loaded");
    if (!this._ranked || this._ranked.ctor !== MiniSearch) {
      const index = new MiniSearch({fields: ["title"], idField: "id", storeFields: []});
      index.addAll(this.titles.map((title, id) => ({id, title})));
      this._ranked = {ctor: MiniSearch, index};
    }
    const bits = new Uint32Array(this.W);
    for (const {id} of this._ranked.index.search(text, {...{prefix: true, fuzzy: 0.2, combineWith: "AND"}, ...(opts || {})})) bits[id >>> 5] |= (1 << (id & 31)) >>> 0;
    return bits;
  }
}

function hasOrdinal(list, ordinal) {
  let low = 0, high = list.length - 1;
  while (low <= high) {
    const mid = (low + high) >>> 1;
    if (list[mid] === ordinal) return true;
    if (list[mid] < ordinal) low = mid + 1;
    else high = mid - 1;
  }
  return false;
}

function unionSorted(lists) {
  const merged = [];
  const positions = lists.map(() => 0);
  while (true) {
    let next = Infinity;
    for (let i = 0; i < lists.length; i++) if (positions[i] < lists[i].length) next = Math.min(next, lists[i][positions[i]]);
    if (next === Infinity) break;
    merged.push(next);
    for (let i = 0; i < lists.length; i++) while (lists[i][positions[i]] === next) positions[i]++;
  }
  return Int32Array.from(merged);
}

// The heatmap is optional while older published data remains live.
export async function loadAggregateEvidence(base, fetcher = fetch) {
  const get = async (path) => {
    const response = await fetcher(`${base}${path}`);
    if (!response.ok) throw new Error(`fetch failed: ${path} (${response.status})`);
    return response.json();
  };
  const [manifest, core, facetCounts, detail] = await Promise.all([
    get("views/evidence_manifest.json"), get("views/evidence_core.json"),
    get("views/evidence_facet_counts.json"), get("views/evidence_detail/1.json")
  ]);
  validateAggregateEvidence(manifest, core, facetCounts, detail);
  // A missing, stale or broken summary is not an error: the page then counts from the partitions.
  let heatmap = null;
  if (manifest.heatmap === "evidence_heatmap.json") {
    const summary = await get(`views/${manifest.heatmap}`).catch(() => null);
    if (summary?.schema === "evidence-heatmap-v1" && summary.generation === manifest.generation
        && summary.count === manifest.count && Array.isArray(summary.matrix) && Array.isArray(summary.year)
        && Array.isArray(summary.topics) && Array.isArray(summary.matrices) && Array.isArray(summary.yearRange)) heatmap = summary;
  }
  return {manifest, core, facetCounts, firstDetail: detail, heatmap};
}

// The aggregate index expands only the core/facet partitions requested by filters or page navigation.
// `lists` (from the core pointer) turns the numbers in the partitions into journal names and tags.
export function createAggregateIndex({base, manifest, facetCounts, lists = {}, fetcher = fetch}) {
  let facets = null;
  let facetsPromise = null;
  const titleLoads = new Map();
  const getFacets = async () => {
    if (!facetsPromise) facetsPromise = fetcher(`${base}views/evidence_bundle/${manifest.bundleVersion}/facets.json`)
      .then((response) => {
        if (!response.ok) throw new Error("facet manifest fetch failed");
        return response.json();
      }).then((payload) => {
        if (payload.schema !== "evidence-facets-manifest-v1" || payload.encoding !== "posting-leb128-v1"
            || !payload.values || !Array.isArray(payload.partitions)) throw new Error("invalid evidence facet manifest");
        facets = payload;
        return facets;
      }).catch((error) => { facetsPromise = null; throw error; });
    return facetsPromise;
  };
  let partManifest = null;
  const getParts = async () => {
    if (!partManifest) partManifest = await getFacets();
    return partManifest;
  };
  const values = {};
  const facetNames = Object.keys(values);
  const loaded = new Map();
  const pending = new Map();
  const partForOrdinal = (ordinal) => manifest.partitions.findIndex((part) => ordinal >= part.start && ordinal < part.end);
  async function loadPart(index) {
    if (loaded.has(index)) return loaded.get(index);
    if (pending.has(index)) return pending.get(index);
    const part = manifest.partitions[index];
    const promise = Promise.all([
      getParts(),
      fetcher(`${base}views/${part.file}`).then((r) => { if (!r.ok) throw new Error(`fetch failed: ${part.file}`); return r.json(); }),
      fetcher(`${base}views/${part.file.replace("/core/", "/facets/")}`).then((r) => { if (!r.ok) throw new Error("facet partition fetch failed"); return r.json(); })
    ]).then(([facetManifest, corePart, facetPart]) => {
      if (corePart.schema !== "evidence-core-partition-v1" || corePart.start !== part.start || corePart.end !== part.end
          || facetPart.schema !== "evidence-facet-postings-v1" || facetPart.start !== part.start || facetPart.end !== part.end) {
        throw new Error("invalid evidence partition");
      }
      const postings = {};
      for (const [facet, byId] of Object.entries(facetPart.postings || {})) {
        const labels = new Map((facetManifest.values[facet] || []).map((row) => [String(row.id), row.label]));
        postings[facet] = new Map(Object.entries(byId).map(([id, encoded]) => [labels.get(id), new Set(decodePostingLeb128(encoded, part.start, part.end))]));
      }
      const value = {core: corePart, facets: facetPart, postings}; loaded.set(index, value); pending.delete(index); return value;
    }).catch((error) => { pending.delete(index); throw error; });
    pending.set(index, promise); return promise;
  }
  return {
    N: manifest.count, facetCounts, get loadedParts() { return loaded.size; },
    async ensureAll() { await Promise.all(manifest.partitions.map((_, i) => loadPart(i))); },
    async materialize() {
      const [facetManifest, parts] = await Promise.all([getFacets(), Promise.all(manifest.partitions.map((_, i) => loadPart(i)))]);
      return new SparseFacetIndex({manifest, facetManifest, facetCounts, partitions: parts, lists});
    },
    async ensureOrdinal(ordinal) { const i = partForOrdinal(ordinal); if (i >= 0) return loadPart(i); },
    async loadTitles(ordinal) {
      const manifestKey = "manifest";
      if (!titleLoads.has(manifestKey)) titleLoads.set(manifestKey, fetcher(`${base}views/evidence_bundle/${manifest.bundleVersion}/titles.json`)
        .then((response) => { if (!response.ok) throw new Error("title manifest fetch failed"); return response.json(); })
        .then((payload) => {
          if (payload.schema !== "evidence-titles-v1" || !Array.isArray(payload.partitions)) throw new Error("invalid title manifest");
          return payload;
        }).catch((error) => { titleLoads.delete(manifestKey); throw error; }));
      const titleManifest = await titleLoads.get(manifestKey);
      if (titleManifest.schema !== "evidence-titles-v1" || !Array.isArray(titleManifest.partitions)) throw new Error("invalid title manifest");
      const part = titleManifest.partitions.find((item) => ordinal >= item.start && ordinal < item.end);
      if (!part) throw new Error("title ordinal is not covered");
      if (!titleLoads.has(part.file)) titleLoads.set(part.file, fetcher(`${base}views/${part.file}`)
        .then((response) => { if (!response.ok) throw new Error("title partition fetch failed"); return response.json(); })
        .then((payload) => {
          if (payload.schema !== "evidence-titles-partition-v1" || payload.start !== part.start || payload.end !== part.end
              || !Array.isArray(payload.titles) || payload.titles.length !== part.end - part.start) throw new Error("invalid title partition");
          return payload;
        }).catch((error) => { titleLoads.delete(part.file); throw error; }));
      const payload = await titleLoads.get(part.file);
      return payload;
    },
    async loadAllTitles() {
      const first = await this.loadTitles(0);
      const titleManifest = await titleLoads.get("manifest");
      const parts = await Promise.all(titleManifest.partitions.map(async (part) => {
        await this.loadTitles(part.start);
        return titleLoads.get(part.file);
      }));
      return parts.sort((a, b) => a.start - b.start).flatMap((part) => part.titles);
    },
    loadPart
  };
}

// Resolves the compact per-scope detail pages through the content-addressed shared map.
export function createSharedDetailStore({
  scopeBase, sharedBase, detailBase = scopeBase, fetcher = fetch, initialRows = [], rankOf = null,
  pageSize = DEFAULT_PAGE_SIZE, generation = "", loadAllTitles = null, loadCoreRows = null
}) {
  const rows = new Map(initialRows.filter((row) => row && typeof row.work_id === "string").map((row) => [row.work_id, row]));
  const authorIds = new Map();
  let mapPromise = null;
  const shards = new Map();
  const detailPages = new Map();
  const settled = new Set();
  // Works with a real detail row (opening rows, scope detail pages, shared shards); loadAll fallbacks are not.
  const detailed = new Set();
  let materializedRows = null;
  let allPromise = null;
  if (initialRows.length) detailPages.set(1, Promise.resolve(initialRows));
  function remember(row) {
    if (!row || typeof row.work_id !== "string") return;
    const normalized = {...row};
    if (normalized.year === undefined && Number.isInteger(normalized.publication_year)) normalized.year = normalized.publication_year;
    if (!normalized.pub_date && typeof normalized.publication_date === "string") normalized.pub_date = normalized.publication_date;
    const current = rows.get(row.work_id) || {};
    rows.set(row.work_id, {...current, ...normalized});
    detailed.add(row.work_id);
    (normalized.authors || []).forEach((name, index) => {
      if (typeof name === "string" && typeof normalized.author_ids?.[index] === "string") authorIds.set(name, normalized.author_ids[index]);
    });
  }
  // The opening rows link their authors too, not only rows fetched later.
  initialRows.forEach(remember);
  async function loadMap() {
    if (!mapPromise) mapPromise = fetcher(`${scopeBase}views/shared_works.json`).then((r) => {
      if (!r.ok) throw new Error("shared works map fetch failed"); return r.json();
    }).then((value) => {
      if (value.schema !== SHARED_MAP_SCHEMA || !value.shards || typeof value.shards !== "object") throw new Error("invalid shared works map");
      return value.shards;
    }).catch((error) => { mapPromise = null; throw error; });
    return mapPromise;
  }
  async function loadDetailPage(page) {
    if (!detailPages.has(page)) detailPages.set(page, fetcher(`${detailBase}views/evidence_detail/${page}.json${generation ? `?v=${generation}` : ""}`)
      .then((response) => { if (!response.ok) throw new Error(`evidence detail page ${page} fetch failed`); return response.json(); })
      .then((payload) => {
        if (payload.schema !== DETAIL_SCHEMA || payload.page !== page || !Array.isArray(payload.rows)
            || payload.rows.length > pageSize) throw new Error(`invalid evidence detail page ${page}`);
        for (const row of payload.rows) remember(row);
        return payload.rows;
      }).catch((error) => { detailPages.delete(page); throw error; }));
    return detailPages.get(page);
  }
  function loadAll() {
    if (!loadAllTitles) return Promise.reject(new Error("aggregate title loader is not configured"));
    if (!allPromise) {
      const corePromise = materializedRows || (loadCoreRows ? Promise.resolve().then(loadCoreRows) : Promise.resolve(new Map()));
      allPromise = Promise.all([loadAllTitles(), corePromise]).then(([titles, materialized]) => {
        const coreRows = materialized.coreRows || materialized;
        const ranks = materialized.rankOf || rankOf || new Map();
        const ordered = [...ranks.entries()].sort((a, b) => a[1] - b[1]);
        for (const [id, rank] of ordered) {
          const core = coreRows.get(id) || {};
          const date = core.pub_date || "";
          const fallback = {
            work_id: id,
            title: typeof titles[rank] === "string" ? titles[rank] : "",
            year: core.year ?? null,
            publication_year: core.year ?? null,
            pub_date: date,
            publication_date: date
          };
          const current = rows.get(id) || {};
          rows.set(id, {...fallback, ...current,
            title: current.title || fallback.title,
            year: current.year ?? fallback.year,
            publication_year: current.publication_year ?? fallback.publication_year,
            pub_date: current.pub_date || fallback.pub_date,
            publication_date: current.publication_date || fallback.publication_date
          });
        }
        return rows;
      }).catch((error) => { allPromise = null; throw error; });
    }
    return allPromise;
  }
  return {
    get: (id) => rows.get(id), authorIds, isMissing: () => false, isSettled: (id) => detailed.has(id) || settled.has(id),
    hasShardRow: (id) => rows.has(id),
    // A failed background materialization must not make loadAll fail for good: it retries through loadCoreRows.
    setMaterializedRows(promise) {
      materializedRows = Promise.resolve(promise);
      materializedRows.catch(() => { materializedRows = null; });
    },
    loadAll,
    async need(ids) {
      const pages = new Set();
      for (const id of ids || []) {
        const rank = rankOf?.get(id);
        if (Number.isInteger(rank)) pages.add(Math.floor(rank / pageSize) + 1);
      }
      await Promise.all([...pages].map(loadDetailPage));
      // The scope's detail pages normally cover every ranked work; a shared shard (~270 KB, mixed scopes)
      // is fetched only for a work still without a detail row.
      const missing = (ids || []).filter((id) => !detailed.has(id));
      const map = missing.length ? await loadMap() : {};
      const needed = new Map();
      for (const id of missing) {
        const prefix = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(id)).then((hash) =>
          [...new Uint8Array(hash)].slice(0, 1).map((byte) => byte.toString(16).padStart(2, "0"))[0]);
        const path = map[prefix];
        if (path) needed.set(path, prefix);
      }
      await Promise.all([...needed].map(async ([path, prefix]) => {
        if (!shards.has(path)) shards.set(path, fetcher(`${sharedBase}${path.replace(/^shared\//, "")}`).then((r) => {
          if (!r.ok) throw new Error("shared work shard fetch failed"); return r.json();
        }).then((payload) => {
          if (payload.schema !== "shared-work-details-v1" || !payload.records) throw new Error("invalid shared work shard");
          for (const row of Object.values(payload.records)) remember(row);
        }).catch((error) => { shards.delete(path); throw error; }));
        await shards.get(path);
      }));
      for (const id of ids || []) if (rankOf?.has(id)) settled.add(id);
      return (ids || []).map((id) => rows.get(id)).filter(Boolean);
    }
  };
}

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`fetch failed: ${url} (${response.status})`);
  return response.json();
}

// Titles in bit-set order: evidence-titles-v1 ({titles}) from the core's bundle folder, or a
// works_index.json ({work_ids, titles}), whose order is then checked against expectedWorkIds.
export async function loadEvidenceTitles(url, expectedWorkIds) {
  const payload = await fetchJson(url);
  if (!payload || !Array.isArray(payload.titles)) throw new Error("invalid titles payload");
  if (expectedWorkIds && payload.titles.length !== expectedWorkIds.length) {
    throw new Error("title count does not match the evidence bundle");
  }
  if (Array.isArray(payload.work_ids) && expectedWorkIds
    && payload.work_ids.some((id, index) => id !== expectedWorkIds[index])) {
    throw new Error("title order does not match the evidence bundle");
  }
  return payload.titles;
}

function requiredArray(core, key, count) {
  if (!Array.isArray(core[key]) || core[key].length !== count) throw new Error(`invalid evidence core ${key}`);
  return core[key];
}

function labelAt(list, index) {
  return Number.isInteger(index) && index >= 0 && index < list.length ? list[index] : "";
}

export async function loadEvidenceCore(url) {
  const core = await fetchJson(url);
  if (!core || core.schema !== CORE_SCHEMA || !Number.isInteger(core.count) || core.count < 0) {
    throw new Error("invalid evidence-core-v1 payload");
  }
  const count = core.count;
  const pageSize = Number.isInteger(core.detailPageSize) && core.detailPageSize > 0 ? core.detailPageSize : DEFAULT_PAGE_SIZE;
  const pageCount = Math.max(1, Math.ceil(count / pageSize));
  if (!Number.isInteger(core.detailPages) || core.detailPages !== pageCount) throw new Error("invalid evidence core detail page count");
  const ids = requiredArray(core, "work_id", count);
  const years = requiredArray(core, "year", count);
  const dates = requiredArray(core, "pub_date", count);
  const citations = requiredArray(core, "cited_by_count", count);
  const authors = requiredArray(core, "author_count", count);
  const journals = requiredArray(core, "journal", count);
  const types = requiredArray(core, "type", count);
  const firstSeen = Array.isArray(core.first_seen) && core.first_seen.length === count ? core.first_seen : Array(count).fill("");
  const flags = requiredArray(core, "flags", count);
  const facetTags = requiredArray(core, "facet_tags", count);
  const domainTags = requiredArray(core, "domain_tags", count);
  const ranks = requiredArray(core, "rank", count);
  const lists = core.lists || {};
  for (const key of ["journal", "type", "tag", "first_seen"]) {
    if (!Array.isArray(lists[key])) throw new Error(`invalid evidence core lists.${key}`);
  }
  const rows = new Map();
  const rankOf = new Map();
  const rankSeen = new Set();
  for (let i = 0; i < count; i++) {
    const id = ids[i];
    const rank = ranks[i];
    if (typeof id !== "string" || !id || rows.has(id) || !Number.isInteger(rank) || rank < 0 || rank >= count || rankSeen.has(rank)) {
      throw new Error("invalid evidence core work ordering");
    }
    rankSeen.add(rank);
    rankOf.set(id, rank);
    const date = dates[i];
    const pubDate = Number.isInteger(date) && date >= 10000101 && date <= 99991231
      ? `${String(date).slice(0, 4)}-${String(date).slice(4, 6)}-${String(date).slice(6, 8)}`
      : "";
    const flag = Number.isInteger(flags[i]) ? flags[i] : 0;
    rows.set(id, {
      work_id: id,
      title: "",
      year: Number.isInteger(years[i]) && years[i] > 0 ? years[i] : null,
      pub_date: pubDate,
      first_seen: labelAt(lists.first_seen, firstSeen[i]),
      doi: "",
      journal: labelAt(lists.journal, journals[i]),
      type: labelAt(lists.type, types[i]),
      cited_by_count: Number.isFinite(citations[i]) && citations[i] > 0 ? Math.floor(citations[i]) : 0,
      is_oa: Boolean(flag & 1),
      oa_url: "",
      plastic_related: flag & 16 ? true : flag & 32 ? false : null,
      ca_led: Boolean(flag & 8),
      domain_tags: Array.isArray(domainTags[i]) ? domainTags[i].map((idx) => labelAt(lists.tag, idx)).filter(Boolean) : [],
      facet_tags: Array.isArray(facetTags[i]) ? facetTags[i].map((idx) => labelAt(lists.tag, idx)).filter(Boolean) : [],
      authors: [],
      author_count: Number.isInteger(authors[i]) && authors[i] >= 0 ? authors[i] : 0,
      has_abstract: Boolean(flag & 4)
    });
  }
  // generation changes whenever any detail shard changes; shard URLs carry it so a browser never mixes a
  // cached shard from an older build with a newer core.
  const generation = typeof core.generation === "string" ? core.generation : "";
  if (typeof core.bundleVersion !== "string" || !/^[0-9a-f]{16}$/.test(core.bundleVersion)) {
    throw new Error("invalid evidence core bundleVersion");
  }
  const bundleVersion = core.bundleVersion;
  return {workIds: ids.slice(), years: years.slice(), rows, rankOf, pageCount, pageSize, generation, bundleVersion};
}

export function createDetailStore(urlForPage, {loadAll: loadAllUrl, rankOf, pageSize = DEFAULT_PAGE_SIZE} = {}) {
  // details: rows from shards (they carry author_ids); full: rows from works_detail.json, used only
  // where no shard row is loaded yet, so a full load never stops visible rows fetching their shard.
  const details = new Map();
  const full = new Map();
  // Byline name -> author_id from the shards' author_ids, filled as shards arrive (the table's link map).
  const authorIds = new Map();
  const missing = new Set();
  // Works whose shard lookup has finished (found, filled from the full file, or missing): never asked again.
  const settled = new Set();
  const shards = new Map();
  let allPromise = null;
  const loadShard = (page) => {
    if (shards.has(page)) return shards.get(page);
    const promise = fetchJson(urlForPage(page)).then((payload) => {
      if (!payload || payload.schema !== DETAIL_SCHEMA || payload.page !== page || !Array.isArray(payload.rows)) {
        throw new Error(`invalid evidence detail page ${page}`);
      }
      for (const row of payload.rows) {
        if (!row || typeof row.work_id !== "string") continue;
        details.set(row.work_id, row);
        const names = Array.isArray(row.authors) ? row.authors : [];
        const ids = Array.isArray(row.author_ids) ? row.author_ids : [];
        names.forEach((name, i) => {
          if (typeof name === "string" && typeof ids[i] === "string" && ids[i]) authorIds.set(name, ids[i]);
        });
      }
      return payload.rows;
    }).catch((error) => {
      shards.delete(page);
      throw error;
    });
    shards.set(page, promise);
    return promise;
  };
  return {
    async need(ids) {
      const pages = new Set();
      for (const id of ids || []) {
        const rank = rankOf && rankOf.get(id);
        if (Number.isInteger(rank) && !details.has(id)) pages.add(Math.floor(rank / pageSize) + 1);
      }
      await Promise.all([...pages].map(loadShard));
      // A shard without a requested work (an inconsistent publish) falls back to the full details once;
      // works still absent are marked missing so the table stops asking for them.
      let absent = (ids || []).filter((id) => rankOf && rankOf.has(id) && !details.has(id));
      if (absent.length && loadAllUrl) {
        await this.loadAll().catch(() => null);
        absent = absent.filter((id) => !details.has(id) && !full.has(id));
      }
      for (const id of absent) missing.add(id);
      for (const id of ids || []) if (rankOf && rankOf.has(id)) settled.add(id);
      return ids.map((id) => details.get(id) || full.get(id)).filter(Boolean);
    },
    get(id) { return details.get(id) || full.get(id); },
    authorIds,
    isMissing(id) { return missing.has(id); },
    // True once the work's shard row (with its author links) is loaded.
    hasShardRow(id) { return details.has(id); },
    // True once a shard lookup for the work has finished, whatever it found.
    isSettled(id) { return settled.has(id); },
    loadAll() {
      if (!loadAllUrl) return Promise.reject(new Error("works_detail.json URL is not configured"));
      if (!allPromise) {
        allPromise = fetchJson(loadAllUrl).then((payload) => {
          const rows = Array.isArray(payload) ? payload : payload && Array.isArray(payload.works) ? payload.works : [];
          for (const row of rows) if (row && typeof row.work_id === "string") full.set(row.work_id, row);
          return full;
        }).catch((error) => {
          allPromise = null;
          throw error;
        });
      }
      return allPromise;
    }
  };
}
