# Handoff — 2026-12-12 — Cloud inputs are fixed; the weekly live release is being built

## In progress

- Codex Sol `atlas155` (worktree `~/codexws/atlas155`, brief `scratch/brief_atlas155b.md`): `scripts/global_release.py`,
  `global_release_weekly.yml` and the watchdog job. Review the 13 points of the brief before integration.
- Codex Sol `atlas156` (brief `scratch/brief_atlas156.md`): stop tracking the exports of R2-tier regions in Git.
- Hosted delta dry run 48997441041 on the current revision with the fresh author caches; the new `region_regression` phase must pass.

## Done this session

- The private store requires all three author caches above a size floor, and every cloud build compares its regions with the live site.
- Author caches have their own snapshots (`caches/LATEST`), full builds restore CURRENT, and a delta build compares with RELEASED.
- `scripts/region_release.py` backs up and restores live regions, aggregates and `_shared`.
- `author_metrics_daily.yml` (04:40 UTC) fetches missing author rows and career years in the cloud.
- Worker deployed (`e4064463`), private seed `seed/2026-12-12`, shadow live drill passed.

## Next task

1. Integrate atlas155 and atlas156, gate, push. `git rm --cached` the paths in `scratch/r2_untrack.txt` of atlas156.
2. Seed the shared monthly PUT ledger: `global_release.py seed --month 2026-12 --writes <count in data/interim/r2_writes.json>`.
3. Two-country live drill from Actions (`global_release_weekly.yml`, `only: uruguay jordan`, `apply: true`). It backs up, publishes, restores
   and publishes again. The agent may undo this drill without asking; a larger rollback needs the owner.
4. First full country release, then set the repository variable `ENABLE_GLOBAL_RELEASE=true`. Retire laptop publication after two healthy weeks.
5. Check the first real run of `author_metrics_daily.yml` on 2026-12-13. Do NOT run REGION-CAREER batches on the laptop any more.
6. After that: H92 again, `CITATION.cff`, README and the Zenodo release.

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

HUMAN_TASKS "Do now": H89, H87, H39, H28, H42; H58 optional. H92, H93 and H94 were answered on 2026-12-12.
