import type { Preferences } from "./alerts";
import { issueAlertToken } from "./alerts";
import { alertMailMapping } from "./alerts_webhook";
import { isPilotReader } from "./alerts_pilot";
import { normalizePlace, placeLabel } from "./alerts_places";
import { b64url } from "./crypto";
import { alertsAreOpen, requireSecret, type Env } from "./env";
import { chooseSender, type EmailSender, MailHttpError } from "./mail";
import { mailBudget, mailBudgetReservation } from "./mail_budget";
import { brandedHtml, escapeHtml, listUnsubscribeHeaders } from "./templates";

/**
 * ALERTS-GLOBAL slice 3: matching, rendering and sending of the weekly digest
 * (docs/ALERTS_GLOBAL_DESIGN.md section 4 steps 4-5 and section 7).
 */

const HOUR_MS = 60 * 60 * 1000;
const DAY_MS = 24 * HOUR_MS;
export const DISPLAY_LIMIT = 10;
export const HTML_BUDGET_BYTES = 80 * 1024;
export const TEXT_BUDGET_BYTES = 20 * 1024;
// Three readers per tick keeps D1 statements under the free plan limit of 50.
const BATCH_SIZE = 3;
const LEASE_MS = 5 * 60 * 1000;
const RETRY_WINDOW_MS = DAY_MS;
const RETRY_BACKOFF_MS = 10 * 60 * 1000;
const MAX_ATTEMPTS = 8;
const UNSUBSCRIBE_TTL_MS = 400 * DAY_MS;
const MANAGE_TTL_MS = 7 * DAY_MS;
const encoder = new TextEncoder();

// ---- matching (pure) ----

export interface WorkRecord {
  id: string;
  title: string;
  publishedAt: number | null;
  sourceId: string | null;
  excerpt: string | null;
  abstractState: "unavailable" | "complete" | "truncated";
  url: string | null;
  /** Source two-year mean citedness; null when the source or metric is unknown. */
  citedness: number | null;
  topics: ReadonlySet<string>;
  places: ReadonlySet<string>;
  authors: ReadonlySet<string>;
  institutions: ReadonlySet<string>;
}

export interface MatchedWork {
  work: WorkRecord;
  reasons: string[];
  /** Places this work counts in (empty for a work that matched only through follows). */
  countedPlaces: string[];
  viaRule: boolean;
}

export interface MatchResult {
  /** Ranked newest first, work ID as tie-break. */
  works: MatchedWork[];
  total: number;
  perPlace: { key: string; label: string; count: number }[];
  overlapWorks: number;
  followOnly: number;
}

/**
 * Design section 2: "In one rule, a work must have all selected topics and match any selected place." "All topics"
 * allows works with no topic tags. A followed author or institution qualifies independently of the rules.
 * Journal screens then apply: explicit exclusions drop a work; a threshold drops a work only when its source metric
 * is known and below the minimum (equal passes, unknown stays).
 */
