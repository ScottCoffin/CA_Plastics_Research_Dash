import type { Ctx } from "./auth";
import { isPilotReader } from "./alerts_pilot";
import { PENDING_RETENTION_MS, SUPPRESSION_RETENTION_MS } from "./alerts_purge";
import { keyedHash, randomHex, randomToken, sha256Hex } from "./crypto";
import { alertsAreOpen, requireSecret, type Env } from "./env";
import { json } from "./http";
import { chooseSender } from "./mail";
import { transactionalMailHtml } from "./templates";
import { verifyTurnstile } from "./turnstile";

/**
 * ALERTS-GLOBAL slice 2: subscriptions and privacy (docs/ALERTS_GLOBAL_DESIGN.md sections 2, 5, 6).
 * Everything here talks to the dedicated ALERTS_DB.
 * Emails are never logged. Tokens are random, stored only as SHA-256 hashes, with purpose and expiry.
 */

export const CONSENT_VERSION = "2026-11-v1";
export const LIMITS = {
  rules: 5,
  topics: 3,
  places: 10,
  followsPerKind: 10,
  exclusions: 20,
} as const;
const DAY_MS = 24 * 60 * 60 * 1000;
const HOUR_MS = 60 * 60 * 1000;
const MANAGE_TTL_MS = HOUR_MS;
const DEFAULT_DAILY_CEILING = 20;
const DEFAULT_READER_CAP = 80;
const DEFAULT_INTAKE_RESERVE = 10;
/** Hard D1 limit: confirmation and recovery requests per address per UTC day. */
const ADDRESS_PER_DAY = 2;
/** Coarse client limit: attempts per hour per daily keyed client hash. */
const CLIENT_PER_HOUR = 5;
const MAX_CITEDNESS = 1000;

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TOKEN_RE = /^[A-Za-z0-9_-]{43}$/;
const TOPIC_RE = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/;
const PLACE_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const AUTHOR_RE = /^A\d{1,15}$/;
const INSTITUTION_RE = /^I\d{1,15}$/;
const SOURCE_RE = /^S\d{1,15}$/;

export type TokenPurpose = "confirm" | "manage" | "unsubscribe";

export interface Preferences {
  rules: { allTopics: boolean; topics: string[]; places: string[] }[];
  follows: { authors: string[]; institutions: string[] };
  journal: { excludeSources: string[]; minCitedness: number | null };
}

type Parsed = { ok: true; prefs: Preferences } | { ok: false; error: string };

const NO_REFERRER = { "Referrer-Policy": "no-referrer" };
const reply = (body: unknown, status = 200): Response => json(body, status, NO_REFERRER);
const bad = (error: string): Response => reply({ ok: false, error }, 400);

function stringList(value: unknown): string[] | null {
  if (!Array.isArray(value)) return null;
  const out: string[] = [];
  for (const item of value) {
    if (typeof item !== "string") return null;
    out.push(item.trim());
  }
  return out;
}

