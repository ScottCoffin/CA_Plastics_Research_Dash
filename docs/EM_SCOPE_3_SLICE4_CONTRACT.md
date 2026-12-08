# EM-SCOPE-3 Slice 4 Contract: Aggregate View Payloads

Plan: [EM_SCOPE_3_PHASE3_PLAN.md](EM_SCOPE_3_PHASE3_PLAN.md), slice row 4. Drafted by Codex Sol (read-only, measured on the local global Parquet files) on 2026-12-08 and adopted by the lead without changes. Slice 6 changes the front end to read the partitioned files.

**Status:** implementation contract for Slice 4. Output root is `<out>`. Scope slugs are `world`, `africa`, `asia`, `europe`, `north-america`, `south-america`, and `oceania`.

## Measured scope cardinalities

Counts were measured from the four processed global Parquet files. Works are distinct `works.work_id`; authors and institutions are distinct non-null IDs in `authorships` attached to those works. The regional author and institution counts therefore use the **affiliation-row** basis.

| Scope | Works | Authors | Institutions |
|---|---:|---:|---:|
| World | 136,074 | 325,070 | 19,206 |
| Africa | 5,435 | 19,211 | 4,059 |
| Asia | 59,842 | 182,507 | 12,521 |
| Europe | 35,282 | 92,539 | 10,738 |
| North America | 16,806 | 52,170 | 7,623 |
| South America | 5,509 | 18,698 | 3,275 |
| Oceania | 3,939 | 13,887 | 3,356 |

These are membership-based counts, not counts of country totals added together. A work may belong to more than one continent.

## Opening-budget projections

Limits are **2,000,000 raw bytes and 500,000 gzip bytes**. Projections below scale the plan’s current-country-format estimates by measured cardinality: Evidence uses 9.4 MB / 1.9 MB gzip at 136,000 works; Authors uses its 923 KB / 280 KB index at 23,600 authors; Institutions uses 1.35 MB / 300 KB at 5,600 institutions. Figures are approximate, decimal units, and exclude the small first page and summary additions. Treat them as sizing signals; the checker must measure actual serialized files.

| Scope | Evidence raw / gzip | Authors raw / gzip | Institutions raw / gzip |
|---|---:|---:|---:|
| World | 9.41 MB / 1.90 MB **fail gzip** | 12.71 MB / 3.86 MB **fail both** | 4.63 MB / 1.03 MB **fail both** |
| Africa | 376 KB / 76 KB pass | 752 KB / 228 KB pass | 978 KB / 217 KB pass |
| Asia | 4.13 MB / 835 KB **fail both** | 7.14 MB / 2.17 MB **fail both** | 3.02 MB / 671 KB **fail both** |
| Europe | 2.44 MB / 492 KB **fail raw** | 3.62 MB / 1.10 MB **fail both** | 2.59 MB / 577 KB **fail both** |
| North America | 1.16 MB / 235 KB pass | 2.04 MB / 618 KB **fail both** | 1.84 MB / 408 KB pass |
| South America | 381 KB / 77 KB pass | 731 KB / 222 KB pass | 790 KB / 175 KB pass |
| Oceania | 272 KB / 55 KB pass | 543 KB / 165 KB pass | 809 KB / 180 KB pass |

Overview’s existing `region.json` is about **13 KB raw / 2.6 KB gzip**; use a **150 KB raw** cap. Include the shared `regions.json` registry in its measured first-request set. Network’s current country example is **397 KB / 49 KB gzip**, but aggregate edge density is data-dependent; its opening request must be measured and capped. The global phone graph example is 359 KB / 140 KB gzip; the desktop graph example is 1.73 MB / 618 KB gzip and fails gzip.

Reuse the country formats verbatim where the table projects a pass. Where it fails, shard/defer the large index or evidence positional data; do not raise the budget.

## Membership and selection

- **World:** every distinct `work_id` in `works.parquet`, including works without country assignments.
- **Continent:** union distinct `work_id`s from `work_regions.parquet` where `region_kind == "country"` and `region_code` maps to that continent through `continents.py`. Use its country-prefix behavior for subnational codes, including `US-CA`. Ignore unmapped codes for continent membership; report unmapped/missing coverage in World overview metadata.
- `region_export.py` currently selects one ISO. Parameterize its selection seam to accept either one ISO or an explicit scope membership set/iterator. Preserve its single-ISO behavior. Aggregate selection must not apply the country Evidence institution filter.
- Count authors and institutions as distinct IDs from `authorships` rows whose `work_id` belongs to the scope. Document this basis in the aggregate provenance. Do not infer scope membership from institution country.

