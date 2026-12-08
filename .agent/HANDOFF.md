# Handoff — 2026-12-08 — EM-SCOPE-3 released; GLOBAL-CLOUD-REFRESH California phase

## In progress

- GLOBAL-CLOUD-REFRESH slice 2 follow-up. The California phase fix is committed: delta and replay dry runs now run `build_region_pages.py --slug california` after `countries` (Codex Luna, worktree `C:\codexws\atlas30`). Nothing hosted has run since. Next: dispatch `global_refresh_dryrun.yml` with `mode=delta` to heal the first live revision, re-measure (target <=120 min), then an identical replay (0 region PUTs), then cold recovery.

## Done

- EM-SCOPE-3 is complete. Slice 6 is live: World plus 6 continents at `/<scope>/` and Evidence, Authors, Institutions and Network (Topics hidden). Details:
  - R2 publish: 28,318 PUTs (about 594 MB), replay 0, CORS ok.
  - Repo variable `ATLAS_AGGREGATE_ROUTES=1`.
  - Deploy 48070426428, then 84/84 live probes clean and live Evidence smokes for Africa and World.
  - Evidence: `docs/EM_SCOPE_3_SLICE6_VERIFICATION.md` (Release section).
- CI fix: `build_region_routes.py` keeps the committed registry's aggregate state when `ATLAS_AGGREGATE_ROUTES` is unset. CI, the weekly ingest and region batches never set the variable. Before the fix, CI failed `--check` on a29582568 and 2d397690d.
- The hosted delta dry run (run 48025260851) is recorded in `docs/GLOBAL_CLOUD_REFRESH_S2_VERIFICATION.md`:
  - Total 4 h 20 m, regions phase 4 h 2 m, RSS 1.6 GB.
  - The first delta behaves like a full rebuild.
  - California drift from countries.json. Fixed by the new phase above.

## State of the repo

- Live: country routes, World and continent routes, and REGION-CAREER batches 1-2 (162 of 208 regions have complete career caches).
- OpenAlex: on 2026-12-08 about 6,900 credits were spent (career batches plus the 500-credit delta). Check the free `/rate-limit` before more career batches.
- Worktrees `C:\codexws\atlas18`, `atlas24` to `atlas29` are dirty and resets are permission-denied, so use a fresh `git worktree add --detach C:/codexws/atlasNN HEAD` per dispatch. `atlas28` has `framework/node_modules`. `atlas30` holds the merged Luna diff and can be removed.
- Local owner edits to `AGENTS.md` and `CLAUDE.md` stay outside commits.

## Next task

1. GLOBAL-CLOUD-REFRESH: the hosted delta, replay and cold-recovery cases above. Then slice 3 (shadow publish).
2. EM-SCOPE-AGG-FIELDS (new, M): journal filter, Topics and author/institution counts for World and continents.
   - Missing because the global partition has no `journal`/`domain_tags`. Region exports compute them per work from raw pages plus `atlas.nlp.labels` (`src/atlas/build/region_export.py` around lines 377-610).
   - Get a short contract from Codex Sol first: a side table keyed by work id, built once in the global build, then read by `src/atlas/build/scope_aggregate_views.py`.
3. REGION-CAREER batch 3: czechia, vietnam, south-africa, singapore, denmark, hong-kong (about 400 credits each) within the daily budget.

## Gotchas

- `agy` is not on PATH in Git Bash. Use `/c/Users/scoff/AppData/Local/agy/bin/agy.exe`.
- Run any registry build or check with `ATLAS_AGGREGATE_ROUTES` unset, or set it to `1`. `0` drops the live aggregate rows.
- Browser-smoke a reader change on a real flag-on build (`?regiondata=` override) before sealing.

## Needs owner input

- H78 step 3c, then H39, H28, H42 and optional H58. "Test send OK" triggers the Worker CPU measurement. "Open updates" triggers the flags, deploy and Buttondown draft.
