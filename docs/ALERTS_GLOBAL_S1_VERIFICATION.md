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

## Slice 3: upload, matching and sending (2026-12-01)

- Python: `src/atlas/alerts/upload.py` and `scripts/upload_alert_week.py` validate the file (schema, count,
  checksum), post works then sources in chunks of 200 to `/alerts/feed/chunk` and publish with
  `/alerts/feed/publish` (Bearer `ALERTS_UPLOAD_SECRET`; retries only 429/5xx; the secret never appears in
  messages). `alerts_weekly.yml` uploads after keeping the artifact. Tests: 61 passed with the feed tests.
- Worker: `src/alerts_feed.ts` (constant-time bearer check; idempotent staged chunks per build, kind and number;
  publish validates every chunk and count, then writes works, match keys and the journal snapshot in one batch;
  a ready week is immutable; partial or exhausted weeks are marked failed and send nothing),
  `src/alerts_send.ts` (cron every 15 minutes from Monday 14:00 UTC, only while `ALERTS_OPEN` is "true";
  3 readers per tick, about 30 D1 queries; unique subscriber/week claim with a lease; frozen payload; Resend
  idempotency key `alerts-<week>-<subscriber>`; daily 90 and monthly 2,700 send ceilings; retries for 24 hours),
  `src/alerts_places.ts` (ISO country to continent). Migration `migrations_alerts/0002_alerts_feed_send.sql`
  applied to the EU database on 2026-12-01.
