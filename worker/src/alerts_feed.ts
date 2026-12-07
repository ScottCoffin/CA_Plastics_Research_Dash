import { sha256Hex } from "./crypto";
import type { Env } from "./env";
import { json } from "./http";
import { placeKeysFor } from "./alerts_places";

/**
 * ALERTS-GLOBAL slice 3: weekly feed upload (docs/ALERTS_GLOBAL_DESIGN.md section 4, step 3).
 * Server-to-server only: `Authorization: Bearer <ALERTS_UPLOAD_SECRET>`. Chunks are staged idempotently, then one
 * publish call validates them and moves the whole week into the live tables in a single D1 batch. A ready week is frozen.
 */

export const MAX_CHUNK_ITEMS = 200;
const MAX_TOTAL_CHUNKS = 1000;
const BUILD_RE = /^[A-Za-z0-9:_-]{8,128}$/;
const WORK_RE = /^W\d{1,15}$/;
const SOURCE_RE = /^S\d{1,15}$/;
const AUTHOR_RE = /^A\d{1,15}$/;
const INSTITUTION_RE = /^I\d{1,15}$/;
const TOPIC_RE = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/;
const AUTHOR_NAME_MAX = 100;
const AUTHOR_NAMES_MAX = 20;
const AUTHOR_EMAIL_RE = /[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}/g;
const SUCCESS_STATUSES = new Set(["complete", "empty"]);
const NO_REFERRER = { "Referrer-Policy": "no-referrer" };

const reply = (body: unknown, status = 200): Response => json(body, status, NO_REFERRER);
const fail = (error: string, status = 400): Response => reply({ ok: false, error }, status);

/** Constant-time bearer check: both sides are hashed first so length never leaks. */
async function authorised(request: Request, env: Env): Promise<boolean> {
  const secret = env.ALERTS_UPLOAD_SECRET;
  const header = request.headers.get("Authorization") ?? "";
  const presented = header.startsWith("Bearer ") ? header.slice(7) : "";
  const [a, b] = await Promise.all([sha256Hex(presented), sha256Hex(secret ?? "")]);
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return secret !== undefined && secret !== "" && diff === 0;
}

/** "2026-11-23" (a UTC Monday) to Unix ms, or null. */
export function mondayMs(value: unknown): number | null {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const ms = Date.parse(`${value}T00:00:00Z`);
  if (!Number.isFinite(ms) || new Date(ms).toISOString().slice(0, 10) !== value) return null;
  return new Date(ms).getUTCDay() === 1 ? ms : null;
}

