# EM-SCOPE-3 Slice 6 Contract: Activate Aggregate Routes

**Plan:** [EM_SCOPE_3_PHASE3_PLAN.md](EM_SCOPE_3_PHASE3_PLAN.md), slice 6
**Data interface:** [EM_SCOPE_3_SLICE4_CONTRACT.md](EM_SCOPE_3_SLICE4_CONTRACT.md), including both amendments
**Scope:** Activate `world`, `africa`, `asia`, `europe`, `north-america`, `south-america`, and `oceania` after their aggregate objects are published and verified.

## 1. Routes, registry, and indexing

### Routes

Add the seven aggregate slugs to the generated scope inventory and `framework/observablehq.config.js` dynamic routes. Each uses the existing ten-page `[scope]` template inventory:

- Overview: `/<slug>/`
- Evidence: `/<slug>/evidence`
- Authors: `/<slug>/authors`
- Institutions: `/<slug>/institutions`
- Institution detail: `/<slug>/institution`
- Network: `/<slug>/network`
- Topics: `/<slug>/topics`
- Search: `/<slug>/search`
- About: `/<slug>/about`
- Glossary: `/<slug>/glossary`

All seven aggregates have Overview, Evidence, Authors, Institutions, Network, and Topics data. Search, About, and Glossary remain shared template routes. `institution` remains the shared detail route; it is not a separate switcher tab. Use the existing `REGION_ROUTES` menu order for visible tabs.

Keep `/brazil/` and all other country routes live with their current country payloads and design. California remains static and excluded from `dynamicPaths`; its routes, page groups, and links remain unchanged.

### Registry shape

Extend the generated `ATLAS_REGIONS` rows and `data/global/regions.json` rows to carry the capability fields used by routing and the switcher:

```js
{
  slug, name, kind, parent, hostingTier, views,
  // existing fields as applicable: templated, iso, continent,
  // works, authors, institutions, modules
}
```

For aggregates, set `kind` to `"world"` or `"continent"`, `parent` to `null` for World and `"world"` for each continent, `hostingTier` to `"r2"`, and `views` to `["index", "evidence", "authors", "institutions", "network", "topics"]`. Preserve country registry values and California’s `modules`. Do not add “in preparation” or other status wording to registry rows or the UI.

Update `scripts/build_region_routes.py`’s `render_registry_js()` and `render_regions_json()` to generate the fields. Keep `regions.json` at `schema_version: "regions-v1"`; aggregate rows include their published counts. The registry must list only real scopes, so an unknown slug is never an eligible route.

### Switcher, canonical URLs, and sitemap

In `framework/src/components/scope_shell.js`, make `scopeHref()` resolve the target scope’s `views` before navigating. If the current view is missing on the selected scope, send the reader to `/<slug>/`. Keep Topics grouped under Evidence and the institution detail route grouped under Institutions. Test both direct switching and fallback behavior.

`framework/src/components/atlas.js` must keep explicit scope loading through `regionFileUrl(slug, file)` and path-derived compatibility through `regionDataUrl(path, base)`. Aggregate hosting resolves through the existing public R2 root, `https://data.plastiverse.live/regions/<slug>/`; preserve assembled-root, repository-prefix, legacy `/app/`, and same-origin `regiondata` override behavior.

Generate absolute canonical URLs on `https://plastiverse.live/` for aggregate pages. Add the seven aggregate route inventories to `src/atlas/build/seo.py`’s page sitemap generation, matching the built route files and omitting nonexistent pages. Check each sitemap URL against assembled HTML. Do not emit canonicals or sitemap entries for unknown scopes.

In shared `[scope]` Markdown cells, retain the registry membership check before mounting page code. Since dynamic routes are concrete build outputs, production requests for an unknown scope or unbuilt path must return 404; assert this against the assembled candidate rather than relying on dev-server behavior.

## 2. Reader interface by view

The Slice 4 aggregate data layout is authoritative. Readers use `regionFileUrl(scope, file)` for scope files and do not infer aggregate availability from country files. Keep country behavior byte-identical wherever payloads use the country format.

### Evidence

Change `framework/src/components/evidence.js` and `framework/src/components/evidence_scope.js`.

