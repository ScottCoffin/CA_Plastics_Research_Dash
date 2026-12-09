# EM-SCOPE-4 contract: data-driven scope modules

Status: design contract only. No code or data changes are authorized by this file.
Basis: `.agent/TODO.md` EM-SCOPE-4, `docs/EVIDENCE_MAP_IA.md` sections 3, 4, 6 and 7, and Add-on A2.

## 1. Current inventory

The inspected registry has 216 rows: 209 country rows (California plus 208 other scopes) and seven aggregate rows. Only California's registry row currently advertises modules. None of the 208 other countries has a published module JSON payload today. Norway and Belgium have module-like ambassador sections, but every item is `to_confirm`; these are not publishable evidence. Among non-California scopes, confirmed/published module data counts are therefore 0 for each module. Do not treat a zero count as proof that no relevant sources exist.

| Module | California source today | Current data shape | Non-California data today | Main gap |
|---|---|---|---|---|
| Monitoring | `framework/src/california/monitoring.md`; `framework/src/components/monitoring.js`; `site/data/california/monitoring.json`; build inputs include `src/atlas/ingest/monitoring/` | `monitoring.json` schema `s7.5`: `datasets[]`, `samples[]`, `coverage_basis`, `publication_mode`, `sample_count`, exclusions and generation time. Samples may include locations and measurements. | 0 published payloads; Norway and Belgium have only unconfirmed `monitoring` section items. | Existing California component assumes its California sample schema, map bounds and captions. A global module needs scope-aware payload loading and honest geography/coverage semantics. |
| Funding | `framework/src/california/funding.md`; `framework/src/components/funding.js`; `site/data/california/grants.json`, `open_calls.json`, and California funding inputs under `src/atlas/ingest/grants/` | Awards: `grants.json` with `rows[]`, `columns[]`, `sources[]`, `aggregates`, counts, caveat and schema version. Calls are a separate `open_calls.json`. Region-grant eligibility and provenance are not a module contract yet. | 0 published payloads; Norway and Belgium have only unconfirmed `funding` section items. | California awards are geographically biased; a grant must be assigned to a scope from an explicit recipient/project basis, not the funder's name or a California default. Global federal/international expansion is separately planned in `docs/FUNDING_GLOBAL_PLAN.md`. |
| Policy | `framework/src/california/policy.md`; `framework/src/components/policy.js`; `site/data/california/dtsc_timeline.json` and `opc_actions.json` | Timeline `entries[]` with source/caveat/order; OPC strategy/actions/objectives with source and mapping status. California policy copy is also embedded in the page. | 0 published payloads; Norway and Belgium have only unconfirmed `policy` section items. | California-only DTSC and OPC entries cannot be shown as universal policy. Scope attribution, jurisdiction and authoritative status need explicit fields. |
| Related resources | `framework/src/california/resources.md`; `framework/src/components/resources.js`; `site/data/california/linkouts.json`, from `config/linkouts.yml`; further reading is static page copy. | Link-only catalogue: title/name, URL, steward text/description, kind/category, licence and optional local icon. The component intentionally does not mirror or ingest linked data. | 0 published scope payloads; Norway and Belgium have no `resources` section, and a shared global linkout registry is not per-scope evidence. | Separate global resources useful everywhere from resources explicitly relevant to a scope. Keep link-only policy and licensing constraints. |

Supporting facts: `regions/<slug>/region.yml` has `sections[]` with `id`, `title`, `summary`, `needs`, and `items[]`; the public region-page build turns missing config into invite-only placeholder sections. Current `site/data/global/regions.json` rows have `views` and `modules`; `scripts/build_region_routes.py` currently constructs `modules` from California page-file existence only. Worker `submissions` stores pending/approved/rejected region submissions with `stream`, `kind`, plain-string JSON `payload`, decision timestamps and notes. `GET /export/approved` omits ambassador IDs and private identity fields. Neither the submissions table nor registry currently provides a public module-data schema.

## 2. Presence, navigation and rendering rules

1. At build time, create a module payload only from non-empty, validated, public items assigned to that scope. Calculate each scope's registry `modules` from the successfully built payloads, not from hard-coded country lists, works counts, ambassador sign-ups, section existence, or unconfirmed placeholders. Use one module catalogue for the four stable IDs: `monitoring`, `funding`, `policy`, `resources`.
2. At `$0`, every country gets all four module capabilities through the common templates and empty-by-default schemas. This is a template guarantee, not four always-on tabs: only California keeps all four visible regardless of current row count. Every other scope exposes a module when its payload contains at least one publishable item. No supported scope list or country-specific condition is added to source code.
3. Add module entries to the registry row as stable `[label, route]` pairs (labels Monitoring, Funding, Policy, Related resources; routes `monitoring`, `funding`, `policy`, `resources`). Keep the existing row's `views` for standard views. Preserve the live country route design, including `/brazil/`, and use the existing scope shell, switcher, breadcrumbs, tab separator and small-scope single-page behavior. Module views are sections/child routes in that shell; they are not bespoke site chrome.
4. Reuse the existing California modules and components as the interaction and visual baseline. Refactor loading/rendering only behind explicit scope payload adapters; retain California features and URLs. Use the same `--pv-*` tokens, shared shell, accessible labels, table/map controls and responsive behavior everywhere. For a module with no observations but a curated source list, render that source list and state clearly that it is not measured coverage.
5. Keep the scope bar's fail-closed behavior: absent registry metadata means no module tab. A module URL is valid only when its registry entry lists the module and its payload passes validation. A missing, stale or invalid payload must not silently render California data under another scope.

