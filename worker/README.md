# Ambassador Worker (AMB-1 slices 1, 2a and 2b, local only)

Cloudflare Worker with D1 for ambassador sign-in: ORCID-first sign-up (slice 2a) and the email-first magic link
(slice 1, kept for compatibility). Spec: `docs/AMBASSADORS_SPEC.md` (sections 2, 3, 12, 13, "Backend slice 1 (local)"
and "Backend slice 2a (ORCID-first sign-up, local only)"). This folder is its own npm package; nothing here is deployed.

## Local development (no network, no real email)

Prerequisites: Node.js 20+ and npm. Run from `worker/`.

```bash
npm ci                                   # exact versions from package-lock.json
npx wrangler d1 migrations apply DB --local
npm test                                 # vitest in workerd with a local D1 (fakes Turnstile, ORCID, OpenAlex; blocks other fetches)
npx tsc --noEmit                         # typecheck
npx wrangler dev                         # optional: local server
```

For `wrangler dev`, create `worker/.dev.vars` (gitignored) with fake values only, for example:

```
MAIL_MODE=outbox
TURNSTILE_SECRET=1x0000000000000000000000000000000AA
SESSION_SIGNING_KEY=local-dev-only-signing-key-change-me
EMAIL_HASH_KEY=local-dev-only-email-key-change-me
ORCID_CLIENT_ID=APP-LOCAL-ONLY
ORCID_CLIENT_SECRET=local-dev-only-orcid-secret
```

`MAIL_MODE=outbox` writes sign-in links to the local D1 table `outbox` instead of sending them. Turnstile's published
test secret always passes; it is for local use only. Local `wrangler dev` cannot complete a real ORCID login with fake
client values; the tests cover the flow with a fake ORCID.

## Configuration

- `wrangler.toml` holds names, the D1 binding (the production database id, created 2026-11-25) and non-secret vars.
  `PUBLIC_API_URL` is the API host `https://api.plastiverse.live` (QUESTIONS AMB-API-HOST).
- Secrets (never in the repo): `RESEND_API_KEY`, `TURNSTILE_SECRET`, `SESSION_SIGNING_KEY`, `EMAIL_HASH_KEY`,
  `ORCID_CLIENT_ID`, `ORCID_CLIENT_SECRET`. Email lookups use `EMAIL_HASH_KEY` only (separate from the session key).
- The ORCID redirect URI to register with ORCID: `https://api.plastiverse.live/orcid/callback`.
- The allowlists are bundled from `site/data/<region>/ambassador_institutions.json` at build time.
- `OWNER_ORCID` (wrangler.toml `[vars]`) is a placeholder; the account with that ORCID iD is the owner. The owner sets the
  real iD before deploy (owner action).
- Secret `EXPORT_TOKEN` (owner-approved `wrangler secret put` only): the bearer token for `/export/approved`. Unset, the export refuses every request.
- `PUBLIC_SITE_URL` (wrangler.toml `[vars]`, `https://plastiverse.live`): the only host the reminder pass reads case files from.
- Migrations: `0001_init.sql` (slice 1), `0002_orcid_signup.sql` (slice 2a), `0003_submissions.sql` (slice 2b),
  `0004_notifications.sql` (slice 2c), `0005_proposal_allowlist.sql`, `0006_unlisted_institutions.sql`,
  `0007_group_leases.sql` (CG-6a; applied remotely 2026-11-26), `0008_group_qa.sql` (CG-7b; local only until H59). Read the migration note in 0002 before any
  remote apply: slice-1 local rows were keyed with `SESSION_SIGNING_KEY` and must be reset, not re-hashed.

## Routes

- `POST /auth/start`, `GET /auth/verify`, `GET /me`, `POST /auth/signout`: slice 1 (see the spec).
- `GET /orcid/start`, `GET /orcid/callback`: ORCID OAuth (`/authenticate`), state and nonce hashed, single use.
- `GET /signup/profile` (signup cookie): OpenAlex author and ORCID employments, returns the institution checklist.
- `POST /signup/claims` (signup cookie): claims from the checklist, regions tied to claimed eligible institutions, proposals.
  Unlisted institution (migration 0006): an institution proposal `{kind:"institution", region, payload:{name, url?, domain}}`
  whose domain is valid and trusted for that region (`trusted_email_suffixes`, `untrusted_domain` otherwise). With no
  eligible institution and exactly one such proposal the status is `pending_email_proposal`; regions must then be empty.
- `POST /signup/email` (signup cookie): one institutional email (Turnstile, rate limits), single-use link. On the unlisted
  path the address must equal the proposed domain or sit under it (`domain_not_proposed` otherwise).
