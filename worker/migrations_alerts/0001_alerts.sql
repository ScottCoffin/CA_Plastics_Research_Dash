-- ALERTS-GLOBAL slice 2: weekly research alerts (subscriptions, privacy, and the slice-3 feed and delivery tables).
-- ADDITIVE and for the dedicated ALERTS_DB database ONLY (EU jurisdiction). Never apply this file to the ambassador
-- database (DB). Times are Unix milliseconds (INTEGER, UTC). Every child table cascades from alert_subscribers, so
-- withdrawal erases the address, preferences, tokens and delivery records (erasure, not a soft delete).

-- 1. Subscribers. The address is kept only while the enrollment is pending or active. Lookups use the keyed hash.
CREATE TABLE alert_subscribers (
  id TEXT PRIMARY KEY,                            -- opaque enrollment ID; a later opt-in gets a new one
  email_hash TEXT NOT NULL,                       -- HMAC(ALERTS_HASH_KEY, email)
  email TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('pending', 'active')),
  consent_version TEXT,                           -- copy version the reader agreed to (set on confirmation)
  consented_at INTEGER,                           -- confirmation time (NULL while pending)
  preference_revision INTEGER NOT NULL DEFAULT 1,
  delivery_weekday INTEGER CHECK (delivery_weekday IS NULL OR delivery_weekday BETWEEN 0 AND 6),
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE UNIQUE INDEX alert_subscribers_email_hash ON alert_subscribers (email_hash);
CREATE INDEX alert_subscribers_state_weekday ON alert_subscribers (state, delivery_weekday);

-- 2. Rules: all selected topics AND any selected place. all_topics = 1 means "All topics" (no member rows).
CREATE TABLE alert_rules (
  id TEXT PRIMARY KEY,
  subscriber_id TEXT NOT NULL REFERENCES alert_subscribers (id) ON DELETE CASCADE,
  position INTEGER NOT NULL,
  all_topics INTEGER NOT NULL DEFAULT 0 CHECK (all_topics IN (0, 1))
);
CREATE UNIQUE INDEX alert_rules_subscriber_position ON alert_rules (subscriber_id, position);

CREATE TABLE alert_rule_topics (
  rule_id TEXT NOT NULL REFERENCES alert_rules (id) ON DELETE CASCADE,
  topic_id TEXT NOT NULL,
  PRIMARY KEY (rule_id, topic_id)
);

-- Canonical place keys: "world", a continent, an ISO country code or a registry region slug.
CREATE TABLE alert_rule_places (
  rule_id TEXT NOT NULL REFERENCES alert_rules (id) ON DELETE CASCADE,
  place_key TEXT NOT NULL,
  PRIMARY KEY (rule_id, place_key)
);

-- 3. Followed authors and institutions (stable OpenAlex IDs).
CREATE TABLE alert_follows (
  subscriber_id TEXT NOT NULL REFERENCES alert_subscribers (id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('author', 'institution')),
  entity_id TEXT NOT NULL,
  PRIMARY KEY (subscriber_id, kind, entity_id)
);

-- 4. Journal screens. NULL minimum means the threshold is off. Exclusions are stable OpenAlex source IDs.
CREATE TABLE alert_journal_filters (
  subscriber_id TEXT PRIMARY KEY REFERENCES alert_subscribers (id) ON DELETE CASCADE,
  min_two_yr_mean_citedness REAL
);
CREATE TABLE alert_journal_exclusions (
  subscriber_id TEXT NOT NULL REFERENCES alert_subscribers (id) ON DELETE CASCADE,
  source_id TEXT NOT NULL,
  PRIMARY KEY (subscriber_id, source_id)
);

-- 5. Tokens: only SHA-256 hashes, with purpose, expiry and consumed time. Single use except unsubscribe, which is safe to repeat.
CREATE TABLE alert_tokens (
  token_hash TEXT PRIMARY KEY,
  subscriber_id TEXT NOT NULL REFERENCES alert_subscribers (id) ON DELETE CASCADE,
  purpose TEXT NOT NULL CHECK (purpose IN ('confirm', 'manage', 'unsubscribe')),
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  consumed_at INTEGER
);
CREATE INDEX alert_tokens_subscriber ON alert_tokens (subscriber_id, purpose);
CREATE INDEX alert_tokens_expires ON alert_tokens (expires_at);

