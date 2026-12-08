import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { handle } from "../src/index";
import { canonicalChannelQuery, CHANNEL_CANDIDATE_CAP, handleAtom, handleNtfyRegister, purgeExpiredNtfy, runNtfyPublish } from "../src/alerts_channels";
import { countD1, type D1Counts } from "./d1_counter";
import { clearAlerts, publishWeek, work, DAY } from "./alerts_fixtures";

beforeEach(clearAlerts);
const now = Date.UTC(2026, 11, 8, 12);
const query = new URLSearchParams();
query.set("rule", JSON.stringify({ allTopics: false, topics: ["t1"], places: ["world"] }));
const canonical = query.toString();
const withVars = (overrides: Record<string, unknown> = {}) => ({ ...env, ALERTS_CHANNELS_OPEN: "true", ALERTS_NTFY_KEY: "ntfy-test-key-0123456789", ...overrides });

async function seedCandidateWeek(count: number, topicEvery = 0) {
  const week = Date.UTC(2026, 11, 7);
  await env.ALERTS_DB.prepare("INSERT INTO alert_weeks(week_start,build_id,checksum,expected_works,expected_keys,expected_chunks,state,created_at,ready_at) VALUES(?1,'b','b',?2,?3,1,'ready',?4,?4)")
    .bind(week, count, count + (topicEvery ? Math.ceil(count / topicEvery) : 0), now).run();
  await env.ALERTS_DB.prepare("WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n WHERE x<?2) INSERT INTO alert_works(week_start,work_id,title,published_at) SELECT ?1,'W'||x,'Candidate '||x,?1+x FROM n")
    .bind(week, count).run();
  await env.ALERTS_DB.prepare("INSERT INTO alert_work_keys(week_start,work_id,kind,value) SELECT week_start,work_id,'place','world' FROM alert_works WHERE week_start=?1")
    .bind(week).run();
  if (topicEvery) {
    await env.ALERTS_DB.prepare("INSERT INTO alert_work_keys(week_start,work_id,kind,value) SELECT week_start,work_id,'topic','air' FROM alert_works WHERE week_start=?1 AND CAST(SUBSTR(work_id,2) AS INTEGER) % ?2 = 0")
      .bind(week, topicEvery).run();
  }
}

function atomUrl(rule: Record<string, unknown>) {
  const q = new URLSearchParams();
  q.set("rule", JSON.stringify(rule));
  return `https://x/alerts/atom?${q}`;
}

async function ntfyRegister(q = canonical, token = "ok") {
  return handle(new Request("https://api.plastiverse.live/alerts/ntfy/register", {
    method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": "203.0.113.7" },
    body: JSON.stringify({ query: q, turnstileToken: token }),
  }), withVars(), now);
}

async function ntfyRegisterWithFetcher(at: number, fetcher: typeof fetch, overrides: Record<string, unknown> = {}) {
  return handleNtfyRegister(new Request("https://api.plastiverse.live/alerts/ntfy/register", {
    method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": "203.0.113.7" },
    body: JSON.stringify({ query: canonical, turnstileToken: "ok" }),
  }), withVars(overrides) as never, at, fetcher);
}

