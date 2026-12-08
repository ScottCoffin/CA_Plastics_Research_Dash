import { parsePreferences, LIMITS, type Preferences } from "./alerts";
import { keyedHash, sha256Hex } from "./crypto";
import type { Env } from "./env";
import { loadCandidates, matchWorks, type WorkRecord } from "./alerts_send";
import { verifyTurnstile } from "./turnstile";

const DAY = 86_400_000;
const HOUR = 3_600_000;
export const CHANNEL_CANDIDATE_CAP = 1000;
// One week by default keeps the worst case near 1,000 candidates on the free CPU budget; weeks=2..4 is explicit.
export const DEFAULT_WEEKS = 1;
// One welcome or test push per phone topic per minute; registration itself is also capped per IP.
export const WELCOME_WINDOW = 60_000;
type ChannelEnv = Env & {
  ALERTS_CHANNELS_OPEN?: string;
  ALERTS_NTFY_KEY?: string;
  ALERTS_NTFY_MAX?: string;
  ALERTS_NTFY_DAILY?: string;
};
const CHANNEL_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Access-Control-Allow-Origin": "*",
};
const error = (value: string, status = 400): Response => Response.json({ error: value }, { status, headers: CHANNEL_HEADERS });
async function hmacHex(secret: string, value: string): Promise<string> {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const bytes = new Uint8Array(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(value)));
  return [...bytes].map((x) => x.toString(16).padStart(2, "0")).join("");
}

export function canonicalChannelQuery(prefs: Preferences): string {
  const rules = prefs.rules.map((r) => ({
    allTopics: r.allTopics,
    topics: [...new Set(r.topics)].sort(),
    places: [...new Set(r.places)].sort(),
  })).sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b)));
  const params = new URLSearchParams();
  for (const r of rules) params.append("rule", JSON.stringify(r));
  for (const id of [...new Set(prefs.follows.authors)].sort()) params.append("author", id);
  for (const id of [...new Set(prefs.follows.institutions)].sort()) params.append("institution", id);
  for (const id of [...new Set(prefs.journal.excludeSources)].sort()) params.append("exclude", id);
  if (prefs.journal.minCitedness !== null) params.set("min_citedness", String(prefs.journal.minCitedness));
  return params.toString();
}

function parseChannelQuery(url: URL): { prefs: Preferences; weeks: number; canonical: string } | null {
  if (url.href.length > 4096) return null;
  const allowed = new Set(["rule", "author", "institution", "exclude", "min_citedness", "weeks"]);
  for (const key of url.searchParams.keys()) if (!allowed.has(key)) return null;
  for (const key of ["min_citedness", "weeks"]) if (url.searchParams.getAll(key).length > 1) return null;
  const rules: unknown[] = [];
  for (const raw of url.searchParams.getAll("rule")) {
    try {
      const parsed: unknown = JSON.parse(raw);
      if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) return null;
      const r = parsed as Record<string, unknown>;
      if (Object.keys(r).some((k) => k !== "allTopics" && k !== "topics" && k !== "places")) return null;
      if (typeof r.allTopics !== "boolean" || !Array.isArray(r.topics) || !Array.isArray(r.places)) return null;
      if (r.topics.some((x) => typeof x !== "string") || r.places.some((x) => typeof x !== "string")) return null;
      rules.push({ topics: r.allTopics ? "all" : r.topics, places: r.places });
    } catch { return null; }
  }
  const minRaw = url.searchParams.get("min_citedness");
  let min: number | undefined;
  if (minRaw !== null) {
    min = Number(minRaw);
    if (!Number.isFinite(min) || min < 0.01 || min > 1000) return null;
  }
  const parsed = parsePreferences({
    rules,
    follows: { authors: url.searchParams.getAll("author"), institutions: url.searchParams.getAll("institution") },
    journal: { excludeSources: url.searchParams.getAll("exclude"), minCitedness: min },
  });
  if (!parsed.ok) return null;
  const weeksRaw = url.searchParams.get("weeks");
  const weeks = weeksRaw === null ? DEFAULT_WEEKS : Number(weeksRaw);
  if (!Number.isInteger(weeks) || weeks < 1 || weeks > 4) return null;
  const canonical = canonicalChannelQuery(parsed.prefs);
  if (weeks !== DEFAULT_WEEKS) {
    const q = new URLSearchParams(canonical);
    q.set("weeks", String(weeks));
    return { prefs: parsed.prefs, weeks, canonical: q.toString() };
  }
  return { prefs: parsed.prefs, weeks, canonical };
}

