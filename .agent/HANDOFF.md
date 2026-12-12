# Handoff — 2026-12-12 — Ubuntu laptop ready; ingest and CI fixes wait for a GitHub sign-in

## In progress

Two OpenAlex fetches fill the ignored cache `data/interim/region_author_metrics.json` (logs `scratch/backfill_series2.log`,
`scratch/career_batch8_fetch.log`). They resume from the cache if interrupted. Local commits are NOT pushed: this machine has no
GitHub sign-in (H91). `git status` should show only the owner's `AGENTS.md`/`CLAUDE.md` edits (never stage them).

## Done this session

- Ubuntu 24.04 set up without sudo (details: MEMORY "How to run", first bullet). Clean-worktree gate: 4,898 passed, 20 skipped
  (3.14); 4,851 passed, 47 skipped (CI parity, 3.11 without node_modules). Worker: 457 passed, tsc ok. Framework build: 2,391 pages.
- INGEST-COMMIT: the daily ingest failed on 12-08, 12-10 and 12-11 at its commit step (exit 128: `region_registry.js` unstaged).
  Reproduced and fixed against a local bare remote. The high-water mark lives in the lost commit, so the next good run re-reads
  the missed window.
- CI-RED: CI had failed since 627d3c145 (a runtime test needed jsdom, which CI does not install). Fixed.
- LINUX-PORT: ux19, the sigma bench and `smoke_framework_pages.py` fall back to Playwright Chromium (`scripts/browser_launch.py`).
- 377 tracked files had CRLF from the folder copy; now LF. Stale `C:/codexws` worktree records pruned.

## Next task

1. After H91: `git pull --rebase`, push, confirm CI is green, then `gh workflow run ingest_works.yml` and confirm that its
   "Commit generated outputs" step passes.
2. GLOBAL-CLOUD-REFRESH: `gh workflow run global_refresh_shadow.yml -f mode=full -f baseline=true -f apply=true` (about 135k PUTs;
   local December counter 309,168 of the 800k ceiling), then the replay (must plan 0), then the slice 3 matrix in
   `docs/GLOBAL_CLOUD_REFRESH_S3_VERIFICATION.md`. Then EXPLORE-DEEPDIVE slice 5.
3. Regions: when both fetches are complete, rebuild with `build_region_batch.py --jobs 3` (all regions for the yearly series;
   france, japan and brazil for batch 8), revert timestamp-only JSON (`scratch/ts_only.py`), publish with
   `publish_region_r2.py --all --remote` then `--apply`, replay 0, live check.
4. REGION-CAREER next: united-kingdom, spain, south-korea, germany, indonesia, italy, india, united-states, china.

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

HUMAN_TASKS "Do now": **H91 (GitHub sign-in, blocks pushes and cloud runs)**, H89 (Search Console validation), H87 (113 national
awards to review), H39, H28, H42; H58 optional. `wrangler login` is needed only before the next Worker deploy.
