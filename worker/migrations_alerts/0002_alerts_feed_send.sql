-- ALERTS-GLOBAL slice 3: feed staging and delivery payload freezing. ADDITIVE; ALERTS_DB only.

ALTER TABLE alert_weeks ADD COLUMN query_version TEXT;
ALTER TABLE alert_weeks ADD COLUMN taxonomy_version TEXT;
ALTER TABLE alert_weeks ADD COLUMN feed_status TEXT;

-- Staged upload chunks keyed by kind too (alert_upload_chunks from 0001 cannot tell works from sources, so it stays unused).
-- rows_json holds the normalised work or source rows; keys_json the flattened [work_id, kind, value] triples.
CREATE TABLE alert_staged_chunks (
  week_start INTEGER NOT NULL REFERENCES alert_weeks (week_start) ON DELETE CASCADE,
  build_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('works', 'sources')),
  chunk_no INTEGER NOT NULL,
  total_chunks INTEGER NOT NULL,
  row_count INTEGER NOT NULL,
  key_count INTEGER NOT NULL DEFAULT 0,
  checksum TEXT NOT NULL,
  rows_json TEXT NOT NULL,
  keys_json TEXT NOT NULL DEFAULT '[]',
  received_at INTEGER NOT NULL,
  PRIMARY KEY (week_start, build_id, kind, chunk_no)
);

-- Frozen mail (subject, text, html, headers) for retries with the same idempotency key; cleared once sent or skipped.
ALTER TABLE alert_deliveries ADD COLUMN payload TEXT;
-- accepted (provider took it), failed (provider refused) or uncertain (no clear answer). Retried only inside 24 h.
ALTER TABLE alert_deliveries ADD COLUMN outcome TEXT CHECK (outcome IS NULL OR outcome IN ('accepted', 'failed', 'uncertain'));