## Payload layout and contracts

All scope payloads live under `<out>/<scope>/views/`. JSON is UTF-8, compact, deterministic, newline-terminated. Stable-ID shared detail files live under `<out>/shared/`; scope payloads reference IDs and must not duplicate full work or author exports per scope.

### Overview — first request

- `<out>/<scope>/region.json`: retain the existing `region-v1` shape from `scope_overviews.py` (scope identity/kind, counts, years and partial-year status, topics/authors/institutions, country coverage or partner summary, and provenance). Keep it under 150 KB raw.
- Shared `<out>/regions.json`: existing registry row contract, including `kind`, `parent`, `hostingTier`, `views`, and aggregate counts. This file is included once in the Overview opening budget.
- **First load:** `region.json` and `regions.json`. Keep rankings/trends in `region.json` only while small; any expanded series or detail is on demand. Aggregate Overview must not require the full country `institutions.json` just to render top-institution links.

### Evidence

- `<out>/<scope>/views/evidence_core.json`: preserve `evidence-core-v1` semantics and field names: `schema`, `count`, `detailPageSize`, `detailPages`, `lists`, `work_id`, `year`, `pub_date`, `cited_by_count`, `author_count`, `journal`, `type`, `first_seen`, `flags`, `facet_tags`, `domain_tags`, `rank`, `generation`, and `bundleVersion`. Array positions refer to the same work ordinal.
- Split the oversized core into versioned ordinal partitions of **25,000 work ordinals**. Add a manifest with `schema`, `count`, `partitionSize`, `partitions`, `generation`, and `bundleVersion`; each partition stores the same positional fields for its `[start,end)` range. Retain `evidence_core.json` as a compact compatibility pointer/summary. The checker and Slice 6 reader must use the manifest for aggregate scopes.
- `<out>/<scope>/views/evidence_detail/<page>.json`: preserve `evidence-detail-v1`, `{schema,page,rows}` with **100 ranked rows per page**. Each row has `work_id` and available `title`, `authors`, `doi`, `oa_url`, and aligned `author_ids`.
- `<out>/<scope>/views/evidence_bundle/<bundleVersion>/{facets.json,facets.bin,titles.json}`: retain existing facet/titles contracts, partitioned by ordinal consistently with the core. Titles are deferred until title search; facet data and the first detail page are loaded for the Evidence opening state.
- `<out>/shared/works/<shard>.json`: stable-ID keyed detail records keyed by `work_id`, partitioned by the first two hex digits of SHA-256(`work_id`). Scope detail pages should reference shared records by ID where possible; do not emit complete per-scope work exports.
- Sort ranked rows by descending publication date, null dates last, then ascending `work_id`, matching current export behavior. Paging is 100 ranked rows and must be stable across rebuilds for the same source generation.
- **First load:** manifest/core pointer, required facet files for initial filters, and `evidence_detail/1.json`; title index and later detail pages are on demand. Opening budget includes exactly these fetched files.

### Authors

- `<out>/<scope>/views/authors_summary.json`: current schema 1 fields `schema`, `count`, `pageSize`, `defaultSort`, `facetCounts`, `top`; preserve field meanings.
- `<out>/<scope>/views/authors_pages/<page>.json`: current row objects and fields, including `author_id`, `name`, work/citation metrics, years, affiliation fields, tags, basis, recent count, topic/matrix weights, and optional California-specific fields where applicable. Use 36 rows per page.
- `<out>/<scope>/views/authors_index.json`: preserve `institutions`, `postings`, and `years` meanings, but partition postings and year bounds into stable ordinal partitions of at most **25,000 authors**. Summary identifies partitions. `authors_search.json` must also be partitioned/deferred; it must not force a full-scope index into the opening request.
- Sort by the current country default: citations first for the default region; otherwise descending California works, descending work count, normalized name, then `author_id`. For aggregates use descending scoped `work_count`, normalized name, then `author_id`; paging is stable. Keep existing GX author profile links using `author_id`; do not export full author profiles per scope.
- **First load:** summary, first page, and only the small index metadata needed for initial render. Facet postings, full search/sort indexes, and later pages are on demand.

