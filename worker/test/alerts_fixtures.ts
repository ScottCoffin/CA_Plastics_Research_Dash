import { env } from "cloudflare:test";
import { handle } from "../src/index";
import type { Env } from "../src/env";
import { SITE } from "./helpers";

export const SECRET = "test-upload-secret-0123456789abcdef";
export const DAY = 24 * 60 * 60 * 1000;
export const HOUR = 60 * 60 * 1000;

export const ALERTS_TABLES = [
  "alert_ntfy_topics",
  "alert_webhook_counts",
  "alert_webhook_replays",
  "alert_webhook_pending",
  "reminder_scan_cursor",
  "alert_mail_messages",
  "alert_settings_sessions",
  "alert_staged_chunks",
  "alert_deliveries",
  "alert_week_sources",
  "alert_work_keys",
  "alert_works",
  "alert_upload_chunks",
  "alert_weeks",
  "alert_rate_windows",
  "alert_quota",
  "alert_suppressions",
  "alert_tokens",
  "alert_journal_exclusions",
  "alert_journal_filters",
  "alert_follows",
  "alert_rule_places",
  "alert_rule_topics",
  "alert_rules",
  "alert_subscribers",
];

export async function clearAlerts(): Promise<void> {
  for (const table of ALERTS_TABLES) await env.ALERTS_DB.prepare(`DELETE FROM ${table}`).run();
  await env.DB.prepare("DELETE FROM outbox").run();
}

/** Extend the shared offline Siteverify fake with the fields required by the alerts forms. */
export function mockAlertsTurnstile(): void {
  const baseFetch = globalThis.fetch;
  globalThis.fetch = async (input, init) => {
    const response = await baseFetch(input, init);
    if (input !== "https://challenges.cloudflare.com/turnstile/v0/siteverify") return response;
    const token = (init?.body as FormData).get("response");
    return Response.json({
      ...await response.json<Record<string, unknown>>(),
      hostname: "plastiverse.live",
      action: token === "recover-token" ? "alerts_recover" : "alerts_subscribe",
    });
  };
}

export async function settingsSessionHeaders(response: Response): Promise<Record<string, string>> {
  const cookie = response.headers.get("Set-Cookie");
  if (!cookie) throw new Error("settings cookie missing");
  const { csrfToken } = await response.clone().json<{ csrfToken: string }>();
  return { Cookie: cookie.split(";")[0], "X-Alerts-CSRF": csrfToken };
}

export function alertRequest(
  path: string, body?: unknown, overrides: Partial<Env> = {}, now = Date.now(), headers: Record<string, string> = {},
  executionCtx?: ExecutionContext, clock?: () => number,
): Promise<Response> {
  return handle(new Request(`${SITE}${path}`, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "CF-Connecting-IP": "203.0.113.50", Origin: SITE, ...headers },
    body: JSON.stringify(body),
  }), { ...env, ...overrides }, now, undefined, executionCtx, clock);
}

export function signupBody(email: string): Record<string, unknown> {
  return { email, consent: true, turnstileToken: "signup-token", rules: [{ topics: "all", places: ["world"] }] };
}

export async function rowCount(table: string, db: D1Database = env.ALERTS_DB): Promise<number> {
  return (await db.prepare(`SELECT COUNT(*) AS n FROM ${table}`).first<{ n: number }>())?.n ?? 0;
}

export async function outboxToken(email: string): Promise<string | null> {
  const body = await env.DB.prepare("SELECT body FROM outbox WHERE to_address = ?1 ORDER BY id DESC LIMIT 1").bind(email).first<string>("body");
  return body?.match(/token=([A-Za-z0-9_-]{43})/)?.[1] ?? null;
}