## 3. Region module payload contract

Canonical path: `site/data/<slug>/modules/<module>.json`. Keep these as separate files so module data loads only on its own view. A shared envelope is required for every module:

```json
{
  "schema_version": "scope-module-v1",
  "scope": {"slug": "brazil", "name": "Brazil", "kind": "country"},
  "module": "monitoring",
  "generated_at": "YYYY-MM-DDTHH:MM:SSZ",
  "items": [],
  "provenance": [{"source_id": "stable-id", "name": "Source", "url": "https://example.org/", "checked_at": "YYYY-MM-DD", "basis": "curated|dataset|award|official_record", "citation": "short citation"}],
  "privacy": {"public_only": true, "contains_personal_data": false}
}
```

`items` are public facts, not contributor records. Each item has a stable `id`, display `title`, optional `url`, `jurisdiction` or `geography`, `status` where applicable, and `source_ids[]` referencing envelope provenance. Do not include submitter, ambassador ID, email, ORCID, IP, contact route, private notes, moderation identity, or hidden/private case answers. Public credit is optional and must be an explicit separately approved display field. Validate HTTPS links and escape all displayed text.

| Module | Minimum item fields beyond shared fields |
|---|---|
| Monitoring | `entity_type` (`dataset` or `program`), `steward`, `coverage` (matrix, geography, years, cadence as known), `access_tier`, `license`, `measurement_count` only when an openly reusable source supports it. Sample rows require method, date precision, units, location precision and a row-level source reference; do not emit private coordinates or unlicensed measurements. |
| Funding | `record_type` (`award` or `call`), `funder`, `recipient` where public, `program`, `fiscal_year`, `amount` plus `currency` and source-reported `amount_basis`, `scope_basis` and relevance status. Unknown values stay null; never sum incompatible award bases. |
| Policy | `jurisdiction`, `instrument_type`, `issuing_body`, `announced_date`, `effective_date`, `status_as_reported`, `status_checked_at`, `summary`, `official_url`. Separate enacted/effective/proposed/strategy states and state that listing is not regulation where relevant. |
| Resources | `resource_type`, `steward`, `description`, `license` or `reuse_terms`, `official_url`, optional `icon_path`. Outbound links only; do not fetch, mirror, scrape or quote beyond allowed terms. |

Ambassador path: consume only approved rows from the existing Worker `GET /export/approved` feed; map `region` and allowed `kind` (`dataset`, `policy`, `funder`, `research_network`, plus explicitly allowed link-out kinds) to a module. Merge by stable item ID into `regions/<slug>/region.yml` sections; normalize only public name/URL/description/note fields and preserve source identity/provenance. Convert an item from `to_confirm` to `confirmed` only after the required moderator approval; do not treat `approved` as scientific validation. The region builder validates section/module mapping and schema, emits only confirmed public entries, and records source/approval provenance without submitter identity. Existing region.yml sections are discoverability placeholders, never presence evidence by themselves. Updates and removals must be idempotent and auditable.

## 4. Routes, sitemap and SEO

- Keep `/california/monitoring`, `/california/funding`, `/california/policy`, `/california/resources` and existing IDs. Generate other `/<slug>/<module>` routes from registry module presence and the shared dynamic route templates. Add no module route when the payload is empty or invalid; remove stale generated output when presence disappears.
- Update `scripts/build_region_routes.py`, `framework/observablehq.config.js`, scope templates and the shell from the same generated registry. Route links and the page's current-tab state must agree. Existing Overview/Evidence/Authors/Institutions/Network routes remain unchanged.
- Add only present module pages to `scripts/build_global_seo.py`'s canonical scope URL set and the sitemap. Present, validated module pages are indexable and have a scope-specific title, description, canonical URL and source/provenance links. Do not add empty, placeholder, draft or absent modules to sitemap or internal navigation.
- If a deployed/cached module URL has no current presence, return the site's normal not-found response or a useful Overview redirect; it must not expose an empty indexed page. Any fallback response kept for compatibility must carry `noindex, nofollow`, omit canonical module metadata, and be excluded from sitemap. Existing private tools and preview routes retain their current noindex rules.
- California's four routes remain indexable and preserve their present public content. Shared descriptions must not imply that a global evidence map is complete or that absence means no activity.

## 5. World and continent behavior

