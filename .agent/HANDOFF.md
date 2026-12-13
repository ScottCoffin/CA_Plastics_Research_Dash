# Handoff — 2026-12-13 — External engineering plan worked through

## Done this session

- H95 carried out: trial copy deleted (136,059 objects, live pointers unchanged), backups 14 days, `max_puts` 110,000.
- The external plan was checked against code, history and live site (`docs/ENGINEERING_PLAN_REVIEW.md`). All adopted RV tasks are done except RV-2.1 (H96).
- Full gate on 592bdf29c: 3 failures, each fixed afterwards; CI on 2ecd12936 passed in full. Deploy and its live check passed. The accessibility workflow with
  Lighthouse limits and five browser journeys passed on the Dependabot branches opened from this code; the journeys also pass on the live site.
- Repaired live: the heatmap of World and every continent showed zeros, and its time view crashed on World.

## Next task

1. 2026-12-14: check the 04:40 UTC author and sweep run, the daily ingest, the Monday alert feed and phone messages, then close SCHEDULE-DRIFT and issue #16.
2. Wednesday 2026-12-16, 15:30 UTC (may start on Thursday): first scheduled release. Afterwards check on `/world/evidence`: the "Topic x matrix" view is back with
   numbers above zero, and the page opens with about 1 MB. December has used about 624,000 of 800,000 storage writes, so the releases of 12-23 and 12-30 may stop on `ledger_limit`.
3. After two healthy scheduled releases retire laptop publication and close GLOBAL-CLOUD-REFRESH and EXPLORE-DEEPDIVE. Merge the action updates of Dependabot (#10, #11, #29) after the first one.
4. When the sweep cycle is complete (five or six more runs), compare yearly counts with OpenAlex, close CORPUS-SWEEP, raise H92 again and prepare the Zenodo release.
5. After H96: step 1 and 2 of `docs/DATA_STORAGE.md`.

Open detail: `/california/monitoring` (0.17) and `/california/policy` (0.16) still shift on a wide, slow screen.

## Rules that are easy to break

- Do not publish regions from the laptop, and do not run REGION-CAREER batches there. Local exports are older than the live site. Before any laptop region
  build: `global_store_r2.py restore --dest . --revision CURRENT`. After a pull: `raw_store.py restore`.
- Never promote the shadow trial; it was built from stale author caches.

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

HUMAN_TASKS "Do now": H96 (new), H89, H87, H39, H28, H42; H58 optional. Sixteen empty ambassador pull requests can be closed on the owner's word.
`docs/Engineering_Improvement_Plan.md` is an empty file; the Word version in Downloads was used.
