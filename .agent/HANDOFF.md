# Handoff — 2026-12-11 — author profiles complete, batch 7, shadow plan green; machine transfer

## In progress

Nothing is running. Every change is committed and pushed (HEAD 627d3c145 plus this seal); `git status` shows only the
owner's own `AGENTS.md`/`CLAUDE.md` edits (never stage them). The owner is moving this folder (with `.env` and
all ignored data) to a new laptop.

## Done this session (2026-12-10 to 12-11)

- FUNDING-PARITY [x]: Funding on every country page (US awards app, other countries acknowledged funders); no
  Funding view on World/continent aggregates until attribution is validated.
- PERF-1 [x]: /explore and /groups first load about 2x faster, CLS about 0; simplified world boundaries
  (`site/assets/world/world_simple.json`); /groups map fills live (68/46/21 few/some/many).
- A11Y-DESIGN-2 [x] slice 3 (audit in `docs/A11Y_DESIGN_2_AUDIT.md`; its proposed DESIGN.md clarifications are
  not applied yet, optional).
- EXPLORE-DEEPDIVE slices 2-4: World/continent menus live; R2 publishing resumes after interruption.
- AUTHOR-PROFILE-ONE (live, verified at 1440/390 px):
  - 43,259 static `/authors/<id>/` pages hydrate in place (photo, works table, topic filter, Follow, back link);
    `/author#author=<id>` HEAD-checks the static page and redirects only on 200, else renders in place.
  - 281,811 thin (1-2-work) profiles on R2 `gx3/fallback/` (no static page, noindex shell only).
  - GX-3 shards now carry `citations_by_year` (43,184 of 43,259); R2 `gx3/` republished (4,097 PUTs, replay 0).
  - Owner fixes 2026-12-11: Datasets and Co-authors collapse by default; co-author names linked; works table
    has counted topic filter buttons and clickable row tags; every in-profile author link uses the
    `/author#author=` shell (static pages exist only for GX-5 authors; LESSONS 2026-12-11).
- REGION-CAREER batch 7 (netherlands, portugal, canada, malaysia, australia): 5,345 credits, R2 5,568 PUTs,
  replay 0, live check ALL_OK. 196 of 208 regions complete. `--backfill-series` now works with `--career`.
- H90 done by the owner; shadow full plan run 48718043902 succeeded: 134,525 object PUTs + 204 manifest PUTs.

## Next task

1. GLOBAL-CLOUD-REFRESH: dispatch `gh workflow run global_refresh_shadow.yml -f mode=full -f baseline=true -f apply=true`
   (about 135k PUTs; local December counter 309,168 of the 800k ceiling), then the replay (must plan 0), then
   the slice 3 matrix in `docs/GLOBAL_CLOUD_REFRESH_S3_VERIFICATION.md`. Then EXPLORE-DEEPDIVE slice 5.
2. Region yearly citation series (author charts for region-only authors): after 00:00 UTC with budget left
   (`py -3.14 scratch/dec08_rate_limit.py scratch/<log>.jsonl`), run
   `fetch_region_author_metrics.py --backfill-series --max-credits 400` (about 1 credit per 100 authors), rebuild
   regions with `build_region_batch.py --jobs 3` (or `--regions-file`), revert timestamp-only JSON
   (`scratch/ts_only.py`, strip `\r`), publish with `publish_region_r2.py --all --remote` then `--apply`, replay 0.
3. REGION-CAREER batch 8: france, japan, brazil (~5,230 credits) on a fresh UTC day; then united-kingdom,
   spain, south-korea, germany, indonesia, italy, india, united-states, china.

## Gotchas

- The local preview is http, and `profileAuthorLine` (ev_table.js) only accepts https links, so works-row author
  links render as plain text locally but as links live. Check links on plastiverse.live.
- Local profile checks need `?gx3=/CA_Plastics_Research_Dash/gx3local/` plus a copy of the shards in
  `scratch/fe_site/gx3local/` (`authors/` and `fallback/`), because the R2 data host blocks the localhost origin.
- `git worktree add` fails if the name exists; check `ls -d C:/codexws/<name>` first. A chained `&&` then
  skips the brief write, and Codex runs on a stale brief (happened with atlas113).
- `build_global_author_shards.py --fallback` needs `author_records_thin.parquet` from
  `build_global_author_records.py --min-works 1 --output data/processed/global/author_records_thin.parquet`.
- Node runtime tests that import `framework/src/components/shared/*` need `sync_shared.mjs` first; pytest's
  conftest does it, standalone `node tests/...` in a fresh worktree does not.

## Needs owner input

HUMAN_TASKS "Do now": H89 (Search Console validation), H87 (113 national awards to review), H39, H28, H42;
H58 optional.
