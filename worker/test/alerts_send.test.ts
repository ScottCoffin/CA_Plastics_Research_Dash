import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import type { Preferences } from "../src/alerts";
import {
  DISPLAY_LIMIT,
  HTML_BUDGET_BYTES,
  loadCandidates,
  matchWorks,
  renderDigest,
  runAlertSends,
  TEXT_BUDGET_BYTES,
  type WorkRecord,
} from "../src/alerts_send";
import type { Env } from "../src/env";
import { handle } from "../src/index";
import { chooseSender, type EmailSender, MailHttpError, type OutgoingMail } from "../src/mail";
import { alertRequest, clearAlerts, DAY, mockAlertsTurnstile, publishWeek, rowCount, seedSubscriber, sendTime, signupBody, weekMs, work } from "./alerts_fixtures";

beforeEach(clearAlerts);

const WEEK = "2026-11-02";
const db = (): D1Database => env.ALERTS_DB;
const E = (extra: Record<string, unknown> = {}): Env => ({ ...env, ...extra }) as unknown as Env;

class FakeSender implements EmailSender {
  calls: OutgoingMail[] = [];
  delivered: OutgoingMail[] = [];
  constructor(public plan: ("ok" | "http" | "net")[] = []) {}
  async send(mail: OutgoingMail): Promise<string> {
    this.calls.push(mail);
    const mode = this.plan.shift() ?? "ok";
    if (mode === "http") throw new MailHttpError(500);
    if (mode === "net") throw new TypeError("network down");
    this.delivered.push(mail);
    return `prov-${this.delivered.length}`;
  }
}

async function delivery(id: string): Promise<Record<string, unknown> | null> {
  return db().prepare("SELECT * FROM alert_deliveries WHERE subscriber_id = ?1 AND week_start = ?2").bind(id, weekMs(WEEK)).first();
}

async function quota(kind: string): Promise<number> {
  return (await db().prepare("SELECT COALESCE(SUM(used), 0) AS n FROM alert_quota WHERE kind = ?1").bind(kind).first<{ n: number }>())?.n ?? 0;
}

// ---- pure matching ----

function rec(id: string, extra: Partial<Omit<WorkRecord, "places" | "topics">> & { places?: string[]; topics?: string[] } = {}): WorkRecord {
  const { places, topics, ...rest } = extra;
  return {
    id,
    title: `Paper ${id}`,
    publishedAt: Date.UTC(2026, 10, 3),
    sourceId: null,
    excerpt: null,
    abstractState: "unavailable",
    url: null,
    citedness: null,
    topics: new Set(topics ?? ["t1"]),
    places: new Set(places ?? ["world", "KE", "africa"]),
    authors: new Set(),
    institutions: new Set(),
    ...rest,
  };
}

function prefs(extra: Partial<Preferences> = {}): Preferences {
  return {
    rules: [{ allTopics: false, topics: ["t1"], places: ["KE"] }],
    follows: { authors: [], institutions: [] },
    journal: { excludeSources: [], minCitedness: null },
    ...extra,
  };
}

