const HOUR_MS = 60 * 60 * 1000;
const DAY_MS = 24 * HOUR_MS;
/** Pending (unconfirmed) sign-ups are erased after this long (design section 6). */
export const PENDING_RETENTION_MS = 48 * HOUR_MS;
/** A consumed token is kept this long so a replayed link says "already used" rather than "unknown", then removed. */
export const CONSUMED_TOKEN_GRACE_MS = DAY_MS;
/** Delivery metadata (state, attempts, provider ID, frozen work IDs) is erased after this long. */
export const DELIVERY_RETENTION_MS = 30 * DAY_MS;
/** Weekly work feeds are erased after this long, unless a send inside its retry window is still unfinished. */
export const FEED_RETENTION_MS = 28 * DAY_MS;
/** Must match RETRY_WINDOW_MS in alerts_send.ts: unresolved sends retry for 24 hours after the first attempt. */
const RETRY_WINDOW_MS = DAY_MS;
/** Per-day counters and per-address/client rate windows cannot matter after this long. */
export const COUNTER_RETENTION_MS = 2 * DAY_MS;
/** Provider-cycle (monthly) quota rows span up to about a month, so they are kept much longer than day rows. */
export const MONTHLY_QUOTA_RETENTION_MS = 90 * DAY_MS;
export const SUPPRESSION_RETENTION_MS = 90 * DAY_MS;

export interface AlertsPurgeCounts {
  pending_subscribers: number;
  tokens: number;
  deliveries: number;
  feed_chunks: number;
  work_keys: number;
  works: number;
  week_sources: number;
  weeks: number;
  suppressions: number;
  rate_windows: number;
  quota: number;
  webhook_counts: number;
  webhook_replays: number;
  mail_messages: number;
  settings_sessions: number;
  webhook_pending: number;
}

/**
 * Privacy purge for the alerts database (cron "17 3 * * *"). One D1 batch of a constant number of statements (18),
 * whatever the row counts. Runs even while ALERTS_OPEN is not "true": purging is privacy, not sending.
 * Active subscribers, their preferences and their rules are never touched. Returns counts only: no addresses, hashes or tokens.
 * Children of a pending subscriber (tokens, rules, deliveries ...) go with it through ON DELETE CASCADE.
 */
export async function runAlertsPurge(db: D1Database, now: number): Promise<AlertsPurgeCounts> {
  const pendingCutoff = now - PENDING_RETENTION_MS;
  const consumedCutoff = now - CONSUMED_TOKEN_GRACE_MS;
  const deliveryCutoff = now - DELIVERY_RETENTION_MS;
  const feedCutoff = now - FEED_RETENTION_MS;
  const retryCutoff = now - RETRY_WINDOW_MS;
  const counterCutoff = now - COUNTER_RETENTION_MS;
  const monthlyCutoff = now - MONTHLY_QUOTA_RETENTION_MS;

  // A week is purgeable when it is older than the cutoff (?1) and no send for it can still be retried (?2 = retry cutoff).
  // Unfinished: pending, or failed/claimed whose first attempt is inside the retry window (or never happened).
  // The outer column is table-qualified: an unqualified name would bind to the subquery's own d.week_start.
  const purgeable = (table: string): string =>
    `${table}.week_start < ?1 AND NOT EXISTS (SELECT 1 FROM alert_deliveries d WHERE d.week_start = ${table}.week_start AND ` +
    "(d.state = 'pending' OR (d.state IN ('failed', 'claimed') AND (d.first_attempt_at IS NULL OR d.first_attempt_at > ?2))))";

  const results = await db.batch([
    // D1 counts cascaded child rows in meta.changes, so the pending sign-ups are counted separately.
    db.prepare("SELECT COUNT(*) AS n FROM alert_subscribers WHERE state = 'pending' AND created_at < ?1").bind(pendingCutoff),
    db.prepare("DELETE FROM alert_subscribers WHERE state = 'pending' AND created_at < ?1").bind(pendingCutoff),
    db.prepare("DELETE FROM alert_tokens WHERE expires_at < ?1 OR (consumed_at IS NOT NULL AND consumed_at < ?2)").bind(now, consumedCutoff),
    db.prepare("DELETE FROM alert_deliveries WHERE COALESCE(sent_at, week_start) < ?1").bind(deliveryCutoff),
    // Feed children first, then the week (explicit, so nothing depends on cascade or on statement order inside D1).
    db
      .prepare(
        `DELETE FROM alert_staged_chunks WHERE ${purgeable("alert_staged_chunks")}`,
      )
      .bind(feedCutoff, retryCutoff),
    db.prepare(`DELETE FROM alert_upload_chunks WHERE ${purgeable("alert_upload_chunks")}`).bind(feedCutoff, retryCutoff),
    db.prepare(`DELETE FROM alert_work_keys WHERE ${purgeable("alert_work_keys")}`).bind(feedCutoff, retryCutoff),
    db.prepare(`DELETE FROM alert_works WHERE ${purgeable("alert_works")}`).bind(feedCutoff, retryCutoff),
    db.prepare(`DELETE FROM alert_week_sources WHERE ${purgeable("alert_week_sources")}`).bind(feedCutoff, retryCutoff),
    db.prepare(`DELETE FROM alert_weeks WHERE ${purgeable("alert_weeks")}`).bind(feedCutoff, retryCutoff),
    db.prepare("DELETE FROM alert_suppressions WHERE expires_at < ?1").bind(now),
    db.prepare("DELETE FROM alert_rate_windows WHERE expires_at < ?1").bind(counterCutoff),
    db
      .prepare(
        "DELETE FROM alert_quota WHERE (kind IN ('mail_day', 'send_day', 'provider_day', 'ntfy_day', 'ntfy_welcome_day') AND updated_at < ?1) OR (kind IN ('mail_month', 'send_month', 'provider_month') AND updated_at < ?2)",
      )
      .bind(counterCutoff, monthlyCutoff),
    db.prepare("DELETE FROM alert_webhook_counts WHERE day < ?1")
      .bind(Math.floor((now - SUPPRESSION_RETENTION_MS) / DAY_MS) * DAY_MS),
    db.prepare("DELETE FROM alert_webhook_replays WHERE expires_at <= ?1").bind(now),
    db.prepare("DELETE FROM alert_mail_messages WHERE sent_at < ?1").bind(deliveryCutoff),
    db.prepare("DELETE FROM alert_settings_sessions WHERE expires_at <= ?1").bind(now),
    db.prepare("DELETE FROM alert_webhook_pending WHERE expires_at <= ?1").bind(now),
  ]);
  const n = (i: number): number => results[i].meta.changes ?? 0;
  return {
    pending_subscribers: (results[0].results[0] as { n: number } | undefined)?.n ?? 0,
    tokens: n(2),
    deliveries: n(3),
    feed_chunks: n(4) + n(5),
    work_keys: n(6),
    works: n(7),
    week_sources: n(8),
    weeks: n(9),
    suppressions: n(10),
    rate_windows: n(11),
    quota: n(12),
    webhook_counts: n(13),
    webhook_replays: n(14),
    mail_messages: n(15),
    settings_sessions: n(16),
    webhook_pending: n(17),
  };
}
