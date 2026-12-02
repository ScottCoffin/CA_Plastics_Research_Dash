# Handoff — 2026-12-02 — ALERTS-HARDEN live (pilot); cloud refresh approved, slice 1 code done

## Done this session (pushed; hosted CI confirmed in the final report)

- ALERTS-HARDEN done. (a)-(e) 0085dd5b5: Codex Sol build, Sol pre-deploy review HOLD (capacity oracle, address-dependent D1 work, unchecked transactional sends, lost early webhooks, sign-in starvation), one Sol fix round, Sol re-review DEPLOY. (f) b4e0ce46f: Codex Luna watchdog requires a ready week (`alerts-feed-status` artifact); lead fixed an immediate-issue case. Migration 0004 applied to ALERTS_DB (0 readers, 0 frozen retries before). Worker c41fbc9b live in pilot.
- Live smoke after deploy: `/alerts/status` {open, paused:false}; webhook unsigned 401; settings wrong Origin 403, no session 401, preflight allows `X-Alerts-CSRF` with credentials (first probe hit the old version for ~1 min); subscribe without consent 400; old GET preview 405 (intended); ambassador `/auth/start` bad region still returns the region list.
- Owner H78 3a/3b done (pilot allowlist + RESEND_WEBHOOK_SECRET; the owner's shell needed `env -u CLOUDFLARE_API_TOKEN -u CLOUDFLARE_ACCOUNT_ID`, now a memory).
- GLOBAL-CLOUD-REFRESH: design 77f08f939 (Codex Sol); owner accepted all defaults (ADR-GLOBAL-CLOUD-REFRESH-2026-12-02; owner answers in section 6 committed). Slice 1 code d07063f35 (Codex Luna x3): private store inventory/pack/upload/restore, dispatch-only dry-run workflow, OpenAlex delta probe run live (31 credits: ID lists 1 credit/100 IDs, singletons free, 30-day window 1,843 hits). Seed packed locally in ignored `scratch/global_seed/` (511 MB, 8 archives).

## State of the repo

- Gate on 0085dd5b5: 4,442 passed, Worker 411, build OK, links/scaffolds A1-A4/ruff/public text OK.
- `.agent/TODO.md` working copy carries an owner-editor reformat (escapes/blank lines, same words); agent edits were staged onto the HEAD blob. Leave the reformat unstaged unless the owner says to keep it.
- `UPDATES_OPEN` stays false; `ALERTS_OPEN = "pilot"`.

## Next tasks (suggested order)

1. When the owner says "H79 done": `py -3.14 scripts/global_store_r2.py upload --from scratch/global_seed --apply` (re-run `pack` first if the raw store changed), `restore` into a temp dir + `verify`, then `gh workflow run global_refresh_dryrun.yml`; record minutes, peak RSS/disk, planned PUTs and rebuilt-vs-committed parity in `docs/GLOBAL_CLOUD_REFRESH_S1_VERIFICATION.md`.
2. When the owner says "test send OK" (digest Mon 7 Dec after 14:00 UTC): read Worker CPU per tick from Cloudflare metrics into `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`; on "open updates" set `ALERTS_OPEN = "true"` and `UPDATES_OPEN = true`, deploy, live check, then draft the Buttondown note (H78 step 5).
3. EM-SCOPE-1 data diet next phase (views/ for every R2 region, Evidence detail on demand, CI budget step); then GLOBAL-CLOUD-REFRESH slice 2 after the dry run; EM-SCOPE-3; GX-6.

## Gotchas

- Push races the daily ingest bot: fetch and merge `origin/main` before pushing.
- After `wrangler deploy`, wait ~1 minute before judging live smoke results.
- Codex worktrees atlas5/6/8/9 hold this session's work (all carried back); reset before reuse.

## Needs owner input

- H78 step 3c (sign up at /updates before Mon 7 Dec 13:00 UTC; check the confirm mail, settings, then the Monday digest), H79 (private R2 bucket + token + secrets). Existing: H39, H28, H42; optional H58; H64 deferred.