export function matchWorks(prefs: Preferences, works: readonly WorkRecord[]): MatchResult {
  const excluded = new Set(prefs.journal.excludeSources.map((s) => s.toUpperCase()));
  const minimum = prefs.journal.minCitedness;
  const authors = new Set(prefs.follows.authors.map((a) => a.toUpperCase()));
  const institutions = new Set(prefs.follows.institutions.map((i) => i.toUpperCase()));
  const rules = prefs.rules.map((r) => ({ allTopics: r.allTopics, topics: r.topics, places: r.places.map(normalizePlace) }));

  const matched: MatchedWork[] = [];
  for (const work of works) {
    const counted = new Set<string>();
    const reasons: string[] = [];
    let viaRule = false;
    for (const rule of rules) {
      const topicsOk = rule.allTopics || (rule.topics.length > 0 && rule.topics.every((t) => work.topics.has(t)));
      if (!topicsOk) continue;
      const hit = rule.places.filter((p) => work.places.has(p));
      if (hit.length === 0) continue;
      viaRule = true;
      for (const p of hit) counted.add(p);
      const reason = `Matches your topics in ${hit.map(placeLabel).join(", ")}`;
      if (!reasons.includes(reason)) reasons.push(reason);
    }
    const followedAuthor = [...work.authors].some((a) => authors.has(a));
    const followedInstitution = [...work.institutions].some((i) => institutions.has(i));
    if (followedAuthor) reasons.push("By an author you follow");
    if (followedInstitution) reasons.push("From an institution you follow");
    if (!viaRule && !followedAuthor && !followedInstitution) continue;
    if (work.sourceId !== null && excluded.has(work.sourceId.toUpperCase())) continue;
    if (minimum !== null && work.citedness !== null && work.citedness < minimum) continue;
    matched.push({ work, reasons, countedPlaces: [...counted], viaRule });
  }

  matched.sort((a, b) => {
    const da = a.work.publishedAt ?? Number.NEGATIVE_INFINITY;
    const db = b.work.publishedAt ?? Number.NEGATIVE_INFINITY;
    if (da !== db) return db - da;
    return a.work.id < b.work.id ? -1 : a.work.id > b.work.id ? 1 : 0;
  });

  const counts = new Map<string, number>();
  let overlapWorks = 0;
  let followOnly = 0;
  for (const m of matched) {
    if (!m.viaRule) followOnly += 1;
    if (m.countedPlaces.length > 1) overlapWorks += 1;
    for (const p of m.countedPlaces) counts.set(p, (counts.get(p) ?? 0) + 1);
  }
  const perPlace = [...counts.entries()]
    .map(([key, count]) => ({ key, label: placeLabel(key), count }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
  return { works: matched, total: matched.length, perPlace, overlapWorks, followOnly };
}

// ---- rendering ----

export interface DigestInput {
  match: MatchResult;
  weekStart: number;
  siteOrigin: string;
  settingsUrl: string;
  unsubscribeUrl: string;
}

export interface RenderedDigest {
  subject: string;
  text: string;
  html: string;
  shown: string[];
}

const isoDate = (ms: number): string => new Date(ms).toISOString().slice(0, 10);
const papers = (n: number): string => `${n} ${n === 1 ? "paper" : "papers"}`;
const openAlexUrl = (id: string): string => `https://openalex.org/${id}`;
const bytes = (s: string): number => encoder.encode(s).length;

function shorten(excerpt: string, maxChars: number): { text: string; cut: boolean } {
  if (excerpt.length <= maxChars) return { text: excerpt, cut: false };
  const slice = excerpt.slice(0, maxChars);
  const at = slice.lastIndexOf(" ");
  return { text: `${(at > 40 ? slice.slice(0, at) : slice).trimEnd()}...`, cut: true };
}

function renderOnce(input: DigestInput, show: number, maxExcerpt: number): RenderedDigest {
  const { match } = input;
  const date = isoDate(input.weekStart);
  const subject = `New plastics research for your updates: ${papers(match.total)} (week of ${date})`;
  const shownWorks = match.works.slice(0, show);
  const summaryLines: string[] = [`${papers(match.total)} published in the week of ${date} match your updates.`];
  if (match.perPlace.length > 0) {
    summaryLines.push(`By place: ${match.perPlace.map((p) => `${p.label} ${p.count}`).join(", ")}.`);
  }
  if (match.overlapWorks > 0) {
    summaryLines.push(
      `${papers(match.overlapWorks)} involve more than one of your places, so each place counts them and the place totals can add up to more than ${match.total}.`,
    );
  }
  if (match.followOnly > 0) summaryLines.push(`${papers(match.followOnly)} matched only through authors or institutions you follow.`);
  if (show < match.total) summaryLines.push(`Showing the ${show} newest of ${match.total}.`);

  const textItems: string[] = [];
  const htmlItems: string[] = [];
  shownWorks.forEach((m, index) => {
    const w = m.work;
    const meta = [w.publishedAt !== null ? `Published ${isoDate(w.publishedAt)}` : null, ...m.reasons].filter(Boolean).join(" | ");
    const workUrl = openAlexUrl(w.id);
    let excerptText = "";
    let readMore: string | null = null;
    if (w.excerpt !== null && w.abstractState !== "unavailable") {
      const cut = shorten(w.excerpt, maxExcerpt);
      excerptText = cut.text;
      if (w.abstractState === "truncated" || cut.cut) readMore = w.url ?? workUrl;
    }
    const lines = [`${index + 1}. ${w.title}`, `   ${meta}`];
    if (excerptText) lines.push(`   ${excerptText}`);
    if (readMore) lines.push(`   Read more: ${readMore}`);
    lines.push(`   OpenAlex: ${workUrl}`);
    textItems.push(lines.join("\n"));
    const style = "font-family:'Helvetica Neue',Arial,sans-serif;color:#17263D";
    htmlItems.push(
      `<div style="margin:0 0 20px;${style}"><a href="${escapeHtml(workUrl)}" style="color:#17263D;font-size:17px;font-weight:bold;text-decoration:underline">${escapeHtml(w.title)}</a>` +
        `<div style="margin:4px 0 0;color:#436487;font-size:13px;line-height:1.5">${escapeHtml(meta)}</div>` +
        (excerptText ? `<div style="margin:8px 0 0;font-size:15px;line-height:1.55">${escapeHtml(excerptText)}${readMore ? ` <a href="${escapeHtml(readMore)}" style="color:#436487;text-decoration:underline">Read more</a>` : ""}</div>` : "") +
        `</div>`,
    );
  });

  const explore = `${input.siteOrigin}/`;
  const text =
    `${summaryLines.join("\n\n")}\n\n${textItems.join("\n\n")}\n\nExplore more research: ${explore}\n\n` +
    `Settings: ${input.settingsUrl}\nUnsubscribe (one click): ${input.unsubscribeUrl}\n`;
  const para = "margin:0 0 14px;font-family:'Helvetica Neue',Arial,sans-serif;font-size:15px;line-height:1.55;color:#17263D";
  const bodyHtml =
    summaryLines.map((l, i) => `<p style="${para}${i === 0 ? ";font-size:16px;font-weight:bold" : ""}">${escapeHtml(l)}</p>`).join("") +
    htmlItems.join("") +
    `<p style="${para}"><a href="${escapeHtml(explore)}" style="color:#436487;text-decoration:underline">Explore more research</a></p>`;
  const html = brandedHtml({
    preheader: summaryLines[0] ?? subject,
    heading: "Your weekly research updates",
    bodyHtml,
    links: {
      settingsUrl: input.settingsUrl,
      unsubscribeUrl: input.unsubscribeUrl,
      settingsLabel: "Change what you follow",
      unsubscribeLabel: "Stop these updates",
    },
  });
  return { subject, text, html, shown: shownWorks.map((m) => m.work.id) };
}

/**
 * Up to 10 works. If the render exceeds the design budget (80 KiB HTML, 20 KiB text) shorten excerpts at word
 * boundaries, then show fewer works with the same total and the explore link.
 */
export function renderDigest(input: DigestInput): RenderedDigest {
  let show = Math.min(DISPLAY_LIMIT, input.match.works.length);
  for (const maxExcerpt of [1200, 400, 160]) {
    const out = renderOnce(input, show, maxExcerpt);
    if (bytes(out.html) <= HTML_BUDGET_BYTES && bytes(out.text) <= TEXT_BUDGET_BYTES) return out;
  }
  for (; show > 1; show -= 1) {
    const out = renderOnce(input, show - 1, 160);
    if (bytes(out.html) <= HTML_BUDGET_BYTES && bytes(out.text) <= TEXT_BUDGET_BYTES) return out;
  }
  return renderOnce(input, 1, 160);
}

// ---- sending ----

export interface SendSummary {
  open: boolean;
  week: string | null;
  due: number;
  sent: number;
  skipped: number;
  failed: number;
  released: number;
  ceilingReached: boolean;
  /** Attempts unresolved after the 24 hour retry window: owner review. */
  overdue: number;
}

interface DeliveryState {
  attempts: number;
  payload: string | null;
  preference_revision: number;
  sub_state: string | null;
  sub_revision: number | null;
  email: string | null;
}

interface FrozenMail {
  subject: string;
  text: string;
  html: string;
  headers: Record<string, string>;
}

async function retryKey(env: Env): Promise<CryptoKey> {
  const secret = encoder.encode(requireSecret(env.ALERTS_HASH_KEY, "ALERTS_HASH_KEY"));
  const material = await crypto.subtle.importKey("raw", secret, "HKDF", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({
    name: "HKDF", hash: "SHA-256", salt: new Uint8Array(0),
    info: encoder.encode("plastiverse:alerts:digest-retry:aes-gcm:v1"),
  }, material, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

function decodeBase64url(value: string): Uint8Array<ArrayBuffer> {
  return Uint8Array.from(atob(value.replace(/-/g, "+").replace(/_/g, "/")), (char) => char.charCodeAt(0));
}

async function freezeMail(key: CryptoKey, mail: FrozenMail, context: Uint8Array<ArrayBuffer>): Promise<string> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const sealed = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv, additionalData: context }, key, encoder.encode(JSON.stringify(mail)),
  );
  return `v1.${b64url(iv)}.${b64url(new Uint8Array(sealed))}`;
}

async function thawMail(key: CryptoKey, payload: string, context: Uint8Array<ArrayBuffer>): Promise<FrozenMail> {
  const [version, iv, sealed] = payload.split(".");
  if (version !== "v1" || !iv || !sealed) throw new Error("invalid retry payload");
  const body = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: decodeBase64url(iv), additionalData: context }, key, decodeBase64url(sealed),
  );
  return JSON.parse(new TextDecoder().decode(body)) as FrozenMail;
}

