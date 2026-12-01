# Handoff — 2026-12-01 — Every country live (208 regions); research updates built, closed; evidence page fixes live

## Done this session (pushed unless noted; hosted CI green unless noted)

- H77 done: `alerts_weekly.yml` rerun 46650629125 uploaded week 2026-11-23 (5 chunks, 457 works, 255 sources); EU D1 `alert_weeks` row `ready`, feed `complete`.
- ALERTS-GLOBAL slice 4 (a2a338935): `/updates`, `/updates/{confirm,manage,unsubscribe}` (Haiku; Sonnet privacy review), Worker purge job in the 03:17 cron (Sonnet), constants in `components/api_config.js`; data notice says the project is unfunded community service (owner). Entry points behind `UPDATES_OPEN = false` (`components/updates_entry.js`, in 1f9c06076). Evidence: `docs/ALERTS_GLOBAL_S1_VERIFICATION.md` "Slice 4". Worker NOT redeployed yet (purge goes live with the next Worker deploy).
- EXPLORE-REGION-LINKS (e85073260). EV-CALLOUT-FIX (91a650872): the In development notice was one word per line. EV-FILTER-FIX (40adaa28d) and 554811355: journal rows no longer overlap; Journal, Work type, Sector show top 3 + Show more; header Regions menus filled from regions.json (`components/regions_pop.js`, no more "2 regions").
- 765620ed6: heatmap cells coloured by relative magnitude (fill rules outrank `components.css`) and fit 1280/1440 without side-scroll; works table no longer capped at 640px, Sort by select works, newest first; open-licence author photos for 359 authors (`site/data/global/author_photos.json`).
- GP-SCALE-2 stage 4 (1f9c06076, 53a3d466b): the last 76 countries incl. US/India/UK/Germany/Japan; 208 regions; batch 205 min; Git budget 278.7 MB / 1 GB; R2 publish 66,749 PUTs (see State).

## State of the repo

- Gate on b3415705d: 4,393 passed, Worker 332, build OK; everything through 8b234192a pushed, CI and Pages deploy green.
- Stage 4 live 2026-12-01 14:45: R2 `--remote` dry run 0 PUTs; live smoke United States, India, Germany, Western Sahara (overview, evidence, authors at 1440/390, 24 loads) clean; header Regions menu reads 208 regions. Evidence fixes verified live on Mexico and California (heatmap fills, no side-scroll at 1440, table fills panel, newest first, Sort by works, top-3 filters).
- Worker `8880ea68` deployed 2026-12-01 from main (H70): 208 regions (live `/auth/start` bad-region check lists 208), alerts purge in the 03:17 cron, alerts still closed (`alerts_not_open`), secrets intact. Ambassadors open for all 208 regions (b3415705d).
- R2 publisher gained `--workers N` (86a278e8c) and a Windows-safe counter write (8b234192a); stage 4 needed three resumes (two "could not read or update publish data" stops, fixed by the retry). Use `--workers 8`.
- `framework/dist-*` build folders and `scratch/` previews are ignored.

## Next tasks (suggested order)

1. ALERTS-LAUNCH (Codex Sol): 80-reader cap and pause, pilot allowlist mode, Turnstile hostname/action check, Resend bounce/complaint webhook, cohort CPU/D1 measurement; deploy in pilot mode; hand owner H78.
2. AUTHOR-PHOTOS-2 (Codex Luna + Haiku for the network rerun): name sanity check, rerun, commit.
3. EM-SCOPE-3 parameterised routes and continent/world scopes; EM-SCOPE-1 detail on demand; GX-6 finish.

## Gotchas

- Push races the daily ingest bot: fetch and merge `origin/main` before pushing.
- Publish R2 data before pushing pages that read it (`publish_region_r2.py --all --remote`, then `--apply`).
- With every country a region, tests that assumed "US/DE has no region" changed (groups admission, alerts fixture, Explore runtime).
- `index.md` (landing) must not contain `${` (Framework interpolation test).
- `build_author_photos.py` takes ~40 min cold; `--offline` fails when the author universe changed.

## Needs owner input

- H78 (research updates launch steps; step 1 can be done now). Existing: H39, H28, H42; optional H58; H64 deferred.
- Owner confirmed 2026-12-01: privacy notice controller wording "created and run by Scott Coffin" plus the unfunded community service sentence.
