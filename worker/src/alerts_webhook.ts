import { DELIVERY_RETENTION_MS } from "./alerts_purge";
import { keyedHash, randomHex } from "./crypto";
import { requireSecret, type Env } from "./env";
import { json } from "./http";

const MAX_CLOCK_SKEW_MS = 5 * 60 * 1000;
const DAY_MS = 24 * 60 * 60 * 1000;
const REPLAY_RETENTION_MS = 7 * DAY_MS;
const PENDING_EVENT_RETENTION_MS = 3 * DAY_MS;
const MAX_BODY_BYTES = 64 * 1024;
const MAX_HEADER_BYTES = 1024;
const MAX_SIGNATURES = 5;
const encoder = new TextEncoder();

function base64Bytes(value: string): Uint8Array<ArrayBuffer> {
  return Uint8Array.from(atob(value), (char) => char.charCodeAt(0));
}

/** Read at most one bounded buffer even if the sender understates Content-Length. */
async function readCappedBody(body: ReadableStream<Uint8Array>): Promise<Uint8Array<ArrayBuffer> | null> {
  const reader = body.getReader();
  const bytes = new Uint8Array(MAX_BODY_BYTES);
  let length = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return bytes.subarray(0, length);
      if (value.byteLength > MAX_BODY_BYTES - length) {
        void reader.cancel().catch(() => {});
        return null;
      }
      bytes.set(value, length);
      length += value.byteLength;
    }
  } finally {
    reader.releaseLock();
  }
}

/** Check the signature over the exact bytes from Resend, before decoding the event. */
async function verifySignature(secret: string, id: string, timestamp: string, signatures: string[], rawBody: Uint8Array): Promise<boolean> {
  let key: CryptoKey;
  try {
    key = await crypto.subtle.importKey(
      "raw", base64Bytes(secret.slice("whsec_".length)), { name: "HMAC", hash: "SHA-256" }, false, ["verify"],
    );
  } catch {
    return false;
  }
  const prefix = encoder.encode(`${id}.${timestamp}.`);
  const content = new Uint8Array(prefix.length + rawBody.byteLength);
  content.set(prefix);
  content.set(rawBody, prefix.length);

  for (const signature of signatures) {
    if (!signature.startsWith("v1,")) continue;
    try {
      const bytes = base64Bytes(signature.slice(3));
      if (bytes.length === 32 && await crypto.subtle.verify("HMAC", key, bytes, content)) return true;
    } catch {
      // An invalid entry can accompany a valid signature during key rotation.
    }
  }
  return false;
}

type Event = { type?: unknown; data?: { email_id?: unknown; bounce?: { type?: unknown } } };

function suppressionReason(event: Event | null): "hard_bounce" | "complaint" | null {
  if (event?.type === "email.complained") return "complaint";
  const bounce = event?.data?.bounce?.type;
  if (event?.type === "email.bounced" && typeof bounce === "string" && /^(permanent|hard)$/i.test(bounce)) {
    return "hard_bounce";
  }
  return null;
}

function providerHash(env: Env, id: string): Promise<string> {
  return keyedHash(requireSecret(env.ALERTS_HASH_KEY, "ALERTS_HASH_KEY"), "alerts-resend-id", id);
}

/** Include both statements in the same batch as any delivery outcome update. */
export async function alertMailMapping(
  db: D1Database, env: Env, id: string, subscriberId: string, sentAt: number, now: number,
): Promise<D1PreparedStatement[]> {
  const hash = await providerHash(env, id);
  return [
    db.prepare(
      "INSERT INTO alert_mail_messages (provider_hash, subscriber_id, sent_at) " +
        "SELECT ?1, id, ?3 FROM alert_subscribers WHERE id = ?2 ON CONFLICT (provider_hash) DO NOTHING",
    ).bind(hash, subscriberId, sentAt),
    db.prepare(
      "UPDATE alert_webhook_pending SET subscriber_id = ?2 WHERE provider_hash = ?1 AND expires_at > ?3 " +
        "AND EXISTS (SELECT 1 FROM alert_mail_messages WHERE provider_hash = ?1 AND subscriber_id = ?2)",
    ).bind(hash, subscriberId, now),
  ];
}