function channelOpen(env: ChannelEnv): boolean {
  return env.ALERTS_DB !== undefined && env.ALERTS_CHANNELS_OPEN === "true";
}

function urlForCanonical(url: URL, canonical: string): string {
  return `${url.origin}${url.pathname}${canonical ? `?${canonical}` : ""}`;
}

const xml = (value: string): string => value.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/g, "")
  .replace(/[<>&'\"]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", "'": "&apos;", '"': "&quot;" })[c]!);
const date = (ms: number | null): string => new Date(ms ?? 0).toISOString();
const workUrl = (work: WorkRecord): string => work.url && /^https?:\/\/(doi\.org|www\.doi\.org|openalex\.org)\//i.test(work.url)
  ? work.url
  : `https://openalex.org/${work.id}`;

async function feedXml(db: D1Database, prefs: Preferences, weeks: number, now: number, self: string, canonical: string): Promise<Response> {
  const rows = await db.prepare("SELECT week_start FROM alert_weeks WHERE state = 'ready' AND week_start >= ?1 ORDER BY week_start DESC LIMIT ?2")
    .bind(now - 28 * DAY, weeks).all<{ week_start: number }>();
  const works: WorkRecord[] = [];
  for (const row of rows.results) {
    const candidates = await loadCandidates(db, row.week_start, prefs, CHANNEL_CANDIDATE_CAP + 1, { topicPrefilter: true });
    if (candidates.length > CHANNEL_CANDIDATE_CAP) return error("channel_capacity", 503);
    works.push(...matchWorks(prefs, candidates).works.map((m) => m.work));
  }
  const unique = [...new Map(works.map((w) => [w.id, w])).values()]
    .sort((a, b) => (b.publishedAt ?? 0) - (a.publishedAt ?? 0) || a.id.localeCompare(b.id)).slice(0, 100);
  const hash = (await sha256Hex(canonical)).slice(0, 16);
  const entries = unique.map((w) => `<entry><id>tag:plastiverse.live,2026:alerts/work/${xml(w.id)}</id><title>${xml(w.title)}</title>${(w.authorNames ?? []).map((n) => `<author><name>${xml(n)}</name></author>`).join("")}<published>${date(w.publishedAt)}</published><updated>${date(w.publishedAt)}</updated>${w.sourceName ? `<source><title>${xml(w.sourceName)}</title></source>` : ""}<link rel="alternate" href="${xml(workUrl(w))}"/></entry>`).join("");
  const subtitle = "Research metadata from OpenAlex (CC0). Selected by your Plastiverse Live filters.";
  const body = `<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><id>tag:plastiverse.live,2026:alerts/atom/${hash}</id><title>Plastiverse Live research updates</title><subtitle>${xml(subtitle)}</subtitle><rights>${xml(subtitle)}</rights><updated>${date(unique[0]?.publishedAt ?? now)}</updated><link rel="self" href="${xml(self)}"/><link rel="alternate" href="https://plastiverse.live/updates"/>${entries}</feed>`;
  return new Response(body, { headers: { ...CHANNEL_HEADERS, "Content-Type": "application/atom+xml; charset=utf-8", "Cache-Control": "public, max-age=3600" } });
}

export async function handleAtom(request: Request, env: ChannelEnv, now: number): Promise<Response> {
  if (!channelOpen(env)) return error("channels_closed", 503);
  const url = new URL(request.url);
  const query = parseChannelQuery(url);
  if (!query) return error("invalid_query");
  const self = urlForCanonical(url, query.canonical);
  if (self !== `${url.origin}${url.pathname}${url.search}`) return new Response(null, { status: 301, headers: { ...CHANNEL_HEADERS, Location: self, "Cache-Control": "public, max-age=3600" } });
  const cache = (globalThis as typeof globalThis & { caches?: CacheStorage }).caches?.default;
  const cacheKey = new Request(self, { method: "GET" });
  if (cache) {
    const found = await cache.match(cacheKey);
    if (found) return found;
  }
  const result = await feedXml(env.ALERTS_DB!, query.prefs, query.weeks, now, self, query.canonical);
  if (result.status === 200 && cache) await cache.put(cacheKey, result.clone());
  return result;
}

function randomTopic(): string {
  const alphabet = "abcdefghijklmnopqrstuvwxyz234567";
  const chars = crypto.getRandomValues(new Uint8Array(24));
  return `pv-${[...chars].map((x) => alphabet[x & 31]).join("")}`;
}

function truncateUtf8(value: string, maxBytes: number): string {
  const encoder = new TextEncoder();
  let out = "";
  let bytes = 0;
  for (const char of value) {
    const size = encoder.encode(char).byteLength;
    if (bytes + size > maxBytes) break;
    out += char;
    bytes += size;
  }
  return out;
}

export async function handleNtfyRegister(request: Request, env: ChannelEnv, now: number, fetcher: typeof fetch = fetch): Promise<Response> {
  if (!channelOpen(env)) return error("channels_closed", 503);
  const db = env.ALERTS_DB!;
  let body: Record<string, unknown>;
  try { const b: unknown = await request.json(); if (!b || typeof b !== "object" || Array.isArray(b)) return error("invalid_request"); body = b as Record<string, unknown>; }
  catch { return error("invalid_request"); }
  if (Object.keys(body).some((k) => k !== "query" && k !== "turnstileToken") || typeof body.query !== "string" || body.query.length > 4096) return error("invalid_request");
  const queryUrl = new URL(`https://channels.invalid/alerts/atom?${body.query}`);
  const query = parseChannelQuery(queryUrl);
  if (!query || query.canonical !== body.query) return error("invalid_query");
  const key = env.ALERTS_NTFY_KEY;
  if (!key) return error("ntfy_unavailable", 503);
  const hosts = (env.ALERTS_TURNSTILE_HOSTNAMES ?? "plastiverse.live").split(",").map((x) => x.trim()).filter(Boolean);
  const ok = await verifyTurnstile(env.TURNSTILE_SECRET, typeof body.turnstileToken === "string" ? body.turnstileToken.slice(0, 2048) : "", request.headers.get("CF-Connecting-IP"), { hostnames: hosts, action: "alerts_ntfy" });
  if (!ok) return error("bot_check_failed", 403);
  const ip = await keyedHash(key, `ntfy-ip:${Math.floor(now / DAY)}`, request.headers.get("CF-Connecting-IP") ?? "unknown");
  const bucket = `ntfy:${ip}:${Math.floor(now / HOUR)}`;
  const hit = await db.prepare("INSERT INTO alert_rate_windows (bucket,count,expires_at) VALUES (?1,1,?2) ON CONFLICT(bucket) DO UPDATE SET count=count+1 RETURNING count")
    .bind(bucket, (Math.floor(now / HOUR) + 1) * HOUR).first<{ count: number }>();
  if (!hit || hit.count > 5) return error("rate_limited", 429);
  const ruleHash = await hmacHex(key, query.canonical);
  const expires = now + 365 * DAY;
  const cap = Number(env.ALERTS_NTFY_MAX ?? "500");
  const proposedTopic = randomTopic();
  const inserted = await db.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) SELECT ?1,?2,?3,?4,?4,?5 WHERE ((SELECT COUNT(*) FROM alert_ntfy_topics WHERE expires_at > ?4) < ?6 OR EXISTS (SELECT 1 FROM alert_ntfy_topics WHERE rule_hash = ?1)) ON CONFLICT(rule_hash) DO UPDATE SET last_requested=excluded.last_requested,expires_at=excluded.expires_at RETURNING topic")
    .bind(ruleHash, query.canonical, proposedTopic, now, expires, Number.isFinite(cap) ? cap : 500).first<{ topic: string }>();
  const result = inserted ?? await db.prepare("SELECT topic FROM alert_ntfy_topics WHERE rule_hash=?1").bind(ruleHash).first<{ topic: string }>();
  if (!result) return error("ntfy_full", 503);
  const topic = result.topic;
  let welcome: "sent" | "throttled" | "quota" | "failed" = "failed";
  const welcomeDay = Math.floor(now / DAY);
  let welcomeReserved = false;
  try {
    const welcomeWindow = Math.floor(now / WELCOME_WINDOW);
    const welcomeHit = await db.prepare("INSERT INTO alert_rate_windows (bucket,count,expires_at) VALUES (?1,1,?2) ON CONFLICT(bucket) DO UPDATE SET count=count+1 RETURNING count")
      .bind(`ntfy-welcome:${ruleHash}:${welcomeWindow}`, (welcomeWindow + 1) * WELCOME_WINDOW).first<{ count: number }>();
    if (!welcomeHit) throw new Error("welcome_throttle_failed");
    if (welcomeHit.count !== 1) welcome = "throttled";
    else {
      const configuredDailyCap = Number(env.ALERTS_NTFY_DAILY ?? "100");
      const dailyCap = Number.isFinite(configuredDailyCap) ? configuredDailyCap : 100;
      const reservation = await db.prepare("INSERT INTO alert_quota(kind,period,used,updated_at) SELECT 'ntfy_welcome_day',?1,1,?2 WHERE ?3 > 0 ON CONFLICT(kind,period) DO UPDATE SET used=used+1,updated_at=excluded.updated_at WHERE alert_quota.used < ?3 RETURNING used")
        .bind(welcomeDay, now, dailyCap).first<{ used: number }>();
      if (!reservation) welcome = "quota";
      else {
        welcomeReserved = true;
        const expiresDate = new Date(expires).toISOString().slice(0, 10);
        const text = `This topic works. Each Monday you will get one alert listing new papers that match your choices, only when there are matches. This topic stops on ${expiresDate} unless you get your topic again at plastiverse.live/updates.`;
        const response = await fetcher(`https://ntfy.sh/${topic}`, {
          method: "POST",
          headers: {
            Title: "Plastiverse Live: phone alerts are set up",
            Tags: "white_check_mark",
            Click: "https://plastiverse.live/updates",
            "Content-Type": "text/plain; charset=utf-8",
          },
          body: text,
          signal: AbortSignal.timeout(5000),
        });
        if (response.ok) welcome = "sent";
        else {
          // Clear the flag first so an ambiguous release failure is never retried (no undercount).
          welcomeReserved = false;
          await db.prepare("UPDATE alert_quota SET used=MAX(used-1,0),updated_at=?2 WHERE kind='ntfy_welcome_day' AND period=?1").bind(welcomeDay, now).run();
          welcome = "failed";
        }
      }
    }
  } catch {
    if (welcomeReserved) {
      try { await db.prepare("UPDATE alert_quota SET used=MAX(used-1,0),updated_at=?2 WHERE kind='ntfy_welcome_day' AND period=?1").bind(welcomeDay, now).run(); } catch { /* Keep registration successful if quota cleanup also fails. */ }
    }
    welcome = "failed";
  }
  return Response.json({ topic, subscribe_url: `https://ntfy.sh/${topic}`, expires_at: expires, welcome }, { headers: CHANNEL_HEADERS });
}

function preferencesFromCanonical(canonical: string): Preferences | null {
  const parsed = parseChannelQuery(new URL(`https://channels.invalid/alerts/atom?${canonical}`));
  return parsed?.canonical === canonical ? parsed.prefs : null;
}

export async function runNtfyPublish(env: ChannelEnv, now: number, fetcher: typeof fetch = fetch): Promise<{ week: number | null; rows: number; published: number; stopped429: boolean }> {
  const db = env.ALERTS_DB;
  const summary = { week: null as number | null, rows: 0, published: 0, stopped429: false };
  if (!db || env.ALERTS_CHANNELS_OPEN !== "true" || !env.ALERTS_NTFY_KEY) return summary;
  const week = await db.prepare("SELECT week_start FROM alert_weeks WHERE state='ready' ORDER BY week_start DESC LIMIT 1").first<{ week_start: number }>();
  if (!week) return summary;
  summary.week = week.week_start;
  const rows = await db.prepare("SELECT rule_hash,canonical,topic,expires_at FROM alert_ntfy_topics WHERE expires_at > ?1 AND (last_published_week IS NULL OR last_published_week != ?2) ORDER BY last_requested LIMIT 40")
    .bind(now, new Date(week.week_start).toISOString().slice(0, 10)).all<{ rule_hash: string; canonical: string; topic: string; expires_at: number }>();
  summary.rows = rows.results.length;
  if (!rows.results.length) return summary;
  const prefs = rows.results.map((r) => preferencesFromCanonical(r.canonical));
  const union: Preferences = {
    rules: prefs.flatMap((p) => p?.rules ?? []),
    follows: { authors: [...new Set(prefs.flatMap((p) => p?.follows.authors ?? []))], institutions: [...new Set(prefs.flatMap((p) => p?.follows.institutions ?? []))] },
    journal: { excludeSources: [], minCitedness: null },
  };
  const candidates = await loadCandidates(db, week.week_start, union, CHANNEL_CANDIDATE_CAP + 1, { topicPrefilter: true });
  if (candidates.length > CHANNEL_CANDIDATE_CAP) return summary;
  const day = Math.floor(now / DAY);
  const max = Number(env.ALERTS_NTFY_DAILY ?? "100");
  const processed: string[] = [];
  const toSend: { row: typeof rows.results[number]; matched: ReturnType<typeof matchWorks>["works"] }[] = [];
  const weekId = new Date(week.week_start).toISOString().slice(0, 10);
  for (let i = 0; i < rows.results.length; i++) {
    const row = rows.results[i];
    const pref = prefs[i];
    if (!pref) continue;
    const matched = matchWorks(pref, candidates).works;
    if (matched.length) toSend.push({ row, matched });
    else processed.push(row.rule_hash);
  }
  const quotaLimit = Number.isFinite(max) ? max : 100;
  const reservations = toSend.length ? await db.batch(toSend.map(() => db.prepare(
    "INSERT INTO alert_quota(kind,period,used,updated_at) SELECT 'ntfy_day',?1,1,?2 WHERE ?3 > 0 ON CONFLICT(kind,period) DO UPDATE SET used=used+1,updated_at=excluded.updated_at WHERE alert_quota.used < ?3 RETURNING used",
  ).bind(day, now, quotaLimit))) : [];
  const release: D1PreparedStatement[] = [];
  let stoppedAt = -1;
  for (let i = 0; i < toSend.length; i++) {
    const { row, matched } = toSend[i];
    if (!reservations[i]?.results?.length) break;
    const titles = matched.slice(0, 5).map((m) => m.work.title).join("\n");
    const renew = row.expires_at - now <= 30 * DAY ? "\nRenew: open https://plastiverse.live/updates and tap Phone again." : "";
    let sent = false;
    try {
      const response = await fetcher(`https://ntfy.sh/${row.topic}`, { method: "POST", headers: { Title: `Plastiverse Live: ${matched.length} new papers`, Click: "https://plastiverse.live/updates", Tags: "newspaper", "Content-Type": "text/plain; charset=utf-8" }, body: truncateUtf8(`${titles}${renew}`, 4000) });
      sent = response.ok;
      if (response.status === 429) summary.stopped429 = true;
    } catch { /* Keep failed sends eligible and release their quota reservation. */ }
    if (sent) {
      summary.published++;
      processed.push(row.rule_hash);
    } else {
      release.push(db.prepare("UPDATE alert_quota SET used=MAX(used-1,0),updated_at=?2 WHERE kind='ntfy_day' AND period=?1").bind(day, now));
    }
    if (summary.stopped429) { stoppedAt = i; break; }
  }
  // Release reserved quota for rows not attempted after quota exhaustion or ntfy's 429 response.
  if (stoppedAt >= 0) {
    for (let i = stoppedAt + 1; i < toSend.length; i++) {
      if (reservations[i]?.results?.length) release.push(db.prepare("UPDATE alert_quota SET used=MAX(used-1,0),updated_at=?2 WHERE kind='ntfy_day' AND period=?1").bind(day, now));
    }
  }
  const statements: D1PreparedStatement[] = [];
  statements.push(...release);
  for (const hash of processed) statements.push(db.prepare("UPDATE alert_ntfy_topics SET last_published_week=?2 WHERE rule_hash=?1").bind(hash, weekId));
  if (statements.length) await db.batch(statements);
  return summary;
}

export async function purgeExpiredNtfy(db: D1Database, now: number): Promise<number> {
  const result = await db.prepare("DELETE FROM alert_ntfy_topics WHERE expires_at <= ?1").bind(now).run();
  return result.meta.changes ?? 0;
}

export { LIMITS };