describe("matchWorks", () => {
  it("needs ALL selected topics of a rule and ANY selected place", () => {
    const rules = [{ allTopics: false, topics: ["t1", "t2"], places: ["KE", "NO"] }];
    const works = [
      rec("W1", { topics: ["t1", "t2", "t3"], places: ["world", "NO"] }),
      rec("W2", { topics: ["t1"], places: ["world", "KE"] }),
      rec("W3", { topics: ["t1", "t2"], places: ["world", "DE"] }),
    ];
    expect(matchWorks(prefs({ rules }), works).works.map((m) => m.work.id)).toEqual(["W1"]);
  });

  it("lets All topics include works with no topic tags, and Worldwide include works with no country", () => {
    const rules = [{ allTopics: true, topics: [], places: ["world"] }];
    const out = matchWorks(prefs({ rules }), [rec("W1", { topics: [], places: ["world"] })]);
    expect(out.total).toBe(1);
  });

  it("matches follows independently of rules and counts follow-only works", () => {
    const followed = rec("W2", { topics: ["zz"], places: ["world", "DE"], authors: new Set(["A1"]) });
    const out = matchWorks(
      prefs({ follows: { authors: ["A1"], institutions: ["I9"] } }),
      [rec("W1"), followed, rec("W3", { topics: ["zz"], places: ["world"], institutions: new Set(["I9"]) })],
    );
    expect(out.total).toBe(3);
    expect(out.followOnly).toBe(2);
    expect(out.perPlace).toEqual([{ key: "KE", label: "Kenya", count: 1 }]);
  });

  it("drops an explicitly excluded source, even for a followed author", () => {
    const works = [rec("W1", { sourceId: "S1" }), rec("W2", { sourceId: "S2", topics: ["zz"], authors: new Set(["A1"]) }), rec("W3")];
    const out = matchWorks(
      prefs({ follows: { authors: ["A1"], institutions: [] }, journal: { excludeSources: ["S1", "S2"], minCitedness: null } }),
      works,
    );
    expect(out.works.map((m) => m.work.id)).toEqual(["W3"]);
  });

  it("applies the threshold: equal passes, just below is dropped, unknown is kept", () => {
    const works = [
      rec("W1", { sourceId: "S1", citedness: 1.0 }),
      rec("W2", { sourceId: "S2", citedness: 0.9999 }),
      rec("W3", { sourceId: "S3", citedness: null }),
      rec("W4", { sourceId: null, citedness: null }),
      rec("W5", { sourceId: "S5", citedness: 3 }),
    ];
    const out = matchWorks(prefs({ journal: { excludeSources: [], minCitedness: 1.0 } }), works);
    expect(out.works.map((m) => m.work.id).sort()).toEqual(["W1", "W3", "W4", "W5"]);
    expect(matchWorks(prefs({ journal: { excludeSources: [], minCitedness: 0 } }), works).total).toBe(5);
  });

  it("ranks newest first with work ID as the tie-break", () => {
    const out = matchWorks(prefs(), [
      rec("W2", { publishedAt: 1000 }),
      rec("W1", { publishedAt: 1000 }),
      rec("W3", { publishedAt: 2000 }),
      rec("W4", { publishedAt: null }),
    ]);
    expect(out.works.map((m) => m.work.id)).toEqual(["W3", "W1", "W2", "W4"]);
  });

  it("counts a work once per place and reports overlap", () => {
    const rules = [{ allTopics: false, topics: ["t1"], places: ["KE", "NO", "africa"] }];
    const works = [rec("W1", { places: ["world", "KE", "NO", "africa", "europe"] }), rec("W2", { places: ["world", "KE", "africa"] }), rec("W3", { places: ["world", "NO", "europe"] })];
    const out = matchWorks(prefs({ rules }), works);
    expect(out.total).toBe(3);
    const counts = Object.fromEntries(out.perPlace.map((p) => [p.key, p.count]));
    expect(counts).toEqual({ KE: 2, NO: 2, africa: 2 });
    expect(out.overlapWorks).toBe(2);
    const text = renderDigest({ match: out, weekStart: weekMs(WEEK), siteOrigin: "https://plastiverse.live", settingsUrl: "https://x/s", unsubscribeUrl: "https://x/u" }).text;
    expect(text).toContain("3 papers");
    expect(text).toContain("more than one of your places");
    expect(text).toContain("Kenya 2");
  });
});

describe("candidate loading", () => {
  it("keeps the default lookup SQL and bindings unchanged", async () => {
    const statements: { sql: string; binds: unknown[] }[] = [];
    const spyingDb = {
      prepare(sql: string) {
        const statement = db().prepare(sql);
        return {
          bind(...binds: unknown[]) {
            statements.push({ sql, binds });
            return statement.bind(...binds);
          },
        };
      },
    } as unknown as D1Database;
    await loadCandidates(spyingDb, weekMs(WEEK), prefs());
    expect(statements).toEqual([{
      sql: "SELECT w.work_id AS id, w.title AS title, w.published_at AS published_at, w.source_id AS source_id, w.abstract_excerpt AS excerpt, " +
        "w.abstract_state AS state, w.url AS url, s.two_yr_mean_citedness AS citedness, s.name AS source_name, w.author_names_json, " +
        "(SELECT json_group_array(k.kind || ':' || k.value) FROM alert_work_keys k WHERE k.week_start = w.week_start AND k.work_id = w.work_id) AS keys " +
        "FROM alert_works w LEFT JOIN alert_week_sources s ON s.week_start = w.week_start AND s.source_id = w.source_id " +
        "WHERE w.week_start = ?1 AND w.work_id IN (SELECT work_id FROM alert_work_keys WHERE week_start = ?1 AND ((kind = 'place' AND value IN (SELECT value FROM json_each(?2))))) ",
      binds: [weekMs(WEEK), '["KE"]'],
    }]);
  });

  it("prefilters a superset of two-rule matches while keeping follow matches independent", async () => {
    await publishWeek(WEEK, [
      work("W1", { topic_ids: ["t1", "t2"], country_codes: ["KE"] }),
      work("W2", { topic_ids: ["t3"], country_codes: ["NO"] }),
      work("W3", { topic_ids: ["t2"], country_codes: ["KE"] }),
      work("W4", { topic_ids: ["other"], country_codes: ["DE"], author_ids: ["A1"] }),
      work("W5", { topic_ids: ["other"], country_codes: ["DE"], institution_ids: ["I1"] }),
    ]);
    const selection = prefs({
      rules: [
        { allTopics: false, topics: ["t1", "t2"], places: ["KE"] },
        { allTopics: false, topics: ["t3"], places: ["NO"] },
      ],
      follows: { authors: ["A1"], institutions: ["I1"] },
    });
    const candidates = await loadCandidates(db(), weekMs(WEEK), selection, undefined, { topicPrefilter: true });
    const matchedIds = matchWorks(selection, candidates).works.map((item) => item.work.id);
    expect(matchedIds).toEqual(["W1", "W2", "W4", "W5"]);
  });
});