-- 6. Suppressions: keyed address hash only (no address). Survive withdrawal for at most the expiry.
CREATE TABLE alert_suppressions (
  address_hash TEXT PRIMARY KEY,
  reason TEXT NOT NULL CHECK (reason IN ('unsubscribe', 'hard_bounce', 'complaint')),
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX alert_suppressions_expires ON alert_suppressions (expires_at);

-- 7. Atomic counters. alert_quota: mail attempts per period (kind 'mail_day': UTC day index; 'mail_month': provider cycle).
--    alert_rate_windows: expiring counters per keyed address or short-lived client key.
CREATE TABLE alert_quota (
  kind TEXT NOT NULL,
  period INTEGER NOT NULL,
  used INTEGER NOT NULL DEFAULT 0,
  updated_at INTEGER NOT NULL,
  PRIMARY KEY (kind, period)
);
CREATE TABLE alert_rate_windows (
  bucket TEXT PRIMARY KEY,
  count INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX alert_rate_windows_expires ON alert_rate_windows (expires_at);

-- 8. Slice 3 (weekly feed). Staged uploads by build and chunk; a week is readable only once ready.
CREATE TABLE alert_weeks (
  week_start INTEGER PRIMARY KEY,                 -- UTC Monday 00:00
  build_id TEXT NOT NULL,
  checksum TEXT NOT NULL,
  expected_works INTEGER NOT NULL,
  expected_keys INTEGER NOT NULL,
  expected_sources INTEGER NOT NULL DEFAULT 0,
  expected_chunks INTEGER NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('staged', 'ready', 'failed')),
  created_at INTEGER NOT NULL,
  ready_at INTEGER
);
CREATE TABLE alert_upload_chunks (
  week_start INTEGER NOT NULL REFERENCES alert_weeks (week_start) ON DELETE CASCADE,
  build_id TEXT NOT NULL,
  chunk_no INTEGER NOT NULL,
  checksum TEXT NOT NULL,
  row_count INTEGER NOT NULL,
  received_at INTEGER NOT NULL,
  PRIMARY KEY (week_start, build_id, chunk_no)
);

CREATE TABLE alert_works (
  week_start INTEGER NOT NULL REFERENCES alert_weeks (week_start) ON DELETE CASCADE,
  work_id TEXT NOT NULL,                          -- canonical OpenAlex work ID
  title TEXT NOT NULL,
  published_at INTEGER,
  source_id TEXT,                                 -- primary source, nullable
  source_type TEXT,
  abstract_excerpt TEXT,
  abstract_state TEXT NOT NULL DEFAULT 'unavailable' CHECK (abstract_state IN ('unavailable', 'complete', 'truncated')),
  doi TEXT,
  url TEXT,
  PRIMARY KEY (week_start, work_id)
);
CREATE TABLE alert_work_keys (
  week_start INTEGER NOT NULL,
  work_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('topic', 'place', 'author', 'institution')),
  value TEXT NOT NULL,
  PRIMARY KEY (week_start, work_id, kind, value),
  FOREIGN KEY (week_start, work_id) REFERENCES alert_works (week_start, work_id) ON DELETE CASCADE
);
CREATE INDEX alert_work_keys_lookup ON alert_work_keys (week_start, kind, value, work_id);

CREATE TABLE alert_week_sources (
  week_start INTEGER NOT NULL REFERENCES alert_weeks (week_start) ON DELETE CASCADE,
  source_id TEXT NOT NULL,
  name TEXT NOT NULL,
  type TEXT,
  issn_l TEXT,
  two_yr_mean_citedness REAL,
  h_index INTEGER,
  PRIMARY KEY (week_start, source_id)
);

-- 9. Deliveries: one per subscriber and week. Deleted with the subscription.
CREATE TABLE alert_deliveries (
  subscriber_id TEXT NOT NULL REFERENCES alert_subscribers (id) ON DELETE CASCADE,
  week_start INTEGER NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('pending', 'claimed', 'sent', 'failed', 'skipped')),
  claim_expires_at INTEGER,
  preference_revision INTEGER NOT NULL,
  work_ids TEXT NOT NULL DEFAULT '[]',            -- JSON array of selected canonical work IDs
  provider_id TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  first_attempt_at INTEGER,
  last_attempt_at INTEGER,
  sent_at INTEGER,
  PRIMARY KEY (subscriber_id, week_start)
);
CREATE INDEX alert_deliveries_state ON alert_deliveries (week_start, state);
