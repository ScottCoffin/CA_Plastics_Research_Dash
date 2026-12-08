import { createExecutionContext, env, waitOnExecutionContext } from "cloudflare:test";
import { beforeEach, expect, it } from "vitest";
import { issueAlertToken } from "../src/alerts";
import { keyedHash, sha256Hex } from "../src/crypto";
import { handle } from "../src/index";
import { mailBudget, mailBudgetReservation } from "../src/mail_budget";
import { alertRequest, clearAlerts, DAY, mockAlertsTurnstile, rowCount, seedSubscriber, settingsSessionHeaders, signupBody } from "./alerts_fixtures";
import { SITE } from "./helpers";

const NOW = Date.UTC(2026, 11, 1, 12);
const db = () => env.ALERTS_DB;

beforeEach(async () => {
  await clearAlerts();
  mockAlertsTurnstile();
});

async function addressHash(email: string): Promise<string> {
  return keyedHash(env.ALERTS_HASH_KEY!, "alerts-email", email);
}

async function seedAddress(email: string, state: "pending" | "active"): Promise<string> {
  const id = await seedSubscriber([{ topics: "all", places: ["world"] }], { state, email });
  await db().prepare("UPDATE alert_subscribers SET email_hash = ?1, created_at = ?2 WHERE id = ?3")
    .bind(await addressHash(email), NOW, id).run();
  return id;
}