async function loadPreferences(db: D1Database, subscriberId: string): Promise<Preferences> {
  const rules = await db
    .prepare(
      "SELECT r.all_topics AS all_topics, " +
        "(SELECT json_group_array(topic_id) FROM alert_rule_topics WHERE rule_id = r.id) AS topics, " +
        "(SELECT json_group_array(place_key) FROM alert_rule_places WHERE rule_id = r.id) AS places " +
        "FROM alert_rules r WHERE r.subscriber_id = ?1 ORDER BY r.position",
    )
    .bind(subscriberId)
    .all<{ all_topics: number; topics: string; places: string }>();
  const rest = await db
    .prepare(
      "SELECT 'f' AS k, kind AS a, entity_id AS b FROM alert_follows WHERE subscriber_id = ?1 " +
        "UNION ALL SELECT 'x', source_id, NULL FROM alert_journal_exclusions WHERE subscriber_id = ?1 " +
        "UNION ALL SELECT 'm', NULL, min_two_yr_mean_citedness FROM alert_journal_filters WHERE subscriber_id = ?1",
    )
    .bind(subscriberId)
    .all<{ k: string; a: string | null; b: string | number | null }>();
  const prefs: Preferences = {
    rules: rules.results.map((r) => ({
      allTopics: r.all_topics === 1,
      topics: JSON.parse(r.topics) as string[],
      places: JSON.parse(r.places) as string[],
    })),
    follows: { authors: [], institutions: [] },
    journal: { excludeSources: [], minCitedness: null },
  };
  for (const row of rest.results) {
    if (row.k === "f" && row.a === "author") prefs.follows.authors.push(String(row.b));
    else if (row.k === "f" && row.a === "institution") prefs.follows.institutions.push(String(row.b));
    else if (row.k === "x" && row.a !== null) prefs.journal.excludeSources.push(row.a);
    else if (row.k === "m" && typeof row.b === "number") prefs.journal.minCitedness = row.b;
  }
  return prefs;
}

