import { env } from "cloudflare:test";
import { beforeEach, expect, it } from "vitest";
import { issueAlertToken } from "../src/alerts";
import type { Env } from "../src/env";
import { alertRequest, clearAlerts, DAY, HOUR, mockAlertsTurnstile, outboxToken, rowCount, seedSubscriber, settingsSessionHeaders, signupBody } from "./alerts_fixtures";

const NOW = Date.UTC(2026, 11, 1, 12);
const signup = (email: string, overrides: Partial<Env> = {}, now = NOW) =>
  alertRequest("/alerts/subscribe", signupBody(email), overrides, now);
const status = (overrides: Partial<Env> = {}, now = NOW) => alertRequest("/alerts/status", undefined, overrides, now);

beforeEach(async () => {
  await clearAlerts();
  mockAlertsTurnstile();
});

it("reserves the last slot atomically across competing sign-ups and counts active and pending readers", async () => {
  await seedSubscriber([]);
  const cap = { ALERTS_READER_CAP: "2" };
  expect(await (await status(cap)).json()).toEqual({ ok: true, open: true, paused: false });
  const responses = await Promise.all([signup("one@example.org", cap), signup("two@example.org", cap)]);
  for (const response of responses) {
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true, status: "check_inbox" });
  }
  expect(await rowCount("alert_subscribers")).toBe(2);
  expect(await rowCount("alert_tokens")).toBe(1);
  expect(await rowCount("outbox", env.DB)).toBe(1);
  expect(await (await status(cap)).json()).toEqual({ ok: true, open: true, paused: false });
  const rejected = await signup("full@example.org", cap);
  expect(await rejected.json()).toEqual({ ok: true, status: "check_inbox" });
  expect(await rowCount("alert_tokens")).toBe(1);
});

it("defaults to a cap of 80 readers and publishes only open and paused flags", async () => {
  await env.ALERTS_DB.prepare(
    "WITH RECURSIVE nums(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM nums WHERE n < 80) " +
      "INSERT INTO alert_subscribers (id, email_hash, email, state, created_at, updated_at) SELECT n, n, n, 'active', 0, 0 FROM nums",
  ).run();
  const response = await status({ ALERTS_READER_CAP: undefined });
  expect(response.status).toBe(200);
  expect(response.headers.get("Cache-Control")).toBe("no-store");
  expect(await response.json()).toEqual({ ok: true, open: true, paused: false });
  expect(await (await signup("above-cap@example.org", { ALERTS_READER_CAP: undefined })).json())
    .toEqual({ ok: true, status: "check_inbox" });
  expect(await rowCount("alert_subscribers")).toBe(80);
  expect(await rowCount("outbox", env.DB)).toBe(0);
  expect(await (await status({ ALERTS_OPEN: "false" })).json()).toEqual({ ok: true, open: false, paused: false });
  expect(await (await status({ ALERTS_DB: undefined })).json()).toEqual({ ok: true, open: false, paused: false });
});