- Matching follows design section 2: in one rule a work needs all selected topics and any selected place ("all
  topics" also admits untagged works); follows qualify on their own; excluded journals drop a work; a citedness
  minimum drops it only when the metric is known and lower (equal passes, unknown stays). Newest first, work ID
  tie-break, up to 10 works with excerpts and Read more links, per-place counts with an overlap note.
- Worker tests: 322 passed; typecheck clean.

Still open before opening (`ALERTS_OPEN = "true"`): slice 4 site pages (`/updates`, `/updates/confirm`,
`/updates/manage`, `/updates/unsubscribe`) and entry points; an owner-only test send (DKIM, one-click headers,
plain text); Resend plan and privacy check; D1/CPU measurement with a full cohort; a purge job for expired
tokens and old deliveries.

## Live deploy and workflow run (2026-12-01)

- Worker version `ece04102` deployed from `ee434b72e` (H70): bindings `DB`, `ALERTS_DB`, `ALERTS_OPEN = "false"`;
  crons `17 3 * * *` and `*/15 * * * *`. Live: `POST /alerts/subscribe` answers 503 `alerts_not_open`;
  `POST /alerts/feed/publish` without a token answers 401.
- `alerts_weekly.yml` dispatched (run 46600201945): fetch `complete`, 421 works for 2026-11-23..29, 53 credits.
  The upload step found the GitHub secret `ALERTS_UPLOAD_SECRET` empty and skipped with a notice, as designed;
  owner task H77 re-sets the value on both sides, then the run is repeated to prove the upload.

## Slice 4: site pages, purge and entry points (2026-12-01)

- H77 done: rerun 46650629125 uploaded week 2026-11-23 (5 chunks, 457 works, 255 sources); the EU D1 row is
  `state = ready`, `feed_status = complete`.
- Pages `/updates`, `/updates/confirm`, `/updates/manage`, `/updates/unsubscribe` (`components/updates.js`,
  `updates_model.js`, `updates.css`, constants in `api_config.js`). Chromium walk at 1440/390 against a mocked API:
  prefill `?place=KE&place=norway&topic=…&author=A123` shown in the summary; a hostile `?place=<img …>` is dropped;
  tokens leave the address bar; confirm/manage only GET on load and unsubscribe sends nothing until the click;
  no page overflow. A 503 `alerts_not_open` shows "Research updates open soon" and keeps every choice.
- Data notice ("How we handle your data") names the controller, says the project is unfunded community service,
  lists data held, processors, retention (48 h / 30 d / 28 d / 90 d keyed suppression) and rights.
- Purge (`worker/src/alerts_purge.ts`, 03:17 cron, 13 statements in one batch): Worker tests 332 passed.
- Entry points render nothing while `UPDATES_OPEN = false` (`components/updates_entry.js`).

Still open before opening: ALERTS-LAUNCH (80-reader cap and pause, pilot allowlist mode, Turnstile
hostname/action, Resend bounce/complaint webhook, cohort CPU/D1 measurement), then owner H78.

## Cohort measurement (80 readers, local D1)

Measured with the Worker Vitest workerd runtime, a deterministic 450-work week and a capturing sender.

| Measure | Result |
| --- | ---: |
| Synthetic readers / matching readers | 80 / 77 (3 skipped) |
| Work-bearing ticks (plus empty completion probe) | 27 (+1) |
| D1 statements per invocation, max / mean | 39 / 36.64 |
| D1 batch calls per invocation, max / mean | 3 / 2.75 |
| Readers sent | 77, exactly once; replay sent 0 |
| Largest HTML / text digest | 8,183 / 2,419 bytes |
| Coarse summed wall time | 8,162 ms |

Every measured invocation stayed below 50 D1 statements. Real CPU per tick must be read from Cloudflare Workers metrics during the pilot, because workerd tests cannot measure CPU.

## ALERTS-LAUNCH: launch gates and pilot mode (2026-12-01)

Built by Codex Sol (Worker) and Codex Luna (cohort harness, feed watchdog); Sol pre-deploy review, then one Sol fix round.

- Reader cap: `ALERTS_READER_CAP` (80) counts active readers plus unexpired pending sign-ups; the spot is reserved in the same statement as the pending insert. At the cap, or with `ALERTS_SIGNUPS_PAUSED = "true"`, new sign-ups get 503 `signups_paused` and `/updates` says sign-ups are full; settings, recovery and unsubscribe stay open. `GET /alerts/status` gives `{open, paused}` and no counts.
- Mail budget: 20 confirmation/recovery mails a day (`ALERTS_MAIL_DAILY_CEILING`) of which the last 10 are kept for recovery (`ALERTS_INTAKE_RESERVE`), plus 80 digests a day and 2,400 a month: 100 a day in total, Resend's free limit.
- Pilot: `ALERTS_OPEN = "pilot"` enrols, confirms and sends only to addresses whose HMAC (secret `ALERTS_PILOT_KEY`) is in secret `ALERTS_PILOT_ALLOWLIST` (`worker/scripts/alerts_pilot_hash.mjs`, address on stdin). Everyone else gets the normal "check your inbox" answer with no row, no mail and no quota use. Mail goes out through `waitUntil`, so the answer never waits for Resend.
- Turnstile: sign-up must carry action `alerts_subscribe`, recovery `alerts_recover`, and hostname `plastiverse.live` (`ALERTS_TURNSTILE_HOSTNAMES`).
- Tokens: confirm and settings previews POST the token in the body; the old GET previews answer 410.
- Resend webhook `POST /alerts/webhook/resend`: Svix signature (secret `RESEND_WEBHOOK_SECRET`, 5-minute window, at most 5 signatures, 64 KiB body cap before verification). A hard bounce or complaint for a current reader withdraws the reader, keeps a 90-day keyed suppression, and adds to a daily count (`alert_webhook_counts`, migration 0003, purged after 90 days).
- Cloud watchdog: `watchdog.yml` job `alerts-feed` reruns `alerts_weekly.yml` when the last success is older than 7 days and 6 hours (or the last run failed more than 20 hours ago), and opens or comments on the issue "Research updates: weekly feed needs attention". No step needs a local machine.
- Tests: Worker 373 passed (cohort included); focused pytest 157 passed.
- Deferred to ALERTS-HARDEN (before `ALERTS_OPEN = "true"`): uniform answers in every address state, webhook `email_id`/`svix-id` correlation, a conditional check right before each send, an HttpOnly settings session, one shared mail budget, and a watchdog that also catches a skipped upload.