/** One indexed lookup of every week work that could match (by place or follow), keys and source metric included. */
async function loadCandidates(db: D1Database, weekStart: number, prefs: Preferences): Promise<WorkRecord[]> {
  const places = [...new Set(prefs.rules.flatMap((r) => r.places.map(normalizePlace)))];
  const authors = [...new Set(prefs.follows.authors.map((a) => a.toUpperCase()))];
  const institutions = [...new Set(prefs.follows.institutions.map((i) => i.toUpperCase()))];
  const binds: (string | number)[] = [weekStart];
  const clauses: string[] = [];
  for (const [kind, values] of [
    ["place", places],
    ["author", authors],
    ["institution", institutions],
  ] as const) {
    if (values.length === 0) continue;
    const marks = values.map((v) => {
      binds.push(v);
      return `?${binds.length}`;
    });
    clauses.push(`(kind = '${kind}' AND value IN (${marks.join(", ")}))`);
  }
  if (clauses.length === 0) return [];
  const result = await db
    .prepare(
      "SELECT w.work_id AS id, w.title AS title, w.published_at AS published_at, w.source_id AS source_id, w.abstract_excerpt AS excerpt, " +
        "w.abstract_state AS state, w.url AS url, s.two_yr_mean_citedness AS citedness, " +
        "(SELECT json_group_array(k.kind || ':' || k.value) FROM alert_work_keys k WHERE k.week_start = w.week_start AND k.work_id = w.work_id) AS keys " +
        "FROM alert_works w LEFT JOIN alert_week_sources s ON s.week_start = w.week_start AND s.source_id = w.source_id " +
        `WHERE w.week_start = ?1 AND w.work_id IN (SELECT work_id FROM alert_work_keys WHERE week_start = ?1 AND (${clauses.join(" OR ")}))`,
    )
    .bind(...binds)
    .all<{
      id: string;
      title: string;
      published_at: number | null;
      source_id: string | null;
      excerpt: string | null;
      state: "unavailable" | "complete" | "truncated";
      url: string | null;
      citedness: number | null;
      keys: string;
    }>();
  return result.results.map((r) => {
    const sets: Record<string, Set<string>> = { topic: new Set(), place: new Set(), author: new Set(), institution: new Set() };
    for (const key of JSON.parse(r.keys) as string[]) {
      const at = key.indexOf(":");
      sets[key.slice(0, at)]?.add(key.slice(at + 1));
    }
    return {
      id: r.id,
      title: r.title,
      publishedAt: r.published_at,
      sourceId: r.source_id,
      excerpt: r.excerpt,
      abstractState: r.state,
      url: r.url,
      citedness: r.citedness,
      topics: sets.topic,
      places: sets.place,
      authors: sets.author,
      institutions: sets.institution,
    };
  });
}

