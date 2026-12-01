# Handoff — 2026-12-01 — Stage 3 live (132 regions), research updates slices 1-3 deployed closed

## Done this session (all pushed; hosted CI green unless noted)

- GP-SCALE-2 stage 3 live: 54 more countries (Ghana..Mozambique, incl. Indonesia, Italy, Malaysia, Mexico) in `ee434b72e`; 132 region pages. R2 publish 22,066 PUTs, no errors. `add_registry_countries.py --skip` holds the five largest (United States, India, Japan, Germany, United Kingdom) for stage 4. Checks: GP-1, region links (1,443 pages / 105,278 links), band smoke, axe 59 routes, all clean; live Chromium smoke of Indonesia/Mexico/Gibraltar (6 pages x 1440/390, 36 loads) clean against plastiverse.live + data.plastiverse.live.
- Worker `ece04102` deployed from `ee434b72e` (H70). Ambassadors open for all 132 regions (`7c3fc6c37`, `worker/deployed_regions.json`). Secrets intact after the deploy.
- ALERTS-GLOBAL (H69 approved) slices 1-3: weekly feed (`fetch_alert_week.py`, `alerts_weekly.yml` Mon 13:17 UTC), Worker subscriptions/privacy (`worker/src/alerts.ts`), upload API + matching + idempotent send cron (`alerts_feed.ts`, `alerts_send.ts`, `upload_alert_week.py`). EU D1 `plastiverse-alerts` bound with its own `worker/migrations_alerts/` (0001-0002 applied remote). Closed: every subscriber route answers 503 until `ALERTS_OPEN = "true"` (live-checked); feed routes need the bearer (401 live-checked). Evidence: `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`.
- Workflow dispatch 2026-12-01 (run 46600201945): fetch complete, 421 works, 53 credits; upload skipped because the GitHub secret `ALERTS_UPLOAD_SECRET` is empty (H77).

## State of the repo

- Main clean after this seal. Gate on `540cec32a`: 4,337 passed, Worker 322, build OK; CI green on `ee434b72e`.
- Worktrees `C:\codexws\atlas` and `atlas2` hold stale, already-integrated slice 1-2 copies (hard reset was refused by the permission classifier; reset them with `git -C C:/codexws/atlasN checkout -B codex-ws main` and clean by hand, or ignore). `atlas3`/`atlas4` were used for slice 3 and are integrated.
- Codex credits return Dec 1 2026 17:00: then Codex Luna/Sol again (memory `route-workers-by-runtime`).

## Next tasks (suggested order)

1. H77 then rerun `gh workflow run alerts_weekly.yml`; confirm the upload published (`wrangler d1 execute ALERTS_DB --remote --command "SELECT week_start,status FROM alert_weeks"`). Week 2026-11-23 will then be "ready"; sending stays off.
2. ALERTS-GLOBAL slice 4: site pages `/updates`, `/updates/confirm`, `/updates/manage`, `/updates/unsubscribe` from `.impeccable/sketches/alerts.html` (design section 9), entry points (main page, region pages, California subscribe links), Turnstile on subscribe; purge job for expired tokens/pending sign-ups/old deliveries; then an owner-only test send (DKIM, one-click unsubscribe headers, plain text) and a cohort D1/CPU measurement before `ALERTS_OPEN = "true"` (owner go/no-go).
3. EXPLORE-REGION-LINKS (size S): Explore's country tabs still show the old preview notice instead of linking to the live region pages.
4. GP-SCALE-2 stage 4: 76 countries incl. the held five (check sizes; US/India likely need R2 views and the data diet). Same recipe as stage 3.
5. EM-SCOPE-3 next: parameterised routes and continent/world scopes. EM-SCOPE-1 evidence detail on demand; GX-6 finish.

## Gotchas

- Push races the daily ingest bot: fetch and merge `origin/main` before pushing.
- `smoke_region_bands.py --live-r2` from a local origin fails on CORS (R2 allows only https://plastiverse.live); smoke the live site instead.
- `wrangler deploy` warns it overrides the remote config; dashboard-set secrets survive (checked with `wrangler secret list`).
- Alerts migrations: `wrangler d1 migrations apply ALERTS_DB --remote` (never `DB`).

## Needs owner input

- H77 (re-set the upload secret on both sides). Existing: H39, H28, H42, optional H58; H64 deferred.
