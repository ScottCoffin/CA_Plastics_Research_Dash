# Handoff — 2026-12-14 — Weekly citation counts, storage trial, late schedules

## Done this session

- H96 (yes, yes): the daily ingest refreshes California citation counts once a week, and daily only for new authors and authors with a new paper.
- Storage trial passed (`scripts/derived_archive.py`), but `scripts/git_growth_report.py` on a repacked copy shows about 48 MB growth a week, not 80, and
  only 3 to 7 MB from California. No files were moved (ADR-GIT-GROWTH-2026-12-14).
- Four schedule faults fixed: the author job read a late Monday as Tuesday and skipped the sweep; the Sunday deep sweep of the ingest depended on the real start
  time; the watchdog restarted a missed Tuesday run without its paper fetch; the Worker sent the weekly phone messages on Sunday (deploy waits for H97).
- Full gate on 6d9f6caca passed (5,069 on Python 3.14, 5,116 on 3.11). The later schedule commit ran only its related tests locally; CI covers the rest.
- Tried and not shipped: a width-matched fallback font against layout shift (no net gain, MEMORY).

## Next task

1. After the next daily ingest: the log line `author metrics ... N due` must show few authors, and the commit should change far fewer than 1,500 author files.
   Everyone is due again on about 2026-12-20 or 21.
2. Tuesday 2026-12-15: the author job must print a paper fetch and no sweep. On other days except Wednesday it must sweep. Then close SCHEDULE-DRIFT after H97.
3. Wednesday 2026-12-16, 15:30 UTC (may start on Thursday): first scheduled release. Afterwards check on `/world/evidence`: the "Topic x matrix" view is back with
   numbers above zero, and the page opens with about 1 MB. December has used about 624,000 of 800,000 storage writes, so the releases of 12-23 and 12-30 may stop on `ledger_limit`.
4. After two healthy scheduled releases retire laptop publication and close GLOBAL-CLOUD-REFRESH and EXPLORE-DEEPDIVE. Merge the action updates of Dependabot (#10, #11, #29) after the first one.
5. When the sweep cycle is complete (five or six more runs), compare yearly counts with OpenAlex, close CORPUS-SWEEP, raise H92 again and prepare the Zenodo release.
6. 2027-01-11: read the Git growth again (`docs/DATA_STORAGE.md`).

Workers: the owner asked on 2026-12-14 for Gemini instead of Codex. Recipe in `.claude/memory/agy-path-git-bash.md`; `scratch/gemini.sh` runs one brief in one worktree.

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

HUMAN_TASKS "Do now": H97 (new, deploy the Worker), H89, H87, H39, H28, H42; H58 optional. Sixteen empty ambassador pull requests can be closed on the owner's word.
