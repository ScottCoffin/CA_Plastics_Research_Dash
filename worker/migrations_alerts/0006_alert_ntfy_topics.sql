CREATE TABLE alert_ntfy_topics (
  rule_hash TEXT PRIMARY KEY,
  canonical TEXT NOT NULL,
  topic TEXT NOT NULL UNIQUE,
  created_at INTEGER NOT NULL,
  last_requested INTEGER NOT NULL,
  last_published_week TEXT,
  expires_at INTEGER NOT NULL
);
CREATE INDEX alert_ntfy_topics_expires ON alert_ntfy_topics (expires_at);
