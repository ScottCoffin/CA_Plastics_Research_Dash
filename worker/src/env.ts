export interface Env {
  DB: D1Database;
  SITE_ORIGIN: string;
  ALLOWED_ORIGIN: string;
  WORKSPACE_URL: string;
  PUBLIC_API_URL: string;
  /** Public site origin (slice 2c): the only host the reminder pass fetches case files from. */
  PUBLIC_SITE_URL: string;
  MAIL_FROM: string;
  /** ORCID iD of the owner account (non-secret, wrangler.toml). The account with this iD is the owner. */
  OWNER_ORCID: string;
  /** "resend" (production) or "outbox" (local dev and tests only). */
  MAIL_MODE?: string;
  /** Shared Resend capacity that background mail leaves for transactional mail. */
  MAIL_TRANSACTIONAL_DAILY_RESERVE?: string;
  MAIL_TRANSACTIONAL_MONTHLY_RESERVE?: string;
  /** Shared capacity available only to ambassador sign-in. */
  MAIL_SIGNIN_DAILY_RESERVE?: string;
  MAIL_SIGNIN_MONTHLY_RESERVE?: string;
  // Secrets (Worker secrets; never in wrangler.toml).
  RESEND_API_KEY?: string;
  TURNSTILE_SECRET?: string;
  SESSION_SIGNING_KEY?: string;
  /** Keys email lookups (slice 2a). Separate from SESSION_SIGNING_KEY so either can rotate alone. */
  EMAIL_HASH_KEY?: string;
  ORCID_CLIENT_ID?: string;
  ORCID_CLIENT_SECRET?: string;
  /** Bearer token for GET /export/approved (the PR job). Unset means the export refuses every request. */
  EXPORT_TOKEN?: string;
  /** Dedicated alerts database. Required for every alerts route except the public status check. */
  ALERTS_DB?: D1Database;
  /** Keys alert address and client lookups (separate from EMAIL_HASH_KEY so either can rotate alone). */
  ALERTS_HASH_KEY?: string;
  /** Daily ceiling for alert confirmation and recovery mails (default 20). */
  ALERTS_MAIL_DAILY_CEILING?: string;
  ALERTS_READER_CAP?: string;
  ALERTS_SIGNUPS_PAUSED?: string;
  ALERTS_INTAKE_RESERVE?: string;
  ALERTS_TURNSTILE_HOSTNAMES?: string;
  /** "true" opens reader routes; "pilot" limits enrolment and digests to the secret allowlist. */
  ALERTS_OPEN?: string;
  ALERTS_PILOT_KEY?: string;
  ALERTS_PILOT_ALLOWLIST?: string;
  RESEND_WEBHOOK_SECRET?: string;
  /** Bearer secret for the weekly feed upload (POST /alerts/feed/*). Unset means every upload answers 401. */
  ALERTS_UPLOAD_SECRET?: string;
  /** Daily and monthly ceilings for digest send attempts (defaults 80 and 2400). */
  ALERTS_SEND_DAILY_CEILING?: string;
  ALERTS_SEND_MONTHLY_CEILING?: string;
}

export function alertsAreOpen(env: Env): boolean {
  return env.ALERTS_OPEN === "true" || env.ALERTS_OPEN === "pilot";
}

/** Fail closed: a missing secret is a server error, never a silent fallback. */
export function requireSecret(value: string | undefined, name: keyof Env): string {
  if (!value) throw new Error(`missing secret ${String(name)}`);
  return value;
}
