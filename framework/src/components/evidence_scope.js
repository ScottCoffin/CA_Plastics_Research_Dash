const CORE_SCHEMA = "evidence-core-v1";
const DETAIL_SCHEMA = "evidence-detail-v1";
const DEFAULT_PAGE_SIZE = 100;
// The core's immutable bundle folder: bit-sets and titles from the same build as the core.
export const bundlePath = (version) => `views/evidence_bundle/${version}/`;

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