- `POST /signup/profile` (session cookie): display name, credit (default on), terms `v1`.
- `POST /cases/answer` (session, active member of the region): `{region, case_id, answer: agree|disagree|unsure,
  correct_value?}` (`correct_value` required for `disagree` only). One answer per ambassador and case; a re-answer replaces it.
  Returns the case's consensus (null until two active ambassadors agree).
- `GET /cases/answers?region=`: the caller's own answers, each with its consensus. Other people's single answers are never returned.
- `POST /submissions` (session, member): `{region, stream: confirm|knowledge, kind, payload}`, status `pending`.
  Payload keys are allowed per kind (`src/submissions.ts`, `KINDS`); https URLs only; no HTML; length limits.
- `GET /submissions/mine` (session): the caller's submissions with status and decision note.
- `GET /groups/batch?region=` (session, active member): returns `leases` (group id, name, country, URL) and remaining count; claims up to 25 untagged groups only when the caller has no active holds in that region. Holds expire after two hours. `GET /groups/batch?region=&group_id=` silently refreshes that caller's still-active, untagged hold and returns `{ok:true}` even when it cannot refresh. A group tag is authorized by the caller's own hold in that region (even if expired), a prior tag in that region, or a roster match to the region's country. Every accepted group tag permanently removes the group from all pools; the first tag is canonical and a later tag by another ambassador is retained as a blind `second_tag_for` row.
  CG-7b: one random position in each block of 10 usable primary tags per region (`ambassador_tagged`, not
  `not_an_organisation`) is sampled for a blind second tag. The batch first holds up to 5 open samples for a different
  active member of the region (two-hour hold, refreshed like a lease; the 25-group cap counts them), then fills with
  untagged groups. The first usable second tag of a usable primary is recorded in `group_tag_pairs` with basis
  `sample` or `overlap`. Selection runs in the tag's insert batch, so retries and concurrent tags stay consistent.
