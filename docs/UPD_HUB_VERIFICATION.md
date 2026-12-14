# UPD-PICKERS, UPD-HUB and ABOUT-FLOW-GLOBAL verification (2026-12-08)

Owner requests (2026-12-08):

- Following an author or institution and journal screening on `/updates` must not require finding OpenAlex IDs. Explain two-year mean citedness against the JIF, with reference journals.
- Show the PRISMA-style flow on the site-wide About page.
- Fold the ntfy and XML feed methods into the one `/updates` page with the same granular filters, and drop California's own Get updates section.

## What changed

- **Name pickers** (`components/updates_lookup.js`, `updates.js`, `updates_model.js`):
  - Authors, institutions and journals are found by name through anonymous OpenAlex autocomplete, called from the visitor's browser.
  - Journal results show the two-year mean citedness from the source record.
  - Names are kept on the page only (`state.labels`). The email payload keys are unchanged. The manage page resolves stored IDs to names with one batch lookup per kind.
  - Pasting an ID or an openalex.org link still works.
  - The privacy notice now explains name search.
- **Citedness explainer**: the measure is defined, the JIF differences are given (open index, every item in the denominator, continuous updates), and a reference table is shown (`CITEDNESS_REFERENCE`).
- **Global flow**:
  - Built by `scripts/build_global_flow.py [--check]` into `site/data/global/flow.json` (`global-flow-v1`).
  - It needs the local global store: 136,086 records retrieved, 12 duplicates merged, 136,074 unique works (equal to World `works_total`), 108,740 also on country pages.
  - Rendered on `/about` by `mountGlobalFlow` in `components/about_flow.js`. California keeps its own flow.
- **One updates page**:
  - California About keeps `#get-updates` only as a pointer to `/updates?place=california`. The header, footer and landing links point to `/updates`.
  - `/updates` adds "Other ways to get these updates" (`components/updates_channels.js`). It offers a filtered Atom feed address and an ntfy phone topic, built from the same rule as the email (`buildRules`).
  - Until the Worker answers, the page says these open soon. The earlier California-only `feed.xml` and `plastiverse-california` topic remain listed for existing subscribers.
- **Worker** (`worker/src/alerts_channels.ts`, D1 migration `0006`; not deployed):
  - `GET /alerts/atom`: public, canonical parameters, 301 to the canonical form, at most 5 D1 statements, a 500-candidate cap that fails closed, 1 h edge cache, no abstracts, stable work entry IDs.
  - `POST /alerts/ntfy/register`: Turnstile action `alerts_ntfy`, HMAC rule hash (secret `ALERTS_NTFY_KEY`), random topic, 500 active topics enforced atomically, 365-day expiry with renewal.
  - Weekly publisher (cron `41 * * * MON,TUE`; until 2026-12-14 it was `41 * * * 1`, which Cloudflare reads as Sunday): at most 40 topics and 45 subrequests per run, an atomic daily cap of 100, failed and rate-limited sends stay retryable, and expired rows are purged nightly.
  - Gated by `[vars] ALERTS_CHANNELS_OPEN` (committed `"false"`).

## Checks

- OpenAlex probe (Haiku, 2026-12-08, anonymous):
  - Autocomplete and singletons cost 0 credits and allow any origin (CORS `*`), at about 0.5 s.
  - Citedness: Nature 21.48, Water Research 14.20, Environmental Science & Technology 12.88, Microplastics and Nanoplastics 10.53, Science of the Total Environment 9.91, Microplastics (MDPI) 6.46.
  - Definition from help.openalex.org: "a journal impact factor-style measure ... every work counts except peer reviews".
- Codex Sol:
  - Contract first.
  - Pre-deploy review: verdict "fix first", 4 major and 2 minor findings, all fixed by Luna in one correction round.
  - Recheck: 1 new major (an expired rule could not renew at a full cap). Fixed by the lead, with a regression test that fails without the fix.