export function upload(path: string, body: unknown, token: string | null = SECRET, e: Env = env as unknown as Env): Promise<Response> {
  return handle(
    new Request(`${SITE.replace("plastiverse.live", "api.plastiverse.live")}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(token === null ? {} : { Authorization: `Bearer ${token}` }) },
      body: JSON.stringify(body),
    }),
    e,
    Date.UTC(2026, 10, 9, 13, 20),
  );
}

export interface FeedWork {
  id: string;
  title?: string;
  publication_date?: string;
  topic_ids?: string[];
  country_codes?: string[];
  region_ids?: string[];
  author_ids?: string[];
  author_names?: string[];
  institution_ids?: string[];
  source_id?: string | null;
  source_type?: string;
  url?: string | null;
  abstract_excerpt?: string | null;
  abstract_state?: string;
}

export function work(id: string, extra: Partial<FeedWork> = {}): FeedWork {
  return {
    id,
    title: `Paper ${id}`,
    publication_date: "2026-11-03",
    topic_ids: ["t1"],
    country_codes: ["KE"],
    region_ids: [],
    author_ids: [],
    institution_ids: [],
    source_id: null,
    source_type: "journal",
    url: `https://doi.org/10.1/${id}`,
    abstract_excerpt: "An abstract.",
    abstract_state: "complete",
    ...extra,
  };
}

export interface FeedSource {
  id: string;
  display_name: string;
  type?: string;
  issn_l?: string | null;
  two_yr_mean_citedness: number | null;
  h_index?: number | null;
}

export const BUILD = "build-0123456789abcdef";

/** Uploads and publishes one week (works in chunks of 2 to exercise chunking). Returns the publish response. */
export async function publishWeek(
  week: string,
  works: FeedWork[],
  sources: FeedSource[] = [],
  build = BUILD,
  status = "complete",
): Promise<Response> {
  const chunks: FeedWork[][] = [];
  for (let i = 0; i < works.length; i += 2) chunks.push(works.slice(i, i + 2));
  for (let i = 0; i < chunks.length; i++) {
    const res = await upload("/alerts/feed/chunk", { week_start: week, build_id: build, kind: "works", chunk: i, total_chunks: chunks.length, items: chunks[i] });
    if (res.status !== 200) throw new Error(`chunk ${i}: ${res.status} ${await res.text()}`);
  }
  if (sources.length > 0) {
    const res = await upload("/alerts/feed/chunk", { week_start: week, build_id: build, kind: "sources", chunk: 0, total_chunks: 1, items: sources });
    if (res.status !== 200) throw new Error(`sources: ${res.status} ${await res.text()}`);
  }
  return upload("/alerts/feed/publish", {
    week_start: week,
    build_id: build,
    status,
    count: works.length,
    sources_count: sources.length,
    query_version: "q1",
    taxonomy_version: "tx1",
  });
}

export function weekMs(week: string): number {
  return Date.parse(`${week}T00:00:00Z`);
}

/** First moment sends may begin for a week: Monday 14:00 UTC after it, plus a few minutes. */
export function sendTime(week: string): number {
  return weekMs(week) + 7 * DAY + 14 * HOUR + 5 * 60 * 1000;
}

export interface SeedRule {
  topics: string[] | "all";
  places: string[];
}

let counter = 0;

/** Inserts an active subscriber (confirmed long before the week) with the given choices. */
export async function seedSubscriber(
  rules: SeedRule[],
  opts: {
    consentedAt?: number;
    follows?: { authors?: string[]; institutions?: string[] };
    exclude?: string[];
    minCitedness?: number | null;
    state?: "active" | "pending";
    email?: string;
  } = {},
): Promise<string> {
  const db = env.ALERTS_DB;
  counter += 1;
  const id = `sub${String(counter).padStart(4, "0")}`;
  const email = opts.email ?? `${id}@example.org`;
  await db
    .prepare(
      "INSERT INTO alert_subscribers (id, email_hash, email, state, consent_version, consented_at, preference_revision, created_at, updated_at) VALUES (?1, ?2, ?3, ?4, 'v', ?5, 1, 0, 0)",
    )
    .bind(id, `hash-${id}`, email, opts.state ?? "active", opts.consentedAt ?? Date.UTC(2026, 0, 1))
    .run();
  for (const [position, rule] of rules.entries()) {
    const ruleId = `${id}-r${position}`;
    await db
      .prepare("INSERT INTO alert_rules (id, subscriber_id, position, all_topics) VALUES (?1, ?2, ?3, ?4)")
      .bind(ruleId, id, position, rule.topics === "all" ? 1 : 0)
      .run();
    if (rule.topics !== "all") {
      for (const t of rule.topics) await db.prepare("INSERT INTO alert_rule_topics (rule_id, topic_id) VALUES (?1, ?2)").bind(ruleId, t).run();
    }
    for (const p of rule.places) await db.prepare("INSERT INTO alert_rule_places (rule_id, place_key) VALUES (?1, ?2)").bind(ruleId, p).run();
  }
  for (const a of opts.follows?.authors ?? []) {
    await db.prepare("INSERT INTO alert_follows (subscriber_id, kind, entity_id) VALUES (?1, 'author', ?2)").bind(id, a).run();
  }
  for (const i of opts.follows?.institutions ?? []) {
    await db.prepare("INSERT INTO alert_follows (subscriber_id, kind, entity_id) VALUES (?1, 'institution', ?2)").bind(id, i).run();
  }
  await db.prepare("INSERT INTO alert_journal_filters (subscriber_id, min_two_yr_mean_citedness) VALUES (?1, ?2)").bind(id, opts.minCitedness ?? null).run();
  for (const s of opts.exclude ?? []) {
    await db.prepare("INSERT INTO alert_journal_exclusions (subscriber_id, source_id) VALUES (?1, ?2)").bind(id, s).run();
  }
  return id;
}