World and the six continents keep the same module envelope and UI. Build an aggregate module only from deduplicated child-scope records with valid global/jurisdiction relevance; never concatenate duplicate country copies or infer coverage from a missing child. Use the aggregate's own scope slug, provenance and item counts. A child-only national policy or local program does not become a World record unless it is useful as a global comparative record; retain it in the child scope and optionally show it in a clearly labelled aggregate summary with jurisdiction. Aggregate registry rows gain `modules` only when aggregate payloads exist. The existing `AGGREGATE_VIEWS` standard-view contract is unchanged. California-specific content is not copied into World or North America merely because California is within that aggregate.

## 6. Shippable slices and ownership

Use up to three Codex Luna workers per slice, with the following disjoint file ownership. Each slice is independently reviewable; merge in order because payload validation precedes route exposure. No worker edits files assigned to another worker.

| Slice / worker | Owned files | Acceptance checks and tests |
|---|---|---|
| 1. Payload contract and build (one worker) | `src/atlas/build/scope_modules.py`; `scripts/build_scope_modules.py`; `tests/test_scope_modules.py` | Fixture builds all four module payloads; schema, privacy exclusions, provenance, deterministic output, empty omission, California compatibility and idempotent `--check` pass. Confirm 0 non-California module payloads remains true on current data. |
| 2. Registry and shared shell (up to three workers) | W1: `scripts/build_region_routes.py`, `tests/test_region_routes.py`; W2: `framework/src/components/scope_shell.js`, `tests/test_scope_shell.py`; W3: `framework/observablehq.config.js`, `framework/src/[scope]/monitoring.md`, `framework/src/[scope]/funding.md`, `framework/src/[scope]/policy.md`, `framework/src/[scope]/resources.md` | Synthetic registry fixtures produce exactly payload-backed module routes; tabs, switcher preservation, small-scope behavior, route presence and California's four module tabs pass. Build both `/brazil/` and a module-enabled country; no absent module route is emitted. |
| 3. Module adapters and California parity (up to three workers) | W1: `framework/src/components/scope_module_data.js`, `tests/test_scope_module_data.py`; W2: `framework/src/components/monitoring.js`, `framework/src/components/monitoring_view.js`, `tests/test_framework_monitoring.py`, `tests/test_monitoring_view_runtime.py`; W3: `framework/src/components/funding.js`, `framework/src/components/policy.js`, `framework/src/components/resources.js`, `tests/test_framework_funding.py`, `tests/test_framework_policy.py`, `tests/test_framework_resources.py` | Components request the current scope's payload only, reject wrong scope/schema, preserve California behavior and styling, show scope-aware caveats, escape data, and never imply unobserved absence. Focused component tests pass. |
| 4. SEO, aggregate build and end-to-end gate (up to three workers) | W1: `src/atlas/build/global_seo.py`, `tests/test_global_seo.py`; W2: `src/atlas/build/scope_modules.py` aggregate functions and `tests/test_scope_modules.py` aggregate cases; W3: `scripts/check_scope_modules.py`, `tests/test_scope_module_routes.py` | Sitemap includes only present modules; empty/stale routes are absent or noindex; aggregate deduplication and provenance pass; California live routes and Brazil route smoke pass; full `make test`, Framework build, region-link check, `scripts/build_region_routes.py --check`, and `git diff --check` pass. |

Before dispatch, reconcile the named paths with current tests and move any test ownership as a whole so no two workers touch the same file. If a reused component has no separate view helper as named above, add a new adapter file rather than assigning a file twice. Publish module JSON with the existing scope-data publishing path and its freshness/orphan checks; test a dry run and zero-change replay before any live upload.

## 7. Risks and owner questions

| Risk or question | Proposed default |
|---|---|
| Does a confirmed ambassador link alone make a module present? | Yes only after moderator approval and public schema/provenance validation; confirmation means locally checked, not independently verified science. California remains the explicit all-four exception. |
| How much evidence is required to show Monitoring? | One source/program with an explicit scope basis is enough for a source-list module; show sample-derived measures only when licensed, attributable records exist. Do not label source-list presence as observed coverage. |
| What geographic rule assigns awards and policies? | Require recipient/project geography or explicit legal jurisdiction. Keep ambiguous awards unassigned; never inherit California from funder or author affiliation. |
| Should worldwide resources show in every country's Related resources? | Default no. Keep universal methods/global resources global; include a scope resource only when it has a documented local relationship or the owner marks it as globally relevant. |
| Can policy summaries paraphrase laws? | Use short factual summaries with primary official links and checked dates; preserve proposed/effective distinctions; no legal advice or claim about implementation/effectiveness. |
| Are aggregate module counts additive? | Deduplicate stable records first; report counts by record and source basis. Never sum money across incomparable award definitions or years. |
| Should module payloads enter Git or R2? | Follow the existing scope payload host tier and commit-size policy; module files are small JSON, but preserve R2 pointer/publish ordering and no orphaned live pointers. |
| What happens after moderation rejects or withdraws a public item? | Remove it on the next deterministic build, recompute registry presence and sitemap, and preserve a private audit record only in the Worker. |

## 8. Design gate

Owner review is required only for a material change to the listed defaults, public ambassador-credit policy, source licensing, or the meaning of California's retained features. Otherwise, implement the defaults above. This contract does not authorize implementation or publication.
