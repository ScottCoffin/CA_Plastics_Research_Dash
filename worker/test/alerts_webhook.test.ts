import { env } from "cloudflare:test";
import { beforeEach, expect, it } from "vitest";
import { issueAlertToken } from "../src/alerts";
import { keyedHash } from "../src/crypto";
import type { Env } from "../src/env";
import { handle } from "../src/index";
import { alertRequest, clearAlerts, DAY, mockAlertsTurnstile, outboxToken, rowCount, signupBody } from "./alerts_fixtures";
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

async function signedHeaders(body: string, timestamp = EPOCH): Promise<Headers> {
  const id = "msg_test";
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

function complaint(...to: string[]): string {
  return JSON.stringify({ type: "email.complained", data: { to } });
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

it("withdraws all known recipients of a permanent bounce, erases their children and counts each once", async () => {
  const active = "active@example.org";
  const pending = "pending@example.org";
  const other = "keep@example.org";
  expect((await enroll(active, {
    ...signupBody(active), rules: [{ topics: ["t1"], places: ["world"] }],
    follows: { authors: ["A1"], institutions: ["I1"] }, journal: { excludeSources: ["S1"] },
  })).status).toBe(200);
  const confirm = await outboxToken(active);
  expect((await alertRequest("/alerts/confirm", { token: confirm }, {}, NOW)).status).toBe(200);
  expect((await enroll(pending)).status).toBe(200);
  expect((await enroll(other)).status).toBe(200);
  const id = (await env.ALERTS_DB.prepare("SELECT id FROM alert_subscribers WHERE email = ?1").bind(active).first<string>("id"))!;
  const unsub = await issueAlertToken(env.ALERTS_DB, id, "unsubscribe", NOW, DAY);
  await unsub.statement.run();
  await env.ALERTS_DB.prepare(
    "INSERT INTO alert_deliveries (subscriber_id, week_start, state, preference_revision) VALUES (?1, 1, 'claimed', 1)",
  ).bind(id).run();

  const body = JSON.stringify({
    type: "email.bounced",
    data: { to: [" ACTIVE@EXAMPLE.ORG ", pending, active, "unknown@example.org"], bounce: { type: "Permanent", subType: "General" } },
  });
  const signed = await signedHeaders(body);
  expect((await webhook(body, signed)).status).toBe(200);
  expect((await webhook(body, signed)).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(1);
  expect(await env.ALERTS_DB.prepare("SELECT email FROM alert_subscribers").first("email")).toBe(other);
  for (const table of ["alert_rules", "alert_rule_places", "alert_journal_filters", "alert_tokens"]) {
    expect(await rowCount(table), table).toBe(1);
  }
  for (const table of ["alert_rule_topics", "alert_follows", "alert_journal_exclusions", "alert_deliveries"]) {
    expect(await rowCount(table), table).toBe(0);
  }
  const suppressed = await env.ALERTS_DB.prepare("SELECT * FROM alert_suppressions").all();
  const hashes = await Promise.all([active, pending].map((email) => keyedHash(env.ALERTS_HASH_KEY!, "alerts-email", email)));
  expect(suppressed.results).toEqual(expect.arrayContaining(hashes.map((address_hash) => ({
    address_hash, reason: "hard_bounce", created_at: NOW, expires_at: NOW + 90 * DAY,
  }))));
  expect(suppressed.results).toHaveLength(2);
  expect(await env.ALERTS_DB.prepare("SELECT * FROM alert_webhook_counts").all().then((res) => res.results))
    .toEqual([{ day: NOW - DAY / 2, kind: "hard_bounce", count: 2 }]);
  expect((await enroll(active)).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(1);
});

it("ignores soft bounces and unknown recipients, then aggregates complaints for known readers", async () => {
  const first = "first@example.org";
  const second = "second@example.org";
  expect((await enroll(first)).status).toBe(200);
  expect((await enroll(second)).status).toBe(200);
  const soft = JSON.stringify({ type: "email.bounced", data: { to: [first], bounce: { type: "Transient" } } });
  for (const ignored of [soft, complaint("unknown@example.org"), JSON.stringify({ type: "email.delivered", data: { to: [first] } })]) {
    const response = await webhook(ignored);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true });
  }
  expect(await rowCount("alert_suppressions")).toBe(0);
  expect(await rowCount("alert_webhook_counts")).toBe(0);
  expect(await rowCount("alert_subscribers")).toBe(2);
  for (const email of [first, second]) expect((await webhook(complaint(email))).status).toBe(200);
  expect(await rowCount("alert_subscribers")).toBe(0);
  expect(await rowCount("alert_suppressions")).toBe(2);
  expect(await env.ALERTS_DB.prepare("SELECT DISTINCT reason FROM alert_suppressions").first("reason")).toBe("complaint");
  expect(await env.ALERTS_DB.prepare("SELECT count FROM alert_webhook_counts WHERE kind = 'complaint'").first("count")).toBe(2);
});

it("uses three statements regardless of the number of recipients", async () => {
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
    expect((await webhook(complaint(...recipients), undefined, { ALERTS_DB: measured })).status).toBe(200);
    expect(statements).toBe(3);
  }
});
