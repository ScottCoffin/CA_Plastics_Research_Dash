# Handoff — 2026-12-03 — OWNER-FIXES-2 sealed

## Done

- `6139a2190` tightens regional author membership to an in-region authorship, publishes scope overviews for continent Explore, adds Countries networks to regional pages, and makes the institution lead-authors table use the available width. Regional profiles load abstracts from `work_text/abstracts.json`. `network.py` retries a non-finite ForceAtlas2 layout with a deterministic nudge.
- `d630aa9e3` rebuilds all 207 non-California exports and search indexes. Generated routes, profiles, scope overviews, and both payload budgets pass. A5039798807 is absent in Canada and present in the United States.
- `14601ec89` checks the current compact author list on R2 profile pages before fetching details. R2 retains old objects under its existing retirement policy. In the local browser regression, the stale profile object was available but was never fetched. Pages-tier profile behavior is preserved.
- R2 published 83,470 PUTs across 195 regions. Dry-run receipt is `scratch/of2_r2_remote.log` and apply receipt is `scratch/of2_r2_apply.log`. The monthly ledger finished at 182,313 attempts against the 800,000 ceiling.
- Local Chromium passed at 1440 and 390 px on Norway, California, and all five Europe Explore views. Live Chromium passed at both widths for the Canada institution and abstracts, the excluded Canada and retained United States profiles, the five North America Explore views, the California institution and network, and the Australia and China Countries views. The live China R2 payload matched the rebuilt local payload byte for byte. Logs are `scratch/verify_of2_local.log`, `scratch/of2_r2_profile_local.log`, `scratch/of2_canada_live.log`, and `scratch/verify_of2_live_final.log`.

## State of the repo

- Full clean-worktree gates pass on the code, data, and profile commits. The last gate ran 4,534 Python tests and 411 Worker tests successfully and built Framework. Local receipts are `scratch/gate_of2.log`, `scratch/gate_of2_data.log`, and `scratch/gate_of2_profile.log`.
- Hosted CI and Pages deployment passed on all three commits. [Code CI](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47030980278) · [Code Pages](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47030980113) · [Data CI](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47040301787) · [Data Pages](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47040301262) · [Profile CI](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47043583222) · [Profile Pages](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47043583102)
- `UPDATES_OPEN` is false and `ALERTS_OPEN` is `"pilot"`. The batch ended with this checkpoint.

## Next task

1. REGION-CAREER. Fetch career start years for the remaining regions in budgeted batches with `fetch_region_author_metrics.py --career`, then rebuild and publish affected regions. Norway already has career years.
2. EM-SCOPE-3 slice 3. Refactor country routes for parity with the live design approved in H80, per `docs/EM_SCOPE_3_PHASE3_PLAN.md`.
3. GLOBAL-CLOUD-REFRESH slice 2. Build and verify shadow delta per `docs/GLOBAL_CLOUD_REFRESH_S2_PLAN.md`. The dry runner now has a `scope_overviews` phase.

## Gotchas

- The full 207-region rebuild takes roughly three hours across four local shards. Use the successful `done <slug>` lines to resume, and keep generated timestamps with the batch.
- After a restart, check for a stale `.git/index.lock` and remove it only after confirming no active Git process owns it.
- The restricted Windows sandbox can report bundle directories as missing. When that happens, inspect actual Git status or assemble the preview under the Windows user with access to those directories.

## Needs owner input

- H78 step 3c digest after Monday, 7 December at 14:00 UTC, followed by H39, H28, H42, and optional H58.
- On “test send OK”, record Worker CPU per send tick in `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`. On “open updates”, set the approved flags, deploy, verify live, and prepare the Buttondown note.

## Large files

- Inspect `site/data/<slug>/index.json` with a targeted JSON query. Summarize logs under `scratch/` with `Get-Content -Tail`. Keep credentials and raw store data out of output.