const OWNS_CLAIM = "subscriber_id = ?1 AND week_start = ?2 AND state = 'claimed' AND claim_expires_at = ?3";
const ACTIVE_REVISION = "EXISTS (SELECT 1 FROM alert_subscribers WHERE id = ?1 AND state = 'active' AND preference_revision = ?4)";
const CLAIM_RELEASE =
  "UPDATE alert_deliveries SET state = CASE WHEN attempts > 0 THEN 'failed' ELSE 'pending' END, claim_expires_at = NULL " +
  `WHERE ${OWNS_CLAIM}`;

type Step = "sent" | "failed" | "skipped" | "busy" | "released" | "ceiling";

async function deliverOne(
  env: Env,
  db: D1Database,
  sender: EmailSender,
  encryptionKey: CryptoKey,
  weekStart: number,
  sub: { id: string; revision: number },
  now: number,
  clock: () => number,
): Promise<Step> {
  const lease = now + LEASE_MS;
  const claim = await db
    .prepare(
      "INSERT INTO alert_deliveries (subscriber_id, week_start, state, claim_expires_at, preference_revision, work_ids) SELECT id, ?2, 'claimed', ?3, ?4, '[]' FROM alert_subscribers WHERE id = ?1 AND state = 'active' " +
        "ON CONFLICT (subscriber_id, week_start) DO UPDATE SET state = 'claimed', claim_expires_at = ?3 WHERE " +
        "alert_deliveries.state = 'pending' " +
        "OR (alert_deliveries.state = 'failed' AND alert_deliveries.first_attempt_at > ?5 AND alert_deliveries.last_attempt_at <= ?6 AND alert_deliveries.attempts < ?7) " +
        "OR (alert_deliveries.state = 'claimed' AND alert_deliveries.claim_expires_at < ?8 AND (alert_deliveries.first_attempt_at IS NULL OR alert_deliveries.first_attempt_at > ?5))",
    )
    .bind(sub.id, weekStart, lease, sub.revision, now - RETRY_WINDOW_MS, now - RETRY_BACKOFF_MS, MAX_ATTEMPTS, now)
    .run();
  if (claim.meta.changes !== 1) return "busy";

  const row = await db
    .prepare(
      "SELECT d.attempts AS attempts, d.payload AS payload, d.preference_revision AS preference_revision, " +
        "s.state AS sub_state, s.preference_revision AS sub_revision, s.email AS email " +
        "FROM alert_deliveries d LEFT JOIN alert_subscribers s ON s.id = d.subscriber_id " +
        "WHERE d.subscriber_id = ?1 AND d.week_start = ?2 AND d.state = 'claimed' AND d.claim_expires_at = ?3",
    )
    .bind(sub.id, weekStart, lease)
    .first<DeliveryState>();
  const skip = async (): Promise<Step> => {
    await db
      .prepare(`UPDATE alert_deliveries SET state = 'skipped', claim_expires_at = NULL, payload = NULL, work_ids = '[]' WHERE ${OWNS_CLAIM}`)
      .bind(sub.id, weekStart, lease)
      .run();
    return "skipped";
  };
  if (row === null || row.sub_state !== "active" || row.sub_revision === null || row.email === null) return skip();

  const revision = row.sub_revision;
  const context = new Uint8Array(encoder.encode(JSON.stringify([sub.id, weekStart, revision])));
  let mail: FrozenMail;
  if (row.payload !== null && revision === row.preference_revision) {
    mail = await thawMail(encryptionKey, row.payload, context);
  } else {
    // A provider retry must use the same body. Never retry with stale choices.
    if (row.attempts > 0) return skip();
    const prefs = await loadPreferences(db, sub.id);
    const match = matchWorks(prefs, await loadCandidates(db, weekStart, prefs));
    if (match.total === 0) return skip();
    const unsub = await issueAlertToken(db, sub.id, "unsubscribe", now, UNSUBSCRIBE_TTL_MS);
    const manage = await issueAlertToken(db, sub.id, "manage", now, MANAGE_TTL_MS);
    await db.batch([unsub.statement, manage.statement]);
    const digest = renderDigest({
      match,
      weekStart,
      siteOrigin: env.SITE_ORIGIN,
      settingsUrl: `${env.SITE_ORIGIN}/updates/manage#token=${manage.token}`,
      unsubscribeUrl: `${env.SITE_ORIGIN}/updates/unsubscribe#token=${unsub.token}`,
    });
    mail = {
      subject: digest.subject,
      text: digest.text,
      html: digest.html,
      headers: listUnsubscribeHeaders(`${env.PUBLIC_API_URL}/alerts/unsubscribe?token=${unsub.token}`),
    };
    const frozen = await db
      .prepare(
        `UPDATE alert_deliveries SET payload = ?5, work_ids = ?6, preference_revision = ?4 WHERE ${OWNS_CLAIM} AND ${ACTIVE_REVISION}`,
      )
      .bind(sub.id, weekStart, lease, revision, await freezeMail(encryptionKey, mail, context), JSON.stringify(digest.shown))
      .run();
    if (frozen.meta.changes !== 1) {
      await db.prepare(CLAIM_RELEASE).bind(sub.id, weekStart, lease).run();
      return "released";
    }
  }

  const key = `alerts-${isoDate(weekStart)}-${sub.id}`;
  const sentAt = clock();
  const [budget, authorized] = await db.batch([
    mailBudgetReservation(db, sentAt, mailBudget(env, sentAt, "digest")),
    // changes() is the reservation's row count on this D1 transaction.
    db.prepare(
      "UPDATE alert_deliveries SET attempts = attempts + 1, last_attempt_at = ?5, first_attempt_at = COALESCE(first_attempt_at, ?5) " +
        `WHERE changes() > 0 AND ${OWNS_CLAIM} AND preference_revision = ?4 AND ${ACTIVE_REVISION}`,
    ).bind(sub.id, weekStart, lease, revision, sentAt),
  ]);
  if (!budget.meta.changes) {
    await db.prepare(CLAIM_RELEASE).bind(sub.id, weekStart, lease).run();
    return "ceiling";
  }
  if (authorized.meta.changes !== 1) return skip();
  try {
    const providerId = await sender.send({
      to: row.email,
      subject: mail.subject,
      text: mail.text,
      html: mail.html,
      headers: mail.headers,
      idempotencyKey: key,
    });
    const accepted = db.prepare(
      "UPDATE alert_deliveries SET state = 'sent', outcome = 'accepted', sent_at = ?4, provider_id = ?5, claim_expires_at = NULL, payload = NULL " +
        `WHERE ${OWNS_CLAIM}`,
    ).bind(sub.id, weekStart, lease, sentAt, typeof providerId === "string" ? providerId : null);
    if (typeof providerId === "string") {
      const mapping = await alertMailMapping(db, env, providerId, sub.id, sentAt, clock());
      await db.batch([accepted, ...mapping]);
    } else {
      await accepted.run();
    }
    return "sent";
  } catch (err) {
    // A provider refusal is "failed"; anything without a clear answer (network, timeout) is "uncertain". Both retry
    // with the same key inside 24 hours. Class only in the log: never the address, body or link.
    const outcome = err instanceof MailHttpError ? "failed" : "uncertain";
    console.error("alerts digest send failed", err instanceof Error ? err.name : "unknown", outcome);
    await db
      .prepare(`UPDATE alert_deliveries SET state = 'failed', outcome = ?4, claim_expires_at = NULL WHERE ${OWNS_CLAIM}`)
      .bind(sub.id, weekStart, lease, outcome)
      .run();
    return "failed";
  }
}

