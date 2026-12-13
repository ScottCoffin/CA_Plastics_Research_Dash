# ALERTS-GLOBAL slices 1-2 verification (2026-11-30)

Design: [ALERTS_GLOBAL_DESIGN.md](ALERTS_GLOBAL_DESIGN.md) sections 4, 5, 6 and 9.1-9.2 (owner approval H69,
ADR-ALERTS-GLOBAL-DESIGN-2026-11-30).

## Slice 1: weekly feed

- Code: `src/atlas/alerts/feed.py`, `scripts/fetch_alert_week.py`, workflow `.github/workflows/alerts_weekly.yml`
  (Sunday 17:17 and 21:17 UTC, then Monday 01:17, 05:17, 09:17 and 13:17 UTC; each run targets the previous
  Monday..Sunday week at its actual UTC start; skipped when `OPENALEX_API_KEY` is absent; uploads `alerts_week.json` as an Actions artifact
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

## ALERTS-HARDEN (2026-12-01)

The pre-deploy fix round makes `/alerts/status.paused` a manual flag. Signup checks capacity privately
and holds pending slots atomically. At capacity the Worker acknowledges the request without creating
a token or sending mail. One coarse client rate-window write runs on the response path. Enrollment
lookups and writes, per-address rate windows and mail authorization run through `waitUntil`.

| Valid request and state | Signup | Recovery |
| --- | --- | --- |
| New, pending, active, withdrawn, suppressed, outside the pilot allowlist, rate-limited, full cap, or exhausted mail quota | 200 `{ok:true,status:"check_inbox"}` | 200 `{ok:true,status:"check_inbox_if_subscribed"}` |
| Manual signup pause in public mode | 503 `{ok:false,error:"signups_paused"}` | 200 `{ok:true,status:"check_inbox_if_subscribed"}` |
| Manual signup pause in pilot mode | 200 `{ok:true,status:"check_inbox"}` | 200 `{ok:true,status:"check_inbox_if_subscribed"}` |
| Reader routes closed or alerts D1 absent | 503 `{ok:false,error:"alerts_not_open"}` | 503 `{ok:false,error:"alerts_not_open"}` |

Validation and Turnstile responses follow the existing contract. The pilot allowlist gates new
enrollment, confirmation and digest delivery. Active readers can recover during pilot or a pause.
Immediately before Resend, the transactional batch claims a live, unspent token for the original
enrollment in the expected state, checks suppression, and reserves mail budget. The digest batch
checks the live enrollment and preference revision. A provider call already in flight can finish.

A signed hard bounce or complaint is deduplicated by Svix ID. Unmatched events keep a keyed hash of
the provider ID, reason and timestamps for 72 hours. They carry no address and cannot withdraw
anyone until an alerts provider-ID mapping exists. Writing a mapping also reconciles a waiting event
in the same D1 transaction. Mail mappings keep 30 days from send time, replay claims seven days, and
suppressions 90 days. The next purge clears expired rows.

Browser-facing confirm, manage and unsubscribe links carry `#token=`. The site removes it before
issuing requests and still accepts existing query links. RFC 8058 sends its token as a query parameter
on the API route. Worker application logs use classes and aggregate counts. The manage page exchanges
its one-use token for a hashed session and a CSRF token after the reader clicks Open settings. The
cookie uses the `__Host-` prefix and `Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=1800`.
Only settings routes process it. Writes require Origin `https://plastiverse.live` and `X-Alerts-CSRF`.

Frozen retries use AES-256-GCM with a random nonce and authenticated enrollment, week and revision.
HKDF-SHA-256 derives the key from `ALERTS_HASH_KEY` with info `plastiverse:alerts:digest-retry:aes-gcm:v1`.
Migration `0004_alerts_harden.sql` adds send claims, the session and webhook tables, and a reminder
scan cursor. It clears legacy retry payloads and seeds the shared counters from recorded alerts attempts.

The shared guard reserves UTC daily and calendar-month capacity at final authorization. The limits
are 100/day and 3,000/month for all mail. Background mail yields 20/day and 600/month, including the
last 5/day and 150/month dedicated to ambassador sign-in. Digests keep their 80/day and 2,400/month
limits. Alerts transactional mail keeps its 20/day class cap and 10/day recovery reserve, subject
to shared budget availability. The mixed-load test exercises real `/auth/start` delivery after 80 digest
reservations and 10 attempts each at signup and recovery, plus exhaustion of the monthly non-sign-in limit.
The nightly reminder tick caps the scan at three candidates and 48 D1 statements including cleanup,
purge and the mail budget. A durable cursor carries the rest to later ticks.

The lead owns rollout, including cached-bundle compatibility, live quota reset verification,
the provider-usage snapshot and a pilot browser smoke test. See the Worker README for that sequence.

The fix round passed 411 Worker tests across 27 files, 19 focused framework pytest tests, all 28
framework runtime checks, TypeScript and `git diff --check`. The 80-reader cohort sent 77 digests
exactly once, with 42 D1 statements at peak. An in-memory upgrade from migrations 0001 through 0003
preserved usage and webhook counts, cleared a seeded plaintext retry, reconciled a seeded early
event and passed the foreign-key check.

## Pilot digest recovery (2026-12-07)

The Monday feed had no scheduled run when checked at 16:10 UTC. D1 had one active pilot reader,
the previous ready feed for November 23, and zero deliveries. Prior retries rebuilt that same week
and returned HTTP 409 because it was already ready. The watchdog's elapsed-time cooldown had no
publication-week boundary.

The lead dispatched the weekly feed on main. Run 47863432525 uploaded the November 30–December 6
publication week with 540 works. D1 recorded exactly one `sent` delivery with provider acceptance
at 16:15:09 UTC. The owner confirmed inbox receipt and supplied feedback for the revisions below.
[Weekly feed recovery run](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47863432525)

The watchdog now checks `week_start` in successful upload receipts and runs on Mondays at 13:47
UTC in addition to its daily check. Prior-week attempts do not hold the current week's cooldown.
An already-ready current week prevents a duplicate dispatch. Tests reproduce the failed Sunday
retry, missed Monday schedule, failed primary Monday run, and already-ready week.

The candidate passed 4,536 Python tests. The same Worker and Framework sources passed 411
Worker tests and the clean Framework build in the prerequisite checkpoint. Replaying the
actual successful hosted upload receipt selected the current week and issued no duplicate
dispatch.

The hosted watchdog completed its healthy replay on the production branch, and the latest
weekly feed run stayed at 47863432525. [Hosted watchdog run](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47927568481)

## Pilot digest revisions (2026-12-07)

The owner checked the email and confirmed that Edit digest opened settings and Stop these updates
opened the right page. The production database recorded the unsubscribe. The stop pages now show
and focus a visible confirmation after the API succeeds.

The full-width digest reports exact counts for selected topic combinations and places. Broad rules
also show the top six observed topic and affiliation-country pairs. It displays up to 40 papers
with linked titles, available venue and author names, tags, and short abstract previews. Each entry
shows up to five authors and uses “et al.” where more names are available. Migration 0005 adds an
optional author-name field to the feed path. Chunks staged before the migration keep their checksum
and can publish with empty author names.

The clean candidate passed 4,537 Python tests, 415 Worker tests and the Framework build.
Chromium verified the unsubscribe confirmation and the full-width synthetic digests at 1440 and
390 px. The normal fixture showed 40 of 87 papers. The long-metadata fixture showed 14 of 540 to
stay under the 20 KiB text limit. Both stayed under the 80 KiB HTML limit. The renderer’s median
local Node time was 1.53 ms on the normal fixture and 3.76 ms on the stress fixture. Cloudflare CPU
measurement remains an owner-triggered step after the pilot email is accepted.

The release applied migration 0005 to production D1 before deploying Worker
`88009fa6-5dff-444e-be31-9d512f08888f`. All 997 existing work rows had valid author arrays after
the migration. The live API reported open and unpaused in pilot mode, and its region registry
matched all 209 entries in the deployed Worker. The owner remains unsubscribed. The release
did not send another pilot email.
[Hosted CI](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47927805262)

Live Chromium at 1440 and 390 px verified the deployed stop page with an intercepted API response
and a synthetic token. Each viewport sent one request after the click and showed a focused
confirmation. [Hosted Pages](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47927805189)

The owner approved the synthetic layout and requested the quoted abstract excerpt start directly.
Worker `2b4095ab-16f2-4331-b026-ee5f4aa72575` removes the prefix in HTML and plain text. Gemini
drafted the scoped source and test edits and Luna independently checked the fixture procedure.
The normal and stress fixtures still show 40 of 87 and 14 of 540 papers and fit both byte limits.
Chromium checks passed at 1440 and 390 px. Typechecking passed. The first full Worker run passed
412 of 415 checks, with three group integration timeouts under concurrent load. All three passed
on serial replay, and the 30 digest tests passed on a dedicated run.

## Real Worker CPU and opening (2026-12-08)

The owner read the Cloudflare dashboard (Workers & Pages > `plastiverse-ambassadors` > Metrics, last 7 days, which covers the pilot send ticks of Monday 2026-12-07 and the H83 checks):

- CPU time P50 is 2.36 ms and P99 is 10.33 ms. There were no "Exceeded CPU" errors.
- These figures cover all invocations, not only send ticks. Each send tick handles at most `BATCH_SIZE = 3` digests, so cost per tick does not grow with the number of readers.
- The P99 sits at the free plan's nominal 10 ms. Cloudflare allows short overruns, and none failed. Re-read the metrics after the first open Monday (2026-12-14); if "Exceeded CPU" appears, cut `BATCH_SIZE` to 2.

The owner then said "open updates":

- Commit dca3d57ff sets Worker `ALERTS_OPEN = "true"` and site `UPDATES_OPEN = true`; the reader cap stays 80.
- The lead deployed Worker version `f338e42f-f00b-44f6-b1d5-80f4e38b232b`, and live `/alerts/status` returns `{"ok":true,"open":true,"paused":false}`.
- The site deploy, CI and the accessibility audit all succeeded, and the live `updates_entry` module serves `UPDATES_OPEN = true`.
- Live Playwright smoke by Haiku at 1440 and 390 px, read-only with nothing submitted:
  - Get updates links are visible and return 200 on `/`, `/norway/`, `/california/` and `/groups`.
  - `/updates` shows the email field, the pickers and the Send button, with no closed or paused text.
  - `/updates?place=california` preselects California.
  - No page overflows horizontally and no request failed.
  - The only console entries are the security-check widget's hidden `%c` probes (Cloudflare Turnstile), not site code.