/** Accepts "A123" or an OpenAlex URL; returns the bare ID or null. */
function openAlexId(raw: string, re: RegExp): string | null {
  const id = raw.replace(/^https?:\/\/openalex\.org\//i, "").toUpperCase();
  return re.test(id) ? id : null;
}

/** Validates and normalises submitted choices and enforces the owner-approved limits. */
export function parsePreferences(input: { rules?: unknown; follows?: unknown; journal?: unknown }): Parsed {
  const rulesIn = input.rules === undefined ? [] : input.rules;
  if (!Array.isArray(rulesIn)) return { ok: false, error: "invalid_rules" };
  const rules: Preferences["rules"] = [];
  for (const raw of rulesIn as unknown[]) {
    if (typeof raw !== "object" || raw === null) return { ok: false, error: "invalid_rules" };
    const r = raw as { topics?: unknown; places?: unknown };
    let allTopics = false;
    let topics: string[] = [];
    if (r.topics === "all") allTopics = true;
    else {
      const list = stringList(r.topics);
      if (list === null || list.some((t) => !TOPIC_RE.test(t))) return { ok: false, error: "invalid_topics" };
      topics = [...new Set(list)];
      if (topics.length === 0) return { ok: false, error: "invalid_topics" };
      if (topics.length > LIMITS.topics) return { ok: false, error: "too_many_topics" };
    }
    const placeList = stringList(r.places);
    if (placeList === null || placeList.some((p) => !PLACE_RE.test(p))) return { ok: false, error: "invalid_places" };
    const places = [...new Set(placeList)];
    if (places.length === 0) return { ok: false, error: "invalid_places" };
    if (places.length > LIMITS.places) return { ok: false, error: "too_many_places" };
    rules.push({ allTopics, topics, places });
  }
  if (rules.length > LIMITS.rules) return { ok: false, error: "too_many_rules" };

  const f = (input.follows ?? {}) as { authors?: unknown; institutions?: unknown };
  if (typeof f !== "object" || f === null) return { ok: false, error: "invalid_follows" };
  const follows = { authors: [] as string[], institutions: [] as string[] };
  for (const [key, re, field] of [
    ["authors", AUTHOR_RE, "authors"],
    ["institutions", INSTITUTION_RE, "institutions"],
  ] as const) {
    const list = f[key] === undefined ? [] : stringList(f[key]);
    if (list === null) return { ok: false, error: "invalid_follows" };
    const ids: string[] = [];
    for (const item of list) {
      const id = openAlexId(item, re);
      if (id === null) return { ok: false, error: "invalid_follows" };
      ids.push(id);
    }
    follows[field] = [...new Set(ids)];
    if (follows[field].length > LIMITS.followsPerKind) return { ok: false, error: "too_many_follows" };
  }

  const j = (input.journal ?? {}) as { excludeSources?: unknown; minCitedness?: unknown };
  if (typeof j !== "object" || j === null) return { ok: false, error: "invalid_journal" };
  const exclList = j.excludeSources === undefined ? [] : stringList(j.excludeSources);
  if (exclList === null) return { ok: false, error: "invalid_journal" };
  const excludeSources: string[] = [];
  for (const item of exclList) {
    const id = openAlexId(item, SOURCE_RE);
    if (id === null) return { ok: false, error: "invalid_journal" };
    excludeSources.push(id);
  }
  const uniqueSources = [...new Set(excludeSources)];
  if (uniqueSources.length > LIMITS.exclusions) return { ok: false, error: "too_many_exclusions" };
  let minCitedness: number | null = null;
  if (j.minCitedness !== undefined && j.minCitedness !== null) {
    if (typeof j.minCitedness !== "number" || !Number.isFinite(j.minCitedness) || j.minCitedness < 0 || j.minCitedness > MAX_CITEDNESS) {
      return { ok: false, error: "invalid_journal" };
    }
    minCitedness = j.minCitedness;
  }

  if (rules.length === 0 && follows.authors.length === 0 && follows.institutions.length === 0) {
    return { ok: false, error: "empty_preferences" };
  }
  return { ok: true, prefs: { rules, follows, journal: { excludeSources: uniqueSources, minCitedness } } };
}

/** Insert each kind of preference in one query, including when every choice is used. */
function writePreferences(db: D1Database, subscriberId: string, prefs: Preferences): D1PreparedStatement[] {
  const insert = (table: string, columns: string[], rows: (string | number | null)[][]): D1PreparedStatement => {
    const fields = columns.map((_, index) => `json_extract(value, '$[${index}]')`);
    return db.prepare(
      `INSERT INTO ${table} (${columns.join(", ")}) SELECT ${fields.join(", ")} FROM json_each(?1) ` +
        "WHERE EXISTS (SELECT 1 FROM alert_subscribers WHERE id = ?2)",
    ).bind(JSON.stringify(rows), subscriberId);
  };
  const rules = prefs.rules.map((rule, position) => ({ ...rule, position, id: randomHex(16) }));
  return [
    insert("alert_rules", ["id", "subscriber_id", "position", "all_topics"],
      rules.map((rule) => [rule.id, subscriberId, rule.position, rule.allTopics ? 1 : 0])),
    insert("alert_rule_topics", ["rule_id", "topic_id"], rules.flatMap((rule) => rule.topics.map((topic) => [rule.id, topic]))),
    insert("alert_rule_places", ["rule_id", "place_key"], rules.flatMap((rule) => rule.places.map((place) => [rule.id, place]))),
    insert("alert_follows", ["subscriber_id", "kind", "entity_id"], [
      ...prefs.follows.authors.map((id) => [subscriberId, "author", id]),
      ...prefs.follows.institutions.map((id) => [subscriberId, "institution", id]),
    ]),
    insert("alert_journal_filters", ["subscriber_id", "min_two_yr_mean_citedness"], [[subscriberId, prefs.journal.minCitedness]]),
    insert("alert_journal_exclusions", ["subscriber_id", "source_id"], prefs.journal.excludeSources.map((id) => [subscriberId, id])),
  ];
}

async function readPreferences(db: D1Database, subscriberId: string): Promise<Preferences> {
  const rules = await db
    .prepare("SELECT id, all_topics FROM alert_rules WHERE subscriber_id = ?1 ORDER BY position")
    .bind(subscriberId)
    .all<{ id: string; all_topics: number }>();
  const outRules: Preferences["rules"] = [];
  for (const r of rules.results) {
    const topics = await db.prepare("SELECT topic_id FROM alert_rule_topics WHERE rule_id = ?1 ORDER BY topic_id").bind(r.id).all<{ topic_id: string }>();
    const places = await db.prepare("SELECT place_key FROM alert_rule_places WHERE rule_id = ?1 ORDER BY place_key").bind(r.id).all<{ place_key: string }>();
    outRules.push({ allTopics: r.all_topics === 1, topics: topics.results.map((t) => t.topic_id), places: places.results.map((p) => p.place_key) });
  }
  const follows = await db
    .prepare("SELECT kind, entity_id FROM alert_follows WHERE subscriber_id = ?1 ORDER BY entity_id")
    .bind(subscriberId)
    .all<{ kind: string; entity_id: string }>();
  const filter = await db
    .prepare("SELECT min_two_yr_mean_citedness AS m FROM alert_journal_filters WHERE subscriber_id = ?1")
    .bind(subscriberId)
    .first<{ m: number | null }>();
  const excl = await db
    .prepare("SELECT source_id FROM alert_journal_exclusions WHERE subscriber_id = ?1 ORDER BY source_id")
    .bind(subscriberId)
    .all<{ source_id: string }>();
  return {
    rules: outRules,
    follows: {
      authors: follows.results.filter((f) => f.kind === "author").map((f) => f.entity_id),
      institutions: follows.results.filter((f) => f.kind === "institution").map((f) => f.entity_id),
    },
    journal: { excludeSources: excl.results.map((e) => e.source_id), minCitedness: filter?.m ?? null },
  };
}

// ---- tokens, quota, rate windows ----

/** Creates a random token (returned once, never stored) and its hashed row. Exported for slice 3 digests and tests. */
export async function issueAlertToken(
  db: D1Database,
  subscriberId: string,
  purpose: TokenPurpose,
  now: number,
  ttlMs: number,
): Promise<{ token: string; statement: D1PreparedStatement }> {
  const token = randomToken(32);
  const statement = db
    .prepare("INSERT INTO alert_tokens (token_hash, subscriber_id, purpose, created_at, expires_at) VALUES (?1, ?2, ?3, ?4, ?5)")
    .bind(await sha256Hex(token), subscriberId, purpose, now, now + ttlMs);
  return { token, statement };
}

function nonnegativeInteger(value: string | undefined, fallback: number): number {
  const trimmed = value?.trim() ?? "";
  const parsed = Number(trimmed);
  return /^\d+$/.test(trimmed) && Number.isSafeInteger(parsed) ? parsed : fallback;
}

function readerCap(env: Env): number {
  return nonnegativeInteger(env.ALERTS_READER_CAP, DEFAULT_READER_CAP);
}

function dailyMailCeiling(env: Env): number {
  const ceiling = Number.parseInt(env.ALERTS_MAIL_DAILY_CEILING ?? "", 10);
  return Number.isFinite(ceiling) ? ceiling : DEFAULT_DAILY_CEILING;
}

function mailQuotaReservation(db: D1Database, now: number, ceiling: number, tokenHash: string | null): D1PreparedStatement {
  return db.prepare(
    "INSERT INTO alert_quota (kind, period, used, updated_at) SELECT 'mail_day', ?1, 1, ?2 " +
      "WHERE ?3 > 0 AND (?4 IS NULL OR EXISTS (SELECT 1 FROM alert_tokens WHERE token_hash = ?4)) " +
      "ON CONFLICT (kind, period) DO UPDATE SET used = used + 1, updated_at = ?2 WHERE used < ?3 RETURNING used",
  ).bind(Math.floor(now / DAY_MS), now, ceiling, tokenHash);
}

/** Atomically reserves one recovery mail, which can use the full daily quota. */
export async function reserveMailQuota(env: Env, db: D1Database, now: number): Promise<boolean> {
  const row = await mailQuotaReservation(db, now, dailyMailCeiling(env), null).first<{ used: number }>();
  return row !== null;
}

async function bump(db: D1Database, bucket: string, windowMs: number, now: number): Promise<number> {
  const expires = (Math.floor(now / windowMs) + 1) * windowMs;
  const row = await db
    .prepare(
      "INSERT INTO alert_rate_windows (bucket, count, expires_at) VALUES (?1, 1, ?2) " +
        "ON CONFLICT (bucket) DO UPDATE SET count = count + 1 RETURNING count",
    )
    .bind(`${bucket}:${Math.floor(now / windowMs)}`, expires)
    .first<{ count: number }>();
  return row?.count ?? Number.POSITIVE_INFINITY;
}

/** Counts every request (eligible or not) so limits reveal nothing about an address. True while within both limits. */
async function withinAlertLimits(db: D1Database, key: string, emailHash: string, ip: string | null, now: number): Promise<boolean> {
  await db.prepare("DELETE FROM alert_rate_windows WHERE expires_at < ?1").bind(now).run();
  const day = Math.floor(now / DAY_MS);
  const clientKey = await keyedHash(key, `alerts-ip:${day}`, ip ?? "unknown");
  const addr = await bump(db, `addr:${emailHash}`, DAY_MS, now);
  const client = await bump(db, `ip:${clientKey}`, HOUR_MS, now);
  return addr <= ADDRESS_PER_DAY && client <= CLIENT_PER_HOUR;
}

/** True when a hard bounce or complaint suppression is current. Voluntary unsubscribe does not block fresh consent. */
async function isBlocked(db: D1Database, emailHash: string, now: number): Promise<boolean> {
  const row = await db
    .prepare("SELECT 1 AS x FROM alert_suppressions WHERE address_hash = ?1 AND reason IN ('hard_bounce', 'complaint') AND expires_at > ?2")
    .bind(emailHash, now)
    .first();
  return row !== null;
}

async function sendMail(env: Env, to: string, subject: string, text: string, heading: string, buttonLabel: string, link: string): Promise<void> {
  try {
    await chooseSender(env).send({
      to,
      subject,
      text,
      html: transactionalMailHtml({ text, heading, preheader: subject, buttonLabel, mainUrl: link }),
    });
  } catch (err) {
    // Class only; never the address, link or provider body.
    console.error("alerts mail failed", err instanceof Error ? err.name : "unknown");
  }
}

async function dispatchMail(executionCtx: ExecutionContext | undefined, send: () => Promise<void>): Promise<void> {
  if (executionCtx === undefined) return send();
  // Start the provider call in a later task so it cannot delay the response.
  executionCtx.waitUntil(scheduler.wait(0).then(send));
}

async function readBody(request: Request): Promise<Record<string, unknown> | null> {
  try {
    const body = (await request.json()) as unknown;
    return typeof body === "object" && body !== null && !Array.isArray(body) ? (body as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

export function normalizeAlertEmail(value: unknown): string | null {
  const email = typeof value === "string" ? value.trim().toLowerCase() : "";
  return email && email.length <= 254 && EMAIL_RE.test(email) ? email : null;
}

async function botCheck(env: Env, request: Request, body: Record<string, unknown>, action: string): Promise<boolean> {
  const token = typeof body.turnstileToken === "string" ? body.turnstileToken.slice(0, 2048) : "";
  const hostnames = (env.ALERTS_TURNSTILE_HOSTNAMES ?? "plastiverse.live").split(",").map((host) => host.trim()).filter(Boolean);
  return verifyTurnstile(env.TURNSTILE_SECRET, token, request.headers.get("CF-Connecting-IP"), { hostnames, action });
}

// ---- handlers ----

const ACCEPTED = { ok: true, status: "check_inbox" } as const;
const SIGNUPS_PAUSED = { ok: false, error: "signups_paused" } as const;
const OCCUPIES_SPOT = "state = 'active' OR (state = 'pending' AND created_at > ?1)";

export async function handleAlertsStatus(env: Env, now: number): Promise<Response> {
  const db = env.ALERTS_DB;
  if (db === undefined || !alertsAreOpen(env)) return reply({ ok: true, open: false, paused: false });
  if (env.ALERTS_SIGNUPS_PAUSED === "true") return reply({ ok: true, open: true, paused: true });
  const row = await db.prepare(`SELECT COUNT(*) >= ?2 AS full FROM alert_subscribers WHERE ${OCCUPIES_SPOT}`)
    .bind(now - PENDING_RETENTION_MS, readerCap(env)).first<{ full: number }>();
  return reply({ ok: true, open: true, paused: row?.full === 1 });
}

/** A failed attempt commits neither a new enrollment nor a mail reservation. A pending retry keeps its original choices. */
async function reserveSignup(
  env: Env, db: D1Database, now: number, emailHash: string, email: string, prefs: Preferences,
): Promise<{ token: string } | "paused" | "busy" | "duplicate"> {
  const id = randomHex(16);
  const token = randomToken(32);
  const tokenHash = await sha256Hex(token);
  const intakeCeiling = dailyMailCeiling(env) - nonnegativeInteger(env.ALERTS_INTAKE_RESERVE, DEFAULT_INTAKE_RESERVE);
  const cutoff = now - PENDING_RETENTION_MS;
  // Leaving out the candidate ID lets the same check be used before and after its insert.
  const gate = `SELECT CASE
    WHEN (SELECT COUNT(*) FROM alert_subscribers WHERE (${OCCUPIES_SPOT}) AND id <> ?3) >= ?2 THEN 'paused'
    WHEN EXISTS (SELECT 1 FROM alert_subscribers WHERE email_hash = ?4 AND state = 'active')
      OR EXISTS (SELECT 1 FROM alert_suppressions WHERE address_hash = ?4 AND reason IN ('hard_bounce', 'complaint') AND expires_at > ?5)
      THEN 'duplicate'
    WHEN COALESCE((SELECT used FROM alert_quota WHERE kind = 'mail_day' AND period = ?6), 0) >= ?7 THEN 'busy'
    ELSE 'ready' END`;
  const bindings = [cutoff, readerCap(env), id, emailHash, now, Math.floor(now / DAY_MS), intakeCeiling] as const;
  const [, , issued, declined] = await db.batch([
    // Expire old holds in the same batch so they cannot be confirmed after their slots are reused.
    db.prepare("DELETE FROM alert_subscribers WHERE state = 'pending' AND created_at <= ?1").bind(cutoff),
    db.prepare(
      "INSERT INTO alert_subscribers (id, email_hash, email, state, preference_revision, created_at, updated_at) " +
        `SELECT ?3, ?4, ?8, 'pending', 1, ?5, ?5 WHERE (${gate}) = 'ready' ON CONFLICT (email_hash) DO NOTHING`,
    ).bind(...bindings, email),
    db.prepare(
      "INSERT INTO alert_tokens (token_hash, subscriber_id, purpose, created_at, expires_at) " +
        "SELECT ?8, s.id, 'confirm', ?5, s.created_at + ?9 FROM alert_subscribers s " +
        `WHERE s.email_hash = ?4 AND s.state = 'pending' AND (s.id = ?3 OR (${gate}) = 'ready')`,
    ).bind(...bindings, tokenHash, PENDING_RETENTION_MS),
    db.prepare(`SELECT (${gate}) AS state WHERE NOT EXISTS (SELECT 1 FROM alert_tokens WHERE token_hash = ?8)`)
      .bind(...bindings, tokenHash),
    mailQuotaReservation(db, now, intakeCeiling, tokenHash),
    ...writePreferences(db, id, prefs),
  ]);
  if (issued.meta.changes === 1) return { token };
  const state = (declined.results[0] as { state: string } | undefined)?.state;
  return state === "paused" || state === "busy" ? state : "duplicate";
}

export async function handleSubscribe(request: Request, env: Env, db: D1Database, ctx: Ctx, executionCtx?: ExecutionContext): Promise<Response> {
  const body = await readBody(request);
  if (body === null) return bad("invalid_request");
  const email = normalizeAlertEmail(body.email);
  if (email === null) return bad("invalid_email");
  if (body.consent !== true) return bad("consent_required");
  const parsed = parsePreferences(body as { rules?: unknown; follows?: unknown; journal?: unknown });
  if (!parsed.ok) return bad(parsed.error);
  if (!(await botCheck(env, request, body, "alerts_subscribe"))) return reply({ ok: false, error: "bot_check_failed" }, 403);
  const pilot = env.ALERTS_OPEN === "pilot";
  if (pilot && !(await isPilotReader(env, email))) return reply(ACCEPTED);
  if (env.ALERTS_SIGNUPS_PAUSED === "true") {
    // Keep pilot membership private even when no enrollments can be accepted.
    return pilot ? reply(ACCEPTED) : reply(SIGNUPS_PAUSED, 503);
  }

  const key = requireSecret(env.ALERTS_HASH_KEY, "ALERTS_HASH_KEY");
  const emailHash = await keyedHash(key, "alerts-email", email);
  if (!(await withinAlertLimits(db, key, emailHash, request.headers.get("CF-Connecting-IP"), ctx.now))) {
    return pilot ? reply(ACCEPTED) : reply({ ok: false, error: "rate_limited" }, 429);
  }
  const reserved = await reserveSignup(env, db, ctx.now, emailHash, email, parsed.prefs);
  if (typeof reserved === "string") {
    if (pilot || reserved === "duplicate") return reply(ACCEPTED);
    if (reserved === "paused") return reply(SIGNUPS_PAUSED, 503);
    return reply({ ok: false, error: "alerts_busy" }, 503);
  }

  const link = `${env.SITE_ORIGIN}/updates/confirm?token=${reserved.token}`;
  const text =
    "Confirm that you want weekly research updates from Plastiverse Live within 48 hours of signing up. Use this link once:\n\n" +
    `${link}\n\nNothing is sent until you confirm. If you did not ask for this, ignore this message.`;
  await dispatchMail(executionCtx, () => sendMail(env, email, "Confirm your Plastiverse research updates", text, "Confirm your updates", "Confirm updates", link));
  return reply(ACCEPTED);
}

function validToken(raw: unknown): string | null {
  return typeof raw === "string" && TOKEN_RE.test(raw) ? raw : null;
}

async function confirmableEmail(db: D1Database, hash: string, now: number): Promise<string | null> {
  return db.prepare(
    "SELECT s.email AS email FROM alert_tokens t JOIN alert_subscribers s ON s.id = t.subscriber_id " +
      "WHERE t.token_hash = ?1 AND t.purpose = 'confirm' AND t.consumed_at IS NULL AND t.expires_at > ?2 " +
      "AND (s.state = 'active' OR s.created_at > ?3)",
  ).bind(hash, now, now - PENDING_RETENTION_MS).first<string>("email");
}

/** POST /alerts/confirm/preview reads the link without spending it. */
export async function handleConfirmPreview(request: Request, env: Env, db: D1Database, ctx: Ctx): Promise<Response> {
  const token = validToken((await readBody(request))?.token);
  const email = token === null ? null : await confirmableEmail(db, await sha256Hex(token), ctx.now);
  const valid = email !== null && (env.ALERTS_OPEN !== "pilot" || await isPilotReader(env, email));
  return reply({ ok: true, valid, action: "post_to_confirm" });
}

export async function handleConfirm(request: Request, env: Env, db: D1Database, ctx: Ctx): Promise<Response> {
  const token = validToken((await readBody(request))?.token);
  if (token === null) return bad("invalid_token");
  const hash = await sha256Hex(token);
  if (env.ALERTS_OPEN === "pilot") {
    const email = await confirmableEmail(db, hash, ctx.now);
    if (email === null || !(await isPilotReader(env, email))) return bad("invalid_token");
  }
  const owner = "(SELECT subscriber_id FROM alert_tokens WHERE token_hash = ?2 AND purpose = 'confirm' AND consumed_at = ?1)";
  const results = await db.batch([
    db
      .prepare(
        "UPDATE alert_tokens SET consumed_at = ?1 WHERE token_hash = ?2 AND purpose = 'confirm' AND consumed_at IS NULL AND expires_at > ?1 " +
          "AND EXISTS (SELECT 1 FROM alert_subscribers WHERE id = subscriber_id AND (state = 'active' OR created_at > ?3))",
      )
      .bind(ctx.now, hash, ctx.now - PENDING_RETENTION_MS),
    db
      .prepare(`UPDATE alert_subscribers SET state = 'active', consent_version = ?3, consented_at = ?1, updated_at = ?1 WHERE state = 'pending' AND id = ${owner}`)
      .bind(ctx.now, hash, CONSENT_VERSION),
    // Fresh consent clears an earlier voluntary unsubscribe record for this address.
    db
      .prepare(`DELETE FROM alert_suppressions WHERE reason = 'unsubscribe' AND address_hash = (SELECT email_hash FROM alert_subscribers WHERE id = ${owner})`)
      .bind(ctx.now, hash),
  ]);
  if (results[0].meta.changes !== 1) return bad("invalid_token");
  return reply({ ok: true, state: "active" });
}

export async function handleRecover(request: Request, env: Env, db: D1Database, ctx: Ctx, executionCtx?: ExecutionContext): Promise<Response> {
  const body = await readBody(request);
  if (body === null) return bad("invalid_request");
  const email = normalizeAlertEmail(body.email);
  if (email === null) return bad("invalid_email");
  if (!(await botCheck(env, request, body, "alerts_recover"))) return reply({ ok: false, error: "bot_check_failed" }, 403);
  const key = requireSecret(env.ALERTS_HASH_KEY, "ALERTS_HASH_KEY");
  const emailHash = await keyedHash(key, "alerts-email", email);
  const accepted = { ok: true, status: "check_inbox_if_subscribed" };
  if (!(await withinAlertLimits(db, key, emailHash, request.headers.get("CF-Connecting-IP"), ctx.now))) {
    // Pilot sign-up only uses rate windows for invited addresses. Keep recovery from exposing that difference.
    return env.ALERTS_OPEN === "pilot" ? reply(accepted) : reply({ ok: false, error: "rate_limited" }, 429);
  }
  if (await isBlocked(db, emailHash, ctx.now)) return reply(accepted);
  const sub = await db
    .prepare("SELECT id FROM alert_subscribers WHERE email_hash = ?1 AND state = 'active'")
    .bind(emailHash)
    .first<{ id: string }>();
  if (sub === null) return reply(accepted);
  if (!(await reserveMailQuota(env, db, ctx.now))) return reply(accepted);
  const { token, statement } = await issueAlertToken(db, sub.id, "manage", ctx.now, MANAGE_TTL_MS);
  await statement.run();
  const link = `${env.SITE_ORIGIN}/updates/manage?token=${token}`;
  const text = `Manage your Plastiverse research updates (valid 1 hour):\n\n${link}\n\nIf you did not ask for this, ignore this message.`;
  await dispatchMail(executionCtx, () => sendMail(env, email, "Manage your Plastiverse research updates", text, "Manage your updates", "Manage updates", link));
  return reply(accepted);
}

async function manageSubscriber(db: D1Database, token: string, now: number): Promise<{ hash: string; subscriberId: string } | null> {
  const hash = await sha256Hex(token);
  const row = await db
    .prepare(
      "SELECT t.subscriber_id AS id FROM alert_tokens t JOIN alert_subscribers s ON s.id = t.subscriber_id " +
        "WHERE t.token_hash = ?1 AND t.purpose = 'manage' AND t.consumed_at IS NULL AND t.expires_at > ?2 AND s.state = 'active'",
    )
    .bind(hash, now)
    .first<{ id: string }>();
  return row === null ? null : { hash, subscriberId: row.id };
}

/** POST /alerts/settings/preview reads the current choices without spending the token. */
export async function handleGetSettings(request: Request, db: D1Database, ctx: Ctx): Promise<Response> {
  const token = validToken((await readBody(request))?.token);
  const found = token === null ? null : await manageSubscriber(db, token, ctx.now);
  if (found === null) return bad("invalid_token");
  const rev = await db
    .prepare("SELECT preference_revision AS r FROM alert_subscribers WHERE id = ?1")
    .bind(found.subscriberId)
    .first<{ r: number }>();
  return reply({ ok: true, preferenceRevision: rev?.r ?? 1, preferences: await readPreferences(db, found.subscriberId) });
}

/** POST /alerts/settings: consumes the manage token, replaces every choice atomically, returns a fresh token. */
export async function handleSetSettings(request: Request, db: D1Database, ctx: Ctx): Promise<Response> {
  const body = await readBody(request);
  if (body === null) return bad("invalid_request");
  const token = validToken(body.token);
  if (token === null) return bad("invalid_token");
  const parsed = parsePreferences(body as { rules?: unknown; follows?: unknown; journal?: unknown });
  if (!parsed.ok) return bad(parsed.error);
  const found = await manageSubscriber(db, token, ctx.now);
  if (found === null) return bad("invalid_token");
  const claimed = await db
    .prepare("UPDATE alert_tokens SET consumed_at = ?1 WHERE token_hash = ?2 AND purpose = 'manage' AND consumed_at IS NULL AND expires_at > ?1")
    .bind(ctx.now, found.hash)
    .run();
  if (claimed.meta.changes !== 1) return bad("invalid_token");
  const next = await issueAlertToken(db, found.subscriberId, "manage", ctx.now, MANAGE_TTL_MS);
  const id = found.subscriberId;
  await db.batch([
    db.prepare("DELETE FROM alert_rules WHERE subscriber_id = ?1").bind(id),
    db.prepare("DELETE FROM alert_follows WHERE subscriber_id = ?1").bind(id),
    db.prepare("DELETE FROM alert_journal_filters WHERE subscriber_id = ?1").bind(id),
    db.prepare("DELETE FROM alert_journal_exclusions WHERE subscriber_id = ?1").bind(id),
    ...writePreferences(db, id, parsed.prefs),
    db.prepare("UPDATE alert_subscribers SET preference_revision = preference_revision + 1, updated_at = ?2 WHERE id = ?1").bind(id, ctx.now),
    next.statement,
  ]);
  const rev = await db.prepare("SELECT preference_revision AS r FROM alert_subscribers WHERE id = ?1").bind(id).first<{ r: number }>();
  return reply({ ok: true, preferenceRevision: rev?.r ?? 1, token: next.token });
}

/** GET /alerts/unsubscribe: shows nothing and changes nothing (the stop button POSTs). */
export function handleUnsubscribePreview(): Response {
  return reply({ ok: true, action: "post_to_unsubscribe" });
}

/**
 * POST /alerts/unsubscribe?token= (RFC 8058 one-click or the stop button). Erases the subscriber and, by cascade,
 * every child row, then keeps only a keyed-hash suppression. Safe to repeat: an unknown or used link answers 200.
 */
export async function handleUnsubscribe(request: Request, url: URL, db: D1Database, ctx: Ctx): Promise<Response> {
  const contentType = request.headers.get("Content-Type") ?? "";
  const body = contentType.includes("json") ? await readBody(request) : null;
  const token = validToken(url.searchParams.get("token") ?? body?.token);
  if (token === null) return bad("invalid_token");
  const row = await db
    .prepare(
      "SELECT s.id AS id, s.email_hash AS email_hash FROM alert_tokens t JOIN alert_subscribers s ON s.id = t.subscriber_id " +
        "WHERE t.token_hash = ?1 AND (t.purpose = 'unsubscribe' OR " +
        // A live settings link can also stop updates, so erasure never waits for a digest.
        "(t.purpose = 'manage' AND t.consumed_at IS NULL AND t.expires_at > ?2))",
    )
    .bind(await sha256Hex(token), ctx.now)
    .first<{ id: string; email_hash: string }>();
  if (row !== null) {
    await db.batch([
      db
        .prepare(
          "INSERT INTO alert_suppressions (address_hash, reason, created_at, expires_at) VALUES (?1, 'unsubscribe', ?2, ?3) " +
            "ON CONFLICT (address_hash) DO UPDATE SET created_at = excluded.created_at, expires_at = excluded.expires_at " +
            "WHERE alert_suppressions.reason = 'unsubscribe'",
        )
        .bind(row.email_hash, ctx.now, ctx.now + SUPPRESSION_RETENTION_MS),
      db.prepare("DELETE FROM alert_subscribers WHERE id = ?1").bind(row.id),
    ]);
  }
  return reply({ ok: true, status: "unsubscribed" });
}

/** Routes /alerts/*. The caller has already checked the ALERTS_DB guard. Returns null for unknown paths. */
export async function handleAlerts(request: Request, url: URL, env: Env, db: D1Database, ctx: Ctx, executionCtx?: ExecutionContext): Promise<Response | null> {
  const method = request.method;
  const notAllowed = (): Response => reply({ ok: false, error: "method_not_allowed" }, 405);
  const gone = (): Response => reply({ ok: false, error: "gone" }, 410);
  switch (url.pathname) {
    case "/alerts/subscribe":
      return method === "POST" ? handleSubscribe(request, env, db, ctx, executionCtx) : notAllowed();
    case "/alerts/confirm/preview":
      return method === "POST" ? handleConfirmPreview(request, env, db, ctx) : notAllowed();
    case "/alerts/confirm":
      if (method === "GET") return gone();
      return method === "POST" ? handleConfirm(request, env, db, ctx) : notAllowed();
    case "/alerts/recover":
      return method === "POST" ? handleRecover(request, env, db, ctx, executionCtx) : notAllowed();
    case "/alerts/settings/preview":
      return method === "POST" ? handleGetSettings(request, db, ctx) : notAllowed();
    case "/alerts/settings":
      if (method === "GET") return gone();
      return method === "POST" ? handleSetSettings(request, db, ctx) : notAllowed();
    case "/alerts/unsubscribe":
      if (method === "GET") return handleUnsubscribePreview();
      return method === "POST" ? handleUnsubscribe(request, url, db, ctx) : notAllowed();
    default:
      return null;
  }
}
