import { env } from "cloudflare:test";
import { beforeEach, expect, it } from "vitest";
import { issueAlertToken } from "../src/alerts";
import { runAlertSends } from "../src/alerts_send";
import { alertMailMapping } from "../src/alerts_webhook";
import { keyedHash } from "../src/crypto";
import type { Env } from "../src/env";
import { handle } from "../src/index";
import { alertRequest, clearAlerts, DAY, mockAlertsTurnstile, outboxToken, publishWeek, rowCount, seedSubscriber, signupBody, work } from "./alerts_fixtures";
import { SITE } from "./helpers";

const NOW = Date.UTC(2026, 11, 1, 12);
const EPOCH = NOW / 1000;
const URL = `${SITE}/alerts/webhook/resend`;
const SIGNING_KEY = "0123456789abcdef0123456789abcdef";
const MAX_BODY_BYTES = 64 * 1024;

beforeEach(async () => {
  await clearAlerts();
  mockAlertsTurnstile();
});

async function signedHeaders(body: string, timestamp = EPOCH, id = "msg_test"): Promise<Headers> {
  const encode = new TextEncoder();
  const key = await crypto.subtle.importKey("raw", encode.encode(SIGNING_KEY), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", key, encode.encode(`${id}.${timestamp}.${body}`)));
  return new Headers({
    "content-length": String(encode.encode(body).byteLength),
    "svix-id": id,
    "svix-timestamp": String(timestamp),
    "svix-signature": `v1,${btoa(String.fromCharCode(...sig))}`,
  });
}

async function webhook(body: string, headers?: Headers, overrides: Partial<Env> = {}): Promise<Response> {
  return handle(new Request(URL, { method: "POST", headers: headers ?? await signedHeaders(body), body }),
    { ...env, ALERTS_OPEN: "false", ...overrides }, NOW);
}

function complaint(emailId: string, ...to: string[]): string {
  return JSON.stringify({ type: "email.complained", data: { email_id: emailId, to } });
}

const enroll = (email: string, body = signupBody(email)) => alertRequest("/alerts/subscribe", body, {}, NOW);

it("requires the secret, exact body, versioned signature and a timestamp within five minutes", async () => {
  const body = complaint("reader@example.org");
  const valid = await signedHeaders(body);
  const noId = new Headers(valid);
  noId.delete("svix-id");
  const noTimestamp = new Headers(valid);
  noTimestamp.delete("svix-timestamp");
  const malformed = new Headers(valid);
  malformed.set("svix-signature", "v2,ABCD v1,not-base64!");
  const forged = await signedHeaders(complaint("forged@example.org"));
  const badTime = new Headers(valid);
  badTime.set("svix-timestamp", "NaN");
  for (const headers of [noId, noTimestamp, malformed, forged, badTime, await signedHeaders(body, EPOCH - 301), await signedHeaders(body, EPOCH + 301)]) {
    const response = await webhook(body, headers);
    expect(response.status).toBe(401);
    expect(await response.json()).toEqual({ ok: false, error: "invalid_signature" });
  }
  expect((await webhook(body + "\n", valid)).status).toBe(401);
  for (const secret of [undefined, "wrong", "whsec_not-base64!"]) {
    expect((await webhook(body, valid, { RESEND_WEBHOOK_SECRET: secret })).status).toBe(401);
  }
  expect((await webhook(body, valid, { ALERTS_DB: undefined })).status).toBe(503);
  expect((await handle(new Request(URL), { ...env, ALERTS_OPEN: "false" }, NOW)).status).toBe(405);
  expect(await rowCount("alert_webhook_counts")).toBe(0);
});

it("accepts a valid v1 entry among rotation signatures and checks the raw UTF-8 body", async () => {
  const body = ' { "type": "email.delivered", "data": {"subject": "Étude"} }\n';
  for (const timestamp of [EPOCH - 300, EPOCH + 300]) {
    const headers = await signedHeaders(body, timestamp);
    headers.set("svix-signature", `v2,ignore v1,broken! ${headers.get("svix-signature")}`);
    expect((await webhook(body, headers)).status).toBe(200);
  }
  expect((await webhook("{")).status).toBe(400);
  expect(await rowCount("alert_webhook_counts")).toBe(0);
});

it("checks the declared body size before authenticating", async () => {
  const body = complaint("reader@example.org");
  const headers = await signedHeaders(body);
  headers.delete("content-length");
  expect((await webhook(body, headers, { RESEND_WEBHOOK_SECRET: undefined })).status).toBe(400);
  headers.set("content-length", "invalid");
  expect((await webhook(body, headers, { RESEND_WEBHOOK_SECRET: undefined })).status).toBe(400);
  headers.set("content-length", String(MAX_BODY_BYTES + 1));
  expect((await webhook(body, headers, { RESEND_WEBHOOK_SECRET: undefined })).status).toBe(413);
});

it("cancels the read when actual bytes cross the cap despite a small declared length", async () => {
  const headers = await signedHeaders("{}");
  let cancelled = false;
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(new Uint8Array(MAX_BODY_BYTES));
      controller.enqueue(new Uint8Array(1));
    },
    cancel() { cancelled = true; },
  });
  const response = await handle(new Request(URL, { method: "POST", headers, body }), env, NOW);
  expect(response.status).toBe(413);
  expect(cancelled).toBe(true);
  expect(await rowCount("alert_webhook_counts")).toBe(0);
});

