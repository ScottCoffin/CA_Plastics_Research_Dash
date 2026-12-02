# EM-SCOPE-1 phase 2 verification (2026-12-02)

Data diet, phase 2: the Evidence view of every region scope now loads a small first payload and fetches publication detail on demand; a payload budget runs in CI and before every R2 region publish. Contract and file layout: `docs/SITE_DATA.md`, "Scope view payloads (EM-SCOPE-1)". Design: `docs/EVIDENCE_MAP_IA.md` section 6.

## What changed

- Builder (`atlas.build.scope_payloads`, run by `scripts/build_scope_payloads.py` and the region batch): every region except California gets `views/evidence_core.json`, 100-row `views/evidence_detail/<k>.json` shards (with `author_ids` for byline links), and an immutable `views/evidence_bundle/<bundleVersion>/` folder (bit-sets and titles of the same build).
- Front end (`components/evidence.js`, `ev_table.js`, new `evidence_scope.js`, `site/assets/facets.js`): region Evidence pages load the core, the bundle bit-sets and the visible page's shard. Title search loads `titles.json`; table search, Title sort and CSV load `works_detail.json`; both only when used. Region journal filters build the 60 largest rows and the rest on demand. A failed core falls back to the old path. California's Evidence path is unchanged.
- Budget (`atlas.build.scope_budget`, `scripts/check_scope_payload_budget.py`): first data per view at most 2 MB raw and 500 KB gzip (gzip stands in for brotli), summaries at most 150 KB. CI runs `--committed --require-evidence`; `scripts/publish_region_r2.py` refuses an over-budget, incomplete, orphaned or unexpected snapshot before any upload, and uploads pointer files (summaries, the core) after everything they name.
- Smoke: `scripts/smoke_scope_evidence.py --site <assembled dir> | --base <url> --slug <slug>`.

## Measurements

Evidence first data (bytes the page needs before the table shows; gzip per file):

| Scope | Before raw / gzip | After raw / gzip |
|---|---|---|
| China (largest) | 19,619,051 / 4,395,822 | 1,716,670 / 359,123 |
| United States | 10,127,814 / 2,535,848 | 1,051,419 / 246,455 |
| India | 7,847,678 / 1,796,589 | 802,063 / 186,436 |
| Thailand | 1,353,817 / 326,559 | 175,012 / 53,161 |
| Kenya | 222,596 / 58,237 | 69,426 / 24,459 |

- Budget over all scopes (`--all --require-evidence`): 207 Evidence views pass, California exempt; Authors and Institutions all pass.
- Browser (assembled site, headless Chromium): Thailand first data 215 KB, 1,866 DOM nodes after the journal change (4,414 before it); Kenya 109 KB; Fiji 58 KB. Title sort, a title query from the URL hash, a search applied on blur, paging, a rare-journal search and a shared journal link all work with no page errors.
- Live (https://plastiverse.live after deploy run 46835688682): China Evidence loaded 24,268 works with 1,756,339 bytes of first data (was 19.6 MB), every path above worked; United States 1,091,284 bytes. China then had 10,976 DOM nodes, 9,332 of them journal rows; after the on-demand journal rows (deploy run 46840413113) China has 1,888 DOM nodes and the United States 1,956 (target about 5,000), and a rare journal can still be found and ticked.
- California: `views/` byte-identical (`build_scope_payloads.py --region california --check`: 0 updated); GP-1 contract passed after each round; live California Evidence makes the same requests as before.
- R2: `publish_region_r2.py --all --apply --workers 8` wrote 2,535 PUTs across 195 regions in 844 s (well under the 800,000/month ceiling). China's core, shards and bundle folder return 200 with `Access-Control-Allow-Origin: https://plastiverse.live`; the core has `Cache-Control: public, max-age=300`.
- Gate on each commit: links, A1-A4 scaffolds, ruff, AT-5, public text, Worker 411, pytest 4,463 passed, Framework build, diff check.

## Review (Codex Sol, five rounds)

| Round | Verdict | Findings and outcome |
|---|---|---|
| 1 | HOLD | Missing exports and CI cores (artifacts of the review worktree, which has no ignored data; resolved by building and committing views). Core could go live before its shards; legacy filter too loose; stale shards stay on R2 after a shrink; budget omitted `works_index.json`. Fixed: pointer files last, exact evidence file set, budget paths. |
| 2 | HOLD | Title header recursed forever (California too); title query from blur/hash threw; facet files could mix builds; author lookup outside the budget; budget gate refused exports without views. All fixed. |
| 3 | HOLD | Positional files could still mix builds because R2 overwrites keys in place: fixed with the immutable `evidence_bundle/<bundleVersion>/` folder. Full-detail load dropped author links: fixed with separate maps. Shard mixing across builds judged harmless (rows keyed by work id; a missing work falls back once). |
| 4 | HOLD | Redraw loop when a shard omits a work the full file has; full-file rows could override core fields. Both fixed (settled lookups; merge only title, authors, doi, oa_url). |
| 5 | HOLD | Both round-4 fixes confirmed. Remaining: during the up-to-five-minute window after a refresh, a fallback byline from the newer build can show one author more than the cached core's count. Accepted by the lead (shows the newer, correct byline; cosmetic; transient). |

## Known limits and follow-ups

- R2 keeps every old `evidence_bundle/<version>/` folder and stale shard after a region shrinks (no deletes, by design for readers holding an older core). Each refresh that changes a region adds a folder (China about 3.1 MB). A retention step that deletes folders older than 30 days is needed before weekly cloud refreshes run (TODO EM-SCOPE-RETAIN).
- `works_detail.json` (table search, Title sort, CSV) is not versioned; only the four detail fields are merged, so a cross-build file can change a byline or title for a few minutes after a refresh, never counts or tags.
- IA step 6 (Cloudflare Cache Rule on the data host, then content-hashed names everywhere) remains an owner step.