/**
 * One cron tick (every 15 minutes) when reader routes are open. Picks the latest ready week, then at most
 * three eligible active readers who confirmed before that week's processing start (Monday 13:00 UTC after the week).
 * `sender` is injectable for tests; production uses the configured mail sender.
 */
export async function runAlertSends(env: Env, now: number, sender?: EmailSender, clock = () => now): Promise<SendSummary> {
  const summary: SendSummary = { open: false, week: null, due: 0, sent: 0, skipped: 0, failed: 0, released: 0, ceilingReached: false, overdue: 0 };
  const db = env.ALERTS_DB;
  if (db === undefined || !alertsAreOpen(env)) return summary;
  summary.open = true;

  const week = await db
    .prepare("SELECT week_start FROM alert_weeks WHERE state = 'ready' ORDER BY week_start DESC LIMIT 1")
    .first<{ week_start: number }>();
  if (week === null) return summary;
  const weekStart = week.week_start;
  summary.week = isoDate(weekStart);
  const processingStart = weekStart + 7 * DAY_MS + 13 * HOUR_MS;
  // Sends begin Monday 14:00 UTC and stop before the next window opens (bounded replay).
  if (now < processingStart + HOUR_MS || now >= processingStart + 7 * DAY_MS + HOUR_MS) return summary;

  const pilot = env.ALERTS_OPEN === "pilot";
  const due = await db
    .prepare(
      "SELECT s.id AS id, s.preference_revision AS revision, s.email AS email FROM alert_subscribers s " +
        "LEFT JOIN alert_deliveries d ON d.subscriber_id = s.id AND d.week_start = ?1 " +
        "WHERE s.state = 'active' AND s.consented_at <= ?2 AND (d.subscriber_id IS NULL OR d.state = 'pending' " +
        "OR (d.state = 'failed' AND d.first_attempt_at > ?3 AND d.last_attempt_at <= ?4 AND d.attempts < ?5) " +
        "OR (d.state = 'claimed' AND d.claim_expires_at < ?6 AND (d.first_attempt_at IS NULL OR d.first_attempt_at > ?3))) " +
        "ORDER BY s.id LIMIT ?7",
    )
    .bind(weekStart, processingStart, now - RETRY_WINDOW_MS, now - RETRY_BACKOFF_MS, MAX_ATTEMPTS, now, pilot ? -1 : BATCH_SIZE)
    .all<{ id: string; revision: number; email: string }>();
  let batch = due.results;
  if (pilot) {
    // Filter the whole due cohort before taking the batch so excluded readers cannot block the queue.
    batch = [];
    for (const sub of due.results) {
      if (await isPilotReader(env, sub.email)) batch.push(sub);
      if (batch.length === BATCH_SIZE) break;
    }
  }
  summary.due = batch.length;

  const mailer = sender ?? chooseSender(env, "reserved");
  const encryptionKey = batch.length > 0 ? await retryKey(env) : null;
  for (const sub of batch) {
    let step: Step;
    try {
      step = await deliverOne(env, db, mailer, encryptionKey!, weekStart, sub, now, clock);
    } catch (err) {
      console.error("alerts delivery error", err instanceof Error ? err.name : "unknown");
      continue;
    }
    if (step === "sent") summary.sent += 1;
    else if (step === "skipped") summary.skipped += 1;
    else if (step === "failed") summary.failed += 1;
    else if (step === "released") summary.released += 1;
    else if (step === "ceiling") {
      summary.ceilingReached = true;
      break;
    }
  }

  const overdue = await db
    .prepare("SELECT COUNT(*) AS n FROM alert_deliveries WHERE week_start = ?1 AND state IN ('failed', 'claimed') AND first_attempt_at <= ?2")
    .bind(weekStart, now - RETRY_WINDOW_MS)
    .first<{ n: number }>();
  summary.overdue = overdue?.n ?? 0;
  return summary;
}