- `GET /groups/reviews?region=` (owner or lead): approved primary tags selected for a reviewer check (each
  ambassador's first 25 usable primaries, then one random position in each block of 5) and not yet reviewed; never
  the reviewer's own. `POST /groups/reviews` `{submission_id, facets}` checks all five Tier-1 facets at once: each is
  `{outcome: "agree"}` or `{outcome: "edit", value, reason_code}` (`review_reason` in config/groups_taxonomy.yml).
  The first complete review wins (`already_reviewed`, 409); original and reviewed values are kept. Audited.
- `GET /moderation/queue?region=` (owner or lead): pending submissions and proposals. Owner and leads see every region.
- `POST /moderation/decide` (owner or lead): `{type: submission|proposal, id, decision: approve|reject, note?}`. A
  moderator cannot decide their own item. Audited. Approving an institution proposal also needs `region`, `domain`
  (lowercase registrable host, no free-mail) and `institution_type` (education|government|nonprofit|facility), else
  `allowlist_fields_required` (400). Migration 0005. For an email-confirmed (unlisted) proposal, approval activates the
  proposer (`add:<domain>`, region active, welcome mail queued); rejection returns them to `pending` and keeps the note.
- `POST /moderation/leads` (owner or lead): `{ambassador_id, region}` promotes an active member of that region to lead.
- `POST /moderation/suspend` (owner only): `{ambassador_id}` sets `suspended` and deletes their sessions.
- `GET /export/approved?since=<ms>` (bearer `EXPORT_TOKEN`, read-only): approved submissions and consensus case answers.
  `group_pairs` (approved primary, Tier-1 `value_a`/`value_b`) and `group_reviews` (per facet: outcome, reason code,
  original and reviewed values) feed `curation/group_double_tags.csv` and `curation/group_reviews.csv`.
  AMB-ROSTER-QC: a group_tag may carry `same_as` (up to three `{group_id, answer: same|different|unsure}` answers about
  likely duplicates). The export adds `rater` (keyed hash of the ambassador and the unordered pair, so one person counts
  once per pair and tokens cannot be linked across pairs) and `by_moderator` to each answer; no ambassador id leaves.
  No emails, email hashes, ambassador ids or ORCID iDs. `institutions` lists approved institution proposals decided
  at or after `since` (region, name, url, domain, institution_type, decided_at).
- Slice 2c (local): `GET /me/notifications` and `POST /me/notifications` (session) `{reminders?, product_news?}`
  (reminders on and product news off by default); `GET /unsubscribe?t=` (confirmation page, changes nothing) and
  `POST /unsubscribe?t=` (RFC 8058 one-click, turns reminders off); `POST /invitations` (session; returns `url` and a
  `mailto:` href with no recipient; 50 per 30 days); `GET /invite?t=` (records nothing, redirects to
  `SITE_ORIGIN/ambassadors/?invited=1`). `POST /auth/start` accepts an optional `invite` token, counted once when that
  sign-up joins. Welcome mail once per ambassador (on `/auth/verify`). Mail templates: `src/templates.ts`.
- Scheduled (cron `17 3 * * *`), after the cleanup: the fortnightly reminder pass (`src/reminders.ts`). A reminder goes to an
  active opted-in ambassador with open stream A tasks in the home region, 14 days after the last reminder (or the welcome,
  or the sign-up). It pauses after three unanswered reminders until sign-in or an answer. Batch: 200 candidates per run.
  Logs counts only.
- Scheduled (cron `17 3 * * *`): deletes expired ORCID states, sign-up sessions and magic links, and pending sign-ups
  older than 7 days with no email proof. Logs counts only.

Outbound calls (ORCID token, ORCID employments, OpenAlex) go through `src/outbound.ts`; `handle()` takes the fetch as
an argument, and the production default is the global `fetch`.

## Research updates launch

The dedicated `ALERTS_DB` binding uses `migrations_alerts/`. The lead owns the pilot cutover.

1. Verify zero reader enrollments and zero frozen retry payloads. Drain old alert and ambassador sends and keep
   the old sender quiescent through the usage snapshot and Worker switch.
2. From `worker/`, apply `0004_alerts_harden.sql` with `npx.cmd wrangler d1 migrations apply ALERTS_DB --remote`.
   It clears legacy frozen payloads and carries recorded alerts attempts into the shared counters.
3. Verify this Resend account's quota resets against the Worker's UTC day and calendar month. Take the account
   usage snapshot after draining old sends and reconcile usage from every sender on the account. Replace
   `DAY_USAGE` and `MONTH_USAGE` in the SQL below with the provider's current counts and run it against remote
   `ALERTS_DB`. The day key is the UTC Unix day index and the month key is `year * 12 + zero-based UTC month`.
4. Run `npx.cmd wrangler deploy` with `ALERTS_OPEN = "pilot"` and the values below. Publish the updated
   Pages bundle with `UPDATES_OPEN = false`. Use a fresh browser profile for the pilot smoke test and verify
   the new bundle is served before issuing links to readers. An older cached bundle can submit the single-use
   exchange without accepting its cookie. Smoke-test confirmation, settings save and withdrawal, and check
   the received digest's browser links and RFC 8058 header.

```sql
INSERT INTO alert_quota (kind, period, used, updated_at) VALUES
  ('provider_day', unixepoch() / 86400, DAY_USAGE, unixepoch() * 1000),
  ('provider_month', CAST(strftime('%Y', 'now') AS INTEGER) * 12
    + CAST(strftime('%m', 'now') AS INTEGER) - 1, MONTH_USAGE, unixepoch() * 1000)
ON CONFLICT (kind, period) DO UPDATE SET
  used = MAX(used, excluded.used), updated_at = excluded.updated_at;
```

Pilot deployment values follow.

| Worker var | Pilot value |
| --- | --- |
| `ALERTS_OPEN` | `pilot` restricts enrolment, confirmation and digest delivery to allowlisted addresses. Set `true` when ready for public enrolment. |
| `ALERTS_SIGNUPS_PAUSED` | `false`. Set `true` to stop new sign-ups while leaving reader access and sends available. |
| `ALERTS_READER_CAP` | `80`, the default. Active readers and pending sign-ups younger than 48 hours each hold a spot. |
| `ALERTS_INTAKE_RESERVE` | `10`, the default. Signup confirmation attempts stop this far below the daily transactional mail ceiling. |
| `ALERTS_MAIL_DAILY_CEILING` | `20`, the default for confirmation and recovery mail combined. Recovery can use the full class allowance subject to the shared reserve. |
| `ALERTS_TURNSTILE_HOSTNAMES` | `plastiverse.live`, the default. Comma-separate any additional exact hostnames. |
| `ALERTS_SEND_DAILY_CEILING`, `ALERTS_SEND_MONTHLY_CEILING` | `80` and `2400` by default for digest attempts. |
| `MAIL_TRANSACTIONAL_DAILY_RESERVE`, `MAIL_TRANSACTIONAL_MONTHLY_RESERVE` | `20` and `600`. Digests, ambassador welcome mail and reminders yield this capacity to sign-in, confirmation and recovery. |
| `MAIL_SIGNIN_DAILY_RESERVE`, `MAIL_SIGNIN_MONTHLY_RESERVE` | `5` and `150` of the shared allowance are available only to `/auth/start`. |

Set Worker secrets `ALERTS_PILOT_KEY` (an independent random key), `ALERTS_PILOT_ALLOWLIST` (comma-separated
lowercase hex hashes) and `RESEND_WEBHOOK_SECRET` (the Resend endpoint signing secret, including `whsec_`).
To generate each pilot hash, set `ALERTS_PILOT_KEY` in the local process environment and run
`node scripts/alerts_pilot_hash.mjs` with one address supplied on stdin. The script prints only the hash on success.
Verify the existing Worker secrets `ALERTS_HASH_KEY` (keep its current key for address lookups),
`ALERTS_UPLOAD_SECRET` (must match the weekly workflow), `TURNSTILE_SECRET` (for the widget used on the site),
and `RESEND_API_KEY`. Keep `MAIL_MODE = "resend"` for actual delivery. Enable Resend's
`email.bounced` and `email.complained` events for `https://api.plastiverse.live/alerts/webhook/resend`.

| Public request | Response |
| --- | --- |
| `GET /alerts/status` | 200 `{ok:true, open, paused}`. `open` is true in public and pilot mode with D1 bound. `paused` reflects the manual signup pause when open. Capacity stays private. |
| Public sign-up during a manual pause | 503 `{ok:false,error:"signups_paused"}`. Confirmation, settings, recovery and unsubscribe still work. |
| Valid sign-up, including pilot, at capacity or with either mail quota exhausted | 200 `{ok:true,status:"check_inbox"}`. Pilot enrolment requires both pilot secrets and an allowlisted address. |
| Valid recovery, including with either mail quota exhausted | 200 `{ok:true,status:"check_inbox_if_subscribed"}`. Existing readers can recover during a signup pause or in pilot mode. |
| Closed reader routes | 503 `{ok:false,error:"alerts_not_open"}`. The status check is public; feed and webhook routes use their own authentication. |
| Signup or recovery with failed Turnstile validation | 403 `{ok:false,error:"bot_check_failed"}`. Required actions are `alerts_subscribe` and `alerts_recover`, respectively. |
| `POST /alerts/confirm/preview` | Read-only preview with `{token}` in the JSON body. |
| `POST /alerts/settings/preview` | Exchanges the email token in `{token}` once for a 30-minute `__Host-` HttpOnly cookie with `Path=/`, and returns choices and a CSRF token. |
| `POST /alerts/settings` | Saves choices or handles `{action:"unsubscribe"}`. Only settings routes process that cookie. Both settings routes require Origin `https://plastiverse.live`. Saves and withdrawal require the cookie and `X-Alerts-CSRF`. |
| `POST /alerts/webhook/resend` with D1 bound | 413 for bodies above 64 KiB. 400 for missing or invalid `Content-Length`, header values above 1 KiB, more than five signature entries, or invalid signed JSON. 401 for failed Svix authentication. 200 `{ok:true}` for other signed deliveries, including replays, ignored events and unknown provider message IDs. |

Valid intake records a coarse client rate window before responding, with per-address work in `waitUntil`.
The transactional authorization checks the live enrollment, expected state, token expiry and suppression and charges
the daily and monthly counters before the provider call. Browser-facing confirm, manage and unsubscribe links place
their token in a fragment. Existing site links with query tokens still work. The RFC 8058 endpoint uses a query token
because the mail client must send it to the Worker. Keep full token-bearing URLs out of platform access logs.

Permanent bounces and complaints withdraw the enrollment that owns the Resend `email_id` and leave a keyed
suppression for 90 days. The first unmatched event increments the unknown tally for its Svix ID. The Worker
holds the keyed message ID and event metadata for 72 hours so an early event can reconcile when the mapping
commits. The nightly purge removes expired pending events and sessions, seven-day replay claims, and message
mappings 30 days from sending. A separate nightly scan cursor carries due reminders beyond the three-candidate
limit to later ticks. Delivery retries use AES-GCM with an HKDF-derived key from `ALERTS_HASH_KEY`. Keep that key
stable while retries and provider-ID mappings are live.

## Deploy (owner-approved only)

Do not run these without the owner's explicit approval for each step:

1. Create the D1 database and put its real id in `wrangler.toml` (owner-approved only).
2. `npx wrangler d1 migrations apply DB --remote` (owner-approved only).
3. `npx wrangler secret put RESEND_API_KEY`, `TURNSTILE_SECRET`, `SESSION_SIGNING_KEY`, `EMAIL_HASH_KEY`,
   `ORCID_CLIENT_ID`, `ORCID_CLIENT_SECRET`, `EXPORT_TOKEN` (owner-approved only). Set `OWNER_ORCID` in `wrangler.toml` first.
4. Route the Worker under `api.plastiverse.live` (owner-approved only) and register the ORCID redirect URI above.
5. `npx wrangler deploy` (owner-approved only).

## Tests from the repo root

`py -3.14 -m pytest -q tests/test_ambassador_worker.py` runs `npm test` here when `worker/node_modules` exists; it
skips otherwise.
