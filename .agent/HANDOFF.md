# Handoff — 2026-12-13 — The first country release from the cloud is live

## Done this session

- Two-country live drill passed (run 49015494661); all 218 live pointers were equal to those before it.
- First full country release passed (run 49044374218): 149 R2 regions, 8 Pages regions, 7 aggregates, 48,561 objects plus backups, 0 regression
  findings. 17 live pages at 1440 and 390 px: 200, no console errors, no overflow. Private pointer `RELEASED` is set.
- After it: World and continent totals in the menus, the California `region.json` and a CI run after each release commit were missing; fixed.
- The daily ingest committed only the raw store pointer (REPO-GROWTH closed).
- README, `CITATION.cff` and `.zenodo.json` describe the global site.
- Sweep of older publication dates (CORPUS-SWEEP) runs inside `author_metrics_daily.yml` on every day except Tuesday and Wednesday.

## Next task

1. First sweep passed (run 49079158986, started by hand): 2,500 credits, 841 new and 22,022 changed works, back to 2026-01-11; its batch is 83 MB, so a
   full cycle adds about 0.5 GB to private storage. Five or six more runs finish the cycle. The 04:40 UTC schedule did not fire on 2026-12-13; check it on 2026-12-14.
2. Wednesday 2026-12-16, 15:30 UTC: first scheduled release. Without H95 item 1 it will probably stop on `storage_limit` (8.2 GB used, about 1.5 GB
   needed, limit 9.5 GB); deleting the trial needs the owner's word. `max_puts` is 60,000 until H95 is answered. If it stops on `max_puts`, dispatch by hand with
   `apply=true`, `max_puts=110000`; the monthly ledger must stay under 800,000.
3. After two healthy scheduled releases retire laptop publication and close GLOBAL-CLOUD-REFRESH and EXPLORE-DEEPDIVE.
4. When the first sweep cycle is complete, compare yearly counts with OpenAlex, then raise H92 (public launch) again and prepare the Zenodo release.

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

HUMAN_TASKS "Do now": H95 (new), H89, H87, H39, H28, H42; H58 optional. H92 waits for item 4. Sixteen empty ambassador pull requests can be closed on the owner's word.