- Worker vitest: 431 passed (28 files); `tsc --noEmit` clean.
- Runtime checks:
  - updates model: 32 checks;
  - channels;
  - about flow.
- Focused pytest: 89 passed.
- Full gate in a clean worktree:
  - 4,644 passed. Two failures were investigated:
    - The region-name ratchet flagged "California" in the new builder; the wording was fixed.
    - The AT-10 "outside git" test failed only because pytest's temp folder sat inside the worktree; it passes with the default temp folder.
  - Links and A1-A4 scaffolds OK; ruff check and format clean; `git diff --check` clean.
  - Framework build with postbuild OK; `check_public_text.py` OK (2,827 files); `check_at5.py --dist dist` OK.
  - `build_global_flow.py --check` passes.

## Not done here

- Worker deploy, D1 migration 0006 and secret `ALERTS_NTFY_KEY` are an owner step (HUMAN_TASKS H81). After it, set `ALERTS_CHANNELS_OPEN = "true"` in `wrangler.toml`, then live-check the feed (canonical redirect, cache, attribution) and one phone topic.
- `flow.json` is rebuilt by hand from local data. Adding it to the cloud refresh is a follow-up.

## Live verification (2026-12-08, Haiku Playwright smoke at 1440 and 390 px)

- First pass, deploy 5a74947b0: 20 of 57 checks failed.
  - Name search was always empty: native `fetch` was called as a method and threw "Illegal invocation". The mocked tests could not see this.
  - Picked names were dropped from the model's copy of the state.
  - The `/about` flow script sat inside an HTML block (no blank line before the fence), so it never ran.
  - Global pages still linked Get updates to `#updates`.
  - Axe flagged color-contrast on the California pointer button, because shell links are coral, which put coral text on the ink primary button.
  - All of these were fixed in 002a757fa and the following commit. The unbound fetch has a regression test that fails without the fix.
- Second pass:
  - Author search: "Chelsea M. Rochman" in about 1 s, and the chip shows the name. The institution chip shows "University of Toronto".
  - The journal chip shows "Microplastics · 6.5". The reference table has 6 rows.
  - The channels section shows "open soon" and the California details.
  - `/about` flow: 136,086 / 136,086 / 136,074 / 108,740.
  - `/updates?place=california` preselects "California". Every Get updates link points to `/updates`.
  - Axe: 0 serious/critical on `/updates` and `/about`. The `#about-stats` definition-list finding on `/california/about` is in the a11y baseline (the CI audit passed).
- Since the second pass, a pasted ID's chip also shows the name once OpenAlex answers. Before, it showed the ID.

## After H81 (owner deploy, 2026-12-08)

- Live Worker:
  - `?author=A5031423229` returns Atom 200, with attribution, stable `alerts/work/W…` IDs and `Cache-Control: public, max-age=3600`.
  - Air + China returns 200 with 10 entries.
  - A non-canonical URL returns a 301 to the canonical form; `bogus=1` returns 400.
  - `/alerts/ntfy/register` with a fake token returns 403 `bot_check_failed`, so the route, secret and table are live.
- Bug: topics + Worldwide returned 503 `channel_capacity`, because weekly works (457-540) were prefiltered by place only.
  - Fix f96237b16: a topic prefilter for channels only (the email SQL is unchanged and verified), a cap of 1,000 a week, feeds default to the latest week (`weeks=2..4` explicit) for the free CPU budget, and Atom `updated` follows the newest entry. Worker vitest 435 passed.
  - Sol's claim that the prefilter was uncorrelated was tested in SQLite and is a false positive: only the topic-matching work is admitted.
  - Needs owner redeploy H82.
