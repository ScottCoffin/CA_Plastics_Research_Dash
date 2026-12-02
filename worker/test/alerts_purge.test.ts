import { env } from "cloudflare:test";
import { beforeEach, describe, expect, it } from "vitest";
import { runAlertsPurge } from "../src/alerts_purge";
import { clearAlerts, DAY, HOUR, seedSubscriber } from "./alerts_fixtures";

beforeEach(clearAlerts);

const NOW = Date.UTC(2026, 11, 1, 3, 17);
const db = (): D1Database => env.ALERTS_DB;

async function count(table: string, where = "1 = 1"): Promise<number> {
  return (await db().prepare(`SELECT COUNT(*) AS n FROM ${table} WHERE ${where}`).first<{ n: number }>())?.n ?? 0;
}

async function pending(id: string, createdAt: number): Promise<void> {
  await db()
    .prepare("INSERT INTO alert_subscribers (id, email_hash, email, state, created_at, updated_at) VALUES (?1, ?2, ?3, 'pending', ?4, ?4)")
    .bind(id, `h-${id}`, `${id}@example.org`, createdAt)
    .run();
}

async function token(hash: string, sub: string, expires: number, consumed: number | null = null): Promise<void> {
  await db()
    .prepare("INSERT INTO alert_tokens (token_hash, subscriber_id, purpose, created_at, expires_at, consumed_at) VALUES (?1, ?2, 'confirm', 0, ?3, ?4)")
    .bind(hash, sub, expires, consumed)
    .run();
}

async function week(weekStart: number, works = 1): Promise<void> {
  await db()
    .prepare("INSERT INTO alert_weeks (week_start, build_id, checksum, expected_works, expected_keys, expected_chunks, state, created_at) VALUES (?1, 'b', 'c', 1, 1, 1, 'ready', 0)")
    .bind(weekStart)
    .run();
  await db()
    .prepare("INSERT INTO alert_staged_chunks (week_start, build_id, kind, chunk_no, total_chunks, row_count, checksum, rows_json, received_at) VALUES (?1, 'b', 'works', 0, 1, 1, 'c', '[]', 0)")
    .bind(weekStart)
    .run();
  await db().prepare("INSERT INTO alert_week_sources (week_start, source_id, name) VALUES (?1, 's1', 'S')").bind(weekStart).run();
  for (let i = 0; i < works; i++) {
    await db().prepare("INSERT INTO alert_works (week_start, work_id, title) VALUES (?1, ?2, 't')").bind(weekStart, `w${i}`).run();
    await db().prepare("INSERT INTO alert_work_keys (week_start, work_id, kind, value) VALUES (?1, ?2, 'topic', 't1')").bind(weekStart, `w${i}`).run();
  }
}

async function delivery(sub: string, weekStart: number, state: string, firstAttempt: number | null = null): Promise<void> {
  await db()
    .prepare("INSERT INTO alert_deliveries (subscriber_id, week_start, state, preference_revision, first_attempt_at) VALUES (?1, ?2, ?3, 1, ?4)")
    .bind(sub, weekStart, state, firstAttempt)
    .run();
}

