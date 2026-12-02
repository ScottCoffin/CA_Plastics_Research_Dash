CREATE TABLE alert_mail_messages (
  provider_hash TEXT PRIMARY KEY,
  subscriber_id TEXT NOT NULL REFERENCES alert_subscribers(id) ON DELETE CASCADE,
  sent_at INTEGER NOT NULL
);
CREATE INDEX alert_mail_messages_subscriber ON alert_mail_messages(subscriber_id);
CREATE INDEX alert_mail_messages_sent ON alert_mail_messages(sent_at);
CREATE INDEX alert_deliveries_provider ON alert_deliveries(provider_id) WHERE provider_id IS NOT NULL;

CREATE TABLE alert_webhook_replays (
  svix_id TEXT PRIMARY KEY,
  claim_key TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX alert_webhook_replays_expiry ON alert_webhook_replays(expires_at);

ALTER TABLE alert_webhook_counts RENAME TO alert_webhook_counts_old;
CREATE TABLE alert_webhook_counts (
  day INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('hard_bounce', 'complaint', 'unknown_email_id')),
  count INTEGER NOT NULL CHECK (count > 0),
  PRIMARY KEY (day, kind)
);
INSERT INTO alert_webhook_counts SELECT * FROM alert_webhook_counts_old;
DROP TABLE alert_webhook_counts_old;

-- One claim per confirmation/recovery token, separate from spending the email link.
ALTER TABLE alert_tokens ADD COLUMN mail_claim TEXT;

CREATE TABLE alert_webhook_pending (
  provider_hash TEXT PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('hard_bounce', 'complaint')),
  received_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  subscriber_id TEXT REFERENCES alert_subscribers(id) ON DELETE CASCADE
);
CREATE INDEX alert_webhook_pending_expiry ON alert_webhook_pending(expires_at);
CREATE INDEX alert_webhook_pending_subscriber ON alert_webhook_pending(subscriber_id);

-- Both arrival orders resolve through the same write. The event, suppression and
-- original enrollment are handled together inside the caller's D1 batch.
CREATE TRIGGER alert_webhook_resolve AFTER UPDATE OF subscriber_id ON alert_webhook_pending
WHEN NEW.subscriber_id IS NOT NULL
BEGIN
  INSERT INTO alert_webhook_counts (day, kind, count)
  VALUES ((NEW.received_at / 86400000) * 86400000, NEW.kind, 1)
  ON CONFLICT (day, kind) DO UPDATE SET count = count + 1;
  INSERT INTO alert_suppressions (address_hash, reason, created_at, expires_at)
  SELECT email_hash, NEW.kind, NEW.received_at, NEW.received_at + 7776000000
  FROM alert_subscribers WHERE id = NEW.subscriber_id
  ON CONFLICT (address_hash) DO UPDATE SET reason = excluded.reason,
    created_at = excluded.created_at, expires_at = excluded.expires_at;
  DELETE FROM alert_subscribers WHERE id = NEW.subscriber_id;
END;

CREATE TABLE reminder_scan_cursor (
  singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
  anchor INTEGER NOT NULL,
  ambassador_id TEXT NOT NULL
);

CREATE TABLE alert_settings_sessions (
  session_hash TEXT PRIMARY KEY,
  subscriber_id TEXT NOT NULL REFERENCES alert_subscribers(id) ON DELETE CASCADE,
  csrf_hash TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX alert_settings_sessions_subscriber ON alert_settings_sessions(subscriber_id);
CREATE INDEX alert_settings_sessions_expiry ON alert_settings_sessions(expires_at);

-- Drop legacy frozen retries. A send whose outcome was uncertain must not be
-- rebuilt with different links under the same provider idempotency key.
UPDATE alert_deliveries SET state = 'skipped', payload = NULL, work_ids = '[]', claim_expires_at = NULL
WHERE payload IS NOT NULL;

-- Carry forward recorded alerts attempts into the new shared counters.
INSERT INTO alert_quota (kind, period, used, updated_at)
SELECT 'provider_day', period, SUM(used), MAX(updated_at) FROM alert_quota
WHERE kind IN ('mail_day', 'send_day') GROUP BY period;
INSERT INTO alert_quota (kind, period, used, updated_at)
SELECT 'provider_month', month, SUM(used), MAX(updated_at) FROM (
  SELECT period AS month, used, updated_at FROM alert_quota WHERE kind = 'send_month'
  UNION ALL
  SELECT CAST(strftime('%Y', period * 86400, 'unixepoch') AS INTEGER) * 12
       + CAST(strftime('%m', period * 86400, 'unixepoch') AS INTEGER) - 1, used, updated_at
  FROM alert_quota WHERE kind = 'mail_day'
) GROUP BY month;