describe("renderDigest", () => {
  it("shows more than 10 works, links titles to OpenAlex and adds Read more only for trimmed excerpts", () => {
    const works = Array.from({ length: 45 }, (_, i) =>
      rec(`W${100 + i}`, {
        publishedAt: Date.UTC(2026, 10, 3) - i * 1000,
        excerpt: `Excerpt ${i}`,
        abstractState: i === 0 ? "truncated" : i === 1 ? "truncated" : "complete",
        url: i === 0 ? "https://doi.org/10.1/x" : null,
      }),
    );
    const out = renderDigest({ match: matchWorks(prefs(), works), weekStart: weekMs(WEEK), siteOrigin: "https://plastiverse.live", settingsUrl: "https://x/s", unsubscribeUrl: "https://x/u" });
    expect(out.shown).toHaveLength(DISPLAY_LIMIT);
    expect(out.subject).toBe("New plastics research for your updates: 45 papers (week of 2026-11-02)");
    expect(out.text).toContain("Showing the 40 newest of 45");
    expect(out.text).toContain("Read more: https://doi.org/10.1/x");
    expect(out.text).toContain("Read more: https://openalex.org/W101");
    expect(out.text.match(/Read more:/g)).toHaveLength(2);
    expect(out.html).toContain('href="https://openalex.org/W100"');
    expect(out.text).toContain("Explore more research: https://plastiverse.live/");
  });

  it("counts unique papers per selected topic combination and matched place, and shows readable metadata", () => {
    const selected = [{ allTopics: false, topics: ["t1", "t2"], places: ["KE", "NO"] }];
    const works = [
      rec("W1", { topics: ["t1", "t2", "t3"], places: ["world", "KE", "NO"], authorNames: ["A. Researcher", "B. Scientist"], sourceName: "Open Research Archive", excerpt: "A useful abstract preview that should be clearly marked as a short preview.", abstractState: "complete" }),
      rec("W2", { topics: ["t1", "t2"], places: ["world", "KE"] }),
      rec("W3", { topics: ["t1", "t2"], places: ["world", "NO"] }),
      rec("W4", { topics: ["t1"], places: ["world", "KE"] }),
    ];
    const out = renderDigest({
      match: matchWorks(prefs({ rules: selected }), works),
      preferences: { rules: selected },
      weekStart: weekMs(WEEK),
      siteOrigin: "https://plastiverse.live",
      settingsUrl: "https://x/s",
      unsubscribeUrl: "https://x/u",
    });
    expect(out.text).toContain("By topic and place:");
    expect(out.text).toContain("T1 + T2 · Kenya: 2 papers");
    expect(out.text).toContain("T1 + T2 · Norway: 2 papers");
    expect(out.text).not.toContain("W4");
    expect(out.text).toContain("A. Researcher, B. Scientist | Open Research Archive");
    expect(out.text).toContain("Tags: T1, T2, T3");
    expect(out.text).toContain("“A useful abstract preview");
    expect(out.text).not.toContain("Preview: “");
    expect(out.html).toContain(">“A useful abstract preview");
    expect(out.html).not.toContain("<strong>Preview:</strong>");
    expect(out.html).toContain("table-layout:fixed");
  });

  it("adds a bounded actual tag by country breakdown for broad rules and excludes non-country place keys", () => {
    const selected = [{ allTopics: true, topics: [], places: ["world"] }];
    const works = [
      rec("W1", { topics: ["air", "plastisphere"], places: ["world", "africa", "KE", "NO", "US-CA", "XX"] }),
      rec("W2", { topics: ["air"], places: ["world", "africa", "KE"] }),
      rec("W3", { topics: [], places: ["world", "NO"] }),
    ];
    const out = renderDigest({
      match: matchWorks(prefs({ rules: selected }), works),
      preferences: { rules: selected },
      weekStart: weekMs(WEEK),
      siteOrigin: "https://plastiverse.live",
      settingsUrl: "https://x/s",
      unsubscribeUrl: "https://x/u",
    });
    expect(out.text).toContain("All topics · Worldwide: 3 papers");
    expect(out.text).toContain("Actual tagged topics × affiliation countries (top 4):");
    expect(out.text).toContain("Air · Kenya: 2 papers");
    expect(out.text).toContain("Plastisphere · Norway: 1 paper");
    expect(out.text).not.toContain("Worldwide: 2 papers");
    expect(out.text).not.toContain("Africa:");
    expect(out.text).not.toContain("US CA");
    expect(out.text).toContain("A paper can appear in more than one pair.");
    expect(out.text).toContain("Papers without a topic tag or known country code are omitted");
  });

  it("keeps an excerpt preview within 175 Unicode code points including its ellipsis", () => {
    const excerpt = `${"🧪e\u0301 field observations ".repeat(20)}`;
    const out = renderDigest({
      match: matchWorks(prefs(), [rec("W1", { excerpt, abstractState: "complete" })]),
      weekStart: weekMs(WEEK),
      siteOrigin: "https://plastiverse.live",
      settingsUrl: "https://x/s",
      unsubscribeUrl: "https://x/u",
    });
    const preview = out.text.match(/^ {3}“([^”]+)”$/m)?.[1] ?? "";
    expect(Array.from(preview).length).toBeLessThanOrEqual(175);
    expect(preview.endsWith("…")).toBe(true);
    expect(preview).not.toContain("\uFFFD");
  });

  it("keeps the worst case under the size budgets (long non-ASCII titles, max excerpts, 50 places)", () => {
    const places = Array.from({ length: 50 }, (_, i) => `place-${i}`);
    const rules = Array.from({ length: 5 }, (_, r) => ({ allTopics: false, topics: ["t1"], places: places.slice(r * 10, r * 10 + 10) }));
    const works = Array.from({ length: 40 }, (_, i) =>
      rec(`W${1000 + i}`, {
        title: `${"Ünïcödé–微塑料 ".repeat(40)}`.slice(0, 500),
        excerpt: "é".repeat(2000),
        abstractState: "truncated",
        url: `https://doi.org/10.1234/${"x".repeat(200)}`,
        publishedAt: Date.UTC(2026, 10, 3) - i,
        places: ["world", ...places],
      }),
    );
    const out = renderDigest({
      match: matchWorks(prefs({ rules }), works),
      weekStart: weekMs(WEEK),
      siteOrigin: "https://plastiverse.live",
      settingsUrl: `https://plastiverse.live/updates/manage#token=${"a".repeat(43)}`,
      unsubscribeUrl: `https://plastiverse.live/updates/unsubscribe#token=${"b".repeat(43)}`,
    });
    const bytes = (s: string): number => new TextEncoder().encode(s).length;
    expect(out.shown.length).toBeLessThan(DISPLAY_LIMIT);
    expect(out.shown.length).toBeGreaterThan(0);
    expect(bytes(out.html)).toBeLessThanOrEqual(HTML_BUDGET_BYTES);
    expect(bytes(out.html)).toBeLessThan(100 * 1024);
    expect(bytes(out.text)).toBeLessThanOrEqual(TEXT_BUDGET_BYTES);
    expect(out.html).toContain("updates/manage");
    expect(out.text).toContain("updates/unsubscribe");
  });
});