- Change `mountEvidence(scope)` and the internal `evidenceUrl(path)` so every request uses the explicit scope.
- Add an aggregate loader that opens `views/evidence_manifest.json`, `views/evidence_core.json`, `views/evidence_facet_counts.json`, and `views/evidence_detail/1.json`. The core pointer is `evidence-core-v1`; validate its `count`, `detailPageSize`, `detailPages`, `generation`, and `bundleVersion` against the manifest and detail page.
- Read `evidence_manifest.json` partition entries as `[start, end)` ordinal ranges. Fetch core partitions only as filters or paging need them.
- Decode facet postings with encoding `"posting-leb128-v1"` from `evidence_bundle/<bundleVersion>/facets/<part>.json`; use stable scope-wide facet value IDs from `facets.json`. Decode base64 delta-LEB128 ordinals and offset them by the partition’s `start`. Aggregate facets have no `facets.bin`; omit facets with at most one distinct value.
- Initialize the filter controls and counts from `evidence_facet_counts.json` (`schema: "evidence-facet-counts-v1"`), whose facet entries provide top values, `otherCount`, and `distinct`.
- Fetch title partitions on demand for title search. The title file ranges are nested within their core partitions, at the Slice 4 partition sizes.
- Retain 100-row ranked detail paging. Extend `createDetailStore()` to resolve detail IDs through `views/shared_works.json` (`schema: "shared-works-map-v1"`), fetching only the mapped content-addressed `shared/works/<prefix>.<hash>.json` shards needed for visible rows. Use the shared records keyed by `work_id` for detail fields; keep `author_ids` aligned with author names so author links resolve.
- Keep the existing country Evidence path and its country-format fallback behavior unchanged.

### Authors

Change `framework/src/components/experts.js` and `framework/src/components/experts_model.js`.

- Change `mountExperts(scope)`, `loadScopeSummary(view, scope)`, and `scopePageSource(view, pageSize, scope)` to use the explicit scope for all requests.
- Open with `views/authors_summary.json`, `views/authors_pages/1.json`, and only the small pointer metadata from `views/authors_index.json`.
- Treat `authors_index.json` as a pointer, not a complete postings index. Load its at-most-25,000-author partitions on demand for facets, sorting, and paging. Load `authors_search.json` partitions only when search needs them.
- Preserve the existing page row fields and 36-row paging contract; maintain the aggregate order by descending `work_count`, normalized name, then `author_id`.
- Keep links from author IDs to the existing GX author profiles. Do not build aggregate-local author profile exports. Keep California-specific fields and sorting unchanged.

### Institutions

Change `framework/src/components/institutions.js` and the shared scope helpers in `framework/src/components/experts_model.js`.

- Change `mountInstitutions(scope)` and `loadInstitutionData(signal, scope)` to use the explicit scope.
- Open with `views/institutions_summary.json`, `views/institutions_pages/1.json`, and only the compact `views/institutions_index.json` pointer needed for the initial page.
- Keep the 16-row page contract and current institution row fields. Load later pages, hash-keyed index partitions, facet postings, map coordinates, and detail data only when requested.
- Preserve institution detail links and in-view navigation from institution rows. Keep California’s existing institution/profile links and reader behavior unchanged.

### Network

Change `framework/src/components/network.js`.

- Change `mountNetwork(scope)` to read the explicit scope’s `views/network.json`.
- Preserve `network.py`’s top-level fields (`schema_version`, `generated_at`, `method`, `communities`, `community_labels`, `nodes`, `edges`) and row shapes.
- Treat the supplied graph as the bounded opening graph: at most 400 nodes and 10,000 edges, within the 2 MB raw / 500 KB gzip per-file budget. World opens the bounded Focus/community graph. Any expanded graph data is deferred and separately budgeted.
- Preserve existing California network behavior and author profile links.

### Overview and shared design

Change `framework/src/components/region_page.js` only as needed to keep aggregate Overview interactions connected to the shared views. Aggregate author names link to GX profiles; institution names link to their scope detail where available; work/topic tags remain clickable and open the matching Evidence filter state. Continue loading aggregate overview data from `region.json` and the shared `regions.json`; do not fetch full country institution data just to render aggregate rankings.

The seven scopes retain the live country design. California’s interconnectivity and URLs remain intact. No reader or page should describe aggregate routes as “in preparation” or expose status wording.

## 3. Release order and rollback

1. Build or stage the real aggregate outputs and run the first aggregate publish from the owner PC or approved dry-run runner:

   ```powershell
   py -3.14 scripts/publish_region_r2.py `
     --aggregate-all `
     --aggregate-root <aggregate-output> `
     --apply `
     --allow-aggregate-apply
   ```

   Preserve the publisher’s write ceiling, report, manifests, and existing R2 layout. Aggregate objects use `regions/<slug>/`; shared detail objects use `regions/_shared/works/`. Publish referenced objects before pointer manifests.

2. Replay the publish plan against the now-published remote baseline, for example with the same aggregate selection and `--remote`. Verify the replay reports **0 PUTs** for all seven aggregates and shared data. Keep that report with the release evidence.

3. Only after the data publish and replay pass, merge/deploy the Pages change that activates the routes. The activation deploy must fail if the Framework build, route checks, or required Slice 6 acceptance checks fail; it must not silently fall back to the classic site.

Before the Pages deploy, confirm all manifest-referenced objects exist at their public R2 keys and the public bucket CORS permits the deployed Pages origin to fetch them. Keep Pages and the existing public R2 hosting arrangement; add no paid service or runtime, preserving the $0 hosting constraint.

Rollback by reverting the Pages activation commit and redeploying Pages. This removes the aggregate routes from the active build while leaving published R2 objects untouched.