it("releases a hold at 48 hours even when a legacy confirmation token is still live", async () => {
  const cap = { ALERTS_READER_CAP: "1" };
  const email = "old@example.org";
  expect((await signup(email, cap)).status).toBe(200);
  const { id } = (await env.ALERTS_DB.prepare("SELECT id FROM alert_subscribers").first<{ id: string }>())!;
  const legacy = await issueAlertToken(env.ALERTS_DB, id, "confirm", NOW + DAY, 2 * DAY);
  await legacy.statement.run();
  expect(await (await status(cap, NOW + 2 * DAY - 1)).json()).toMatchObject({ paused: false });
  await signup("still-held@example.org", cap, NOW + 2 * DAY - 1);
  expect(await rowCount("alert_subscribers")).toBe(1);
  expect(await rowCount("outbox", env.DB)).toBe(1);
  expect(await (await status(cap, NOW + 2 * DAY)).json()).toMatchObject({ paused: false });
  const preview = await alertRequest("/alerts/confirm/preview", { token: legacy.token }, cap, NOW + 2 * DAY);
  expect(await preview.json()).toMatchObject({ valid: false });
  expect((await alertRequest("/alerts/confirm", { token: legacy.token }, cap, NOW + 2 * DAY)).status).toBe(400);
  expect((await signup(email, cap, NOW + 2 * DAY)).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(1);
  expect(await rowCount("alert_tokens")).toBe(1);
  expect((await env.ALERTS_DB.prepare("SELECT id FROM alert_subscribers").first("id"))).not.toBe(id);
});

it("keeps confirmation, recovery, settings and unsubscribe accessible during a pause", async () => {
  const email = "reader@example.org";
  const cap = { ALERTS_READER_CAP: "1" };
  const paused = { ...cap, ALERTS_SIGNUPS_PAUSED: "true" };
  const refused = await signup("other@example.org", paused);
  expect(refused.status).toBe(503);
  expect(await refused.json()).toEqual({ ok: false, error: "signups_paused" });
  expect(await (await status(paused)).json()).toMatchObject({ paused: true });
  expect(await rowCount("alert_subscribers")).toBe(0);
  expect((await signup(email, cap)).status).toBe(200);
  expect((await alertRequest("/alerts/confirm", { token: await outboxToken(email) }, paused, NOW)).status).toBe(200);
  expect((await alertRequest("/alerts/recover", { email, turnstileToken: "recover-token" }, paused, NOW)).status).toBe(200);
  const manage = await outboxToken(email);
  const headers = await settingsSessionHeaders(await alertRequest("/alerts/settings/preview", { token: manage }, paused, NOW));
  const saved = await alertRequest("/alerts/settings", { rules: [{ topics: "all", places: ["KE"] }] }, paused, NOW, headers);
  expect(saved.status).toBe(200);
  expect((await alertRequest("/alerts/settings", { action: "unsubscribe" }, paused, NOW, headers)).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(0);
  expect(await (await status(cap)).json()).toMatchObject({ paused: false });
});

it("preserves the default ten-mail reserve under concurrent intake and lets recovery draw from it", async () => {
  const email = "active@example.org";
  expect((await signup(email)).status).toBe(200);
  expect((await alertRequest("/alerts/confirm", { token: await outboxToken(email) }, {}, NOW)).status).toBe(200);
  const quota = { ALERTS_MAIL_DAILY_CEILING: "12", ALERTS_INTAKE_RESERVE: undefined };
  const responses = await Promise.all([signup("a@example.org", quota), signup("b@example.org", quota)]);
  for (const res of responses) {
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true, status: "check_inbox" });
  }
  expect(await rowCount("alert_subscribers")).toBe(2);
  expect(await rowCount("alert_tokens")).toBe(2);
  expect(await rowCount("outbox", env.DB)).toBe(2);
  expect((await alertRequest("/alerts/recover", { email, turnstileToken: "recover-token" }, quota, NOW)).status).toBe(200);
  expect(await rowCount("outbox", env.DB)).toBe(3);
  expect(await env.ALERTS_DB.prepare("SELECT used FROM alert_quota WHERE kind = 'mail_day'").first("used")).toBe(3);
});

it("does not extend the original hold when sending a replacement confirmation", async () => {
  const email = "retry@example.org";
  expect((await signup(email)).status).toBe(200);
  expect((await signup(email, {}, NOW + 47 * HOUR)).status).toBe(200);
  const expiries = await env.ALERTS_DB.prepare("SELECT DISTINCT expires_at FROM alert_tokens").all();
  expect(expiries.results).toEqual([{ expires_at: NOW + 2 * DAY }]);
  expect(await rowCount("outbox", env.DB)).toBe(2);
});

it("uses the same 13 alerts D1 statements for simple and maximum-size sign-ups", async () => {
  let statements = 0;
  const db = env.ALERTS_DB;
  const measured = {
    prepare: (sql: string) => {
      statements += 1;
      return db.prepare(sql);
    },
    batch: (batch: D1PreparedStatement[]) => db.batch(batch),
  } as unknown as D1Database;
  const maximum = {
    ...signupBody("max@example.org"),
    rules: Array.from({ length: 5 }, () => ({
      topics: ["a", "b", "c"],
      places: Array.from({ length: 10 }, (_, i) => `P${i}`),
    })),
    follows: {
      authors: Array.from({ length: 10 }, (_, i) => `A${i + 1}`),
      institutions: Array.from({ length: 10 }, (_, i) => `I${i + 1}`),
    },
    journal: { excludeSources: Array.from({ length: 20 }, (_, i) => `S${i + 1}`) },
  };
  for (const body of [signupBody("simple@example.org"), maximum]) {
    statements = 0;
    expect((await alertRequest("/alerts/subscribe", body, { ALERTS_DB: measured }, NOW)).status).toBe(200);
    expect(statements).toBe(13);
  }
  expect(await rowCount("alert_rule_places")).toBe(51);
  expect(await rowCount("alert_journal_exclusions")).toBe(20);
});
