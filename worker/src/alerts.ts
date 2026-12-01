import type { Ctx } from "./auth";
import { keyedHash, randomHex, randomToken, sha256Hex } from "./crypto";
import { requireSecret, type Env } from "./env";
import { json } from "./http";
import { chooseSender } from "./mail";
import { transactionalMailHtml } from "./templates";
import { verifyTurnstile } from "./turnstile";

/**
 * ALERTS-GLOBAL slice 2: subscriptions and privacy (docs/ALERTS_GLOBAL_DESIGN.md sections 2, 5, 6).
 * Everything here talks to the dedicated ALERTS_DB. When that binding is absent every /alerts/* route answers 503.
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
const CONFIRM_TTL_MS = 48 * HOUR_MS;
const MANAGE_TTL_MS = HOUR_MS;
const SUPPRESSION_TTL_MS = 90 * DAY_MS;
const DEFAULT_DAILY_CEILING = 90;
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

/** Statements that write one subscriber's choices (callers delete the old ones first when replacing). */
function writePreferences(db: D1Database, subscriberId: string, prefs: Preferences): D1PreparedStatement[] {
  const out: D1PreparedStatement[] = [];
  prefs.rules.forEach((rule, position) => {
    const ruleId = randomHex(16);
    out.push(
      db
        .prepare("INSERT INTO alert_rules (id, subscriber_id, position, all_topics) VALUES (?1, ?2, ?3, ?4)")
        .bind(ruleId, subscriberId, position, rule.allTopics ? 1 : 0),
    );
    for (const topic of rule.topics) {
      out.push(db.prepare("INSERT INTO alert_rule_topics (rule_id, topic_id) VALUES (?1, ?2)").bind(ruleId, topic));
    }
    for (const place of rule.places) {
      out.push(db.prepare("INSERT INTO alert_rule_places (rule_id, place_key) VALUES (?1, ?2)").bind(ruleId, place));
    }
  });
  for (const id of prefs.follows.authors) {
    out.push(db.prepare("INSERT INTO alert_follows (subscriber_id, kind, entity_id) VALUES (?1, 'author', ?2)").bind(subscriberId, id));
  }
  for (const id of prefs.follows.institutions) {
    out.push(db.prepare("INSERT INTO alert_follows (subscriber_id, kind, entity_id) VALUES (?1, 'institution', ?2)").bind(subscriberId, id));
  }
  out.push(
    db
      .prepare("INSERT INTO alert_journal_filters (subscriber_id, min_two_yr_mean_citedness) VALUES (?1, ?2)")
      .bind(subscriberId, prefs.journal.minCitedness),
  );
  for (const source of prefs.journal.excludeSources) {
    out.push(db.prepare("INSERT INTO alert_journal_exclusions (subscriber_id, source_id) VALUES (?1, ?2)").bind(subscriberId, source));
  }
  return out;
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

/** Atomically reserves one confirmation or recovery mail in today's quota. False once the ceiling is reached. */
export async function reserveMailQuota(env: Env, db: D1Database, now: number): Promise<boolean> {
  const parsed = Number.parseInt(env.ALERTS_MAIL_DAILY_CEILING ?? "", 10);
  const ceiling = Number.isFinite(parsed) ? parsed : DEFAULT_DAILY_CEILING;
  if (ceiling < 1) return false;
  const row = await db
    .prepare(
      "INSERT INTO alert_quota (kind, period, used, updated_at) VALUES ('mail_day', ?1, 1, ?2) " +
        "ON CONFLICT (kind, period) DO UPDATE SET used = used + 1, updated_at = ?2 WHERE used < ?3 RETURNING used",
    )
    .bind(Math.floor(now / DAY_MS), now, ceiling)
    .first<{ used: number }>();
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

async function readBody(request: Request): Promise<Record<string, unknown> | null> {
  try {
    const body = (await request.json()) as unknown;
    return typeof body === "object" && body !== null && !Array.isArray(body) ? (body as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function emailOf(body: Record<string, unknown>): string | null {
  const email = typeof body.email === "string" ? body.email.trim().toLowerCase() : "";
  return email && email.length <= 254 && EMAIL_RE.test(email) ? email : null;
}

async function botCheck(env: Env, request: Request, body: Record<string, unknown>): Promise<boolean> {
  const token = typeof body.turnstileToken === "string" ? body.turnstileToken.slice(0, 2048) : "";
  return verifyTurnstile(env.TURNSTILE_SECRET, token, request.headers.get("CF-Connecting-IP"));
}

// ---- handlers ----

const ACCEPTED = { ok: true, status: "check_inbox" } as const;

export async function handleSubscribe(request: Request, env: Env, db: D1Database, ctx: Ctx): Promise<Response> {
  const body = await readBody(request);
  if (body === null) return bad("invalid_request");
  const email = emailOf(body);
  if (email === null) return bad("invalid_email");
  if (body.consent !== true) return bad("consent_required");
  const parsed = parsePreferences(body as { rules?: unknown; follows?: unknown; journal?: unknown });
  if (!parsed.ok) return bad(parsed.error);
  if (!(await botCheck(env, request, body))) return reply({ ok: false, error: "bot_check_failed" }, 403);

  const key = requireSecret(env.ALERTS_HASH_KEY, "ALERTS_HASH_KEY");
  const emailHash = await keyedHash(key, "alerts-email", email);
  if (!(await withinAlertLimits(db, key, emailHash, request.headers.get("CF-Connecting-IP"), ctx.now))) {
    return reply({ ok: false, error: "rate_limited" }, 429);
  }
  // Suppressed addresses get no mail and the same answer.
  if (await isBlocked(db, emailHash, ctx.now)) return reply(ACCEPTED);

  const id = randomHex(16);
  const inserted = await db
    .prepare(
      "INSERT INTO alert_subscribers (id, email_hash, email, state, preference_revision, created_at, updated_at) " +
        "VALUES (?1, ?2, ?3, 'pending', 1, ?4, ?4) ON CONFLICT (email_hash) DO NOTHING",
    )
    .bind(id, emailHash, email, ctx.now)
    .run();

  let subscriberId = id;
  let isNew = inserted.meta.changes === 1;
  if (!isNew) {
    // Existing address: never change its choices or reveal its state. A pending one gets a fresh confirmation link.
    const existing = await db
      .prepare("SELECT id, state FROM alert_subscribers WHERE email_hash = ?1")
      .bind(emailHash)
      .first<{ id: string; state: string }>();
    if (existing === null || existing.state !== "pending") return reply(ACCEPTED);
    subscriberId = existing.id;
  }

  if (!(await reserveMailQuota(env, db, ctx.now))) {
    if (isNew) await db.prepare("DELETE FROM alert_subscribers WHERE id = ?1").bind(id).run();
    return reply({ ok: false, error: "alerts_busy" }, 503);
  }
  const { token, statement } = await issueAlertToken(db, subscriberId, "confirm", ctx.now, CONFIRM_TTL_MS);
  const statements = isNew ? [...writePreferences(db, id, parsed.prefs), statement] : [statement];
  await db.batch(statements);

  const link = `${env.SITE_ORIGIN}/updates/confirm?token=${token}`;
  const text =
    "Confirm that you want weekly research updates from Plastiverse Live (valid 48 hours, one use):\n\n" +
    `${link}\n\nNothing is sent until you confirm. If you did not ask for this, ignore this message.`;
  await sendMail(env, email, "Confirm your Plastiverse research updates", text, "Confirm your updates", "Confirm updates", link);
  return reply(ACCEPTED);
}

function tokenFrom(url: URL, body: Record<string, unknown> | null): string | null {
  const raw = url.searchParams.get("token") ?? (body && typeof body.token === "string" ? body.token : null);
  return raw !== null && TOKEN_RE.test(raw) ? raw : null;
}

/** GET /alerts/confirm?token=: read-only so link scanners cannot opt anyone in. Changes nothing. */
export async function handleConfirmPreview(url: URL, db: D1Database, ctx: Ctx): Promise<Response> {
  const token = tokenFrom(url, null);
  let valid = false;
  if (token !== null) {
    const row = await db
      .prepare("SELECT 1 AS x FROM alert_tokens WHERE token_hash = ?1 AND purpose = 'confirm' AND consumed_at IS NULL AND expires_at > ?2")
      .bind(await sha256Hex(token), ctx.now)
      .first();
    valid = row !== null;
  }
  return reply({ ok: true, valid, action: "post_to_confirm" });
}

export async function handleConfirm(request: Request, url: URL, db: D1Database, ctx: Ctx): Promise<Response> {
  const token = tokenFrom(url, await readBody(request));
  if (token === null) return bad("invalid_token");
  const hash = await sha256Hex(token);
  const owner = "(SELECT subscriber_id FROM alert_tokens WHERE token_hash = ?2 AND purpose = 'confirm' AND consumed_at = ?1)";
  const results = await db.batch([
    db
      .prepare("UPDATE alert_tokens SET consumed_at = ?1 WHERE token_hash = ?2 AND purpose = 'confirm' AND consumed_at IS NULL AND expires_at > ?1")
      .bind(ctx.now, hash),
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

export async function handleRecover(request: Request, env: Env, db: D1Database, ctx: Ctx): Promise<Response> {
  const body = await readBody(request);
  if (body === null) return bad("invalid_request");
  const email = emailOf(body);
  if (email === null) return bad("invalid_email");
  if (!(await botCheck(env, request, body))) return reply({ ok: false, error: "bot_check_failed" }, 403);
  const key = requireSecret(env.ALERTS_HASH_KEY, "ALERTS_HASH_KEY");
  const emailHash = await keyedHash(key, "alerts-email", email);
  if (!(await withinAlertLimits(db, key, emailHash, request.headers.get("CF-Connecting-IP"), ctx.now))) {
    return reply({ ok: false, error: "rate_limited" }, 429);
  }
  const accepted = { ok: true, status: "check_inbox_if_subscribed" };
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
  await sendMail(env, email, "Manage your Plastiverse research updates", text, "Manage your updates", "Manage updates", link);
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

/** GET /alerts/settings?token=: read-only; does not consume the token. */
export async function handleGetSettings(url: URL, db: D1Database, ctx: Ctx): Promise<Response> {
  const token = tokenFrom(url, null);
  const found = token === null ? null : await manageSubscriber(db, token, ctx.now);
  if (found === null) return bad("invalid_token");
  const rev = await db
    .prepare("SELECT preference_revision AS r FROM alert_subscribers WHERE id = ?1")
    .bind(found.subscriberId)
    .first<{ r: number }>();
  return reply({ ok: true, preferenceRevision: rev?.r ?? 1, preferences: await readPreferences(db, found.subscriberId) });
}

/** POST /alerts/settings: consumes the manage token, replaces every choice atomically, returns a fresh token. */
export async function handleSetSettings(request: Request, url: URL, db: D1Database, ctx: Ctx): Promise<Response> {
  const body = await readBody(request);
  if (body === null) return bad("invalid_request");
  const token = tokenFrom(url, body);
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
  const token = tokenFrom(url, body);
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
        .bind(row.email_hash, ctx.now, ctx.now + SUPPRESSION_TTL_MS),
      db.prepare("DELETE FROM alert_subscribers WHERE id = ?1").bind(row.id),
    ]);
  }
  return reply({ ok: true, status: "unsubscribed" });
}

/** Routes /alerts/*. The caller has already checked the ALERTS_DB guard. Returns null for unknown paths. */
export async function handleAlerts(request: Request, url: URL, env: Env, db: D1Database, ctx: Ctx): Promise<Response | null> {
  const method = request.method;
  const notAllowed = (): Response => reply({ ok: false, error: "method_not_allowed" }, 405);
  switch (url.pathname) {
    case "/alerts/subscribe":
      return method === "POST" ? handleSubscribe(request, env, db, ctx) : notAllowed();
    case "/alerts/confirm":
      if (method === "GET") return handleConfirmPreview(url, db, ctx);
      return method === "POST" ? handleConfirm(request, url, db, ctx) : notAllowed();
    case "/alerts/recover":
      return method === "POST" ? handleRecover(request, env, db, ctx) : notAllowed();
    case "/alerts/settings":
      if (method === "GET") return handleGetSettings(url, db, ctx);
      return method === "POST" ? handleSetSettings(request, url, db, ctx) : notAllowed();
    case "/alerts/unsubscribe":
      if (method === "GET") return handleUnsubscribePreview();
      return method === "POST" ? handleUnsubscribe(request, url, db, ctx) : notAllowed();
    default:
      return null;
  }
}