describe("filtered public channels", () => {
  it("canonicalizes rule ordering and redirects valid non-canonical Atom URLs", async () => {
    const prefs = { rules: [{ allTopics: false, topics: ["t2", "t1", "t1"], places: ["US", "world"] }], follows: { authors: [], institutions: [] }, journal: { excludeSources: [], minCitedness: null } };
    expect(canonicalChannelQuery(prefs)).toContain("%7B%22allTopics%22%3Afalse%2C%22topics%22%3A%5B%22t1%22%2C%22t2%22%5D");
    const res = await handle(new Request(`https://api.plastiverse.live/alerts/atom?${canonical}&weeks=1`), withVars(), now);
    expect(res.status).toBe(301);
    expect(res.headers.get("Location")).toBe(`https://api.plastiverse.live/alerts/atom?${canonical}`);
  });

  it("rejects unknown, duplicate scalar, malformed, oversized and empty queries", async () => {
    for (const q of ["bad=1", "weeks=1&weeks=2", "min_citedness=0", "rule=nope", "rule=x".padEnd(4097, "x")]) {
      expect((await handleAtom(new Request(`https://x/alerts/atom?${q}`), withVars(), now)).status).toBe(400);
    }
  });

  it("enforces all preference limits from the email parser", async () => {
    const rules = (n: number, topics: string[] = ["t1"], places: string[] = ["world"]) => Array.from({ length: n }, () => ({ allTopics: false, topics, places }));
    const cases = [
      new URLSearchParams(rules(6).map((r) => ["rule", JSON.stringify(r)])),
      new URLSearchParams([["rule", JSON.stringify(rules(1, ["a", "b", "c", "d"])[0])]]),
      new URLSearchParams([["rule", JSON.stringify(rules(1, ["t1"], Array.from({ length: 11 }, (_, i) => `p${i}`))[0])]]),
      new URLSearchParams(Array.from({ length: 11 }, (_, i) => ["author", `A${i + 1}`])),
      new URLSearchParams(Array.from({ length: 11 }, (_, i) => ["institution", `I${i + 1}`])),
      new URLSearchParams(Array.from({ length: 21 }, (_, i) => ["exclude", `S${i + 1}`])),
      new URLSearchParams([["rule", JSON.stringify(rules(1)[0])], ["min_citedness", "1000.1"]]),
      new URLSearchParams(),
    ];
    for (const q of cases) expect((await handleAtom(new Request(`https://x/alerts/atom?${q}`), withVars(), now)).status).toBe(400);
  });

  it("is public-data gated, serves only ready weeks, escapes XML and omits abstracts", async () => {
    await publishWeek("2026-11-30", [work("W123", { title: "A <test> & \"quote\"", abstract_excerpt: "SECRET ABSTRACT", author_names: ["A & B"], source_id: "S1" })], [{ id: "S1", display_name: "J <One>", two_yr_mean_citedness: 2 }]);
    const staged = await env.ALERTS_DB.prepare("INSERT INTO alert_weeks (week_start,build_id,checksum,expected_works,expected_keys,expected_sources,expected_chunks,state,created_at) VALUES (?1,'staged','x',0,0,0,0,'staged',?2)").bind(Date.UTC(2026, 11, 7), now).run();
    expect(staged.meta.changes).toBe(1);
    const res = await handleAtom(new Request(`https://api.plastiverse.live/alerts/atom?${canonical}`), withVars(), now);
    expect(res.status).toBe(200);
    expect(res.headers.get("Content-Type")).toContain("application/atom+xml");
    const text = await res.text();
    expect(text).toContain("A &lt;test&gt; &amp; &quot;quote&quot;");
    expect(text).toContain("A &amp; B");
    expect(text).not.toContain("SECRET ABSTRACT");
    expect(text).toContain("alerts/work/W123");
    expect(res.headers.get("Access-Control-Allow-Origin")).toBe("*");
    expect((await handleAtom(new Request(`https://x/alerts/atom?${canonical}`), withVars({ ALERTS_CHANNELS_OPEN: "false" }), now)).status).toBe(503);
    expect((await handleAtom(new Request(`https://x/alerts/atom?${canonical}`), withVars({ ALERTS_DB: undefined }), now)).status).toBe(503);
  });

  it("prefilters topic plus world before applying the channel capacity limit", async () => {
    await seedCandidateWeek(600, 10);
    const res = await handleAtom(new Request(atomUrl({ allTopics: false, topics: ["air"], places: ["world"] })), withVars(), now);
    expect(res.status).toBe(200);
    const text = await res.text();
    expect([...text.matchAll(/<entry>/g)]).toHaveLength(60);
    expect(text).toContain("W600");
    expect(text).not.toContain("W599");
  });

  it("allows all-topics worldwide feeds with 600 candidates and caps output at 100 entries", async () => {
    await seedCandidateWeek(600);
    const res = await handleAtom(new Request(atomUrl({ allTopics: true, topics: [], places: ["world"] })), withVars(), now);
    expect(res.status).toBe(200);
    expect([...((await res.text()).matchAll(/<entry>/g))]).toHaveLength(100);
    expect(CHANNEL_CANDIDATE_CAP).toBe(1000);
  });

  it("fails closed when the indexed candidate set exceeds 1000", async () => {
    await seedCandidateWeek(CHANNEL_CANDIDATE_CAP + 1);
    const unique = new URL(atomUrl({ allTopics: true, topics: [], places: ["world"] }));
    unique.searchParams.set("min_citedness", "1");
    expect((await handleAtom(new Request(unique), withVars(), now)).status).toBe(503);
  });

  it("keeps entry IDs stable across filters and reads the latest week by default and at most four recent ready weeks", async () => {
    const recent = ["2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07"];
    for (const [i, week] of recent.entries()) await publishWeek(week, [work(`W${i + 1}`, { author_ids: ["A123"] })]);
    const oneRule = new URLSearchParams(canonical);
    oneRule.append("author", "A123");
    const latestOnly = await handleAtom(new Request(`https://x/alerts/atom?${canonical}`), withVars(), now);
    expect([...(await latestOnly.text()).matchAll(/alerts\/work\/W\d+/g)]).toHaveLength(1);
    const a = await handleAtom(new Request(`https://x/alerts/atom?${canonical}&weeks=4`), withVars(), now);
    const b = await handleAtom(new Request(`https://x/alerts/atom?${oneRule}&weeks=4`), withVars(), now);
    const aXml = await a.text();
    const bXml = await b.text();
    expect([...aXml.matchAll(/alerts\/work\/W\d+/g)].map((m) => m[0])).toHaveLength(4);
    expect([...aXml.matchAll(/alerts\/work\/W\d+/g)].map((m) => m[0])).toEqual([...bXml.matchAll(/alerts\/work\/W\d+/g)].map((m) => m[0]));
  });

  it("registers an identical canonical rule idempotently and fails Turnstile closed", async () => {
    const original = globalThis.fetch;
    globalThis.fetch = vi.fn(async () => Response.json({ success: true, hostname: "plastiverse.live", action: "alerts_ntfy" }));
    try {
      const a = await ntfyRegister();
      const b = await ntfyRegister();
      expect(a.status).toBe(200);
      expect((await a.json<{ topic: string }>()).topic).toBe((await b.json<{ topic: string }>()).topic);
      expect(await env.ALERTS_DB.prepare("SELECT COUNT(*) AS n FROM alert_ntfy_topics").first<{ n: number }>()).toMatchObject({ n: 1 });
      globalThis.fetch = vi.fn(async () => Response.json({ success: false }));
      expect((await ntfyRegister(canonical, "bad")).status).toBe(403);
      globalThis.fetch = vi.fn(async () => Response.json({ success: true, hostname: "plastiverse.live", action: "alerts_ntfy" }));
      const another = new URLSearchParams();
      another.append("author", "A777");
      expect((await handle(new Request("https://api.plastiverse.live/alerts/ntfy/register", { method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": "203.0.113.7" }, body: JSON.stringify({ query: another.toString(), turnstileToken: "ok" }) }), withVars({ ALERTS_NTFY_MAX: "1" }), now)).status).toBe(503);
      for (let i = 0; i < 2; i++) expect((await ntfyRegister()).status).toBe(200);
      expect((await ntfyRegister()).status).toBe(429);
    } finally { globalThis.fetch = original; }
  });

  it("sends one welcome per rule in each one-minute window", async () => {
    const original = globalThis.fetch;
    globalThis.fetch = vi.fn(async () => Response.json({ success: true, hostname: "plastiverse.live", action: "alerts_ntfy" }));
    const fetcher = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response("ok"));
    try {
      const first = await ntfyRegisterWithFetcher(now, fetcher);
      const firstBody = await first.json<{ topic: string; subscribe_url: string; expires_at: number; welcome: string }>();
      expect(first.status).toBe(200);
      expect(firstBody).toMatchObject({ subscribe_url: `https://ntfy.sh/${firstBody.topic}`, expires_at: now + 365 * DAY, welcome: "sent" });
      expect(fetcher).toHaveBeenCalledTimes(1);
      const [url, init] = fetcher.mock.calls[0];
      expect(url).toBe(`https://ntfy.sh/${firstBody.topic}`);
      expect(init?.headers).toMatchObject({
        Title: "Plastiverse Live: phone alerts are set up",
        Tags: "white_check_mark",
        Click: "https://plastiverse.live/updates",
        "Content-Type": "text/plain; charset=utf-8",
      });
      expect(init?.signal).toBeInstanceOf(AbortSignal);
      expect(init?.body).toContain("This topic works");
      expect(init?.body).toContain("2027-12-08");

      const second = await ntfyRegisterWithFetcher(now + 30_000, fetcher);
      expect(second.status).toBe(200);
      expect(await second.json()).toMatchObject({ topic: firstBody.topic, welcome: "throttled" });
      expect(fetcher).toHaveBeenCalledTimes(1);

      const nextWindow = await ntfyRegisterWithFetcher(now + 60_000, fetcher);
      expect(nextWindow.status).toBe(200);
      expect(await nextWindow.json()).toMatchObject({ topic: firstBody.topic, welcome: "sent" });
      expect(fetcher).toHaveBeenCalledTimes(2);
    } finally { globalThis.fetch = original; }
  });

  it("releases welcome quota when ntfy fails and reports an exhausted quota", async () => {
    const original = globalThis.fetch;
    globalThis.fetch = vi.fn(async () => Response.json({ success: true, hostname: "plastiverse.live", action: "alerts_ntfy" }));
    try {
      const failedFetcher = vi.fn(async () => new Response("no", { status: 500 }));
      const failed = await ntfyRegisterWithFetcher(now, failedFetcher);
      expect(failed.status).toBe(200);
      const failedBody = await failed.json<{ topic: string; welcome: string }>();
      expect(failedBody).toMatchObject({ welcome: "failed" });
      expect(failedBody.topic).toMatch(/^pv-[a-z2-7]{24}$/);
      expect(await env.ALERTS_DB.prepare("SELECT used FROM alert_quota WHERE kind='ntfy_welcome_day' AND period=?1").bind(Math.floor(now / DAY)).first<{ used: number }>()).toMatchObject({ used: 0 });

      await env.ALERTS_DB.prepare("INSERT INTO alert_quota(kind,period,used,updated_at) VALUES('ntfy_welcome_day',?1,1,?2) ON CONFLICT(kind,period) DO UPDATE SET used=1,updated_at=excluded.updated_at").bind(Math.floor(now / DAY), now).run();
      const blockedFetcher = vi.fn(async () => new Response("unexpected"));
      const quota = await ntfyRegisterWithFetcher(now + 60_000, blockedFetcher, { ALERTS_NTFY_DAILY: "1" });
      expect(quota.status).toBe(200);
      expect(await quota.json()).toMatchObject({ topic: failedBody.topic, welcome: "quota" });
      expect(blockedFetcher).not.toHaveBeenCalled();
    } finally { globalThis.fetch = original; }
  });

  it("returns CORS 503 for a missing ntfy key without calling Turnstile", async () => {
    const original = globalThis.fetch;
    const turnstile = vi.fn();
    globalThis.fetch = turnstile;
    try {
      const res = await handle(new Request("https://api.plastiverse.live/alerts/ntfy/register", {
        method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": "203.0.113.7" },
        body: JSON.stringify({ query: canonical, turnstileToken: "ok" }),
      }), withVars({ ALERTS_NTFY_KEY: undefined }), now);
      expect(res.status).toBe(503);
      expect(await res.json()).toEqual({ error: "ntfy_unavailable" });
      expect(res.headers.get("Access-Control-Allow-Origin")).toBe("*");
      expect(turnstile).not.toHaveBeenCalled();
    } finally { globalThis.fetch = original; }
  });

  it("enforces concurrent topic caps and resolves same-rule insert races", async () => {
    const original = globalThis.fetch;
    globalThis.fetch = vi.fn(async () => Response.json({ success: true, hostname: "plastiverse.live", action: "alerts_ntfy" }));
    const register = (q: string) => handle(new Request("https://api.plastiverse.live/alerts/ntfy/register", {
      method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": crypto.randomUUID() },
      body: JSON.stringify({ query: q, turnstileToken: "ok" }),
    }), withVars({ ALERTS_NTFY_MAX: "1" }), now);
    try {
      const [a, b] = await Promise.all([register(canonical), register(canonical)]);
      expect([a.status, b.status].sort()).toEqual([200, 200]);
      expect((await a.json<{ topic: string }>()).topic).toBe((await b.json<{ topic: string }>()).topic);
      await clearAlerts();
      const other = new URLSearchParams(); other.append("author", "A777");
      const concurrentDifferent = new URLSearchParams(); concurrentDifferent.append("author", "A778");
      const [c, d] = await Promise.all([register(other.toString()), register(concurrentDifferent.toString())]);
      expect([c.status, d.status].sort()).toEqual([200, 503]);
      expect(await env.ALERTS_DB.prepare("SELECT COUNT(*) AS n FROM alert_ntfy_topics WHERE expires_at > ?1").bind(now).first<{ n: number }>()).toMatchObject({ n: 1 });
    } finally { globalThis.fetch = original; }
  });

  it("renews an expired rule's topic even when the active-topic cap is full", async () => {
    const original = globalThis.fetch;
    globalThis.fetch = vi.fn(async () => Response.json({ success: true, hostname: "plastiverse.live", action: "alerts_ntfy" }));
    const register = () => handle(new Request("https://api.plastiverse.live/alerts/ntfy/register", {
      method: "POST", headers: { "Content-Type": "application/json", "CF-Connecting-IP": crypto.randomUUID() },
      body: JSON.stringify({ query: canonical, turnstileToken: "ok" }),
    }), withVars({ ALERTS_NTFY_MAX: "1" }), now);
    try {
      const first = await register();
      const topic = (await first.json<{ topic: string }>()).topic;
      await env.ALERTS_DB.batch([
        env.ALERTS_DB.prepare("UPDATE alert_ntfy_topics SET expires_at=?1").bind(now - 1),
        env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES ('other','author=A1','pv-other',?1,?1,?2)").bind(now, now + 1000),
      ]);
      const again = await register();
      expect(again.status).toBe(200);
      expect((await again.json<{ topic: string }>()).topic).toBe(topic);
      const row = await env.ALERTS_DB.prepare("SELECT expires_at FROM alert_ntfy_topics WHERE topic=?1").bind(topic).first<{ expires_at: number }>();
      expect(row!.expires_at).toBeGreaterThan(now);
    } finally { globalThis.fetch = original; }
  });

  it("publishes at most forty rows, uses one work candidate query, obeys daily cap and purges expired topics", async () => {
    await publishWeek("2026-11-30", [work("W1")]);
    const original = globalThis.fetch;
    const calls: string[] = [];
    globalThis.fetch = vi.fn(async (input) => { calls.push(String(input)); return new Response("ok"); });
    try {
      await env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES ('h',?1,'pv-abcdefghijklmnopqrstuvwx',?2,?2,?3)").bind(canonical, now, now + DAY).run();
      const counts: D1Counts = { statements: 0, batchCalls: 0 };
      const countedEnv = { ...withVars(), ALERTS_DB: countD1(env.ALERTS_DB, counts) } as never;
      const result = await runNtfyPublish(countedEnv, now, globalThis.fetch);
      expect(result.published).toBe(1);
      expect(calls).toHaveLength(1);
      expect(counts.statements).toBeLessThanOrEqual(6);
      await env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES ('expired',?1,'pv-zyxwvutsrqponmlkjihgfedc',?2,?2,?3)").bind(canonical, now - DAY, now - 1).run();
      expect(await purgeExpiredNtfy(env.ALERTS_DB, now)).toBe(1);
      await env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES ('exact-expired',?1,'pv-aaaaaaaaaaaaaaaaaaaaaaaa',?2,?2,?2)").bind(canonical, now).run();
      expect(await purgeExpiredNtfy(env.ALERTS_DB, now)).toBe(1);
      await env.ALERTS_DB.prepare("INSERT INTO alert_quota(kind,period,used,updated_at) VALUES('ntfy_day',?1,100,?2) ON CONFLICT(kind,period) DO UPDATE SET used=100").bind(Math.floor(now / DAY), now).run();
      const capResult = await runNtfyPublish(withVars(), now, globalThis.fetch);
      expect(capResult.published).toBe(0);
    } finally { globalThis.fetch = original; }
  });

  it("caps one publish invocation at forty topic notifications", async () => {
    await publishWeek("2026-11-30", [work("W1")]);
    for (let i = 0; i < 41; i++) await env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES (?1,?2,?3,?4,?4,?5)").bind(`batch-${i}`, canonical, `pv-${i.toString().padStart(24, "a")}`, now, now + DAY).run();
    const fetcher = vi.fn(async () => new Response("ok"));
    const result = await runNtfyPublish(withVars(), now, fetcher as never);
    expect(result.rows).toBe(40);
    expect(result.published).toBe(40);
    expect(fetcher).toHaveBeenCalledTimes(40);
  });

  it("stops publishing on ntfy 429", async () => {
    await publishWeek("2026-11-30", [work("W1")]);
    for (let i = 0; i < 2; i++) await env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES (?1,?2,?3,?4,?4,?5)").bind(`h${i}`, canonical, `pv-${String(i).padStart(24, "a")}`, now, now + DAY).run();
    const fetcher = vi.fn(async () => new Response("", { status: 429 }));
    const result = await runNtfyPublish(withVars(), now, fetcher as never);
    expect(result.stopped429).toBe(true);
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(await env.ALERTS_DB.prepare("SELECT COUNT(*) AS n FROM alert_ntfy_topics WHERE last_published_week IS NOT NULL").first<{ n: number }>()).toMatchObject({ n: 0 });
    expect(await env.ALERTS_DB.prepare("SELECT used FROM alert_quota WHERE kind='ntfy_day' AND period=?1").bind(Math.floor(now / DAY)).first<{ used: number }>()).toMatchObject({ used: 0 });
  });

  it("retries non-429 failures and releases their quota reservation", async () => {
    await publishWeek("2026-11-30", [work("W1")]);
    await env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES ('retry',?1,'pv-bbbbbbbbbbbbbbbbbbbbbbbb',?2,?2,?3)").bind(canonical, now, now + DAY).run();
    const failed = await runNtfyPublish(withVars(), now, vi.fn(async () => new Response("no", { status: 503 })) as never);
    expect(failed.published).toBe(0);
    expect(await env.ALERTS_DB.prepare("SELECT used FROM alert_quota WHERE kind='ntfy_day' AND period=?1").bind(Math.floor(now / DAY)).first<{ used: number }>()).toMatchObject({ used: 0 });
    const retried = await runNtfyPublish(withVars(), now, vi.fn(async () => new Response("ok")) as never);
    expect(retried.published).toBe(1);
  });

  it("reserves concurrent sends against one shared daily quota", async () => {
    await publishWeek("2026-11-30", [work("W1")]);
    for (let i = 0; i < 2; i++) await env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES (?1,?2,?3,?4,?4,?5)").bind(`quota-${i}`, canonical, `pv-${String(i).padStart(24, "c")}`, now, now + DAY).run();
    const sends: string[] = [];
    const fetcher = vi.fn(async (input) => { sends.push(String(input)); await new Promise((resolve) => setTimeout(resolve, 5)); return new Response("ok"); });
    const limitedEnv = withVars({ ALERTS_NTFY_DAILY: "1" });
    const [a, b] = await Promise.all([runNtfyPublish(limitedEnv, now, fetcher), runNtfyPublish(limitedEnv, now, fetcher)]);
    expect(a.published + b.published).toBe(1);
    expect(sends).toHaveLength(1);
    expect(await env.ALERTS_DB.prepare("SELECT used FROM alert_quota WHERE kind='ntfy_day' AND period=?1").bind(Math.floor(now / DAY)).first<{ used: number }>()).toMatchObject({ used: 1 });
  });

  it("keeps Atom to five D1 queries and the publisher to at most forty ntfy calls", async () => {
    for (const [i, week] of ["2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30"].entries()) await publishWeek(week, [work(`W${i + 10}`)]);
    const counts: D1Counts = { statements: 0, batchCalls: 0 };
    const counted = withVars({ ALERTS_DB: countD1(env.ALERTS_DB, counts) }) as never;
    const queryUrl = `https://x/alerts/atom?${canonical}`;
    await handleAtom(new Request(queryUrl), counted, now);
    expect(counts.statements).toBeLessThanOrEqual(5);
    for (let i = 0; i < 40; i++) await env.ALERTS_DB.prepare("INSERT INTO alert_ntfy_topics(rule_hash,canonical,topic,created_at,last_requested,expires_at) VALUES (?1,?2,?3,?4,?4,?5)").bind(`limit-${i}`, canonical, `pv-${i.toString().padStart(24, "d")}`, now, now + DAY).run();
    const fetcher = vi.fn(async () => new Response("ok"));
    const publisherCounts: D1Counts = { statements: 0, batchCalls: 0 };
    await runNtfyPublish(withVars({ ALERTS_DB: countD1(env.ALERTS_DB, publisherCounts) }), now, fetcher as never);
    expect(fetcher).toHaveBeenCalledTimes(40);
    expect(publisherCounts.batchCalls).toBe(2);
    // Three direct D1 reads, two batched writes and forty ntfy requests = 45 subrequests.
    expect(fetcher.mock.calls.length + 3 + publisherCounts.batchCalls).toBeLessThanOrEqual(45);
  });
});