## 4. Worker split and acceptance

The lead owns shared routing interfaces: `framework/src/components/atlas.js`, generated registry inputs/outputs, `[scope]` templates, `framework/observablehq.config.js`, `framework/scripts/postbuild.mjs`, `src/atlas/build/seo.py`, and `.github/workflows/build_deploy.yml`. Up to three Luna workers may take these disjoint assignments after the interfaces below are agreed.

### Shared interfaces

- Registry row: `{slug, name, kind, parent, hostingTier, views, works, authors, institutions}` plus existing country fields (`iso`, `continent`, `modules`) where applicable.
- Runtime URL API: `regionFileUrl(slug, file, base?)` for explicit-scope reads; `regionDataUrl(path, base?)` remains the current-path compatibility API.
- Page mount API: `mountEvidence(scope)`, `mountExperts(scope)`, `mountInstitutions(scope)`, and `mountNetwork(scope)`.
- Shared view helpers: `loadScopeSummary(view, scope)` and `scopePageSource(view, pageSize, scope)` resolve all files for that view under the supplied scope and retain the published page sizes.

### Worker A — switcher and overview

**Owned files:** `framework/src/components/scope_shell.js`, `framework/src/components/region_page.js`.
Implement capability-aware tabs/fallback and aggregate Overview links. Do not edit shared routing, templates, or other readers.

**Tests:** `pytest tests/test_scope_shell.py tests/test_region_page.py`; add Node assertions through the existing pytest wrapper for missing-view fallback and aggregate links.

### Worker B — Evidence

**Owned files:** `framework/src/components/evidence.js`, `framework/src/components/evidence_scope.js`.
Implement partitioned aggregate opening, facet decoding, lazy titles, and shared detail resolution. Do not edit templates, `atlas.js`, or other view loaders.

**Tests:** `pytest tests/test_scope_evidence_payloads.py tests/test_scope_aggregate_views.py`; add pure Node reader tests for manifest validation, LEB128 decoding, on-demand partition requests, and shared-work resolution.

### Worker C — Authors, Institutions, Network

**Owned files:** `framework/src/components/experts.js`, `framework/src/components/experts_model.js`, `framework/src/components/institutions.js`, `framework/src/components/network.js`, `site/assets/site_search.js`.
Pass explicit scopes through list/network loaders and preserve profile, institution, and tag links. Do not edit `atlas.js`, registry, or templates.

**Tests:** `pytest tests/test_scope_payloads.py tests/test_scope_shell.py tests/test_scope_network_budget.py`; add Node assertions for explicit-scope requests, partition-on-demand behavior, profile links, and California compatibility.

All workers preserve existing California and country payload behavior byte-for-byte wherever the input files remain in the country format. The lead runs the assembled acceptance checks after integrating their changes.

### Lead acceptance checks

- Run `py -3.14 scripts/build_region_routes.py --check` and verify all seven aggregate entries and each route file in the assembled candidate.
- Run `py -3.14 scripts/check_region_links.py --site <assembled> --region world --region africa --region asia --region europe --region north-america --region south-america --region oceania`.
- Run `py -3.14 scripts/smoke_scope_evidence.py --site <assembled> --slug africa` and again for `world`. Check the exact first-load request set, later partition/title/shared-detail requests, row paging, and no unrequested full-scope payloads.
- Run `py -3.14 scripts/check_gp1_contract.py --site <assembled>` and country route/link parity checks, including `/brazil/`; compare California’s existing route inventory and behavior.
- Verify canonical URLs, sitemap URLs, and actual 404 responses for unknown scope and unknown view paths on the assembled candidate.
- Record first-load payload requests and raw/gzip bytes by view against the Slice 4 limits: Overview (including `regions.json`) ≤150 KB raw; each view’s required opening payload ≤2,000,000 raw and ≤500,000 gzip.
- Check affected aggregate and country pages at 1440 px and 390 px for horizontal overflow, broken links, page errors, and usable switcher navigation.

## 5. Risks and defaults

- **Missing view metadata:** a missing capability must hide its tab and make switcher navigation fall back to Overview. Do not infer capability from a successful page build alone.
- **Stale or mixed R2 data:** pointer manifests must publish after their referenced objects. Gate activation on manifest/object consistency and replay 0 PUTs.
- **CORS or hosting mismatch:** verify public reads from the actual Pages origin before activation. Keep Pages plus existing R2 hosting, with no additional paid infrastructure.
- **Payload regressions:** measure the real opening request set and individual deferred files. Keep the Slice 4 limits; do not compensate by raising budgets.
- **Route/index drift:** derive dynamic paths and sitemap entries from the same activated inventory, then compare both against assembled HTML.
- **California or country regressions:** keep their data formats, profile links, clickable tags, and routes under parity checks; aggregate-specific decoding must be capability-gated.
- **Over-publishing:** do not remove old shared content-addressed objects during route activation. Keep rollback as a Pages-only revert.