it("bounds signature entries and header values before authenticating", async () => {
  const body = "{}";
  const headers = await signedHeaders(body);
  const signature = headers.get("svix-signature");
  headers.set("svix-signature", `${signature} v2,a v2,b v2,c v2,d v2,e`);
  expect((await webhook(body, headers)).status).toBe(400);
  for (const name of ["svix-id", "svix-timestamp", "svix-signature", "x-extra"]) {
    const oversize = await signedHeaders(body);
    oversize.set(name, "a".repeat(1025));
    expect((await webhook(body, oversize)).status, name).toBe(400);
  }
});

it("accepts exactly 64 KiB, five signature entries and a 1 KiB header", async () => {
  const body = "{}".padEnd(MAX_BODY_BYTES, " ");
  const headers = await signedHeaders(body);
  headers.set("svix-signature", `v2,a v2,b v2,c v2,d ${headers.get("svix-signature")}`);
  headers.set("x-extra", "a".repeat(1024));
  expect((await webhook(body, headers)).status).toBe(200);
});

async function enrollmentId(email: string): Promise<string> {
  return (await env.ALERTS_DB.prepare("SELECT id FROM alert_subscribers WHERE email = ?1").bind(email).first<string>("id"))!;
}

async function recordMail(providerId: string, email: string): Promise<void> {
  await env.ALERTS_DB.batch(await alertMailMapping(env.ALERTS_DB, env, providerId, await enrollmentId(email), NOW, NOW));
}

it("withdraws the correlated enrollment, erases its children, and claims a replay only once", async () => {
  const active = "active@example.org";
  const other = "keep@example.org";
  expect((await enroll(active, {
    ...signupBody(active), rules: [{ topics: ["t1"], places: ["world"] }],
    follows: { authors: ["A1"], institutions: ["I1"] }, journal: { excludeSources: ["S1"] },
  })).status).toBe(200);
  expect((await alertRequest("/alerts/confirm", { token: await outboxToken(active) }, {}, NOW)).status).toBe(200);
  expect((await enroll(other)).status).toBe(200);
  const id = await enrollmentId(active);
  const unsub = await issueAlertToken(env.ALERTS_DB, id, "unsubscribe", NOW, DAY);
  await unsub.statement.run();
  await env.ALERTS_DB.prepare(
    "INSERT INTO alert_deliveries (subscriber_id, week_start, state, preference_revision, provider_id, sent_at) VALUES (?1, 1, 'sent', 1, 'digest-1', ?2)",
  ).bind(id, NOW).run();
  await recordMail("confirm-1", active);

  const body = JSON.stringify({
    type: "email.bounced",
    data: { email_id: "digest-1", to: [other], bounce: { type: "Permanent", subType: "General" } },
  });
  const signed = await signedHeaders(body);
  const responses = await Promise.all([webhook(body, signed), webhook(body, signed)]);
  expect(responses.map((r) => r.status)).toEqual([200, 200]);
  expect(await rowCount("alert_webhook_replays")).toBe(1);
  expect(await rowCount("alert_subscribers")).toBe(1);
  expect(await env.ALERTS_DB.prepare("SELECT email FROM alert_subscribers").first("email")).toBe(other);
  for (const table of ["alert_rules", "alert_rule_places", "alert_journal_filters", "alert_tokens"]) {
    expect(await rowCount(table), table).toBe(1);
  }
  for (const table of ["alert_rule_topics", "alert_follows", "alert_journal_exclusions", "alert_deliveries", "alert_mail_messages"]) {
    expect(await rowCount(table), table).toBe(0);
  }
  const suppressed = await env.ALERTS_DB.prepare("SELECT * FROM alert_suppressions").all();
  expect(suppressed.results).toEqual([{
    address_hash: await keyedHash(env.ALERTS_HASH_KEY!, "alerts-email", active), reason: "hard_bounce",
    created_at: NOW, expires_at: NOW + 90 * DAY,
  }]);
  expect(await env.ALERTS_DB.prepare("SELECT * FROM alert_webhook_counts").all().then((res) => res.results))
    .toEqual([{ day: NOW - DAY / 2, kind: "hard_bounce", count: 1 }]);
  expect((await enroll(active)).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(1);
});

it("counts a stale email_id and ambassador mail as unknown even when their address has an active enrollment", async () => {
  const email = "same@example.org";
  await enroll(email);
  await recordMail("old-confirm", email);
  const oldId = await enrollmentId(email);
  const unsub = await issueAlertToken(env.ALERTS_DB, oldId, "unsubscribe", NOW, DAY);
  await unsub.statement.run();
  expect((await alertRequest("/alerts/unsubscribe", { token: unsub.token }, {}, NOW)).status).toBe(200);
  await enroll(email);
  expect((await alertRequest("/alerts/confirm", { token: await outboxToken(email) }, {}, NOW)).status).toBe(200);
  const newId = await enrollmentId(email);
  expect(newId).not.toBe(oldId);

  for (const providerId of ["old-confirm", "ambassador-sign-in"]) {
    const body = complaint(providerId, email);
    const headers = await signedHeaders(body, EPOCH, `msg_${providerId}`);
    const response = await webhook(body, headers);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true });
    expect(await enrollmentId(email)).toBe(newId);
  }
  expect(await rowCount("alert_suppressions")).toBe(0);
  expect(await env.ALERTS_DB.prepare("SELECT count FROM alert_webhook_counts WHERE kind = 'unknown_email_id'").first("count")).toBe(2);
});