async function pilotHash(email: string): Promise<string> {
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey("raw", enc.encode(env.ALERTS_PILOT_KEY!), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const digest = await crypto.subtle.sign("HMAC", key, enc.encode(email));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

const cases = (["true", "pilot"] as const).flatMap((mode) =>
  ["subscribe", "recover"].flatMap((route) => ["room", "class limit", "provider limit", "at cap"].map((budget) => ({ mode, route, budget }))),
);

it.each(cases)("$route gives equal answers and D1 work for every address ($mode, $budget)", async ({ mode, route, budget }) => {
  const states = ["new", "pending", "active", "withdrawn", "suppressed", "outsider", "limited"];
  const address = (state: string) => `${state}@example.org`;
  await seedAddress(address("pending"), "pending");
  await seedAddress(address("active"), "active");
  await seedAddress(address("outsider"), "active");
  for (const [state, reason] of [["withdrawn", "unsubscribe"], ["suppressed", "hard_bounce"]]) {
    await db().prepare("INSERT INTO alert_suppressions VALUES (?1, ?2, ?3, ?4)")
      .bind(await addressHash(address(state)), reason, NOW, NOW + DAY).run();
  }
  const day = Math.floor(NOW / DAY);
  const rateKey = `addr:${await addressHash(address("limited"))}:${day}`;
  await db().prepare("INSERT INTO alert_rate_windows VALUES (?1, 2, ?2)").bind(rateKey, NOW + DAY).run();
  if (budget === "provider limit") {
    await db().prepare("INSERT INTO alert_quota VALUES ('provider_day', ?1, 100, ?2)").bind(day, NOW).run();
  }

  const logs: string[][] = [];
  let prepared: string[] = [];
  const measured = {
    prepare: (sql: string) => {
      prepared.push(sql);
      return db().prepare(sql);
    },
    batch: (statements: D1PreparedStatement[]) => db().batch(statements),
  } as unknown as D1Database;
  const allowlist = await Promise.all(states.filter((state) => state !== "outsider").map((state) => pilotHash(address(state))));
  for (const [i, state] of states.entries()) {
    prepared = [];
    const email = address(state);
    const body = route === "subscribe" ? signupBody(email) : { email, turnstileToken: "recover-token" };
    const execution = createExecutionContext();
    const response = await alertRequest(`/alerts/${route}`, body, {
      ALERTS_DB: measured, ALERTS_OPEN: mode, ALERTS_PILOT_ALLOWLIST: allowlist.join(","),
      ...(budget === "class limit" ? { ALERTS_MAIL_DAILY_CEILING: "0" } : {}),
      ...(budget === "at cap" ? { ALERTS_READER_CAP: "3" } : {}),
    }, NOW, { "CF-Connecting-IP": `203.0.113.${i + 1}` }, execution);
    logs.push([...prepared]);
    await waitOnExecutionContext(execution);
    expect(response.status, state).toBe(200);
    expect(await response.json(), state).toEqual({
      ok: true, status: route === "subscribe" ? "check_inbox" : "check_inbox_if_subscribed",
    });
  }
  expect(logs[0]).toHaveLength(1);
  for (const sequence of logs) expect(sequence).toEqual(logs[0]);
  const sent = await env.DB.prepare("SELECT to_address FROM outbox ORDER BY id").all<{ to_address: string }>();
  // Subscribing an active address sends a manage link on the recovery budget, like /recover.
  const readers = mode === "true" ? ["active", "outsider"] : ["active"];
  const order = (list: string[]) => states.filter((state) => list.includes(state));
  const expected = route === "recover"
    ? (budget === "room" || budget === "at cap" ? ["active", "outsider"] : [])
    : budget === "room" ? order(["new", "pending", "withdrawn", ...readers])
      : budget === "at cap" ? readers : [];
  expect(sent.results.map((mail) => mail.to_address)).toEqual(expected.map(address));
});

it.each([
  ["subscribe", "withdrawn"], ["subscribe", "already confirmed"], ["subscribe", "suppressed"],
  ["recover", "withdrawn"], ["recover", "spent"], ["recover", "expired"],
])("skips %s when its enrollment or token becomes %s before the final send claim", async (route, race) => {
  const email = "race@example.org";
  if (route === "recover") await seedAddress(email, "active");
  let claimPrepared = false;
  let intervened = false;
  const racedDb = {
    prepare(sql: string) {
      if (sql.startsWith("UPDATE alert_tokens SET mail_claim =")) claimPrepared = true;
      return db().prepare(sql);
    },
    async batch(statements: D1PreparedStatement[]) {
      if (claimPrepared && !intervened) {
        intervened = true;
        if (race === "withdrawn") await db().prepare("DELETE FROM alert_subscribers").run();
        if (race === "already confirmed") await db().prepare("UPDATE alert_subscribers SET state = 'active'").run();
        if (race === "suppressed") {
          await db().prepare("INSERT INTO alert_suppressions VALUES (?1, 'complaint', ?2, ?3)")
            .bind(await addressHash(email), NOW, NOW + DAY).run();
        }
        if (race === "spent") await db().prepare("UPDATE alert_tokens SET consumed_at = ?1").bind(NOW).run();
        if (race === "expired") await db().prepare("UPDATE alert_tokens SET expires_at = ?1").bind(NOW).run();
      }
      return db().batch(statements);
    },
  } as unknown as D1Database;
  const body = route === "subscribe" ? signupBody(email) : { email, turnstileToken: "recover-token" };
  expect((await alertRequest(`/alerts/${route}`, body, { ALERTS_DB: racedDb }, NOW)).status).toBe(200);
  expect(intervened).toBe(true);
  expect(await rowCount("outbox", env.DB)).toBe(0);
  expect(await rowCount("alert_quota")).toBe(0);
});

it.each(["subscribe", "recover"])("charges %s to the new UTC day and month after a boundary crossing", async (route) => {
  const final = Date.UTC(2027, 0, 1);
  const before = final - 1;
  const email = "rollover@example.org";
  if (route === "recover") await seedAddress(email, "active");
  let clockReads = 0;
  const clock = () => clockReads++ === 0 ? before : final;
  const body = route === "subscribe" ? signupBody(email) : { email, turnstileToken: "recover-token" };
  expect((await alertRequest(`/alerts/${route}`, body, {}, before, {}, undefined, clock)).status).toBe(200);
  expect(await rowCount("outbox", env.DB)).toBe(1);
  expect((await db().prepare("SELECT kind, period, updated_at FROM alert_quota ORDER BY kind").all()).results).toEqual([
    { kind: "mail_day", period: final / DAY, updated_at: final },
    { kind: "provider_day", period: final / DAY, updated_at: final },
    { kind: "provider_month", period: 2027 * 12, updated_at: final },
  ]);
});

it.each(["daily", "monthly"])("keeps real /auth/start deliverable when mixed mail exhausts the %s non-sign-in budget", async (period) => {
  for (let i = 0; i < 10; i++) await seedAddress(`recover${i}@example.org`, "active");
  for (let i = 0; i < 80; i++) {
    const result = await mailBudgetReservation(db(), NOW, mailBudget(env, NOW, "digest")).run();
    expect(result.meta.changes).toBe(4);
  }
  if (period === "monthly") {
    await db().prepare("UPDATE alert_quota SET used = 2840 WHERE kind = 'provider_month'").run();
  }
  for (let i = 0; i < 10; i++) {
    const ip = { "CF-Connecting-IP": `203.0.113.${i + 1}` };
    expect((await alertRequest("/alerts/subscribe", signupBody(`new${i}@example.org`), {}, NOW, ip)).status).toBe(200);
  }
  for (let i = 0; i < 10; i++) {
    expect((await alertRequest("/alerts/recover", {
      email: `recover${i}@example.org`, turnstileToken: "recover-token",
    }, {}, NOW, { "CF-Connecting-IP": `203.0.113.${i + 1}` })).status).toBe(200);
  }
  // With daily saturation, ten confirmations and five recoveries use the 15
  // non-sign-in slots above 80. The monthly fixture starts with only ten slots.
  expect(await rowCount("outbox", env.DB)).toBe(period === "daily" ? 15 : 10);

  const previousFetch = globalThis.fetch;
  const recipients: string[] = [];
  globalThis.fetch = async (input, init) => {
    if (input !== "https://api.resend.com/emails") return previousFetch(input, init);
    recipients.push(...JSON.parse(String(init?.body)).to);
    return Response.json({ id: "test-signin-id" });
  };
  try {
    const config = { MAIL_MODE: "resend", RESEND_API_KEY: "test-resend" };
    const response = await alertRequest("/auth/start", {
      email: "reader@niva.no", region: "norway", turnstileToken: "good-token",
    }, config, NOW);
    expect(response.status).toBe(200);
    expect(recipients).toEqual(["reader@niva.no"]);
    const key = period === "daily" ? "provider_day" : "provider_month";
    expect(await db().prepare("SELECT used FROM alert_quota WHERE kind = ?1").bind(key).first("used"))
      .toBe(period === "daily" ? 96 : 2851);
    expect(await rowCount("alert_mail_messages")).toBe(0);
  } finally {
    globalThis.fetch = previousFetch;
  }
});

it("spends the email link once and requires an exact Origin, live cookie and CSRF header", async () => {
  const id = await seedAddress("settings@example.org", "active");
  const { token, statement } = await issueAlertToken(db(), id, "manage", NOW, DAY);
  await statement.run();
  const preview = "/alerts/settings/preview";
  const settings = "/alerts/settings";
  const otherOrigin = "https://other.plastiverse.live";
  const denied = await alertRequest(preview, { token }, {}, NOW, { Origin: otherOrigin });
  expect(denied.status).toBe(403);
  expect(denied.headers.get("Access-Control-Allow-Origin")).toBeNull();
  expect(await rowCount("alert_settings_sessions")).toBe(0);

  const replies = await Promise.all([alertRequest(preview, { token }, {}, NOW), alertRequest(preview, { token }, {}, NOW)]);
  expect(replies.map((response) => response.status).sort()).toEqual([200, 400]);
  const exchanged = replies.find((response) => response.ok)!;
  const headers = await settingsSessionHeaders(exchanged);
  const setCookie = exchanged.headers.get("Set-Cookie")!;
  expect(setCookie).toMatch(/^__Host-plastiverse_alert_settings=[A-Za-z0-9_-]{43}; Secure; HttpOnly; SameSite=Strict; Path=\/; Max-Age=1800$/);
  expect(exchanged.headers.get("Access-Control-Allow-Origin")).toBe(SITE);
  expect(exchanged.headers.get("Access-Control-Allow-Credentials")).toBe("true");
  const sessionId = headers.Cookie.split("=")[1];
  const exchange = await exchanged.json();
  expect(exchange).toMatchObject({ ok: true, preferenceRevision: 1, csrfToken: headers["X-Alerts-CSRF"] });
  expect(JSON.stringify(exchange)).not.toContain(sessionId);
  expect(JSON.stringify(exchange)).not.toContain(token);
  expect(await db().prepare("SELECT * FROM alert_settings_sessions").first()).toEqual({
    subscriber_id: id, session_hash: await sha256Hex(sessionId), csrf_hash: await sha256Hex(headers["X-Alerts-CSRF"]),
    expires_at: NOW + 30 * 60_000,
  });

  const preflight = await handle(new Request(`${SITE}${settings}`, { method: "OPTIONS", headers: { Origin: SITE } }), env, NOW);
  expect(preflight.status).toBe(204);
  expect(preflight.headers.get("Access-Control-Allow-Headers")).toContain("X-Alerts-CSRF");
  expect(preflight.headers.get("Access-Control-Allow-Credentials")).toBe("true");
  const recover = await alertRequest("/alerts/recover", { email: "no@example.org", turnstileToken: "recover-token" }, {}, NOW);
  expect(recover.headers.get("Access-Control-Allow-Origin")).toBe(SITE);
  expect(recover.headers.get("Access-Control-Allow-Credentials")).toBeNull();

  const body = { rules: [{ topics: "all", places: ["KE"] }] };
  const save = (requestHeaders: Record<string, string>, now = NOW) => alertRequest(settings, body, {}, now, requestHeaders);
  for (const [requestHeaders, status, error] of [
    [{}, 401, "invalid_session"],
    [{ Cookie: headers.Cookie }, 403, "invalid_csrf"],
    [{ ...headers, "X-Alerts-CSRF": "x".repeat(43) }, 403, "invalid_csrf"],
    [{ ...headers, Origin: otherOrigin }, 403, "origin_not_allowed"],
    [{ ...headers, Origin: "" }, 403, "origin_not_allowed"],
  ] as const) {
    const res = await save(requestHeaders);
    expect(res.status).toBe(status);
    expect(await res.json()).toEqual({ ok: false, error });
  }
  const expired = await save(headers, NOW + 30 * 60_000);
  expect(expired.status).toBe(401);
  expect(await expired.json()).toEqual({ ok: false, error: "invalid_session" });
  expect(await db().prepare("SELECT preference_revision FROM alert_subscribers").first("preference_revision")).toBe(1);

  const saved = await save(headers);
  expect(await saved.json()).toEqual({ ok: true, preferenceRevision: 2 });
  const stop = await alertRequest(settings, { action: "unsubscribe" }, {}, NOW, headers);
  expect(await stop.json()).toEqual({ ok: true, status: "unsubscribed" });
  expect(stop.headers.get("Set-Cookie")).toContain("Max-Age=0");
  expect(await rowCount("alert_settings_sessions")).toBe(0);
  expect((await save(headers)).status).toBe(401);
});