- Owner report: Send did nothing.
  - The Worker side was verified healthy (preflight and POST CORS, 403 on a bad token, status open).
  - The refusal messages were written below the privacy notice, off screen, and Send was refused while Turnstile still showed "Verifying".
  - Fix d423be8b9 (deployed): the message sits under the button and scrolls into view, Send waits up to 15 s for the check, and the button shows "Sending…".
  - Live headed Chromium: "Finishing the security check…" 76 px under the button with the button disabled, then the timeout message at 15 s (automation never passes Turnstile).

## After H82 (owner redeploy, 2026-12-08)

- Air + Worldwide: 200 with 33 entries in 0.37 s. All topics + Worldwide: 200 with 100 entries in 1.4 s.
- `/updates` shows the Feed reader and Phone alerts cards, and the feed URL follows the choices.
- The owner's "no confirmation email" was explained from D1, without reading addresses:
  - The one subscriber is active and confirmed (signed up about 4.5 h earlier).
  - A repeat sign-up of an active address sends nothing (uniform reply).
  - The address window shows 3 attempts against `ADDRESS_PER_DAY = 2`.
  - No suppressions; the mail budget did not move.
- Still open: one owner phone-topic test (Turnstile blocks automation).

## Welcome push and already-subscribed email (2026-12-08, owner request)

- `/alerts/subscribe` for an active, unsuppressed address now issues a 1-hour manage token (shared `issueManageToken`, same SQL as `/alerts/recover`) and sends "You're already subscribed" on the recovery mail budget. The HTTP reply stays `{ok:true,status:"check_inbox"}` for every address; `alerts_harden` now expects the active address (and, outside pilot mode, the non-allowlisted active address) to receive mail, including at the reader cap.
- `/alerts/ntfy/register` sends a push to the topic after registration: per-rule 60 s window in `alert_rate_windows`, atomic daily reservation `alert_quota` kind `ntfy_welcome_day` (cap `ALERTS_NTFY_DAILY`), 5 s timeout, release once on failure. Response adds `welcome` (`sent`, `throttled`, `quota`, `failed`); registration never fails on a failed push. Purge now also drops `ntfy_day` and `ntfy_welcome_day` rows.
- /updates: after a topic is shown, and while the choices match it, the button reads "Send a test message". The steps say to subscribe first and then send a test, because ntfy's docs do not promise that a new subscriber sees messages cached before it subscribed. An older Worker without `welcome` shows "Your phone topic is ready."
- Checks: Worker vitest 438 passed; `tsc --noEmit` clean; `tests/framework_updates_channels_runtime.mjs` passed; focused pytest 129 passed; doc links OK. Codex Sol pre-deploy review: no blockers; two minor findings (ambiguous quota release retry, "was sent" wording) fixed by the lead.
- Not yet live: the Worker part needs owner redeploy H83.

## After H83 (owner redeploy, 2026-12-08)

- Owner: phone topic and test message work on the redeployed Worker.
- Owner's repeat sign-up sent no mail. D1 (counts only, 23:36 UTC): today's address window count 5 against `ADDRESS_PER_DAY = 2`; no new token and no new mail quota. The limit dropped it, as designed. Retry after the 00:00 UTC reset is pending.
- Owner retries (23:36-23:49 UTC) showed two causes of "no email". Both were by design, and neither was a fault:
  - the 2-a-day address limit and the 5-an-hour connection limit (the agent cleared today's windows at the owner's request);
  - the owner's gmail address was not on the pilot list. Pilot mode drops non-members silently. One try also came in with the owner's other (already active) test address, probably from browser autofill, so its "already subscribed" mail went to that inbox.
- At the owner's request the agent rotated `ALERTS_PILOT_KEY` and set `ALERTS_PILOT_ALLOWLIST` to the active test address plus the owner's gmail (`wrangler secret bulk` from stdin; nothing printed or stored).
- Result in D1 (counts only):
  - gmail confirm token mailed 23:48:57 and used, so the subscriber is active;
  - the repeat sign-up issued a manage token that was mailed and used at 23:49.
- The already-subscribed path works end to end, and H83 is closed.
