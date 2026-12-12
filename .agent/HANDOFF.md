# Handoff — 2026-12-12 — Shadow baseline verified; cutover waits for H93

## In progress

A plan-only shadow run in namespace `trial-48915285006-legacy-7b2cecd54679` may be running (`gh run list --workflow
global_refresh_shadow.yml`). It shows how many objects a second build changes. Nothing else is running. `git status` should
show only the owner's `AGENTS.md`/`CLAUDE.md` edits (never stage them).

## Done this session

- Daily ingest repaired and green twice; countries past the 200-group cap are back in Explore.
- GLOBAL-CLOUD-REFRESH: baseline applied (134,525 objects, 2.00 GB), live pointers unchanged. Slice 4 contract and a
  regression guard are ready. The cloud store holds author caches from 2026-12-02, so its output must not go live yet.
- REGION-CAREER batch 8 and yearly citations for every region are live (R2 80,470 PUTs, replay 0). 199 of 208 complete.
- Cook Islands, Solomon Islands, Tonga and Tuvalu have pages (no works in the 2026-11-25 corpus yet).
- EXPLORE-DEEPDIVE slice 5: 75 of 75 live views clean. GX-6 and AUTHOR-PROFILE-ONE closed. Launch kit drafted.

## Next task

1. Read the plan-only run. If it plans few PUTs, dispatch the same inputs with `apply=true`; the in-run replay must be 0
   (S3 case 2). If it plans most objects again, find the field that changes on each build (likely `generated_at`) first.
2. After H93: upload a new private seed (`scripts/global_store_r2.py pack`, then `upload --apply`), then the slice 4 workers.
3. REGION-CAREER batch 9 after 00:00 UTC: united-kingdom (~1,860 credits), then spain (~2,120). Check the free budget
   first and leave about 4,000 credits for CI.
4. After H92: update `CITATION.cff` and README to the global site and prepare the Zenodo release.

## Gotchas

- The local preview is http, and `profileAuthorLine` (ev_table.js) only accepts https links, so works-row author
  links render as plain text locally but as links live. Check links on plastiverse.live.
- Local profile checks need `?gx3=/CA_Plastics_Research_Dash/gx3local/` plus a copy of the shards in
  `scratch/fe_site/gx3local/` (`authors/` and `fallback/`), because the R2 data host blocks the localhost origin.
- `git worktree add` fails if the name exists; check `ls -d ~/codexws/<name>` first. A chained `&&` then
  skips the brief write, and Codex runs on a stale brief (happened with atlas113).
- `build_global_author_shards.py --fallback` needs `author_records_thin.parquet` from
  `build_global_author_records.py --min-works 1 --output data/processed/global/author_records_thin.parquet`.
- Node runtime tests that import `framework/src/components/shared/*` need `sync_shared.mjs` first; pytest's
  conftest does it, standalone `node tests/...` in a fresh worktree does not.
- In the main tree (not a clean worktree) two tests fail because ignored local caches are older than the committed data:
  `test_ambassador_data::test_check_never_uses_the_network` and `test_bq24_denominators::test_check_mode_on_committed_file_exits_zero`.
  Gate in a clean worktree.
- CLAUDE.md still describes Windows paths; it holds the owner's uncommitted edits, so it was not changed.

## Needs owner input

HUMAN_TASKS "Do now": **H93 (approve automatic country refresh)**, **H92 (read the launch kit)**, H89, H87, H39, H28, H42; H58
optional. The next Worker deploy needs `wrangler login`; until then ambassadors cannot pick the four new countries.