const idOf = (raw: unknown, re: RegExp): string | null => {
  if (typeof raw !== "string") return null;
  const id = raw.trim().replace(/^https?:\/\/openalex\.org\//i, "").toUpperCase();
  return re.test(id) ? id : null;
};

function idList(raw: unknown, re: RegExp): string[] | null {
  if (raw === undefined || raw === null) return [];
  if (!Array.isArray(raw)) return null;
  const out = new Set<string>();
  for (const item of raw) {
    const id = idOf(item, re);
    if (id === null) return null;
    out.add(id);
  }
  return [...out];
}

function textList(raw: unknown): string[] | null {
  if (raw === undefined || raw === null) return [];
  if (!Array.isArray(raw) || raw.some((x) => typeof x !== "string")) return null;
  return raw as string[];
}

function authorNameList(raw: unknown): string[] | null {
  if (raw === undefined || raw === null) return [];
  if (!Array.isArray(raw) || raw.length > AUTHOR_NAMES_MAX || raw.some((x) => typeof x !== "string" || [...x].length > AUTHOR_NAME_MAX)) return null;
  const names: string[] = [];
  for (const value of raw as string[]) {
    // Names are display-only metadata. Never persist an email, even from an older or
    // externally generated feed, and keep the same short bound as the Python producer.
    const name = value.replace(AUTHOR_EMAIL_RE, "").replace(/[\s\u00a0]+/g, " ").trim();
    if (name) names.push(name);
  }
  return names;
}

interface StagedWork {
  row: Record<string, unknown>;
  keys: [string, string, string][];
}

function normaliseWork(raw: unknown): StagedWork | null {
  if (typeof raw !== "object" || raw === null) return null;
  const w = raw as Record<string, unknown>;
  const id = idOf(w.id, WORK_RE);
  if (id === null || typeof w.title !== "string" || w.title.trim() === "") return null;
  let publishedAt: number | null = null;
  if (typeof w.publication_date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(w.publication_date)) {
    const ms = Date.parse(`${w.publication_date}T00:00:00Z`);
    publishedAt = Number.isFinite(ms) ? ms : null;
  }
  const topics = textList(w.topic_ids);
  const countries = textList(w.country_codes);
  const regions = textList(w.region_ids);
  const authors = idList(w.author_ids, AUTHOR_RE);
  const authorNames = authorNameList(w.author_names);
  const institutions = idList(w.institution_ids, INSTITUTION_RE);
  if (topics === null || countries === null || regions === null || authors === null || authorNames === null || institutions === null) return null;
  if (topics.some((t) => !TOPIC_RE.test(t))) return null;
  const hasSource = w.source_id !== null && w.source_id !== undefined && w.source_id !== "";
  const sourceId = hasSource ? idOf(w.source_id, SOURCE_RE) : null;
  if (hasSource && sourceId === null) return null;
  const excerpt = typeof w.abstract_excerpt === "string" && w.abstract_excerpt.trim() !== "" ? w.abstract_excerpt.slice(0, 2000) : null;
  const state = excerpt === null ? "unavailable" : w.abstract_state === "truncated" ? "truncated" : "complete";
  const url = typeof w.url === "string" && /^https?:\/\//i.test(w.url) ? w.url.slice(0, 500) : null;
  const keys: [string, string, string][] = [];
  for (const t of new Set(topics)) keys.push([id, "topic", t]);
  for (const p of placeKeysFor(countries, regions)) keys.push([id, "place", p]);
  for (const a of authors) keys.push([id, "author", a]);
  for (const i of institutions) keys.push([id, "institution", i]);
  return {
    row: {
      id,
      title: w.title.trim().slice(0, 500),
      ...(authorNames.length ? { author_names_json: JSON.stringify(authorNames) } : {}),
      published_at: publishedAt,
      source_id: sourceId,
      source_type: typeof w.source_type === "string" ? w.source_type.slice(0, 40) : null,
      excerpt,
      state,
      url,
    },
    keys,
  };
}

function normaliseSource(raw: unknown): Record<string, unknown> | null {
  if (typeof raw !== "object" || raw === null) return null;
  const s = raw as Record<string, unknown>;
  const id = idOf(s.id, SOURCE_RE);
  if (id === null || typeof s.display_name !== "string" || s.display_name.trim() === "") return null;
  const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
  const h = num(s.h_index);
  return {
    id,
    name: s.display_name.trim().slice(0, 300),
    type: typeof s.type === "string" ? s.type.slice(0, 40) : null,
    issn_l: typeof s.issn_l === "string" ? s.issn_l.slice(0, 20) : null,
    citedness: num(s.two_yr_mean_citedness),
    h_index: h === null ? null : Math.trunc(h),
  };
}

async function readBody(request: Request): Promise<Record<string, unknown> | null> {
  try {
    const body = (await request.json()) as unknown;
    return typeof body === "object" && body !== null && !Array.isArray(body) ? (body as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

interface WeekRow {
  build_id: string;
  state: "staged" | "ready" | "failed";
}

async function weekRow(db: D1Database, weekStart: number): Promise<WeekRow | null> {
  return db.prepare("SELECT build_id, state FROM alert_weeks WHERE week_start = ?1").bind(weekStart).first<WeekRow>();
}

function intIn(value: unknown, min: number, max: number): number | null {
  return typeof value === "number" && Number.isInteger(value) && value >= min && value <= max ? value : null;
}

async function handleChunk(request: Request, db: D1Database, now: number): Promise<Response> {
  const body = await readBody(request);
  if (body === null) return fail("invalid_request");
  const weekStart = mondayMs(body.week_start);
  const buildId = body.build_id;
  const kind = body.kind;
  const total = intIn(body.total_chunks, 1, MAX_TOTAL_CHUNKS);
  const chunk = total === null ? null : intIn(body.chunk, 0, total - 1);
  if (weekStart === null || typeof buildId !== "string" || !BUILD_RE.test(buildId)) return fail("invalid_week");
  if (kind !== "works" && kind !== "sources") return fail("invalid_kind");
  if (total === null || chunk === null) return fail("invalid_chunk");
  if (!Array.isArray(body.items) || body.items.length > MAX_CHUNK_ITEMS) return fail("invalid_items");

  const rows: unknown[] = [];
  const keys: [string, string, string][] = [];
  for (const raw of body.items as unknown[]) {
    if (kind === "works") {
      const work = normaliseWork(raw);
      if (work === null) return fail("invalid_items");
      rows.push(work.row);
      keys.push(...work.keys);
    } else {
      const source = normaliseSource(raw);
      if (source === null) return fail("invalid_items");
      rows.push(source);
    }
  }

  let week = await weekRow(db, weekStart);
  if (week?.state === "ready") {
    return week.build_id === buildId ? reply({ ok: true, status: "already_published" }) : fail("week_frozen", 409);
  }
  if (week === null) {
    await db
      .prepare(
        "INSERT OR IGNORE INTO alert_weeks (week_start, build_id, checksum, expected_works, expected_keys, expected_sources, expected_chunks, state, created_at) " +
          "VALUES (?1, ?2, ?2, 0, 0, 0, 0, 'staged', ?3)",
      )
      .bind(weekStart, buildId, now)
      .run();
    week = await weekRow(db, weekStart);
  } else if (week.build_id !== buildId) {
    // A new build replaces what an earlier unpublished build staged.
    await db.batch([
      db.prepare("DELETE FROM alert_staged_chunks WHERE week_start = ?1").bind(weekStart),
      db
        .prepare("UPDATE alert_weeks SET build_id = ?2, checksum = ?2, state = 'staged' WHERE week_start = ?1 AND state != 'ready'")
        .bind(weekStart, buildId),
    ]);
    week = await weekRow(db, weekStart);
  } else if (week.state === "failed") {
    return fail("week_failed", 409);
  }
  if (week === null || week.state === "ready" || week.build_id !== buildId) return fail("week_conflict", 409);

  const rowsJson = JSON.stringify(rows);
  const checksum = await sha256Hex(rowsJson);
  const inserted = await db
    .prepare(
      "INSERT INTO alert_staged_chunks (week_start, build_id, kind, chunk_no, total_chunks, row_count, key_count, checksum, rows_json, keys_json, received_at) " +
        "VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11) ON CONFLICT DO NOTHING",
    )
    .bind(weekStart, buildId, kind, chunk, total, rows.length, keys.length, checksum, rowsJson, JSON.stringify(keys), now)
    .run();
  if (inserted.meta.changes !== 1) {
    const existing = await db
      .prepare("SELECT checksum, total_chunks FROM alert_staged_chunks WHERE week_start = ?1 AND build_id = ?2 AND kind = ?3 AND chunk_no = ?4")
      .bind(weekStart, buildId, kind, chunk)
      .first<{ checksum: string; total_chunks: number }>();
    if (existing === null || existing.checksum !== checksum || existing.total_chunks !== total) return fail("chunk_conflict", 409);
  }
  return reply({ ok: true, status: inserted.meta.changes === 1 ? "staged" : "duplicate", rows: rows.length });
}

function stagedFrom(column: string, kind: string): string {
  return `FROM alert_staged_chunks sc, json_each(sc.${column}) j WHERE sc.week_start = ?1 AND sc.build_id = ?2 AND sc.kind = '${kind}'`;
}

async function handlePublish(request: Request, db: D1Database, now: number): Promise<Response> {
  const body = await readBody(request);
  if (body === null) return fail("invalid_request");
  const weekStart = mondayMs(body.week_start);
  const buildId = body.build_id;
  const count = intIn(body.count, 0, 1_000_000);
  const sourcesCount = intIn(body.sources_count ?? 0, 0, 1_000_000);
  const status = body.status;
  const clean = (v: unknown): string | null => (typeof v === "string" && v.length <= 64 ? v : null);
  const queryVersion = clean(body.query_version);
  const taxonomyVersion = clean(body.taxonomy_version);
  if (weekStart === null || typeof buildId !== "string" || !BUILD_RE.test(buildId)) return fail("invalid_week");
  if (typeof status !== "string" || count === null || sourcesCount === null) return fail("invalid_manifest");
  if (queryVersion === null || taxonomyVersion === null) return fail("invalid_manifest");

  const week = await weekRow(db, weekStart);
  if (week?.state === "ready") {
    return week.build_id === buildId ? reply({ ok: true, status: "already_published" }) : fail("week_frozen", 409);
  }

  if (!SUCCESS_STATUSES.has(status) || (status === "empty" && count !== 0)) {
    // A partial or exhausted run never reaches readers: the week is recorded as failed, sends stay off.
    await db.batch([
      db.prepare("DELETE FROM alert_staged_chunks WHERE week_start = ?1").bind(weekStart),
      db
        .prepare(
          "INSERT INTO alert_weeks (week_start, build_id, checksum, expected_works, expected_keys, expected_sources, expected_chunks, state, created_at, feed_status) " +
            "VALUES (?1, ?2, ?2, ?3, 0, ?4, 0, 'failed', ?5, ?6) " +
            "ON CONFLICT (week_start) DO UPDATE SET build_id = ?2, checksum = ?2, state = 'failed', feed_status = ?6 WHERE alert_weeks.state != 'ready'",
        )
        .bind(weekStart, buildId, count, sourcesCount, now, status.slice(0, 20)),
    ]);
    console.error("alerts feed not published", JSON.stringify({ status: status.slice(0, 20), count }));
    return fail("feed_not_complete", 422);
  }
  if (week !== null && week.build_id !== buildId) return fail("chunks_missing", 409);

  const meta = await db
    .prepare("SELECT kind, chunk_no, total_chunks, row_count, key_count FROM alert_staged_chunks WHERE week_start = ?1 AND build_id = ?2")
    .bind(weekStart, buildId)
    .all<{ kind: string; chunk_no: number; total_chunks: number; row_count: number; key_count: number }>();
  let keyTotal = 0;
  for (const [kind, expectedRows] of [
    ["works", count],
    ["sources", sourcesCount],
  ] as const) {
    const chunks = meta.results.filter((c) => c.kind === kind);
    const total = chunks[0]?.total_chunks ?? 0;
    const numbers = new Set(chunks.map((c) => c.chunk_no));
    const consistent = chunks.every((c) => c.total_chunks === total);
    const complete = total === chunks.length && numbers.size === total && [...numbers].every((n) => n >= 0 && n < total);
    if (!consistent || !complete) return fail("chunks_missing", 409);
    if (chunks.reduce((sum, c) => sum + c.row_count, 0) !== expectedRows) return fail("count_mismatch", 409);
    if (kind === "works") keyTotal = chunks.reduce((sum, c) => sum + c.key_count, 0);
  }

  await db.batch([
    db
      .prepare(
        "INSERT INTO alert_weeks (week_start, build_id, checksum, expected_works, expected_keys, expected_sources, expected_chunks, state, created_at, ready_at, query_version, taxonomy_version, feed_status) " +
          "VALUES (?1, ?2, ?2, ?3, ?4, ?5, ?6, 'ready', ?7, ?7, ?8, ?9, ?10) " +
          "ON CONFLICT (week_start) DO UPDATE SET state = 'ready', ready_at = ?7, expected_works = ?3, expected_keys = ?4, expected_sources = ?5, " +
          "expected_chunks = ?6, query_version = ?8, taxonomy_version = ?9, feed_status = ?10 WHERE alert_weeks.state != 'ready'",
      )
      .bind(weekStart, buildId, count, keyTotal, sourcesCount, meta.results.length, now, queryVersion, taxonomyVersion, status),
    db
      .prepare(
        "INSERT OR IGNORE INTO alert_works (week_start, work_id, title, author_names_json, published_at, source_id, source_type, abstract_excerpt, abstract_state, url) " +
          "SELECT sc.week_start, json_extract(j.value, '$.id'), json_extract(j.value, '$.title'), COALESCE(json_extract(j.value, '$.author_names_json'), '[]'), " +
          "json_extract(j.value, '$.published_at'), json_extract(j.value, '$.source_id'), json_extract(j.value, '$.source_type'), json_extract(j.value, '$.excerpt'), " +
          `json_extract(j.value, '$.state'), json_extract(j.value, '$.url') ${stagedFrom("rows_json", "works")}`,
      )
      .bind(weekStart, buildId),
    db
      .prepare(
        "INSERT OR IGNORE INTO alert_work_keys (week_start, work_id, kind, value) " +
          `SELECT sc.week_start, json_extract(j.value, '$[0]'), json_extract(j.value, '$[1]'), json_extract(j.value, '$[2]') ${stagedFrom("keys_json", "works")}`,
      )
      .bind(weekStart, buildId),
    db
      .prepare(
        "INSERT OR IGNORE INTO alert_week_sources (week_start, source_id, name, type, issn_l, two_yr_mean_citedness, h_index) " +
          "SELECT sc.week_start, json_extract(j.value, '$.id'), json_extract(j.value, '$.name'), json_extract(j.value, '$.type'), " +
          `json_extract(j.value, '$.issn_l'), json_extract(j.value, '$.citedness'), json_extract(j.value, '$.h_index') ${stagedFrom("rows_json", "sources")}`,
      )
      .bind(weekStart, buildId),
    db.prepare("DELETE FROM alert_staged_chunks WHERE week_start = ?1").bind(weekStart),
  ]);
  return reply({ ok: true, status: "published", works: count, sources: sourcesCount });
}

/** Routes /alerts/feed/*. The caller checked that ALERTS_DB is bound; this is open before ALERTS_OPEN, behind the secret. */
export async function handleAlertsFeed(request: Request, url: URL, env: Env, db: D1Database, now: number): Promise<Response> {
  if (!(await authorised(request, env))) return fail("unauthorized", 401);
  if (request.method !== "POST") return fail("method_not_allowed", 405);
  switch (url.pathname) {
    case "/alerts/feed/chunk":
      return handleChunk(request, db, now);
    case "/alerts/feed/publish":
      return handlePublish(request, db, now);
    default:
      return fail("not_found", 404);
  }
}
