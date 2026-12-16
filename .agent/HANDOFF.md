# Handoff — 2026-12-16 — Global gold done; California gold in progress

## Done this session

- H39 / BQ-G4: 350 global gold works labelled (AI drafts, Gemini second reader, owner check); BQ-G5 second reader
  report (kappa 0.757); owner rulings written up as `docs/LABELING_GUIDE_RULINGS_2026-12.md`.
- California gold (ADR-CA-GOLD-AI-DRAFT-2026-12-16): `merge_claude_labels.py --block ca` and
  `review_claude_labels_app.py -- --block ca`; round 1 drafted (112 dev/test works in `annotations_CL.csv`,
  Gemini agreed on 105, 44 flagged for the owner, H100).
- Fixed: legacy-header CA sheet rows were read shifted by `gold_label_review._parse` (the 38 owner rows read as
  unlabelled in the review app) and widened by appending blanks; now read by their own header and moved.

## Next task

1. After H100 ("CA round 1 done"): redraft every owner difference into `annotations_redraft_CL.csv`, run
   `py -3.14 scripts/merge_claude_labels.py --block ca`, commit the sheet. Then the train works in rounds of
   about 90: `scratch/ca/build_batch.py N 0 90`, `scratch/ca/gemini.py N`, draft `scratch/ca/labelsN_*.py`,
   `scratch/ca/write.py N` (scratch is ignored; the scripts are recreated from this note if lost).
2. When all 500 pool works are labelled: `scripts/build_quality_predictions.py`, `scripts/build_quality_json.py`,
   check the gate releases the estimates, record the numbers.
3. After the next daily ingest: the log line `author metrics ... N due` must show few authors, and the commit should change far fewer than 1,500 author files.
   Everyone is due again on about 2026-12-20 or 21.
4. Tuesday 2026-12-15: the author job must print a paper fetch and no sweep. On other days except Wednesday it must sweep. Then close SCHEDULE-DRIFT (H97 deployed 2026-12-15).
5. Wednesday 2026-12-16, 15:30 UTC (may start on Thursday): first scheduled release. Afterwards check on `/world/evidence`: the "Topic x matrix" view is back with
   numbers above zero, and the page opens with about 1 MB. December has used about 624,000 of 800,000 storage writes, so the releases of 12-23 and 12-30 may stop on `ledger_limit`.
6. After two healthy scheduled releases retire laptop publication and close GLOBAL-CLOUD-REFRESH and EXPLORE-DEEPDIVE. Merge the action updates of Dependabot (#10, #11, #29) after the first one.
7. When the sweep cycle is complete (five or six more runs), compare yearly counts with OpenAlex, close CORPUS-SWEEP, raise H92 again and prepare the Zenodo release.
8. 2027-01-11: read the Git growth again (`docs/DATA_STORAGE.md`).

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

HUMAN_TASKS "Do now": H89, H87, H39, H28, H42; H58 optional. Sixteen empty ambassador pull requests can be closed on the owner's word.