### Institutions

- `<out>/<scope>/views/institutions_summary.json`: current schema 1 fields `schema`, `count`, `pageSize`, `facetCounts`, `hasLocations`, `unscreened`, `top`.
- `<out>/<scope>/views/institutions_pages/<page>.json`: current row contract, including nested `institution`, `taggedCount`, `recentCount`, `firstYear`, `series`, and `topics`; use 16 rows per page.
- `<out>/<scope>/views/institutions_index.json`: retain `tags` and compact `rows` semantics. Partition compact rows by stable institution ID hash, with summary metadata listing partition keys. Map coordinates and full topic postings load on demand.
- Sort by descending `taggedCount`, descending `recentCount`, normalized institution name, then `inst_id`. Page order is stable.
- **First load:** summary and first page, plus only a compact index pointer if needed. Later pages, postings, and map/detail data are on demand.

### Network

- `<out>/<scope>/views/network.json`: retain `network.py` schema and top-level fields `schema_version`, `generated_at`, `method`, `communities`, `community_labels`, `nodes`, `edges`. Node/edge row shapes remain unchanged.
- For continents, select at most **400 nodes** using the current deterministic rank/tie-break rules; cap edges at **10,000** and require the serialized opening graph to pass both byte limits. If it exceeds budget, deterministically prune lowest-weight edges, ties by `(source,target)`, and label the pruning in `method`.
- World first-load graph is a bounded **Focus/community view**, at most 400 nodes and 10,000 edges under both budgets; deeper graph partitions are on demand. Node IDs are stable author IDs and edge endpoints reference node IDs.
- **First load:** `network.json` only. Any expanded edge/community payload is deferred and must be separately budgeted.

## Worker split and acceptance

**Worker A — Evidence, Authors, Institutions builder**

- Owns `src/atlas/build/region_export.py`, `src/atlas/build/scope_payloads.py`, new `src/atlas/build/scope_aggregate_views.py`, and new `scripts/build_scope_views.py`.
- Adds the parameterized membership selection and writes `membership.json`:
  `{"schema":"scope-membership-v1","scope":"<slug>","membershipVersion":"<sha256>","workIds":["..."],"authorBasis":"affiliation-rows"}`.
  `workIds` are unique and sorted ascending by `work_id`. Worker B reads this file as its sole selection interface; it must not edit or depend on private Worker A functions.

**Worker B — Network and opening-budget checker**

- Owns `src/atlas/build/network.py`, `scripts/build_network.py`, `src/atlas/build/scope_budget.py`, and `scripts/check_scope_payload_budget.py`.
- Builds network from the Parquet data selected by `membership.json`; extends the checker to measure Overview and Network opening requests as well as Evidence, Authors, and Institutions. Include shared `regions.json` in Overview and use the Evidence manifest to enumerate its exact first-request files.
- Fixture tests: Worker A adds scope-union/multinational/no-country membership tests; stable-ID shared-detail tests; partition completeness, ordering, exact cross-shard counts, and filter/paging tests for all three views. Worker B adds deterministic graph selection/pruning tests at and over the node/edge/byte caps; tests all seven opening-request file sets, per-file deterministic gzip measurement, missing-file failures, and pass/fail boundaries at both limits. Tests use synthetic fixtures, never the real dataset.

**Disjoint ownership:** Worker A’s files and Worker B’s files do not overlap. The shared `membership.json` schema above is Worker A’s write contract and Worker B’s read contract; no shared source module is required.

## Real-data measurement procedure for the lead

Run the new builder against the four specified Parquet files into a temporary output root, then run:

```powershell
$env:PYTHONPATH = 'C:\codexws\atlas19\src'
py -3.14 scripts/build_scope_views.py --global-data 'C:\Users\scoff\CA_Plastics_Research_Dash\data\processed\global' --out '<temp-out>' --all
py -3.14 scripts/build_network.py --global-data 'C:\Users\scoff\CA_Plastics_Research_Dash\data\processed\global' --views-root '<temp-out>' --all
py -3.14 scripts/check_scope_payload_budget.py --all --views-root '<temp-out>' --require-evidence
```