export async function handleResendWebhook(request: Request, env: Env, db: D1Database, now: number): Promise<Response> {
  const invalidRequest = () => json({ ok: false, error: "invalid_request" }, 400);
  const tooLarge = () => json({ ok: false, error: "payload_too_large" }, 413);
  const invalidSignature = () => json({ ok: false, error: "invalid_signature" }, 401);
  const length = request.headers.get("content-length");
  if (length === null || !/^\d+$/.test(length)) return invalidRequest();
  if (Number(length) > MAX_BODY_BYTES) return tooLarge();
  for (const [, value] of request.headers) {
    if (value.length > MAX_HEADER_BYTES || encoder.encode(value).byteLength > MAX_HEADER_BYTES) return invalidRequest();
  }
  const id = request.headers.get("svix-id");
  const timestamp = request.headers.get("svix-timestamp");
  const signatures = request.headers.get("svix-signature")?.split(/\s+/) ?? [];
  if (signatures.length > MAX_SIGNATURES) return invalidRequest();
  const secret = env.RESEND_WEBHOOK_SECRET;
  if (!secret?.startsWith("whsec_") || !id || !timestamp || signatures.length === 0 || !/^\d+$/.test(timestamp)) return invalidSignature();
  if (Math.abs(now - Number(timestamp) * 1000) > MAX_CLOCK_SKEW_MS) return invalidSignature();
  if (request.body === null) return invalidRequest();

  let rawBody: Uint8Array<ArrayBuffer> | null;
  try {
    rawBody = await readCappedBody(request.body);
  } catch {
    return invalidRequest();
  }
  if (rawBody === null) return tooLarge();
  if (!(await verifySignature(secret, id, timestamp, signatures, rawBody))) return invalidSignature();

  let event: Event | null;
  try {
    event = JSON.parse(new TextDecoder().decode(rawBody)) as Event | null;
  } catch {
    return invalidRequest();
  }
  const reason = suppressionReason(event);
  const claimKey = randomHex(16);
  const claim = db.prepare(
    "INSERT INTO alert_webhook_replays (svix_id, claim_key, expires_at) VALUES (?1, ?2, ?3) ON CONFLICT (svix_id) DO NOTHING",
  ).bind(id, claimKey, now + REPLAY_RETENTION_MS);
  if (reason === null) {
    await claim.run();
    return json({ ok: true });
  }
  const emailId = event?.data?.email_id;
  const providerId = typeof emailId === "string" && emailId.length > 0 && emailId.length <= MAX_HEADER_BYTES ? emailId : null;
  const hash = providerId === null ? null : await providerHash(env, providerId);
  const claimed = "EXISTS (SELECT 1 FROM alert_webhook_replays WHERE svix_id = ?1 AND claim_key = ?2)";
  // The second arm covers delivery IDs written by Workers before this migration.
  const enrollment = "(SELECT subscriber_id FROM alert_mail_messages WHERE provider_hash = ?3 AND sent_at >= ?5 " +
    "UNION ALL SELECT subscriber_id FROM alert_deliveries WHERE provider_id = ?4 AND sent_at >= ?5 LIMIT 1)";
  const binding = [id, claimKey, hash, providerId, now - DELIVERY_RETENTION_MS] as const;
  await db.batch([
    claim,
    db.prepare(
      "INSERT INTO alert_webhook_counts (day, kind, count) " +
        `SELECT ?6, 'unknown_email_id', 1 WHERE ${claimed} AND ${enrollment} IS NULL ` +
        "ON CONFLICT (day, kind) DO UPDATE SET count = count + 1",
    ).bind(...binding, Math.floor(now / DAY_MS) * DAY_MS),
    db.prepare(
      "INSERT INTO alert_webhook_pending (provider_hash, kind, received_at, expires_at) " +
        `SELECT ?3, ?4, ?5, ?6 WHERE ?3 IS NOT NULL AND ${claimed} ` +
        "ON CONFLICT (provider_hash) DO UPDATE SET " +
        "kind = CASE WHEN alert_webhook_pending.expires_at > excluded.received_at AND alert_webhook_pending.kind = 'complaint' " +
        "THEN 'complaint' ELSE excluded.kind END, received_at = excluded.received_at, expires_at = excluded.expires_at",
    ).bind(id, claimKey, hash, reason, now, now + PENDING_EVENT_RETENTION_MS),
    db.prepare(
      `UPDATE alert_webhook_pending SET subscriber_id = ${enrollment} WHERE provider_hash = ?3 AND ${claimed}`,
    ).bind(...binding),
  ]);
  return json({ ok: true });
}
