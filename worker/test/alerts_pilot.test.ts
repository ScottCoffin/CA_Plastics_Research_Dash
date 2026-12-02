import { env } from "cloudflare:test";
import { beforeEach, expect, it } from "vitest";
import { runAlertSends } from "../src/alerts_send";
import type { Env } from "../src/env";
import { alertRequest, clearAlerts, mockAlertsTurnstile, outboxToken, publishWeek, rowCount, seedSubscriber, sendTime, settingsSessionHeaders, signupBody, weekMs, work } from "./alerts_fixtures";

// A fixed Node crypto vector over the normalized address, with no purpose prefix.
const invite = "invite@example.org";
const key = env.ALERTS_PILOT_KEY!;
const hash = "2a8a2240933ffdc514add64860ddfff4014ad2c077431e32d5ff402b158256ab";

beforeEach(async () => {
  await clearAlerts();
  mockAlertsTurnstile();
});

it("enrols only matching hashes and gives outsiders the exact accepted answer without creating an enrollment or charging mail", async () => {
  const pilot = { ALERTS_OPEN: "pilot", ALERTS_PILOT_KEY: key, ALERTS_PILOT_ALLOWLIST: `bad, ${hash}` };
  const outside = await alertRequest("/alerts/subscribe", signupBody("outside@example.org"), pilot);
  for (const table of ["alert_subscribers", "alert_quota", "alert_tokens"]) expect(await rowCount(table)).toBe(0);
  expect(await rowCount("outbox", env.DB)).toBe(0);
  const allowed = await alertRequest("/alerts/subscribe", signupBody(" INVITE@Example.Org "), pilot);
  expect(allowed.status).toBe(200);
  expect(outside.status).toBe(allowed.status);
  expect(await outside.text()).toBe(await allowed.text());
  expect(await rowCount("alert_subscribers")).toBe(1);
  expect(await outboxToken(invite)).not.toBeNull();
});

it.each([
  { ALERTS_PILOT_KEY: undefined, ALERTS_PILOT_ALLOWLIST: hash },
  { ALERTS_PILOT_KEY: key, ALERTS_PILOT_ALLOWLIST: undefined },
  { ALERTS_PILOT_KEY: key, ALERTS_PILOT_ALLOWLIST: hash.toUpperCase() },
])("acknowledges valid sign-ups without enrolling when pilot membership cannot match", async (config) => {
  const response = await alertRequest("/alerts/subscribe", signupBody(invite), { ALERTS_OPEN: "pilot", ...config });
  expect(response.status).toBe(200);
  expect(await response.json()).toEqual({ ok: true, status: "check_inbox" });
  for (const table of ["alert_subscribers", "alert_quota", "alert_tokens"]) expect(await rowCount(table)).toBe(0);
  expect(await rowCount("outbox", env.DB)).toBe(0);
});

it.each([
  { ALERTS_SIGNUPS_PAUSED: "true" },
  { ALERTS_READER_CAP: "0" },
  { ALERTS_MAIL_DAILY_CEILING: "0" },
])("keeps the pilot answer uniform through global intake restrictions", async (config) => {
  const pilot = { ALERTS_OPEN: "pilot", ALERTS_PILOT_KEY: key, ALERTS_PILOT_ALLOWLIST: hash, ...config };
  for (const email of [invite, "outside@example.org"]) {
    const response = await alertRequest("/alerts/subscribe", signupBody(email), pilot);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true, status: "check_inbox" });
  }
  expect(await rowCount("alert_subscribers")).toBe(0);
  expect(await rowCount("outbox", env.DB)).toBe(0);
});

it("keeps the pilot answer uniform when signup attempts consume a shared recovery rate window", async () => {
  const now = Date.UTC(2026, 11, 1, 12);
  const pilot = { ALERTS_OPEN: "pilot", ALERTS_PILOT_KEY: key, ALERTS_PILOT_ALLOWLIST: hash };
  for (const email of [invite, "outside@example.org"]) {
    for (let attempt = 0; attempt < 3; attempt++) {
      const response = await alertRequest("/alerts/subscribe", signupBody(email), pilot, now);
      expect(response.status).toBe(200);
      expect(await response.json()).toEqual({ ok: true, status: "check_inbox" });
    }
    const response = await alertRequest("/alerts/recover", { email, turnstileToken: "recover-token" }, pilot, now);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true, status: "check_inbox_if_subscribed" });
  }
  expect(await rowCount("outbox", env.DB)).toBe(2);
});