// ---- sending ----

const T = sendTime(WEEK);

async function seedWeek(): Promise<void> {
  const res = await publishWeek(
    WEEK,
    [
      work("W1", { topic_ids: ["t1"], country_codes: ["KE"], source_id: "S1" }),
      work("W2", { topic_ids: ["t2"], country_codes: ["NO"], source_id: "S2", publication_date: "2026-11-04" }),
      work("W3", { topic_ids: ["t1"], country_codes: ["KE", "NO"], source_id: "S3", publication_date: "2026-11-05" }),
    ],
    [
      { id: "S1", display_name: "One", two_yr_mean_citedness: 1.0 },
      { id: "S2", display_name: "Two", two_yr_mean_citedness: 0.9999 },
    ],
  );
  expect(res.status).toBe(200);
}

describe("sending", () => {
  it("sends one issue per reader even when several rules match, with unique counts", async () => {
    await seedWeek();
    const id = await seedSubscriber([
      { topics: ["t1"], places: ["KE"] },
      { topics: ["t2"], places: ["NO"] },
      { topics: "all", places: ["world"] },
    ]);
    const sender = new FakeSender();
    const summary = await runAlertSends(E(), T, sender);
    expect(summary).toMatchObject({ open: true, week: WEEK, due: 1, sent: 1 });
    expect(sender.delivered).toHaveLength(1);
    expect(sender.delivered[0].subject).toBe("New plastics research for your updates: 3 papers (week of 2026-11-02)");
    expect(sender.delivered[0].to).toBe(`${id}@example.org`);
    expect(sender.delivered[0].idempotencyKey).toBe(`alerts-${WEEK}-${id}`);
    expect(await delivery(id)).toMatchObject({ state: "sent", outcome: "accepted", provider_id: "prov-1", attempts: 1, payload: null });
    // A second tick and a manual replay never resend.
    await runAlertSends(E(), T + 15 * 60 * 1000, sender);
    expect(sender.calls).toHaveLength(1);
  });

  it("sends nothing for a reader with no matches and for a zero-work week", async () => {
    await seedWeek();
    const id = await seedSubscriber([{ topics: ["t9"], places: ["KE"] }]);
    const sender = new FakeSender();
    const summary = await runAlertSends(E(), T, sender);
    expect(summary.skipped).toBe(1);
    expect(sender.calls).toHaveLength(0);
    expect(await delivery(id)).toMatchObject({ state: "skipped" });

    await clearAlerts();
    await publishWeek("2026-11-09", [], [], "build-empty-0123456789", "empty");
    await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const empty = await runAlertSends(E(), sendTime("2026-11-09"), sender);
    expect(empty.skipped).toBe(1);
    expect(sender.calls).toHaveLength(0);
  });

  it("applies exclusions and the threshold boundary from the frozen source snapshot", async () => {
    await seedWeek();
    const excluding = await seedSubscriber([{ topics: "all", places: ["world"] }], { exclude: ["S1"] });
    const threshold = await seedSubscriber([{ topics: "all", places: ["world"] }], { minCitedness: 1.0 });
    const sender = new FakeSender();
    await runAlertSends(E(), T, sender);
    const byTo = (id: string): OutgoingMail => sender.delivered.find((m) => m.to === `${id}@example.org`) as OutgoingMail;
    // S1 excluded: W2 and W3 remain.
    expect(byTo(excluding).subject).toContain("2 papers");
    expect(byTo(excluding).text).not.toContain("openalex.org/W1\n");
    // Threshold 1.0: S1 (equal) kept, S2 (0.9999) dropped, S3 unknown kept.
    expect(byTo(threshold).subject).toContain("2 papers");
    expect(byTo(threshold).text).toContain("openalex.org/W1");
    expect(byTo(threshold).text).not.toContain("openalex.org/W2\n");
    expect(byTo(threshold).text).toContain("openalex.org/W3");
  });

  it("includes one-click unsubscribe headers, a settings link, no tracking and a working unsubscribe token", async () => {
    await seedWeek();
    const id = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const sender = new FakeSender();
    await runAlertSends(E(), T, sender);
    const mail = sender.delivered[0];
    expect(mail.headers?.["List-Unsubscribe-Post"]).toBe("List-Unsubscribe=One-Click");
    const unsubUrl = mail.headers?.["List-Unsubscribe"]?.slice(1, -1) as string;
    expect(unsubUrl).toMatch(/^https:\/\/api\.plastiverse\.live\/alerts\/unsubscribe\?token=[A-Za-z0-9_-]{43}$/);
    expect(mail.text).toMatch(/https:\/\/plastiverse\.live\/updates\/manage#token=[A-Za-z0-9_-]{43}/);
    expect(mail.html).toContain("/updates/manage#token=");
    expect(mail.text).toContain("/updates/unsubscribe#token=");
    expect((mail.html ?? "").match(/<img\b/g)).toHaveLength(1);
    expect(mail.html).not.toMatch(/utm_|pixel|track|<script|<style/i);
    expect(mail.text).not.toMatch(/utm_|track/i);
    expect(new TextEncoder().encode(mail.html ?? "").length).toBeLessThan(100 * 1024);
    // The manage token lives 7 days; the unsubscribe token is long-lived.
    const tokens = await db().prepare("SELECT purpose, expires_at - created_at AS ttl FROM alert_tokens WHERE subscriber_id = ?1").bind(id).all<{ purpose: string; ttl: number }>();
    expect(Object.fromEntries(tokens.results.map((t) => [t.purpose, t.ttl]))).toEqual({ manage: 7 * DAY, unsubscribe: 400 * DAY });
    // One-click POST from a mail client (no Origin) erases the subscription.
    const res = await handle(new Request(unsubUrl, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: "List-Unsubscribe=One-Click" }), E(), T);
    expect(res.status).toBe(200);
    expect(await db().prepare("SELECT 1 AS x FROM alert_subscribers WHERE id = ?1").bind(id).first()).toBeNull();
  });

  it("records a failed send and retries with the same key and payload, only within 24 hours", async () => {
    await seedWeek();
    const id = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const sender = new FakeSender(["http", "net", "ok"]);
    await runAlertSends(E(), T, sender);
    expect(await delivery(id)).toMatchObject({ state: "failed", outcome: "failed", attempts: 1 });
    const payload = (await delivery(id))?.payload;
    expect(payload).toMatch(/^v1\.[A-Za-z0-9_-]{16}\.[A-Za-z0-9_-]+$/);
    expect(payload).not.toContain("https://");
    // Backoff: the next tick one minute later does not retry.
    expect((await runAlertSends(E(), T + 60 * 1000, sender)).due).toBe(0);
    await runAlertSends(E(), T + 15 * 60 * 1000, sender);
    expect(await delivery(id)).toMatchObject({ state: "failed", outcome: "uncertain", attempts: 2 });
    await runAlertSends(E(), T + 30 * 60 * 1000, sender);
    expect(await delivery(id)).toMatchObject({ state: "sent", outcome: "accepted", attempts: 3 });
    expect(new Set(sender.calls.map((c) => c.idempotencyKey)).size).toBe(1);
    expect(new Set(sender.calls.map((c) => c.html)).size).toBe(1);

    // Outside the 24 hour window nothing is retried and the week is flagged for the owner.
    await clearAlerts();
    await seedWeek();
    const late = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const failing = new FakeSender(["net", "ok"]);
    await runAlertSends(E(), T, failing);
    const next = await runAlertSends(E(), T + 25 * 60 * 60 * 1000, failing);
    expect(next.due).toBe(0);
    expect(next.overdue).toBe(1);
    expect(failing.calls).toHaveLength(1);
    expect(await delivery(late)).toMatchObject({ state: "failed", outcome: "uncertain" });
  });

  it("stops retrying when the reader changes their choices", async () => {
    await seedWeek();
    const id = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const sender = new FakeSender(["http"]);
    await runAlertSends(E(), T, sender);
    await db().prepare("UPDATE alert_subscribers SET preference_revision = 2 WHERE id = ?1").bind(id).run();
    await runAlertSends(E(), T + 15 * 60 * 1000, sender);
    expect(sender.calls).toHaveLength(1);
    expect(await delivery(id)).toMatchObject({ state: "skipped", payload: null });
  });

  it("recalculates with the latest choices when they changed before any attempt", async () => {
    await seedWeek();
    const id = await seedSubscriber([{ topics: ["t2"], places: ["NO"] }]);
    await db().prepare("UPDATE alert_subscribers SET preference_revision = 5 WHERE id = ?1").bind(id).run();
    await db()
      .prepare("INSERT INTO alert_deliveries (subscriber_id, week_start, state, preference_revision, work_ids) VALUES (?1, ?2, 'pending', 1, '[]')")
      .bind(id, weekMs(WEEK))
      .run();
    const sender = new FakeSender();
    await runAlertSends(E(), T, sender);
    expect(sender.delivered).toHaveLength(1);
    expect(await delivery(id)).toMatchObject({ state: "sent", preference_revision: 5 });
  });

  it.each(["withdrawal", "settings change"])("skips a send after a %s between freezing and provider authorization", async (race) => {
    await seedWeek();
    const id = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const underlying = db();
    let authorizationPrepared = false;
    let intervened = false;
    const racedDb = {
      prepare(sql: string) {
        if (sql.startsWith("UPDATE alert_deliveries SET attempts = attempts + 1")) authorizationPrepared = true;
        return underlying.prepare(sql);
      },
      async batch(statements: D1PreparedStatement[]) {
        if (authorizationPrepared && !intervened) {
          expect(await delivery(id)).toMatchObject({ payload: expect.any(String), attempts: 0 });
          if (race === "withdrawal") await underlying.prepare("DELETE FROM alert_subscribers WHERE id = ?1").bind(id).run();
          else await underlying.prepare("UPDATE alert_subscribers SET preference_revision = 2 WHERE id = ?1").bind(id).run();
          intervened = true;
        }
        return underlying.batch(statements);
      },
    } as unknown as D1Database;
    const sender = new FakeSender();
    expect(await runAlertSends(E({ ALERTS_DB: racedDb }), T, sender)).toMatchObject({ skipped: 1, sent: 0 });
    expect(intervened).toBe(true);
    expect(sender.calls).toHaveLength(0);
    if (race === "withdrawal") expect(await delivery(id)).toBeNull();
    else expect(await delivery(id)).toMatchObject({ state: "skipped", payload: null, attempts: 0 });
  });

  it.each(["day", "month"])("shares the provider %s budget and leaves the last slots for transactional mail", async (period) => {
    mockAlertsTurnstile();
    await seedWeek();
    await seedSubscriber([{ topics: "all", places: ["world"] }]);
    await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const date = new Date(T);
    const day = Math.floor(T / DAY);
    const month = date.getUTCFullYear() * 12 + date.getUTCMonth();
    const key = `provider_${period}`;
    const cutoff = period === "day" ? 80 : 2400;
    await db().prepare("INSERT INTO alert_quota VALUES (?1, ?2, ?3, ?4)").bind(key, period === "day" ? day : month, cutoff - 1, T).run();
    const sender = new FakeSender();
    expect(await runAlertSends(E(), T, sender)).toMatchObject({ sent: 1, ceilingReached: true });
    expect(await quota(key)).toBe(cutoff);
    expect(await quota("send_month")).toBe(1);
    expect(await quota("send_day")).toBe(1);
    const otherKey = period === "day" ? "provider_month" : "provider_day";
    expect(await quota(otherKey)).toBe(1);

    const priorFetch = globalThis.fetch;
    let calls = 0;
    globalThis.fetch = async (input, init) => {
      if (input !== "https://api.resend.com/emails") return priorFetch(input, init);
      calls++;
      return Response.json({ id: "ambassador-mail-id" });
    };
    try {
      const config = E({ MAIL_MODE: "resend", RESEND_API_KEY: "fake" });
      const mail = { to: "ambassador@example.org", subject: "Ambassador mail", text: "Fixture" };
      await expect(chooseSender(config, "background", () => T).send(mail)).rejects.toThrow("provider mail budget unavailable");
      expect(calls).toBe(0);
      expect(await quota(otherKey)).toBe(1);
      expect(await chooseSender(config, "transactional", () => T).send(mail)).toBe("ambassador-mail-id");
      expect(calls).toBe(1);
      expect(await rowCount("alert_mail_messages")).toBe(1); // Only the digest had an alerts enrollment.
      expect((await alertRequest("/alerts/subscribe", signupBody("reader@example.org"), {}, T)).status).toBe(200);
      expect(await rowCount("outbox", env.DB)).toBe(1);
      expect(await quota(key)).toBe(cutoff + 2);
      expect(await quota(otherKey)).toBe(3);

      const absolute = period === "day" ? 100 : 3000;
      await db().prepare("UPDATE alert_quota SET used = ?1 WHERE kind = ?2").bind(absolute, key).run();
      await expect(chooseSender(config, "transactional", () => T).send(mail)).rejects.toThrow("provider mail budget unavailable");
      expect(calls).toBe(1);
      expect(await quota(otherKey)).toBe(3);
    } finally {
      globalThis.fetch = priorFetch;
    }
  });

  it("uses the authorization day and month, including for provider-ID retention", async () => {
    const week = "2026-11-23";
    const final = Date.UTC(2026, 11, 1);
    expect((await publishWeek(week, [work("W1")])).status).toBe(200);
    const id = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    await db().prepare("INSERT INTO alert_quota VALUES ('provider_day', ?1, 100, ?2)").bind(final / DAY - 1, final - 1).run();
    const sender = new FakeSender();
    expect((await runAlertSends(E(), final - 1, sender, () => final)).sent).toBe(1);
    expect(await db().prepare("SELECT used FROM alert_quota WHERE kind = 'provider_day' AND period = ?1")
      .bind(final / DAY).first("used")).toBe(1);
    expect(await db().prepare("SELECT period FROM alert_quota WHERE kind = 'provider_month'").first("period")).toBe(2026 * 12 + 11);
    expect(await db().prepare("SELECT sent_at FROM alert_mail_messages WHERE subscriber_id = ?1").bind(id).first("sent_at")).toBe(final);
  });

  it("never double-sends when two ticks run at once", async () => {
    await seedWeek();
    const ids = [] as string[];
    for (let i = 0; i < 3; i++) ids.push(await seedSubscriber([{ topics: "all", places: ["world"] }]));
    const sender = new FakeSender();
    await Promise.all([runAlertSends(E(), T, sender), runAlertSends(E(), T, sender), runAlertSends(E(), T, sender)]);
    const keys = sender.calls.map((c) => c.idempotencyKey);
    expect(new Set(keys).size).toBe(keys.length);
    expect(keys).toHaveLength(3);
    for (const id of ids) expect(await delivery(id)).toMatchObject({ state: "sent", attempts: 1 });
  });

  it("stops the tick at the daily ceiling and resumes the next UTC day", async () => {
    await seedWeek();
    for (let i = 0; i < 4; i++) await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const sender = new FakeSender();
    const capped = E({ ALERTS_SEND_DAILY_CEILING: "2" });
    const first = await runAlertSends(capped, T, sender);
    expect(first).toMatchObject({ sent: 2, ceilingReached: true });
    expect(await quota("send_day")).toBe(2);
    // The rolled-back attempt leaves no month count behind.
    expect(await quota("send_month")).toBe(2);
    expect((await runAlertSends(capped, T + 60 * 1000, sender)).sent).toBe(0);
    expect(sender.calls).toHaveLength(2);
    const nextDay = await runAlertSends(capped, T + DAY, sender);
    expect(nextDay.sent).toBe(2);
    expect(sender.calls).toHaveLength(4);
  });

  it("stops at the monthly ceiling even when the daily one has room", async () => {
    await seedWeek();
    for (let i = 0; i < 5; i++) await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const sender = new FakeSender();
    const capped = E({ ALERTS_SEND_MONTHLY_CEILING: "2", ALERTS_SEND_DAILY_CEILING: "90" });
    const first = await runAlertSends(capped, T, sender);
    expect(first).toMatchObject({ sent: 2, ceilingReached: true });
    expect((await runAlertSends(capped, T + DAY, sender)).sent).toBe(0);
    expect(sender.calls).toHaveLength(2);
    expect(await quota("send_month")).toBe(2);
    expect(await quota("send_day")).toBe(2);
  });

  it("defaults to 80 daily and 2400 monthly digest attempts", async () => {
    await seedWeek();
    for (let i = 0; i < 2; i++) await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const sender = new FakeSender();
    const config = E({ ALERTS_SEND_DAILY_CEILING: undefined, ALERTS_SEND_MONTHLY_CEILING: undefined });
    const date = new Date(T);
    const month = date.getUTCFullYear() * 12 + date.getUTCMonth();
    await db().prepare("INSERT INTO alert_quota (kind, period, used, updated_at) VALUES ('send_day', ?1, 79, ?3), ('send_month', ?2, 2399, ?3)")
      .bind(Math.floor(T / DAY), month, T).run();

    expect(await runAlertSends(config, T, sender)).toMatchObject({ sent: 1, ceilingReached: true });
    expect(await quota("send_day")).toBe(80);
    expect(await quota("send_month")).toBe(2400);
    await db().prepare("UPDATE alert_quota SET used = 2399 WHERE kind = 'send_month'").run();
    expect(await runAlertSends(config, T, sender)).toMatchObject({ sent: 0, ceilingReached: true });
    expect(await quota("send_day")).toBe(80);
    expect(await quota("send_month")).toBe(2399);
    expect(sender.calls).toHaveLength(1);
  });

  it("sends at most three readers per tick", async () => {
    await seedWeek();
    for (let i = 0; i < 7; i++) await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const sender = new FakeSender();
    expect((await runAlertSends(E(), T, sender)).sent).toBe(3);
    expect((await runAlertSends(E(), T + 15 * 60 * 1000, sender)).sent).toBe(3);
    expect((await runAlertSends(E(), T + 30 * 60 * 1000, sender)).sent).toBe(1);
  });

  it("never sends while ALERTS_OPEN is not true, before Monday 14:00 UTC, or for late confirmations", async () => {
    await seedWeek();
    const processingStart = weekMs(WEEK) + 7 * DAY + 13 * 60 * 60 * 1000;
    await seedSubscriber([{ topics: "all", places: ["world"] }]);
    await seedSubscriber([{ topics: "all", places: ["world"] }], { consentedAt: processingStart + 1 });
    await seedSubscriber([{ topics: "all", places: ["world"] }], { state: "pending" });
    const sender = new FakeSender();
    for (const flag of [undefined, "false", "TRUE", ""]) {
      const shut = await runAlertSends(E({ ALERTS_OPEN: flag }), T, sender);
      expect(shut.open).toBe(false);
    }
    expect((await runAlertSends(E(), T - 20 * 60 * 1000, sender)).due).toBe(0);
    expect(sender.calls).toHaveLength(0);
    expect((await db().prepare("SELECT COUNT(*) AS n FROM alert_deliveries").first<{ n: number }>())?.n).toBe(0);
    // Open and on time: only the reader confirmed by Monday 13:00 UTC is due.
    const open = await runAlertSends(E(), T, sender);
    expect(open).toMatchObject({ due: 1, sent: 1 });
  });
});