it("ignores soft bounces and counts a complaint for a correlated pending confirmation", async () => {
  const email = "pending@example.org";
  await enroll(email);
  await recordMail("confirm-pending", email);
  const soft = JSON.stringify({ type: "email.bounced", data: { email_id: "confirm-pending", bounce: { type: "Transient" } } });
  expect((await webhook(soft)).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(1);
  expect(await rowCount("alert_webhook_counts")).toBe(0);
  const body = complaint("confirm-pending");
  expect((await webhook(body, await signedHeaders(body, EPOCH, "msg_complaint"))).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(0);
  expect(await env.ALERTS_DB.prepare("SELECT count FROM alert_webhook_counts WHERE kind = 'complaint'").first("count")).toBe(1);
});

it.each(["confirm", "digest"])("reconciles a signed complaint that beats the %s provider response", async (kind) => {
  const providerId = `early-${kind}`;
  const email = "reader@example.org";
  const event = complaint(providerId, email);

  const deliverEarly = async () => {
    const headers = await signedHeaders(event);
    expect((await webhook(event, headers)).status).toBe(200);
    expect((await webhook(event, headers)).status).toBe(200);
    expect(await rowCount("alert_subscribers")).toBe(1);
    const pending = await env.ALERTS_DB.prepare("SELECT * FROM alert_webhook_pending").first();
    expect(pending).toEqual({
      provider_hash: await keyedHash(env.ALERTS_HASH_KEY!, "alerts-resend-id", providerId),
      kind: "complaint", received_at: NOW, expires_at: NOW + 3 * DAY, subscriber_id: null,
    });
    return providerId;
  };

  if (kind === "confirm") {
    // A transient mapping failure must retry the database write, not the provider call.
    let mappingPrepared = false;
    let mappingAttempts = 0;
    const db = env.ALERTS_DB;
    const flakyMappingDb = {
      prepare(sql: string) {
        if (sql.startsWith("INSERT INTO alert_mail_messages")) mappingPrepared = true;
        return db.prepare(sql);
      },
      async batch(statements: D1PreparedStatement[]) {
        if (mappingPrepared && ++mappingAttempts === 1) throw new Error("transient mapping failure");
        return db.batch(statements);
      },
    } as unknown as D1Database;
    const previousFetch = globalThis.fetch;
    let sent = 0;
    globalThis.fetch = async (input, init) => {
      if (input !== "https://api.resend.com/emails") return previousFetch(input, init);
      sent++;
      return Response.json({ id: await deliverEarly() });
    };
    try {
      expect((await alertRequest("/alerts/subscribe", signupBody(email), {
        ALERTS_DB: flakyMappingDb, MAIL_MODE: "resend", RESEND_API_KEY: "test-resend",
      }, NOW)).status).toBe(200);
      expect(mappingAttempts).toBe(2);
      expect(sent).toBe(1);
    } finally {
      globalThis.fetch = previousFetch;
    }
  } else {
    await seedSubscriber([{ topics: "all", places: ["world"] }], { email });
    expect((await publishWeek("2026-11-23", [work("W1")])).status).toBe(200);
    expect((await runAlertSends(env, NOW, { send: deliverEarly })).sent).toBe(1);
  }

  expect(await rowCount("alert_webhook_pending")).toBe(0);
  expect(await rowCount("alert_subscribers")).toBe(0);
  expect(await env.ALERTS_DB.prepare("SELECT reason FROM alert_suppressions").first("reason")).toBe("complaint");
  expect((await env.ALERTS_DB.prepare("SELECT kind, count FROM alert_webhook_counts ORDER BY kind").all()).results).toEqual([
    { kind: "complaint", count: 1 }, { kind: "unknown_email_id", count: 1 },
  ]);
});

it("uses four statements regardless of the number of recipients in the signed event", async () => {
  let statements = 0;
  const db = env.ALERTS_DB;
  const measured = {
    prepare: (sql: string) => db.prepare(sql),
    batch: (batch: D1PreparedStatement[]) => {
      statements += batch.length;
      return db.batch(batch);
    },
  } as unknown as D1Database;
  for (const size of [1, 20]) {
    const recipients = Array.from({ length: size }, (_, i) => `user${i}@example.org`);
    statements = 0;
    expect((await webhook(complaint("unknown", ...recipients), undefined, { ALERTS_DB: measured })).status).toBe(200);
    expect(statements).toBe(4);
  }
});
