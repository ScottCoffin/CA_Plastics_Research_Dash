import { normalizeAlertEmail } from "./alerts";
import { SUPPRESSION_RETENTION_MS } from "./alerts_purge";
import { keyedHash } from "./crypto";
import { requireSecret, type Env } from "./env";
import { json } from "./http";

const MAX_CLOCK_SKEW_MS = 5 * 60 * 1000;
const DAY_MS = 24 * 60 * 60 * 1000;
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

type Event = { type?: unknown; data?: { to?: unknown; bounce?: { type?: unknown } } };

function suppressionReason(event: Event | null): "hard_bounce" | "complaint" | null {
  if (event?.type === "email.complained") return "complaint";
  const bounce = event?.data?.bounce?.type;
  if (event?.type === "email.bounced" && typeof bounce === "string" && /^(permanent|hard)$/i.test(bounce)) {
    return "hard_bounce";
  }
  return null;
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
  const recipients = event?.data?.to;
  if (reason === null || !Array.isArray(recipients)) return json({ ok: true });
  const emails = new Set(recipients.map(normalizeAlertEmail).filter((email) => email !== null));
  if (emails.size === 0) return json({ ok: true });

  const key = requireSecret(env.ALERTS_HASH_KEY, "ALERTS_HASH_KEY");
  const hashes = JSON.stringify(await Promise.all([...emails].map((email) => keyedHash(key, "alerts-email", email))));
  const known = "email_hash IN (SELECT value FROM json_each(?1))";
  const day = Math.floor(now / DAY_MS) * DAY_MS;
  await db.batch([
    // Count only matching enrollment rows, so a retry after their deletion adds nothing.
    db.prepare(
      "INSERT INTO alert_webhook_counts (day, kind, count) " +
        `SELECT ?2, ?3, COUNT(*) FROM alert_subscribers WHERE ${known} HAVING COUNT(*) > 0 ` +
        "ON CONFLICT (day, kind) DO UPDATE SET count = count + excluded.count",
    ).bind(hashes, day, reason),
    db.prepare(
      "INSERT INTO alert_suppressions (address_hash, reason, created_at, expires_at) " +
        `SELECT email_hash, ?2, ?3, ?4 FROM alert_subscribers WHERE ${known} ` +
        "ON CONFLICT (address_hash) DO UPDATE SET reason = excluded.reason, " +
        "created_at = excluded.created_at, expires_at = excluded.expires_at",
    ).bind(hashes, reason, now, now + SUPPRESSION_RETENTION_MS),
    // The same subscriber deletion as unsubscribe cascades through preferences, tokens and sends.
    db.prepare(`DELETE FROM alert_subscribers WHERE ${known}`).bind(hashes),
  ]);
  return json({ ok: true });
}