describe("alerts purge", () => {
  it("purges pending sign-ups at 48 h with their children, boundary exact", async () => {
    await pending("old", NOW - 48 * HOUR - 1);
    await pending("edge", NOW - 48 * HOUR);
    await pending("young", NOW - 47 * HOUR);
    await token("t-old", "old", NOW + DAY);
    await db().prepare("INSERT INTO alert_rules (id, subscriber_id, position, all_topics) VALUES ('r-old', 'old', 0, 1)").run();
    const counts = await runAlertsPurge(db(), NOW);
    expect(counts.pending_subscribers).toBe(1);
    expect(await count("alert_subscribers", "id = 'old'")).toBe(0);
    expect(await count("alert_tokens", "subscriber_id = 'old'")).toBe(0);
    expect(await count("alert_rules", "subscriber_id = 'old'")).toBe(0);
    expect(await count("alert_subscribers", "id IN ('edge', 'young')")).toBe(2);
  });

  it("leaves active subscribers and their choices untouched, however old", async () => {
    const id = await seedSubscriber([{ topics: ["t1"], places: ["KE"] }], { follows: { authors: ["A1"] }, exclude: ["S1"], minCitedness: 1 });
    await db().prepare("UPDATE alert_subscribers SET created_at = 0 WHERE id = ?1").bind(id).run();
    await token("t-live", id, NOW + DAY);
    await runAlertsPurge(db(), NOW);
    expect(await count("alert_subscribers", `id = '${id}'`)).toBe(1);
    expect(await count("alert_rules", `subscriber_id = '${id}'`)).toBe(1);
    expect(await count("alert_rule_topics")).toBe(1);
    expect(await count("alert_rule_places")).toBe(1);
    expect(await count("alert_follows")).toBe(1);
    expect(await count("alert_journal_exclusions")).toBe(1);
    expect(await count("alert_journal_filters")).toBe(1);
    expect(await count("alert_tokens", "token_hash = 't-live'")).toBe(1);
  });

  it("purges tokens at expiry and a day after consumption", async () => {
    const id = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    await token("exp-out", id, NOW - 1);
    await token("exp-edge", id, NOW);
    await token("con-out", id, NOW + DAY, NOW - DAY - 1);
    await token("con-edge", id, NOW + DAY, NOW - DAY);
    const counts = await runAlertsPurge(db(), NOW);
    expect(counts.tokens).toBe(2);
    expect(await count("alert_tokens", "token_hash IN ('exp-edge', 'con-edge')")).toBe(2);
  });

  it("purges delivery metadata older than 30 days only", async () => {
    const id = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    await delivery(id, NOW - 30 * DAY - 1, "sent");
    await delivery(id, NOW - 30 * DAY, "sent");
    const counts = await runAlertsPurge(db(), NOW);
    expect(counts.deliveries).toBe(1);
    expect(await count("alert_deliveries")).toBe(1);
  });

  it("purges weeks and every child past 28 days, keeps the boundary week", async () => {
    await week(NOW - 28 * DAY - 1, 2);
    await week(NOW - 28 * DAY, 2);
    const counts = await runAlertsPurge(db(), NOW);
    expect(counts).toMatchObject({ weeks: 1, works: 2, work_keys: 2, week_sources: 1, feed_chunks: 1 });
    expect(await count("alert_weeks")).toBe(1);
    expect(await count("alert_works")).toBe(2);
    expect(await count("alert_work_keys")).toBe(2);
    expect(await count("alert_week_sources")).toBe(1);
    expect(await count("alert_staged_chunks")).toBe(1);
  });

  it("keeps a week that still has an unfinished send inside its retry window", async () => {
    const a = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const b = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const c = await seedSubscriber([{ topics: "all", places: ["world"] }]);
    const w1 = NOW - 28 * DAY - DAY;
    const w2 = w1 - 1000;
    const w3 = w1 - 2000;
    await week(w1);
    await week(w2);
    await week(w3);
    await delivery(a, w1, "pending");
    await delivery(b, w2, "failed", NOW - HOUR); // inside the 24 h window: still retryable
    await delivery(c, w3, "failed", NOW - DAY - 1); // retry window over: purgeable
    const counts = await runAlertsPurge(db(), NOW);
    expect(counts.weeks).toBe(1);
    expect(await count("alert_weeks", `week_start IN (${w1}, ${w2})`)).toBe(2);
    expect(await count("alert_works", `week_start IN (${w1}, ${w2})`)).toBe(2);
    expect(await count("alert_weeks", `week_start = ${w3}`)).toBe(0);
  });

  it("purges suppressions past expires_at and old counters, keeps current ones", async () => {
    const ins = (h: string, exp: number): Promise<unknown> =>
      db().prepare("INSERT INTO alert_suppressions (address_hash, reason, created_at, expires_at) VALUES (?1, 'hard_bounce', 0, ?2)").bind(h, exp).run();
    await ins("s-out", NOW - 1);
    await ins("s-edge", NOW);
    const rate = (b: string, exp: number): Promise<unknown> =>
      db().prepare("INSERT INTO alert_rate_windows (bucket, count, expires_at) VALUES (?1, 1, ?2)").bind(b, exp).run();
    await rate("r-out", NOW - 2 * DAY - 1);
    await rate("r-edge", NOW - 2 * DAY);
    const quota = (k: string, p: number, at: number): Promise<unknown> =>
      db().prepare("INSERT INTO alert_quota (kind, period, used, updated_at) VALUES (?1, ?2, 1, ?3)").bind(k, p, at).run();
    await quota("mail_day", 1, NOW - 2 * DAY - 1);
    await quota("send_day", 2, NOW - 2 * DAY);
    await quota("send_month", 3, NOW - 10 * DAY); // current cycle: must survive
    await quota("send_month", 4, NOW - 90 * DAY - 1);
    const counts = await runAlertsPurge(db(), NOW);
    expect(counts).toMatchObject({ suppressions: 1, rate_windows: 1, quota: 2 });
    expect(await count("alert_suppressions", "address_hash = 's-edge'")).toBe(1);
    expect(await count("alert_rate_windows", "bucket = 'r-edge'")).toBe(1);
    expect(await count("alert_quota")).toBe(2);
  });

  it("repeat run is a no-op", async () => {
    await pending("old", 0);
    await week(NOW - 40 * DAY, 3);
    await runAlertsPurge(db(), NOW);
    const again = await runAlertsPurge(db(), NOW);
    expect(Object.values(again).every((v) => v === 0)).toBe(true);
  });

  it("erases aggregate webhook counts from UTC days older than 90 days", async () => {
    const day = Math.floor(NOW / DAY) * DAY;
    for (const from of [91, 90, 1]) {
      await db().prepare("INSERT INTO alert_webhook_counts (day, kind, count) VALUES (?1, 'complaint', 2)").bind(day - from * DAY).run();
    }
    expect((await runAlertsPurge(db(), NOW)).webhook_counts).toBe(1);
    expect((await db().prepare("SELECT day FROM alert_webhook_counts ORDER BY day").all()).results)
      .toEqual([{ day: day - 90 * DAY }, { day: day - DAY }]);
  });

  it("purges expired sessions and webhook claims and ages out provider IDs", async () => {
    await pending("p", NOW);
    for (const [label, expiry, sent] of [["old", NOW, NOW - 31 * DAY], ["live", NOW + 1, NOW - 29 * DAY]] as const) {
      await db().batch([
        db().prepare("INSERT INTO alert_settings_sessions VALUES (?1, 'p', ?1, ?2)").bind(label, expiry),
        db().prepare("INSERT INTO alert_webhook_replays VALUES (?1, ?1, ?2)").bind(label, expiry),
        db().prepare("INSERT INTO alert_mail_messages VALUES (?1, 'p', ?2)").bind(label, sent),
        db().prepare("INSERT INTO alert_webhook_pending (provider_hash, kind, received_at, expires_at) VALUES (?1, 'complaint', ?2, ?3)")
          .bind(label, expiry - 3 * DAY, expiry),
      ]);
    }
    expect(await runAlertsPurge(db(), NOW)).toMatchObject({ settings_sessions: 1, webhook_replays: 1, mail_messages: 1, webhook_pending: 1 });
    for (const table of ["alert_settings_sessions", "alert_webhook_replays", "alert_mail_messages", "alert_webhook_pending"]) {
      expect(await count(table)).toBe(1);
    }
  });

  it("keeps digest correlation for 30 days from sending even when the feed week is older", async () => {
    await pending("p", NOW);
    const sent = NOW - 29 * DAY;
    const weekStart = NOW - 37 * DAY;
    await db().batch([
      db().prepare("INSERT INTO alert_mail_messages VALUES ('hash', 'p', ?1)").bind(sent),
      db().prepare(
        "INSERT INTO alert_deliveries (subscriber_id, week_start, state, preference_revision, provider_id, sent_at) " +
          "VALUES ('p', ?1, 'sent', 1, 'legacy', ?2)",
      ).bind(weekStart, sent),
    ]);
    expect(await runAlertsPurge(db(), NOW)).toMatchObject({ deliveries: 0, mail_messages: 0 });
    expect(await runAlertsPurge(db(), NOW + 2 * DAY)).toMatchObject({ deliveries: 1, mail_messages: 1 });
  });

  it("uses a constant number of statements regardless of row count", async () => {
    const measure = async (): Promise<number> => {
      let statements = 0;
      const spy = {
        prepare: (sql: string) => db().prepare(sql),
        batch: (stmts: D1PreparedStatement[]) => {
          statements += stmts.length;
          return db().batch(stmts);
        },
      } as unknown as D1Database;
      await runAlertsPurge(spy, NOW);
      return statements;
    };
    const empty = await measure();
    for (let i = 0; i < 25; i++) await pending(`p${i}`, 0);
    await week(NOW - 60 * DAY, 20);
    await week(NOW - 61 * DAY, 20);
    expect(await measure()).toBe(empty);
    expect(await count("alert_subscribers")).toBe(0);
  });
});

describe("scheduled wiring", () => {
  it("skips cleanly when ALERTS_DB is unbound and purges when bound, regardless of ALERTS_OPEN", async () => {
    const worker = (await import("../src/index")).default;
    await pending("old", 0);
    const ctl = { cron: "17 3 * * *", scheduledTime: Date.now() } as ScheduledController;
    await worker.scheduled(ctl, { ...env, ALERTS_DB: undefined, ALERTS_OPEN: "false" } as never);
    expect(await count("alert_subscribers")).toBe(1);
    await worker.scheduled(ctl, { ...env, ALERTS_OPEN: "false" } as never);
    expect(await count("alert_subscribers")).toBe(0);
  });
});
