-- Support the reader cap and expiry checks without a scan of expired pending rows.
CREATE INDEX alert_subscribers_state_created_at ON alert_subscribers (state, created_at);

-- Only counts of withdrawals are retained. Day is UTC midnight in Unix milliseconds.
CREATE TABLE alert_webhook_counts (
  day INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('hard_bounce', 'complaint')),
  count INTEGER NOT NULL CHECK (count > 0),
  PRIMARY KEY (day, kind)
);