it("opens confirmation, status and the send tick in pilot mode", async () => {
  const pilot = { ALERTS_OPEN: "pilot", ALERTS_PILOT_KEY: key, ALERTS_PILOT_ALLOWLIST: hash };
  const week = "2026-11-02";
  const enrolled = Date.UTC(2026, 10, 1);
  expect((await alertRequest("/alerts/subscribe", signupBody(invite), pilot, enrolled)).status).toBe(200);
  const confirm = await alertRequest("/alerts/confirm", { token: await outboxToken(invite) }, pilot, enrolled);
  expect(confirm.status).toBe(200);
  expect(await (await alertRequest("/alerts/status", undefined, pilot, enrolled)).json()).toEqual({ ok: true, open: true, paused: false });
  expect((await publishWeek(week, [work("W1")])).status).toBe(200);
  const summary = await runAlertSends({ ...env, ...pilot } satisfies Env, sendTime(week), { send: async () => "test-provider-id" });
  expect(summary).toMatchObject({ open: true, due: 1, sent: 1 });
});

it("treats a non-invited confirmation like an unknown link while keeping settings and unsubscribe available", async () => {
  const pilot = { ALERTS_OPEN: "pilot", ALERTS_PILOT_KEY: key, ALERTS_PILOT_ALLOWLIST: hash };
  const email = "outside@example.org";
  const now = Date.UTC(2026, 11, 1, 12);
  expect((await alertRequest("/alerts/subscribe", signupBody(email), {}, now)).status).toBe(200);
  const token = await outboxToken(email);
  const preview = await alertRequest("/alerts/confirm/preview", { token }, pilot, now);
  expect(await preview.json()).toMatchObject({ valid: false });
  const denied = await alertRequest("/alerts/confirm", { token }, pilot, now);
  const unknown = await alertRequest("/alerts/confirm", { token: "a".repeat(43) }, pilot, now);
  expect(denied.status).toBe(400);
  expect(denied.status).toBe(unknown.status);
  expect(await denied.text()).toBe(await unknown.text());
  expect(await env.ALERTS_DB.prepare("SELECT state FROM alert_subscribers").first("state")).toBe("pending");
  expect((await env.ALERTS_DB.prepare("SELECT consumed_at FROM alert_tokens").first())?.consumed_at).toBeNull();

  expect((await alertRequest("/alerts/confirm", { token }, {}, now)).status).toBe(200);
  expect((await alertRequest("/alerts/recover", { email, turnstileToken: "recover-token" }, pilot, now)).status).toBe(200);
  const manage = await outboxToken(email);
  const headers = await settingsSessionHeaders(await alertRequest("/alerts/settings/preview", { token: manage }, pilot, now));
  const saved = await alertRequest("/alerts/settings", { rules: [{ topics: "all", places: ["KE"] }] }, pilot, now, headers);
  expect(saved.status).toBe(200);
  expect((await alertRequest("/alerts/settings", { action: "unsubscribe" }, pilot, now, headers)).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(0);
});

it("sends past excluded readers in pilot mode and leaves their deliveries available for public mode", async () => {
  const pilot = { ALERTS_OPEN: "pilot", ALERTS_PILOT_KEY: key, ALERTS_PILOT_ALLOWLIST: hash };
  const week = "2026-11-02";
  const now = sendTime(week);
  const seed = (email?: string) => seedSubscriber([{ topics: "all", places: ["world"] }], { email });
  const first = await seed();
  await seed();
  await seed();
  const db = env.ALERTS_DB;
  await db.prepare("INSERT INTO alert_deliveries (subscriber_id, week_start, state, preference_revision) VALUES (?1, ?2, 'pending', 1)")
    .bind(first, weekMs(week)).run();
  expect((await publishWeek(week, [work("W1")])).status).toBe(200);

  const recipients: string[] = [];
  const sender = { send: async ({ to }: { to: string }) => { recipients.push(to); } };
  let queries = 0;
  const measured = {
    prepare: (sql: string) => { queries += 1; return db.prepare(sql); },
  } as D1Database;
  const noEligible = await runAlertSends({ ...env, ...pilot, ALERTS_DB: measured }, now, sender);
  expect(noEligible).toMatchObject({ due: 0, sent: 0 });
  expect(queries).toBe(3);

  await seed(invite);
  const mixed = await runAlertSends({ ...env, ...pilot }, now, sender);
  expect(mixed).toMatchObject({ due: 1, sent: 1 });
  expect(recipients).toEqual([invite]);
  expect(await rowCount("alert_deliveries")).toBe(2);
  expect(await db.prepare("SELECT state, attempts FROM alert_deliveries WHERE subscriber_id = ?1").bind(first).first())
    .toEqual({ state: "pending", attempts: 0 });
  expect((await runAlertSends({ ...env, ALERTS_OPEN: "true" }, now, sender)).sent).toBe(3);
});