Record cardinalities, opening raw/gzip totals per scope and view, shard counts, graph node/edge counts, and peak RSS. Acceptance requires exact membership counts, complete non-overlapping partitions, repeat-build byte stability, and budgets passing for every required opening request. Record any scope/view that still fails; do not enable aggregate routes on an unbudgeted first request.

## Risks and open questions

- **Author/institution affiliation interpretation:** this contract counts distinct IDs on authorship rows attached to member works. Recommended default: use this single rule consistently for cards, views, and registry counts; disclose it in provenance.
- **California-specific author metrics:** aggregate Parquet inputs may not contain the country export’s California-specific basis. Recommended default: leave those fields absent/null for aggregates and use scoped `work_count` as the default rank.
- **Shared-detail retention and cache consistency:** scope references can outlive a detail shard if publishing prunes too early. Recommended default: content-address each shared shard and retain old referenced shards until catalog promotion/retention policy permits removal.
- **Antarctica and unmapped country codes:** no continent route/membership is defined here. Recommended default: World includes all works; only mapped codes contribute to continent scopes; report unmapped/missing assignments in coverage.
- **Projection uncertainty:** serialized sizes vary with abstracts, names, and tags. Recommended default: treat this table as a planning estimate and make measured first-request bytes the release gate.
## Amendments after the real-data measurement (2026-12-08, lead)

The first build passed every opening request except Authors, but the on-demand files were not budgeted. These
changes override the sections above:

- **Evidence facets:** aggregates store each partition's facet sets as sparse delta-LEB128 postings in
  `evidence_bundle/<v>/facets/<part>.json` with stable scope-wide value IDs (`"encoding": "posting-leb128-v1"`).
  Aggregates have no `facets.bin`, and facets with at most one distinct value are omitted. Dense bitsets had
  reached about 30 MB per 25k-work partition.
- **Evidence opening set:** `evidence_manifest.json`, `evidence_core.json`, the new
  `evidence_facet_counts.json` (`evidence-facet-counts-v1`: top 100 values per facet plus `otherCount` and
  `distinct`, at most 150 KB) and `evidence_detail/1.json`. Core, facet and title partitions load on demand.
- **Titles:** four title partitions nest in each core partition (6,250 works). A 25k-work titles file
  measured 2.8 MB raw / 1.0 MB gzip.
- **Summaries:** every `facetCounts` list in `authors_summary.json` and `institutions_summary.json` keeps the
  top 100 values plus `otherCount` and `distinct`. `authors_index.json` is a pointer of at most 100 KB.
- **Checker:** a per-scope "on-demand" row fails when any file under `<scope>/views/` or `shared/` exceeds
  2,000,000 raw or 500,000 gzip bytes.

Measured result: 42 of 42 checks pass across seven scopes. World opens at 11.5 KB gzip for Overview, 82.9 KB
for Network, 9.6 KB for Authors, 38.0 KB for Institutions and 45.1 KB for Evidence. Its largest on-demand file
is 442 KB gzip. Building the views, networks and overviews for all seven scopes takes about 4 minutes and
writes 28,245 files (World 266 MB, shared 61 MB). A repeat build is byte-identical.

## Slice 5 amendments (2026-12-08, after the Codex Sol pre-deploy review)

- **Shared detail shards** are content-addressed (`shared/works/<2 hex>.<16 hex of sha256>.json`). Each scope
  gets `views/shared_works.json` (`shared-works-map-v1`), written after the merge, which names the shard files
  it reads. A subset build keeps the other scopes' maps valid, because the builder never deletes old shard files.
  Retiring unreferenced shards is not built yet: it belongs with the R2 retention step before weekly refreshes.
- **R2 layout:** each aggregate publishes under `regions/<slug>/`, like a country, and the shared detail under
  `regions/_shared/works/`. Aggregate index and manifest files count as pointers and upload after the objects
  they name. A confirmed 404 on a not-yet-published aggregate baseline counts as an empty baseline.
  `--apply` refuses aggregates unless `--allow-aggregate-apply` is given.
- **Measured plan:** the real-data plan for all seven scopes plus `_shared` is 28,304 PUTs and about
  593 MB on a first publish.
