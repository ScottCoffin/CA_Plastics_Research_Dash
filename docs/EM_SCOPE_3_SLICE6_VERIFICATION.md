# EM-SCOPE-3 slice 6 verification: World and continent routes

Contract: [EM_SCOPE_3_SLICE6_CONTRACT.md](EM_SCOPE_3_SLICE6_CONTRACT.md). Data layout:
[EM_SCOPE_3_SLICE4_CONTRACT.md](EM_SCOPE_3_SLICE4_CONTRACT.md). Code landed on 2026-12-08 with the routes switched
off. Activation is recorded under "Release" below.

## What changed

- **Routes and registry.** `scripts/build_region_routes.py` adds the seven aggregate scopes (world, africa, asia,
  europe, north-america, south-america, oceania) only when `ATLAS_AGGREGATE_ROUTES=1`. Each row is `kind`
  world/continent, `parent` null/`world`, `hostingTier` r2, with counts from `--aggregate-root`, or else the previous
  registry. Every row now carries `kind`, `parent`, `hostingTier` and `views`. `build_deploy.yml` reads the repo
  variable `ATLAS_AGGREGATE_ROUTES` (default `0`). When it is `1`, the Framework and SEO steps block the deploy, and a
  step checks the routes, the sitemap, canonical URLs and 404s.
- **Views.** Aggregate rows list Overview, Evidence, Authors, Institutions and Network. Topics is left out: the global
  partition has no domain tags. The builder already writes `topics_timeseries.json` and `topic_bursts.json`
  (deterministic, from `countries.json`). A direct visit to `/<scope>/topics` says the view is not available yet.
- **Evidence** (`evidence.js`, `evidence_scope.js`):
  - The first paint uses four files: manifest, core, facet counts and detail page 1.
  - After the first paint, every core and facet partition loads into a `SparseFacetIndex` that matches
    `BitmaskIndex`.
  - Title partitions load only for a title search or a title sort.
  - Visible rows come from the scope's detail pages. A content-addressed shared shard (about 270 KB, mixed scopes)
    is fetched only for a work missing from those pages.
- **Authors, Institutions, Network, site search, switcher and overview links** honour the explicit scope.
  The region note reads `views/network.json` for aggregates.
- **Fixes found while testing the real flag-on build:**
  - Evidence wrote to the missing `#ev-v4` trend on region pages.
  - Opening rows had no author links.
  - Title search never applied (operator precedence).
  - The title sort needed a `loadAll` that did not exist.
  - Dates were missing.
  - Each page view fetched about 23 shared shards (about 6 MB).
  - The region note requested `network.json` from the wrong folder.
  - Institution cards overflowed at 390 px.
  - `check_s3_8.py` flagged the venue "EGU General Assembly Conference Abstracts" as abstract text. This already
    failed on live `main`, hidden by `continue-on-error`, and would block a flag-on deploy.

## Evidence

All checks below ran on a local flag-on build: real aggregate data, `npm run build`, `assemble_site.py`,
`build_seo_pages.py`, with aggregate data served through `?regiondata=`.

| Check | Result |
|---|---|
| `build_region_routes.py --check` (flag off and on) | ok |
| `check_at5.py`, `check_public_text.py`, `check_s3_8.py` | pass (2,827 public files; 25 sampled expert pages) |
| `check_region_links.py` for the 7 scopes | 70 pages, 5,341 links, 0 problems |
| Deploy workflow aggregate step (routes, sitemap, canonicals, 404s) | pass |
| `smoke_scope_evidence.py --slug africa` | 5,435 works; 25 rows; 92 author links; "microplastic" 1,516; "polymer" 222; paging, title sort, dates |
| `smoke_scope_evidence.py --slug world` | 136,074 works; "microplastic" 42,226; "polymer" 5,641; no shared-shard requests |
| Evidence timing (local disk) | Africa: table and filters 0.7 s. World: table 0.4 s, filters 9.1 s, filter 0.2 s, heap 102 MB |
| 7 scopes x Overview/Evidence/Authors/Institutions/Network x 1440/390 px | 70 probes: no page errors, failed requests or horizontal overflow |
| `check_scope_payload_budget.py --all --require-evidence` | 42/42 pass |
| Repeat real-data build vs the slice 5 output | byte-identical apart from the new topic files |

