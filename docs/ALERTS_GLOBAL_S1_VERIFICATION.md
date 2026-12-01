# ALERTS-GLOBAL slices 1-2 verification (2026-11-30)

Design: [ALERTS_GLOBAL_DESIGN.md](ALERTS_GLOBAL_DESIGN.md) sections 4, 5, 6 and 9.1-9.2 (owner approval H69,
ADR-ALERTS-GLOBAL-DESIGN-2026-11-30).

## Slice 1: weekly feed

- Code: `src/atlas/alerts/feed.py`, `scripts/fetch_alert_week.py`, workflow `.github/workflows/alerts_weekly.yml`
  (Monday 13:17 UTC; skipped when `OPENALEX_API_KEY` is absent; uploads `alerts_week.json` as an Actions artifact
  until slice 3 adds the D1 upload).
- Output `alerts-week-v1`: week bounds, query and taxonomy versions, status (`complete`, `empty`, `exhausted`,
  `partial`), count, checksum, slim works (no raw affiliation strings) and a frozen journal snapshot
  (`two_yr_mean_citedness`, `h_index`, nullable; failed batches listed in `sources_missing`).
- Places: country codes from authorship institutions plus registry regions. California uses the committed
  owner-reviewed registry `data/processed/institutions.parquet` (default `--institution-regions`); country pages
  match by country code; retired regions are skipped.
- Tests: `tests/test_alerts_feed.py`, 38 passed, with HTTP faked. They cover week bounds, topic intersections,
  multi-country works, California, planned regions, abstract trimming (80 words, 1,200 bytes, a single long token,
  a missing index), null and failed source metrics, and complete/empty/exhausted/partial runs. A fixture rerun is
  byte-identical.

### Bounded live dry run (2026-11-30)

`py -3.14 scripts/fetch_alert_week.py --max-pages 10 --out scratch/alerts_week_live.json` (week 2026-11-23..29):

| Measure | Value |
| --- | --- |
| Status | complete |
| Works | 421 (5 search pages of 100) |
| Journals in the snapshot | 239; 0 with missing metrics; 0 missing batches |
| Abstract states | 309 truncated, 12 complete, 100 unavailable |
| Works with a topic tag | 263 |
| Works with a registry place | 206 (California 12) |
| Works without a primary source | 6 |
| Credits | about 53 (5 search pages at 10, 3 source batches at 1); USD ~0.005. Later runs print the total |

## Slice 2: subscriptions and privacy (Worker)

- Code: `worker/src/alerts.ts`, routes `/alerts/{subscribe,confirm,recover,settings,unsubscribe}`, migration
  `worker/migrations_alerts/0001_alerts.sql`. It sits in its own folder so `wrangler d1 migrations apply DB`
  never touches the ambassador database.
- Closed until the owner creates the EU D1: without the `ALERTS_DB` binding every `/alerts/*` route answers
  503 `alerts_not_open`; `wrangler.toml` is unchanged, so Worker deploys stay safe.
- Privacy: random tokens stored as SHA-256 hashes with purpose, expiry and single use; address lookups through
  `ALERTS_HASH_KEY` keyed hashes; no address in logs; GET confirm/settings/unsubscribe change nothing (scanner
  safe); unsubscribe erases the subscriber and every child row and keeps only a keyed-hash suppression; a live
  settings link can also unsubscribe. Voluntary unsubscribe does not block a later double opt-in; hard bounces and
  complaints do.
- Limits: 5 rules, 3 topics and 10 places per rule, 10 follows per kind, 20 journal exclusions, one citedness
  threshold, on signup and settings saves. Daily mail quota (default 90) reserved atomically; 2 requests per
  address per day and 5 per client per hour.
- Tests: Worker `npm test` 289 passed (268 before; 21 alerts tests), `npm run typecheck` clean.

Deferred to slice 3 or launch: the 80-reader cap and intake reserve, a purge job for stale pending sign-ups and
expired tokens, the site pages `/updates/confirm` and `/updates/manage`, Resend webhook suppression, the
Turnstile hostname/action check, and a cookie session for settings instead of rotating single-use links.
