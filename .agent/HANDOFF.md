# Handoff — 2026-12-01 — Research updates in pilot mode; author photos name-checked

## Done this session (pushed; hosted CI to confirm)

- Owner H78 steps 1-2 done (Resend tracking off and plan checked; data notice wording approved). Owner rule saved: recurring processes must not need a local machine (memory `no-local-machine-for-recurring-jobs`).
- ALERTS-LAUNCH (bf8110ec5): Codex Sol built the reader cap (80, atomic reservation, pause, `GET /alerts/status`), pilot mode (`ALERTS_OPEN = "pilot"`, HMAC allowlist; outsiders get the normal answer with no row or mail), Turnstile hostname/action checks, and a Svix-verified Resend webhook (hard bounce/complaint -> withdraw + 90-day keyed suppression + daily counts, migration 0003). Sol pre-deploy review held the deploy; one Sol fix round: mail via `waitUntil`, pilot check at confirm and send, preview tokens in POST bodies (old GET 410), design mail ceilings (20 + 80/day, 2,400/month), webhook pre-auth size limits. Codex Luna: cohort harness (80 readers, 77 sent once, max 39 D1 statements/tick) and the `watchdog.yml` job `alerts-feed` (reruns a missed feed, opens an issue).
- AUTHOR-PHOTOS-2 (2b77fdac9): surname check (Codex Luna; lead reduced SPARQL to one label per person and excluded particles). Online rerun: 405 photos, 6 mismatches rejected.

## State of the repo

- Gate on bf8110ec5: 4,409 passed, Worker 373, build OK, links/scaffolds/ruff/public text OK. Pushed.
- Live: EU D1 migrations 0001-0003; 0 readers. Worker 4b5e507b (pilot; ambassadors unchanged, 208 regions). Live smoke: status `{open:true, paused:false}`, unsigned webhook 401, old GET preview 410.
- Missing secrets (owner H78 step 3a/3b): ALERTS_PILOT_KEY, ALERTS_PILOT_ALLOWLIST, RESEND_WEBHOOK_SECRET. Until set, pilot enrols nobody and the webhook answers 401.
- `UPDATES_OPEN` stays false (site entry points hidden).

## Next tasks (suggested order)

1. When the owner gives the test address: generate ALERTS_PILOT_KEY, hash with `worker/scripts/alerts_pilot_hash.mjs` (address on stdin), `wrangler secret put` both; after the test send, read real CPU per tick from Cloudflare Workers metrics into docs/ALERTS_GLOBAL_S1_VERIFICATION.md.
2. ALERTS-HARDEN (Codex Sol) before `ALERTS_OPEN = "true"`.
3. GLOBAL-CLOUD-REFRESH design (owner rule: no local machine for recurring work); EM-SCOPE-3; EM-SCOPE-1; GX-6.

## Gotchas

- Push races the daily ingest bot: fetch and merge `origin/main` before pushing.
- Codex worktrees need `npm ci` in `worker/` before a dispatch (sandbox is offline); atlas5/6/8/9 hold this session's work.
- `build_author_photos.py` takes ~40 min cold and the SPARQL cache key changed this session.

## Needs owner input

- H78 step 3 (address for the pilot allowlist, Resend webhook secret, then the test send). Existing: H39, H28, H42; optional H58; H64 deferred.