Evidence opening requests (Africa): `region.json` 26,586 B, `regions.json` 53,919 B, `evidence_manifest.json` 245 B,
`evidence_core.json` 17,274 B, `evidence_facet_counts.json` 11,802 B, `evidence_detail/1.json` 40,907 B. Background:
`facets.json`, one core partition and one facet partition (590 KB raw).

## Reviews

- **Codex Sol (pre-deploy).** No defect in flag-off parity, deploy safety, security, topic determinism or the sitemap.
  Its one medium finding is that every visit downloads all partitions. This is kept on purpose: the filter UI shows
  global counts for every value, and the opening paints from four small files first (World: about 2.5 MB gzip in
  the background).
- **Gemini (agy, JSON schema).**
  - High, "search before the index exists": a false positive, since filters bind after materialization. `render()`
    now returns early without an index anyway.
  - Medium, fixed: a failed materialization blocked `loadAll()` retries.
  - Medium, fixed: core rows with no date could blank a date.
  - Medium, accepted: the one table remount after materialization resets a sort chosen in the first seconds.
  - Low, dismissed: empty scopes do not exist; LEB128 ordinals stay far below the 28-bit guard.

## Follow-ups

- Aggregate journal filter and Topics need raw-page fields (journal, domain tags) in the global partition. Countries
  get them from their raw pages.
- Aggregate registry rows have `authors`/`institutions` null: the overview `region.json` has no author or
  institution totals.

## Release

1. **Data first.** `publish_region_r2.py --aggregate-all --aggregate-root <out> --apply --allow-aggregate-apply
   --workers 4` wrote 28,318 PUTs (about 594 MB): `_shared` 257, africa 1,124, asia 6,759, europe 3,889,
   north-america 2,381, oceania 917, south-america 1,062, world 11,929. The `--remote` replay gave 0 PUTs for all
   8 prefixes. CORS on `data.plastiverse.live` returns `Access-Control-Allow-Origin: https://plastiverse.live` for
   manifests, region files, shared shards and topic files.
2. **Activation.**
   - Repo variable `ATLAS_AGGREGATE_ROUTES=1`. `a29582568` committed the activated registry (counts from the
     published output) and made 5 tests treat world/continent rows as non-country rows. Full suite: 4,640
     passed in that state.
   - The first flag-on deploy stopped at the new verification step, as designed: it did not deploy and the live
     site stayed as it was. The step still expected Topics in the sitemap. `2d397690d` fixed it, verified first
     on a fresh local flag-on build of the committed code.
   - CI's `build_region_routes.py --check` then failed, because callers without the variable regenerated the
     registry without aggregates. The weekly ingest and region batches have the same gap. Fix: an unset
     variable keeps the committed registry's state, and `1`/`0` still decide.
3. **Live checks** after deploy run 48070426428:
   - Routes: all 7 scopes return 200 for Overview, Evidence, Authors, Institutions, Institution, Network and Topics.
     `/atlas-scope-unknown/` and `/world/not-a-view` return 404.
   - Sitemap: 63 aggregate URLs (7 x 9, no Topics). `/world/` has canonical `https://plastiverse.live/world/`.
   - `smoke_scope_evidence.py --base https://plastiverse.live`:
     - africa: 5,435 works, 92 author links, "microplastic" 1,516, "polymer" 222.
     - world: 136,074 works, 102 author links.
     - Neither fetched a shared shard.
   - 7 scopes x 6 views x 1440/390 px: 84/84 with no page errors, failed requests or horizontal overflow.
   - Switcher: Kenya Evidence to World Evidence, World Authors to Kenya Authors, Europe Network to Asia Network,
     and Kenya Topics to the Africa Overview (no Topics view).
   - Kenya Evidence is unchanged (266 works, 23 author links, journal filter). `regions.json` grew from 26.7 KB
     to 53.9 KB raw, still under the 150 KB Overview budget.

Rollback: set `ATLAS_AGGREGATE_ROUTES=0` and redeploy (or revert `a29582568`). The R2 objects stay.
