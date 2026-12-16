# Decisions

ADR-style decisions belong here with date, alternatives, rationale, and decision
owner. Unanswered items continue to use the defaults in `spec.md` Part G and
remain listed in `QUESTIONS.md`.

## ADR-012 - 2026-11-06 - Dependency-free S3.2 app shell

- **Decision:** Keep the MVP shell as one responsive `site/index.html` with
  native HTML controls and browser `fetch()` calls to the S3.1 JSON contract.
  Persist the Experts filter state in the URL hash, provide keyboard-operable
  tabs and CSV export, and reserve Monitoring and Funding as explicit stubs.
- **Alternatives:** Add a client framework/bundler; ship a Python runtime to
  the browser; omit filters until the Experts task.
- **Rationale:** The existing static Pages artifact can serve the fixture and
  future generated data without a build dependency, while native controls make
  the shell usable on keyboard and narrow screens. Detailed drawers,
  virtualization, maps, and domain-specific tabs remain scoped to S3.3-S3.5.
- **Decided by:** Build agent under the S3.2 contract; owner may revise the
  client design in later MVP tasks.

## ADR-011 - 2026-11-06 - Static site export contract

- **Decision:** Build compact, deterministic JSON from the normalized C3
  tables. Keep filter/list fields in `site/data/index.json`, split complete
  author records into `authors/<author_id>.json`, and publish separate
  institution, GeoJSON map, and year/type/tag aggregate payloads. Record raw
  and gzip byte sizes in `build_metadata.json`.
- **Alternatives:** Ship Parquet to the browser; put every abstract in the
  index; combine all details into one large JSON document; calculate
  aggregates in the client.
- **Rationale:** The split keeps the initial payload within the C5 budget and
  gives S3.2 stable filter/list data while preserving click-time detail.
  Deterministic ordering makes generated site data reviewable and reproducible.
- **Decided by:** Build agent under the S3.1 implementation contract; the
  owner may revise the client contract during S3.2.

## ADR-010 - 2026-11-06 - Guarded daily works refresh

- **Decision:** Schedule `.github/workflows/ingest_works.yml` daily and allow
  manual bounded dispatches. Treat OpenAlex HTTP 429 responses and optional
  per-run credit/USD ceilings as clean deferred outcomes; do not advance the
  high-water mark or generated outputs until a run completes. Commit generated
  outputs only when `ENABLE_DATA_COMMITS` is exactly `true`.
- **Alternatives:** Retry a daily-budget 429 until the job fails; advance state
  after partial pages; commit on every scheduled run; make the guard implicit.
- **Rationale:** OpenAlex's daily budget may be exhausted by the shared
  account/network, and inclusive publication-date rereads are idempotent. A
  visible clean defer preserves resumability while the exact repository guard
  prevents an unexpected write-capable workflow.
- **Decided by:** Build agent under the S2.4 implementation contract; owner may
  adjust the schedule or budget variables later.

## ADR-009 - 2026-11-06 - Deterministic provisional work labels

- **Decision:** Emit a separate sorted `work_labels` Parquet from normalized
  works joined to raw OpenAlex topic metadata. Apply exclusions before core,
  qualified, and tier-2 query rules; use taxonomy seeds and independent local
  matrix facets for provisional multi-label tags.
- **Alternatives:** Infer topic names from normalized IDs alone; drop works
  with missing raw/topic rows; promote the owner-supplied candidate as a
  validated classifier; copy Trendspotter source code.
- **Rationale:** Normalization intentionally retains topic IDs only, so raw
  records are required for display names. Retaining and counting missing joins
  makes coverage visible. The candidate is not validated, and the MIT
  Trendspotter approach was sufficient without copying code.
- **Decided by:** Build agent under the S2.3 implementation contract; owner
  promotion remains outside this task.

## ADR-008 - 2026-11-06 - Separate normalized institution output

- **Decision:** Normalize each S2.1 work object into C3-shaped works,
  authorships, authors, and institution tables under
  `data/processed/normalized/`. Use the reviewed California institution
  registry as the resolved-CA authority, keep unresolved raw institution rows
  with `ca_flag=false`, and derive `ca_led` from the first authorship plus
  `ca_any_author` from any resolved CA affiliation.
- **Alternatives:** Overwrite the owner-reviewed `institutions.parquet`; drop
  unresolved coauthor institutions; infer California membership from raw
  affiliation text alone.
- **Rationale:** The existing registry contains owner-reviewed classifications
  and must remain intact. Retaining unresolved links makes QC visible without
  turning an affiliation-text heuristic into a resolved CA flag. The separate
  output directory supports repeatable live normalization and fixture-based CI.
- **Decided by:** Build agent under the S2.2 implementation contract; owner
  review is not required for this deterministic schema/QC choice.

## ADR-007 - 2026-11-06 - Resumable OpenAlex works ingestion

- **Decision:** Implement S2.1 with year-window backfills and inclusive
  publication-date incrementals by default. Batch California institution IDs
  in groups of at most 100, follow cursor pagination, preserve each response
  as an ignored raw JSON snapshot, and atomically merge a deduplicated
  `data/interim/works_raw.parquet` before advancing the high-water mark. Keep
  `from_updated_date` available as an explicit mode for plans that support
  OpenAlex daily sync.
- **Alternatives:** Use offset paging; overwrite the raw table on each run;
  advance state before the output write; depend on updated-since for every
  account; store response bodies in Git.
- **Rationale:** OpenAlex accepted the bounded publication-date smoke request
  but returned HTTP 429 Plan upgrade required for `from_updated_date` on the
  available free access level. Inclusive date rereads are safe because stable
  OpenAlex IDs are merged idempotently, and atomic output/state writes make a
  failed run resumable.
- **Decided by:** Build agent under the S2.1 implementation contract; the
  owner may enable updated-since after confirming an eligible OpenAlex plan.

## ADR-006 - 2026-11-05 - Lightweight California GeoNames gazetteer

- **Decision:** Build a committed SQLite lookup database from the official
  GeoNames `US.zip` extract, retaining records where `country_code=US` and
  `admin1_code=CA`. Normalize exact names and alternates for lookup, layer a
  small reviewed alias CSV ahead of GeoNames results, and reject an explicit
  common-word ambiguity blacklist before either lookup.
- **Alternatives:** Run GeoNames web-service calls during classification; ship
  a worldwide or U.S.-wide gazetteer; use a full Elasticsearch/Mordecai stack;
  allow all exact place-name matches and solve ambiguity only downstream.
- **Rationale:** The static CC BY 4.0 source is reproducible and avoids an API
  credential/rate dependency in CI. The California subset is adequate for the
  first gate while curated water and regional aliases cover high-value local
  names. Exact blacklisting prevents obvious false-positive geographic gates;
  it remains intentionally narrow so later context-aware work can recover
  legitimate places.
- **Decided by:** Build agent from S1.4 source/license smoke verification and
  acceptance tests. GeoNames attribution remains required for derived data.

## ADR-005 - 2026-11-05 - California land and state-waters geometry

- **Decision:** Use the Natural Earth 1:10m Admin 1 `US-CA` feature as the
  land-only polygon and the official CDFW ds3158 `ds3158_poly` feature as the
  three-nautical-mile state-waters polygon. Store unsimplified geometry as
  GeoParquet for the pipeline and publish a topology-preserving, 0.002-degree
  simplified combined GeoJSON for the browser. Classify land before water at
  shared shoreline boundaries.
- **Alternatives:** Use a Census legal state boundary as the land polygon;
  derive water by buffering a coastline; use CDFW's line-only ArcGIS layer;
  keep the 22 MB full-resolution water geometry as text GeoJSON.
- **Rationale:** A legal state boundary included offshore jurisdiction and
  mislabeled the known one-mile point as land. Natural Earth is public domain
  and follows the coastline, while CDFW's CC BY 4.0 distribution includes the
  polygon it recommends for analysis. GeoParquet retains all 565,997 source
  coordinates compactly; the 306,997-byte browser asset is below the 1 MB cap.
- **Decided by:** Build agent from live source/license verification and S1.3
  known-point acceptance tests.

## ADR-004 - 2026-11-05 - California institution registry and review queue

- **Decision:** Seed institutions with exact OpenAlex
  `geo.region:California`, then explicitly verify and supplement the official
  10 UC campuses, 23 CSU campus records (22 integrated universities), and an
  11-institution major-private default set. Join every known ROR ID to the
  checksum-verified versioned ROR dump. Apply deterministic name/lineage/type
  rules, then `config/institution_overrides.csv`. Rank the owner review queue
  with 10-target OpenAlex `search=plastic` grouped counts; preserve owner review columns on
  reruns and do not treat this heuristic as the later corpus query.
- **Alternatives:** Trust the geographic seed without explicit coverage;
  exhaustively page the mutable ROR API; hand-type all 4,000+ rows; use total
  works rather than a plastics-specific review priority; overwrite the owner
  queue on every build.
- **Rationale:** Live retrieval required 23 supplements to satisfy system
  coverage. ROR v2.15 matched every known ID reproducibly, and the generated
  top-100 queue concentrated human review on the largest broad-query counts.
  The owner reviewed all 100 rows and supplied 22 type corrections. Institution
  types also indicate that `search=plastic` captures non-pollution meanings, so
  its counts remain review heuristics and must not become leaderboard values.
- **Decided by:** Build agent under S1.2; owner completed the top-100 review on
  2026-11-05. Query retuning remains assigned to S1.5.

## ADR-004 — 2026-11-06 — Versioned plastics query rendering and cache identity

- **Decision:** Render the S1.5 OpenAlex Boolean expression from
  `config/queries.yml` structured term lists, percent-encode the complete
  `title_and_abstract.search` filter, and accept a count cache only when both
  `query_version` and `rendered_query` match. Keep the owner-supplied query in
  candidate status until promotion review.
- **Alternatives:** Reuse a flat count cache; duplicate the terms in Python;
  promote the candidate automatically after the first count.
- **Rationale:** Query identity must travel with every estimate so a changed
  term, qualifier, exclusion, or field scope cannot silently reuse old counts.
  The bounded audit found 20/22 sampled matches relevant by title/abstract and
  4/4 literature-informed anchors included, but this is not the later gold-set
  review.
- **Decided by:** Build agent from the S1.5 acceptance run; owner promotion is
  still required.

## ADR-003 — 2026-11-05 — Institution API retrieval and usage accounting

- **Decision:** Use OpenAlex `geo.region:California` to seed California
  institutions and canonical `institutions.id` works filters in batches of at
  most 100 IDs. Use cursor paging for large works pulls. Use ROR v2 single-ID
  lookups to enrich known ROR IDs; use the ROR data dump, not exhaustive API
  paging, if a complete registry is needed. Record every API request and each
  run's aggregate credits and USD cost in the ignored JSONL usage log.
- **Alternatives:** Use the longer OpenAlex filter alias; send larger ID lists;
  use basic paging for large works pulls; build a complete ROR registry by
  paging the API; omit zero-cost ROR calls from usage accounting.
- **Rationale:** Live S1.1 tests found equivalent OpenAlex filter results, a
  hard 100-value OR cap, cursor metadata for works, and ROR's documented
  10,000-result retrieval ceiling and paging consistency warning. One shared
  log makes per-run request volume and paid/zero-cost usage auditable.
- **Decided by:** Build agent from verified API behavior under S1.1.

## ADR-002 — 2026-11-05 — Public GitHub Pages hosting and repository configuration

- **Decision:** Keep `ScottCoffin/CA_Plastics_Research_Dash` public and host it
  with GitHub Actions Pages. Permit guarded automation commits through
  `ENABLE_DATA_COMMITS=true`. Use MIT for source code and CC BY for derived data
  when upstream source licenses allow it.
- **Alternatives:** Keep the repository private and upgrade the GitHub plan;
  use alternate hosting; keep automation commits disabled.
- **Rationale:** Public visibility resolves the Pages plan restriction and is
  the owner's chosen G-7 hosting model. The existing guard keeps write-capable
  automation explicit. Per-source license review remains required before
  publishing derived data.
- **Decided by:** Owner answers in `QUESTIONS.md`, verified 2026-11-05.

## ADR-001 — 2026-11-05 — Bootstrap automation cadence and guards

- **Decision:** Deploy the static `site/` directory with official GitHub Pages
  actions after every main-branch push, by manual dispatch, and daily at 10:15
  UTC. Check for a missed run daily at 11:47 UTC and redispatch when the latest
  run is at least 25 hours old. Make the monthly keepalive commit only when
  `ENABLE_DATA_COMMITS` is exactly `true`.
- **Alternatives:** Deploy only on pushes; use an external watchdog; use a
  third-party keepalive action; allow unguarded automated commits.
- **Rationale:** This implements the Observable and Job_Scraper patterns named
  in the spec while using off-peak cron minutes, least-privilege permissions,
  and no new third-party workflow dependency.
- **Decided by:** Build agent under the S0.2 implementation contract; owner may
  revise the cadence later.

## ADR-013 -- 2026-11-06 -- Bounded client-side Experts rendering

- **Decision:** Keep the S3.3 Experts view dependency-free and virtualize the
  fixed-height list with a 174px row slot and four-row overscan. Load researcher
  detail JSON only after an explicit selection.
- **Alternatives:** Render every author card eagerly; add a client-side query
  dependency; or defer the drawer to a later stage.
- **Rationale:** The S3.1 export already provides deterministic per-author
  documents, so bounded DOM work and lazy fetches meet the MVP performance
  contract without adding bundle or license cost.
- **Decided by:** Build agent under the S3.3 task contract; revisit if the
  full-data performance ladder in S3.6 shows the static export exceeds budget.

## ADR-014 -- 2026-11-06 -- Dependency-free Institutions map and leaderboard

- **Decision:** Derive institution metrics from the shared slim work index,
  counting only `plastic_related === true` works. Render all qualifying
  institutions in a type-filterable leaderboard with all-time and latest-five-
  year counts, and draw a small SVG sparkline from the indexed work years.
  Render California institutions with coordinates in a client-side grid-
  clustered map; marker and leaderboard actions write the existing Experts
  institution hash filter.
- **Alternatives:** Publish a second institution metrics payload; rank by the
  broad S1.2 `search=plastic` heuristic; add a third-party tile/map runtime.
- **Rationale:** The S3.1 index already contains deterministic work and
  institution joins, so deriving metrics avoids duplicated state and preserves
  the warning that provisional labels describe volume, not quality. A
  dependency-free schematic avoids tile-provider terms and network failures in
  the static MVP while retaining a clear path to a richer map in S3.6.
- **Decided by:** Build agent under the S3.4 task contract.

## ADR-015 -- 2026-11-06 -- Continuous execution through atomic checkpoints

- **Decision:** Replace the mandatory fresh-session boundary with an atomic
  roadmap checkpoint. A continuous chat or Goal-mode run may complete multiple
  tasks sequentially, but every task retains its own acceptance, B4 updates,
  narrow commit, and push before the next task begins.
- **Alternatives:** Require a human to start a fresh chat after every task; or
  allow one long unstructured implementation spanning multiple roadmap items.
- **Rationale:** Durable checkpoint files and automatic context compaction make
  repeated human restarts unnecessary, while task-scoped verification and Git
  boundaries retain the protections that motivated the original protocol.
- **Decided by:** Owner authorization to establish continuous orchestration.

## ADR-016 -- 2026-11-06 -- Luna-first bounded task-agent delegation

- **Decision:** When a selected route or explicit instruction authorizes task
  agents, use Luna roles by default and send a file-scoped context capsule.
  Escalate to a higher-intelligence executor only for a documented exceptional
  difficulty or risk.
- **Alternatives:** Delegate every task at the main agent's intelligence level;
  or give each worker the repository's full documentation and history.
- **Rationale:** Bounded Luna assignments minimize repeated context ingestion
  and token use while retaining an explicit escalation path for rare work that
  needs stronger reasoning.
- **Decided by:** Owner instruction during continuous-goal setup.

## ADR-017 -- 2026-11-07 -- Defer browser database escalation until representative performance evidence

- **Decision:** Keep the static JSON implementation and do not add DuckDB-Wasm
  based on the four-work fixture. Keep S3.6 unchecked until C5 is measured on a
  representative export.
- **Alternatives:** Add DuckDB-Wasm based on the remote count estimate, or treat
  fixture timing as full-corpus evidence.
- **Rationale:** Fixture payload and response times pass C5, but the fixture is
  not representative and the 98,118 S1.5 count is not downloaded data. An
  authorized export requires owner query review first.
- **Decided by:** Build agent under the S3.6 partial evidence checkpoint.

## Add-on A1 open conflicts (L3 register)

### Add-on A1 C1

- **Conflict:** Base S3.2 single-file vs. Framework
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Decided by SPK-3. If Framework is chosen, S3.2 is implemented in it (guardrails in AT-5); the single-file app is the documented fallback
- **Status:** Open
- **Affected base tasks:** S3.2–S3.5

### Add-on A1 C2

- **Conflict:** R vs. Python runtimes
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** R is confined to one monthly job (AT-7); interface is CSV/Parquet. Bibliometrix has 34 imports including igraph, shiny, plotly and tidytext 3, so cache packages (setup-r-dependencies caches the library 4). Drop R if gate G-R fails
- **Status:** Open
- **Affected base tasks:** S11.2

### Add-on A1 C3

- **Conflict:** Schema mismatch
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Bibliometrix expects WoS-style tags. Its README says convert2df can take OpenAlex JSON/XML objects via openalexR 5, but its vignette lists no OpenAlex source 6. Build an adapter from our Parquet; skip analyses needing parsed cited references
- **Status:** Open
- **Affected base tasks:** S11.2

### Add-on A1 C4

- **Conflict:** Two sets of counts
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Counts come only from DuckDB (AT-3). R may output structure (clusters, curves), never counts shown to users
- **Status:** Open
- **Affected base tasks:** S3.1, S11.2

### Add-on A1 C5

- **Conflict:** Licences vs. base G-7 (MIT)
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Bibliometrix is GPL-3 per CRAN 7 and DESCRIPTION 3 though its README says MIT 5. Treat as GPL-3: separate process, no code copied. Others are permissive: openalexR MIT 3, Mosaic BSD-3 3, VOSviewer Online MIT 8, Framework ISC 9, ASReview Apache-2.0 10
- **Status:** Open
- **Affected base tasks:** S3.2–S3.5, S11.2

### Add-on A1 C6

- **Conflict:** DESTINY code
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Excluded: its UI is AGPL-3.0, Keycloak-gated and API-backed 11; its updater is FastAPI, PostgreSQL and Azure Blob Storage 12. Ideas only (bit-masks, compact payloads, human-over-model precedence)
- **Status:** Open
- **Affected base tasks:** S3.6

### Add-on A1 C7

- **Conflict:** Two DuckDB-Wasm builds on a page
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Framework's SQL blocks use DuckDB-Wasm 1.29.0, aligned with DuckDB 1.1.1, not changeable for SQL blocks 13. One DuckDB stack per page; CI Parquet must be readable by it (SPK-2)
- **Status:** Open
- **Affected base tasks:** S3.2-S3.6

### Add-on A1 C8

- **Conflict:** ASReview vs. S4.2 test set
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Active-learning ranking biases a labelled set. Use ASReview (active-learning screening with a Simulate mode 14) for training-pool labelling only; the frozen test set is drawn separately at random, stratified, and never ranked
- **Status:** Open
- **Affected base tasks:** S4.2, S4.3

### Add-on A1 C9

- **Conflict:** Base C5 "Explore only if needed" vs. add-on Explore page
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Explore (AT-6) is optional and lazy-loaded; the main page never loads WASM
- **Status:** Open
- **Affected base tasks:** S3.6

### Add-on A1 C10

- **Conflict:** API budget
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Only ingestion calls OpenAlex. Institution rankings in steady state are computed from local tables, not group_by calls
- **Status:** Open
- **Affected base tasks:** S1.1, S1.2, S2.1–S2.4

### Add-on A1 C11

- **Conflict:** OpenAlex changes under you
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Archive own releases: each quarterly public snapshot "replaces the bucket contents in place" 15
- **Status:** Open
- **Affected base tasks:** S10.3

### Add-on A1 C12

- **Conflict:** Maps vs. facets
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** A VOSviewer iframe cannot share state with facets; pre-render maps per tag × year slice
- **Status:** Open
- **Affected base tasks:** S3.6, S11.2

### Add-on A1 C13

- **Conflict:** Per-entity pages
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Framework parameterized routes create one file per parameter value 16. Don't generate per-researcher pages: Pages has a 10-minute deploy timeout 17 and Cloudflare Pages a 20,000-file limit 18. Use JSON shards + a detail drawer
- **Status:** Open
- **Affected base tasks:** S3.1, S3.2–S3.5

### Add-on A1 C14

- **Conflict:** Heavy work in the site build
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** Framework loaders run at build time, only if the output is referenced and not cached 19. Pipelines run outside the build; loaders only read artifacts
- **Status:** Open
- **Affected base tasks:** S3.1, S3.2–S3.5

### Add-on A1 C15

- **Conflict:** Nondeterminism
- **Rule text (copied verbatim from docs/add_on_spec.md §6):** UMAP/BERTopic: fix random_state (BERTopic's example sets one 20), store coordinates per release, recompute quarterly
- **Status:** Open
- **Affected base tasks:** S10.3, S11.2

## ADR-A2-OWNER: Add-on A2 owner determinations (2026-11-09)

- **Context:** `docs/add_on_spec_2.md` (Add-on A2) records owner determinations
  dated 2026-11-09 and says they are logged in `docs/DECISIONS.md`. This repo's
  decision log is `.agent/DECISIONS.md`; this entry is that log.
- **Decision (copied from the A2 preamble, [OWNER] where marked):**
  - ToMEx DOI list comes from PSSDplusplus dataset `tomex2` (column `DOI`
    [OWNER]); scope is the aquatic-organisms database; ToMEx 3.0 is added later.
  - The Minderoo Plastic Health Map is not included anywhere (EAT-8).
  - Regional Water Board boundaries come from the hosted feature service (A2 §4),
    treated as openly licensed with a mandatory accuracy disclaimer [OWNER].
  - Plastic Pollution Coalition / Global Plastic Laws is link-only; no
    integration and no outreach [OWNER].
  - The Solutions-track policy panel (EM-17) and DTSC timeline (EM-18) are included.
  - The link-out launch set (A2 §8, LO-1..LO-12) is accepted.
  - Block D covers DTSC's narrowed categories plus the broader initial list; the
    ten added ledger rows (N1.9–N1.11, N2.8–N2.10, N4.5, N4.6, M4, M5) are included.
  - The August 2026 SFEI report (#1289) is the canonical Monitoring Strategy [OWNER].
- **Consequence:** A2 replaces base S11.2 with EM-8 and extends S4/S5 with new
  label fields. It reuses A1 AT-3, AT-4 and AT-10 without changing any A1 gate.
- **Decided by:** Owner (Scott Coffin), recorded at A2 integration.

## Add-on A2 open conflicts (register)

Resolution text is copied verbatim from `docs/add_on_spec_2.md` §2. Each entry is
an adopted rule that downstream EM tasks must implement; status stays Open until
the implementing task's acceptance passes.

| ID | Issue | Resolution (verbatim) | Implementing / affected tasks | Status |
|---|---|---|---|---|
| A2-C1 | discipline overlaps study_type = method_development | discipline = topic (multi-label); study_type = design (single). Report collinearity. | EM-1, EM-4; S5.5 | Open |
| A2-C2 | Base matrix ≠ framework compartments | Add compartment[], waterbody_type[]; map matrix in taxonomy.yml. | EM-1; S7.3 matrix field | Open |
| A2-C3 | Base size_class is on samples only | Add works-level size_class[] (§4). | EM-1, EM-4 | Open |
| A2-C4 | Base S7.5 gaps heatmap overlaps V-9, V-2 | Keep S7.5; share one heatmap component. | S7.5, EM-8, EM-9, EM-11 | Open |
| A2-C5 | Base S11.2 | Replaced by EM-8. | S11.2 → EM-8 | Open |
| A2-C6 | A1 C12: iframes cannot share facet state | Client-side bit-set facets (AT-4). | AT-4, EM-5 | Open |
| A2-C7 | Gold-set load (κ ≥ 0.7) | Extend existing gold works (EM-3); weak fields ship "experimental". | EM-3; S4.2, S4.3 | Open |
| A2-C8 | Source text reuse | Paraphrase, short quotes, links. The Monitoring Strategy states image permission only (one-time use in this publication only 4); no text licence was found. | EM-1, EM-11, EM-14 | Open |
| A2-C9 | Monitoring Strategy excludes drinking water | Block X extension rows. | EM-1, EM-11 | Open |
| A2-C10 | Regional layer has no licence text in its metadata | Owner-determined open use plus disclaimer (§4). | EM-2, EM-9, EM-14; REUSE.md | Open |
| A2-C11 | ToMEx loads in R (A1 allows R only if gated) | EM-15 is a one-off owner-run export; R is not added to CI. | EM-15; A1 C2/SPK-5 unaffected | Open |
| A2-C12 | source_category explodes with DTSC products | Coarse source_category plus rule-based product_type[] (§4). | EM-1, EM-4 | Open |
| A2-C13 | Several microplastic and nanoplastic definitions in play | Definitions crosswalk in METHODS (§4). | EM-14; docs/METHODS.md | Open |
| A2-C14 | DTSC sub-rows vs works tagged only at parent level | group_id column and parent product_type values (§6.3). | EM-1, EM-11 (EAT-11) | Open |
| A2-C15 | Many keyword flags with unknown precision | Each flag gets a spot-check in EM-4; rows relying on weak flags stay low rule confidence. | EM-4, EM-13 | Open |

## ADR-DEFAULTS-2026-11-09: Owner accepts all pending defaults

- **Decision:** The owner accepted the stated default for every open question
  with a pending answer: S1.5-A, S7.3-A, A1-D1..D7, A2-D1..D11 and A2-INT-1..3
  (`.agent/QUESTIONS.md`). G-6 keeps its existing owner pointer.
- **Consequences:** A1-D1 ("L0 + L1 now; L2 after spikes; L3 optional") makes
  SPK-1..SPK-4 eligible now; AT-4, AT-5, AT-6 and AT-11 follow their spike gates
  (G-HOST, G-PARQ, G-SHELL, G-FACET). L3 tasks (SPK-5, SPK-6, AT-7..AT-10) stay
  optional and gated. S1.5-A and S7.3-A defaults keep the query candidate inactive
  and SF Bay / 5 Gyres data unpublished. A2 levels E0-E3 are adopted (A2-INT-3).
- **Decided by:** Owner instruction, 2026-11-09.

## ADR-SPK-AUTH-2026-11-09: Owner authorizes the L2 spikes

- **Decision:** The owner authorized SPK-1..SPK-4 to add spike dependencies
  (DuckDB-Wasm, Mosaic, Observable Framework and Node tooling) and to run live
  hosting tests (Pages deploy of synthetic Parquet, Cloudflare R2), 2026-11-09.
- **Guardrails:** Spike dependencies stay isolated (a `spikes/` workspace or dev
  extras), not runtime dependencies of `site/` until the gate decision lands.
  Synthetic test files above 25 MB are generated at deploy time, never committed.
  R2 needs owner-side Cloudflare account steps (bucket, custom domain, CORS);
  the agent never handles Cloudflare credentials.
- **Also recorded:** EM-1-A approved (`guide_v2`); A2-D11 confirmed (CDFW ds3158).

## ADR-AT1-V31-2026-11-11: Promote query v3.1; CA-only experts; reviewed grant relevance
- Context: owner labels showed v3's additions were 53.1% precise (overall ~77.5%, below v2's
  82.8%). Clause attribution located the noise (trash, bioplastic, LCA, litter, single-use).
- Decision: promote the tightened `plastic-v3.1` (est. ~83.8%, no v2-relevant loss) by the
  rule "precision >= v2 and no relevant v2-labelled work lost". The Experts list holds
  authors with at least one CA-affiliated authorship (spec A3.1). Grants count as plastic-related
  on a short-title match or a reviewed label; abstract-only mentions default to false.
- Consequences: a full backfill replaces v2 rows; grant labels from the Haiku review await
  an owner spot-check (QUESTIONS GRANT-REL).


## ADR-S21B-2026-11-11: OpenAlex daily budget, owner labels in the pipeline, assisted work relevance
- **Context:** The v3.1 backfill as written would have fetched only 1950 (end year defaulted to the start year) and replaced the table with it, and its per-year windows multiplied 10-credit boolean searches (~3,800 calls, ~3.8 USD). Owner audit labels never reached the export, so 62 owner-rejected works were live. The owner set a standing rule: OpenAlex may run up to the free USD 1.00/day limit.
- **Decision:** (1) `config/budget.yml` abort threshold 0.95 USD / 9,500 credits (daily ceiling stays 1.00 / 10,000). (2) Backfills page one publication-date window per institution batch, 1950..next year. (3) `scripts/build_audit_overrides.py` generates `curation/overrides_works.csv` from the AT-1 audit CSVs: `not_relevant` becomes the new `exclude` override (work removed like a suppression, counted as `works_excluded_listed`), `relevant` becomes `plastic_related=true`. (4) `curation/work_relevance.csv` holds Claude Haiku relevance calls for works the owner has not labelled; the export applies them to `plastic_related` before owner overrides. They never exclude a work. (5) The export recounts `ca_works_count` from curated authorships and redacts email addresses inside abstracts.
- **Consequence:** CA experts drop from 2,121 to 1,982 (authors whose only works were owner-rejected). A full v3.1 backfill costs about 0.05 USD, so no resumable backfill is needed. Abstract publication remains an open question (ABSTRACT-PUB).

## ADR-GRANT-STRONG-2026-11-11: Strong abstract terms decide grant relevance
- **Context:** Reviewing the Haiku grant calls, the owner found most abstract-only grants are relevant: mentions of "plastic pollution", "microplastics"/"micro-plastics" and usually "anthropogenic debris" indicate a plastic-related grant.
- **Decision:** `grant_plastic_decision` precedence: owner decision (`owner_review` confirmed/changed) > core-term title match > strong abstract term (`STRONG_ABSTRACT_RE`; nanoplastics, plastic debris, marine debris, plastic particles and tire wear particles added by the owner the same day) > Haiku call > false. The review app's default view lists only pending grants the rules do not settle.
- **Evidence:** 41/41 strong-term grants already reviewed by the owner were relevant; the rule flips 93 grants to plastic-related and leaves 40 pending grants for the owner.

## ADR-GRANT-SECTORS-2026-11-11: Recipient sectors and funder agencies for the funding visualizations
- **Context:** The owner asked for a Sankey of funders, recipient institutions grouped by sector (academia, nonprofit, JPA, government, industry) and topics. `institution_type` was unknown for 484/524 grants and funder names were inconsistent (NSF vs National Science Foundation; NOAA under Department of Commerce).
- **Decision:** `config/grant_sectors.yml` + `atlas.build.grant_sectors` add `sector`, `sector_detail` and `funder_agency` at export (names > ordered regex rules > registry type). Current split: academia 405, nonprofit 52, industry 35, government 20, individual 6, JPA 4, unknown 2. Visualizations default to award counts because amounts are not comparable across sources.

## ADR-OA-FALLBACK-2026-11-11: Fallback OpenAlex key; whole-record plastics citations
- **Fallback key (owner rule):** when the primary free account returns a non-burst HTTP 429 (daily allowance exhausted), `_request_json` switches to `OPENALEX_API_KEY_ALT` (local `.env` alias `OPEN_ALEX_API_KEY_ALT`) for the rest of the process; the budget guard scales its per-account ceilings by the number of keys. CI needs the repository secret `OPENALEX_API_KEY_ALT` (owner action).
- **Plastics citations:** the Experts share compared corpus-only plastics citations with career citations and understated specialists (Rochman 42% vs 98.7% whole-record). `scripts/fetch_author_metrics.py` now counts each author's plastics works and citations across their whole OpenAlex record with the active query (incremental, 25 authors per batch; full pass 952 credits). Export field `plastic_basis` says which basis applies.

## ADR-GATES-2026-11-11: Owner clears the A1 L3 gates, defers AT-5/AT-6, sets gold-set labelling
- **AT-5/AT-6 (Observable Framework shell, Explore page):** deferred; the static site is kept. AT-4 targets the existing pages.
- **L3 tasks approved:** SPK-5/AT-7 (bibliometrix, R outside CI), SPK-6/AT-8 (maps), AT-9 (embedding map and taxonomy QA, after S5), AT-10 (release pipeline).
- **Gold set (G-10 revised):** the owner labels the S4.2 sample; a Claude reviewer independently double-labels 20%. Reported kappa is owner-vs-model agreement, disclosed in METHODS; the owner adjudicates disagreements.
- **Abstracts:** kept in public per-author JSON (emails redacted); AT-4 public Parquet stays abstract-free as A1 specifies.

## ADR-FRAMEWORK-REVISIT-2026-11-11: Observable Framework migration deferred, with automatic revisit triggers
- **Context:** SPK-3 (2026-11-10) chose Observable Framework 1.13.4 as G-SHELL when the site was a fixture shell. By 2026-11-11 the hand-built static site covers Experts, Institutions (interactive map), Monitoring, the institution evidence map (`site/sem.html`) and the grants Sankey suite (`site/grants.html`), within C5 budgets (initial payload ~465 KB gzip, expert filtering ~5.5 ms). The owner deferred AT-5/AT-6.
- **What Framework would buy:** (1) build-time data loaders, so Python/R/SQL (AT-3 DuckDB, AT-7 bibliometrix) feed pages directly; (2) Observable Plot + reactive Inputs instead of hand-written SVG charts and wiring; (3) one small Markdown page per view instead of one large `index.html`, which matters for the many Add-on A2 views (EM-5..EM-12); (4) DuckDB-Wasm/Parquet integration for client-side SQL when JSON payloads get too large (AT-4 facets); (5) per-page code splitting, theming/dark mode and search.
- **Costs:** a Node build step in CI; rewriting five working, tested pages; regression risk; no current performance need.
- **Revisit triggers (checked on every CI run by `scripts/check_framework_triggers.py`, which emits a GitHub `::warning::`):** T1 exported works > 10,000; T2 initial payload > 1.5 MB gzip (half the C5 budget); T3 any of EM-5..EM-12 started or done (A2 visual build-out); T4 `site/index.html` > 300 KB or more than 6 hand-built pages.
- **Added 2026-11-11:** SEO (S3.8) needs pre-rendered static pages per expert and institution; when S3.8 starts, weigh building those routes in Framework, since static page generation is one of its strengths.
- **When a trigger fires:** reopen AT-5/AT-6 with the owner. Preferred path: build the new A2 pages in Framework alongside the existing pages (incremental), not a big-bang rewrite.

## ADR-CA-INFERENCE-2026-11-11: California inference beyond linked institutions; CA-only public works
- **Context:** Owner forensics on Aleksandra Karapetrova: a 2022 Zenodo poster had no OpenAlex affiliation, and 35/40 sampled Europe PMC CA papers missing from the corpus had a California raw affiliation but no linked institution.
- **Decision:** authorships carry `ca_basis` = registry | raw_affiliation (strict matcher; excludes Baja California and California, PA) | author_carry_forward (no institution and empty/placeholder affiliation, author has a CA authorship within 2 years). Ingest adds a `raw_affiliation_strings.search:California` scope and author-anchored units (25 CA experts per call, kept only when the anchored authorship is unaffiliated or CA). The public export keeps only works with a CA authorship on any basis; other fetched works stay in the corpus.
- **Result:** corpus 1,486 -> 1,896 works; site 1,774 works, 2,422 experts; authorships by basis: registry 3,648, raw_affiliation 917, carry_forward 230. Karapetrova's alpine poster is in.
- **Risk:** carry-forward can misattribute when OpenAlex merges same-name authors; ORCID dated employments (TODO S2.5c) are the planned confirmation.

## ADR-AL-RELEVANCE-2026-11-11: Active learning for work relevance (owner request)
- **Context:** Reviewing >1,000 Haiku relevance calls one by one is too much for the owner, who asked for an embedding/BERT model that recalibrates with their annotations.
- **Decision:** Owner authorizes local sentence-transformers (already installed) and one small open embedding model download, as an optional `ml` extra that CI never installs. Calibrated logistic regression on embeddings is trained on human labels only (AT-1 owner labels + owner app decisions); Haiku calls are only used to find disagreements. Queue = uncertain + disagreements + random audit of confident labels; auto-labels are accepted only when the audit accuracy's Wilson lower bound reaches the target (default 95%, ≥30 audits). Owner confirmed the 95% target (2026-11-11) and asked for a prominent accuracy indicator (audit accuracy + CI vs target, audits needed, CV fit, errors remaining, trend per retrain) to decide when to stop tagging. The S4.2 test split is excluded from training and the queue. Precedence at export: owner > AT-1 overrides > accepted model labels > Haiku. This is the S5.1 relevance classifier's first iteration (SetFit remains the spec's later option).

## ADR-STATE-AGENCIES-2026-11-11: California state agencies differentiated; owner top-100 review restored
- **Context:** Owner: state institutions did not separate CDPH, OEHHA, State Water Board, OPC. 40 CA government institutions were missing from the registry and government defaulted to local-agency; OEHHA/SWRCB/RWQCBs/State Lands have no OpenAlex record (filed under CalEPA or "State of California").
- **Decision:** registry supplement (`scripts/build_institutions.py --supplement-government --reuse-ror-dump`), state/local/federal/county-health name rules, and `config/ca_state_agencies.yml` resolving sub-agencies from raw affiliations into `CAAG-*` institutions (umbrella replaced, no double count). OEHHA 37 and SWRCB 35 works now appear; "State of California" falls 41 -> 5.
- **Recovered loss:** the owner's 2026-11-05 top-100 review (100/100, commit 0cec765) had been overwritten by a blank regenerated file on 2026-11-06 (44166c7). Restored; `write_outputs` now never rewrites a review file that holds owner reviews. AT-2 regenerated from it: owner_reviewed 56, new entrants 47 (SCCWRP and SFEI among them, as A1 expected).
- **Owner confirmed 2026-11-11:** overrides I4210161945 "Department of Health Services" and I4405283712 (CDPH injury-control branch) typed state-agency.

## ADR-OUTREACH-2026-11-11: Expert outreach by owner-sent email
- **Decision (owner):** collect expert emails only from published corresponding-author data and public ORCID records; store them in `data/private/` (gitignored) only; the owner sends mail-merge invitations from their own account; experts submit bio/photo/licence/consent through an owner-owned Google/Microsoft Form; only owner-approved public fields are imported. No automated sending, no robots-disallowed crawling, no guessed addresses; opt-outs honoured permanently. Spec `docs/OUTREACH.md`, TODO S9.6.

## ADR-DUCKDB-2-2026-11-11: DuckDB 2.0.0 as the pipeline engine and G-PARQ writer pin
- **Context:** AT-3 makes DuckDB a pipeline dependency (A1 C4: counts come only from DuckDB). The G-PARQ pin, DuckDB 1.1.1, has no wheel for the project interpreter (Python 3.14). SPK-2 found that DuckDB 2.0.0 + zstd Parquet passes 15/15 checks in both browser engines (wasm 1.29.0 / engine 1.1.1 and wasm 1.32.0 / engine 1.4.3) and is about 10% smaller.
- **Decision (owner, 2026-11-11):** `duckdb==2.0.0` goes in `pyproject.toml` dependencies and `requirements/lock.txt`. The G-PARQ writer pin moves to 2.0.0 with `COPY ... (FORMAT PARQUET, COMPRESSION zstd)` and default row groups.
- **Alternatives:** keep 1.1.1 in a separate Python 3.12 environment (second interpreter in CI, more fragile); pyarrow-only counts (contradicts C4).
- **Consequence:** AT-4 public Parquet uses the 2.0.0 writer. Re-run the SPK-2 browser checks if the wasm pin changes.

## ADR-RELEVANCE-RULES-2026-11-11: Plastisphere topic, always-relevant micro-nano plastics, shared abstracts ignored
- **Plastisphere (owner, 2026-11-11):** its own topic = life living on plastic. Owner decided microplastic effects on soil/other microbial communities and works only about microbes or insects biodegrading plastic do not count. Taxonomy entries may now carry `title_seed_concepts` (title-only matches; `biofilm`, `biofouled`, `rafting`) and `exclude_concepts` (veto). 29 works, 7 grants. Hatched ecotox pink; `topics.js` hatch patterns are per topic (`#atlas-hatch-<tag>`).
- **Micro-nano plastics (owner, 2026-11-11):** always plastic-related, any spelling (`always_relevant_patterns` in `config/queries.yml`, not part of the rendered OpenAlex query). Export precedence: owner review-app decision > curation/AT-1 overrides > always-relevant > accepted model > Haiku > keyword rule. Grant `STRONG_ABSTRACT_RE` and review-app highlighting include it.
- **Mis-attached abstracts (lead, revised after owner report):** OpenAlex attached one teaser-style micro-nano plastics abstract to 10 unrelated PNAS papers (no real abstract exists; Europe PMC has none). `atlas.ingest.abstract_qc.misattached_abstract_ids` flags an abstract shared by >= 3 works with >= 3 distinct DOI roots (version, chapter and `/supp-N` suffixes stripped) and >= 3 distinct title families; normalization blanks it (QC row), and labels, export and the works review app apply the same check. A plain 'shared by >= 3' rule wrongly caught PeerJ supplement records and book chapters. Effect: 1 false positive removed (W3124276284). Export now also prunes author files not written in the run (171 stale files removed). Upstream fix: owner reports the records to OpenAlex (HUMAN_TASKS).

## ADR-ESCHOLARSHIP-2026-11-12: eScholarship UC evidence as a California basis
- **Decision (owner, 2026-11-11):** leverage eScholarship's UC affiliation evidence. eScholarship's public GraphQL API (`item(id)`, no keyword search; the HTML/OAI site is behind a bot screen) gives each item's units, source and type. `scripts/fetch_escholarship_items.py` writes `data/processed/escholarship_items.parquet` with `ca_evidence`: `etd` (UC thesis), `uc_oa_policy` (UC open-access-policy deposit), `uc_unit` (campus/department series) or `journal_only` (UC-hosted journal: authors anywhere, no evidence), and campus ids via unit parents. Never requests emails.
- **Use:** normalization basis `escholarship`: every work with etd/uc_oa_policy/uc_unit evidence is California research (work level); author level for the sole author of a UC thesis, or a co-author already California-based elsewhere whose name matches an eScholarship author. `scripts/ingest_escholarship_works.py` adds query-matching eScholarship works with such evidence (19 on 2026-11-12). Candidates come from OpenAlex (source S4306400115) via `scripts/audit_escholarship_openalex.py` (20 credits).
- **Limits:** 2 s spacing drew a 403 block after ~120 requests on 2026-11-12; the fetcher now spaces 5 s, stops on 403/429 and resumes from cache (66 of 214 items fetched; 148 pending).

## ADR-GOLD-NEGATIVES-2026-11-11: Negative gold works need no further labels; open design labels
- **Decision (owner, 2026-11-11):** a gold work marked `plastic_related=false` needs no other input. The review app hides CA sampling, design and domain tags for it and saves them blank. `atlas.nlp.annotation` accepts blank `ca_sampled`/`study_type` on negative rows (still validated if given) and still requires both on positive rows.
- **Scoring:** `atlas.nlp.eval` scores `ca_sampled` and `study_type` only on gold rows with `plastic_related=true` (`POSITIVE_ONLY`); predictions on negative gold works are not checked or scored for those fields. The derived CA-plastic flag already requires `plastic_related=true`, so the G-9 `ca_sampled=yes` targets are now measured on plastic-relevant works.
- **New design labels (owner):** the app offers "+ Create a new design label"; a typed label is saved in snake_case and offered for later works (read back from the sheet). `study_type` was already open vocabulary in the importer and evaluator. Domain tags stay a closed list (`DOMAIN_TAGS`).
- **Display:** the app shows authors, journal, year and a DOI link (OpenAlex link when there is no DOI); `load_works` reads them from `works.parquet`, `authorships.parquet` and the raw OpenAlex fallback.

## ADR-GOLD-EVAL-SET-2026-11-11: Owner gold labelling limited to the 150-work evaluation set
- **Context:** the S4.2 sample is 580 works (dev 75, test 75 random + 80 leak-check, train 350). The owner was re-judging works already decided in the AT-1 audit (46 of the 150 dev/test pool works) and asked how many labels a Haiku test needs.
- **Decision (owner, 2026-11-11):** the owner labels only the evaluation set (split dev/test, role pool; 150). Haiku was not tuned on dev, so all 150 are held out for Haiku (95% CI half-width about 0.05 at p near 0.9, about 0.07 at 75); trained models report the final number on the 75 test works only (F3). Train works get no owner gold labels (S5.0 active learning supplies training labels). The 80 leak-check works are labelled for relevance and CA sampling when S5.7 runs.
- **Prior decisions:** AT-1 audit calls (`overrides_works.csv`: `plastic_related=true`, or `exclude=true` with reason `not_relevant`) are pre-selected in the app, never auto-saved: the one overlap labelled so far reversed an audit `not_relevant`. Works-review-app decisions (`work_relevance.csv` confirmed/changed) were made with Haiku's call visible, so they are not pre-selected and are relabelled blind.
- **Consequence:** rare design classes and domain tags will have small support; they are reported with CIs and stay experimental under the per-tag rule.
- **Superseded in part (2026-12-16):** the 350 train works are now labelled too (ADR-CA-GOLD-AI-DRAFT-2026-12-16), because the publication gate needs the whole 500-work pool.

## ADR-EXPERT-METRICS-2026-11-12: Expert page, primary affiliation, citation histogram, m-quotient, rising score
- **Owner request (2026-11-12, after H7):** full-page expert views; primary affiliation(s) instead of co-authors' institutions; citations-per-year histogram with plastics citations coloured separately; sortable/filterable publications with clickable topic tags; Experts default sort by plastics citations; a way to find up-and-coming researchers; the m-quotient.
- **Data:** `scripts/fetch_author_metrics.py` also stores OpenAlex `counts_by_year`, `last_known_institutions`, `affiliations` (the author's own) from the existing `/authors` calls; plastics citations received per year (sum of the whole-record plastics works' `counts_by_year`); works per publication year by `group_by=publication_year` (1 credit per author, refreshed every 180 days).
- **Definitions** (`atlas.build.expert_metrics`): histogram = last 10 years (works' `counts_by_year` covers only ten years, so the plastics series is complete only there). m-quotient = h-index / max(1, build year − first publication year), first year = earliest year with ≥ 2 works in it and the next 5 years (skips isolated misattributed early works; single-work authors use their one year). Rising score = least-squares slope over the last 5 complete years of the expert's share (%) of all exported experts' plastics citations per year (normalizing by the yearly field total removes field growth); scored only with ≥ 10 plastics citations in the window; `rising_pct` = percentile among scored experts. Early career = first publication ≤ 10 years before the build year. "Find up-and-coming researchers" = early career + sort by rising score. Primary affiliation = OpenAlex last-known institutions, else the institution(s) the author used most in their latest Atlas year.
- **UI:** `site/expert.html#author=<id>` (full page; helpers in `site/assets/expert_page.js`, shared with the drawer histogram). Drawer affiliation history now lists only the author's own affiliations. Open question RISING-METRIC records the default.

## ADR-UNSURE-SEM-2026-11-12: Owner-unsure grants are not plastic-related
- Owner answer UNSURE-SEM: "Unsure" in the grant review app sets `plastic_related=false` (was: Haiku's value). No rows were unsure when applied.

## ADR-AT11-WINDOW-2026-11-12: Daily works pull capped at yesterday UTC
- Owner answer AT11-WINDOW: `run_daily_works.py` passes `publication_date_cap` = yesterday UTC; `ingest_live` adds `to_publication_date` to backfill and incremental windows. `--no-date-cap` overrides.

## ADR-CA-CARRY-ORCID-2026-11-12: ORCID contradiction drops a carry-forward
- Owner answer CA-CARRY-ORCID: normalization skips an `author_carry_forward` authorship when the author's ORCID record (committed `data/processed/orcid_profiles.parquet`) has dated employments and none in California covers the work year (±1, `atlas.ingest.orcid.classify_carry_forward`). QC reports the dropped count. Missing file = previous behaviour.

## ADR-EM5-FRAMEWORK-2026-11-12: Observable Framework before the evidence map
- Owner answer EM5-FRAMEWORK: migrate to Observable Framework (AT-5 shell, static routes; also serves S3.8 SEO) before EM-5. Supersedes the "incremental hand-built" preference in ADR-FRAMEWORK-REVISIT-2026-11-11. AT-5 is now eligible; installing `@observablehq/framework@1.13.4` (G-SHELL pin) needs the owner to approve the npm install (HUMAN_TASKS H14). New pages built meanwhile (`site/expert.html`) keep plain JS helpers in `site/assets/` so they port as Framework components.

## ADR-OUTREACH-EMAILS-2026-11-12: Emails allowed only in data/private/
- Owner answer OUTREACH-EMAILS: expert emails may be stored only in gitignored `data/private/`, only for owner-sent outreach (S9.6). Committed tables and public payloads stay email-free (normalization redaction unchanged).

## ADR-AT5-SHELL-2026-11-12: Framework app beside the classic site, lift-and-shift ports
- **Context:** owner chose the Framework migration (ADR-EM5-FRAMEWORK-2026-11-12) and asked to avoid regressions.
- **Decision:** `framework/` builds to `dist/`; the deploy copies it to `site/app/` (best-effort step, so a failed Framework build never blocks the classic deploy). The classic `site/` stays the live root until the owner approves the switch after a parity review (H16). Tabs are ported lift-and-shift (same markup, scoped CSS, same logic as ES modules, DOM-free helpers tested in Node), not rewritten in Plot/Inputs; Framework idioms are for new pages (EM-5+). Pages read the classic payloads at runtime from `../data/` (one copy of the data; every page is top-level in `src/`); shared helpers are copied from `site/assets/` at build. No external fonts/CDNs (`globalStylesheets: []`). `npm audit` findings are build-time only; keep the 1.13.4 pin.
- **Switch plan (after H16):** build Framework at the root, move classic-only pages (`grants.html`, `sem.html`, `expert.html`, `status.html`, `feed.xml`, `data/`, `assets/`) alongside, and make `index.html#<tab>?...` redirect to the matching page hash.

## ADR-EM5-SHELL-2026-11-12: Evidence Map shell in Framework; link-out strip rules in the registry
- EM-5 is the Framework page `/app/evidence`, not a classic tab. Filters are the AT-4 bit-set facets (counts = popcounts of build-time bit-sets; EAT-5), hash `#facet=a,b&year_from&year_to&q`. One shared works drawer (`openWorksDrawer`) for every later view. The related-resources strip reads `site/data/linkouts.json`, exported from `config/linkouts.yml`; display rules are `trigger_rules` strings `topic=<tag>` and `default` (other strings are ignored), defaults pending owner question EM5-STRIP. Link-only: names, stewards and descriptions as stated; nothing ingested (EAT-9).

## ADR-UX-SPEC-2026-11-12: Owner UX remediation spec integrated as UX-0..UX-25
- Owner spec `docs/EM_spec.md` (UX/UI remediation from a text walkthrough of the live site) becomes TODO section "UX". A browser audit (Playwright + axe-core 4.10.3 + Lighthouse 12.8.2, 2026-11-12) was added as its Section 1A: it confirmed the broken "Classic site" link and the internal vocabulary, refuted the broken expert-profile links and the stuck loading text, and added UX-21..UX-25 (template lang/viewport, contrast, headings, Monitoring CLS, mobile).
- The spec's branch-per-PR rule and `.agent/handoff.md` append are replaced by this repo's checkpoint protocol (commit on main as `UX-<n>: ...`, HANDOFF overwritten). Spec decisions UXD-1..8 plus UXD-9 (CI audit tooling) are QUESTIONS rows with defaults in use.
- Framework 1.13.4 template limits (no `<html lang>`, `maximum-scale=1`, header links outside the app root rewritten to `./`) are fixed by `framework/scripts/postbuild.mjs`, run by npm's postbuild hook; revisit when upgrading Framework.

## ADR-REL-1-2026-11-13: Public views use resolved plastic relevance; title-only rescue patterns; tier-2 survives low-confidence Haiku "false"
Context: a Neolithic pottery paper (OpenAlex matched a withheld abstract on "microfibers") showed on the Evidence map although the rule and Haiku labels said not plastic-related; the map ignored `plastic_related`. Decision: every Evidence map view uses only `plastic_related === true`; `title_relevant_patterns` (title-only, 100% precision on export titles) sit at the always-relevant precedence; `relevance_policy.tier2_survives_low_confidence_false` keeps rule chemicals-in-plastics hits against pending low-confidence Haiku calls; works ingested outside the OpenAlex query need a Haiku screen before export. Owner decisions still win. Evidence: `docs/RELEVANCE_AUDIT_2026-11-13.md`. Questions: REL-TIER2, REL-TITLE.

## ADR-S3.8-RENDER-2026-11-13: Crawlable entity pages are static Python output at deploy
Decision (lead default, QUESTIONS S3.8-RENDER): `scripts/build_seo_pages.py` writes `/experts/<id>/`, `/institutions/<id>/` and sitemaps into `site/` during `build_deploy.yml` (gitignored, ~10 MB), each linking into the interactive app. Independent of the classic-vs-Framework root switch, so pages are built once. robots.txt allows all crawlers (S3.8-AI default).

## ADR-S9.4-VIEW-2026-11-13: Network page without VOSviewer/sigma.js; networkx local-only for now
Owner asked to start S9.4 before SPK-6. The page is a hand-built SVG over a precomputed seeded spring layout (no new front-end dependency). networkx (spec-named) is not a declared dependency yet, so `site/data/network.json` is rebuilt locally with `scripts/build_network.py` and committed; CI export waits for S9.4-DEP. Revisit when SPK-6 runs.

## ADR-FUNDING-MERGE-2026-11-13: Funding visualizations live in the Framework Funding page
Owner prefers the Framework layout. The grants.html views are ported to `/app/funding` and follow its single filter form; grants.html stays for the classic root until the H16 switch, then becomes a redirect (UX-13).

## ADR-H16-ROOT-SWITCH-2026-11-14: Observable Framework app is the site root
Owner H16 answer (2026-11-13): "Switch to observable framework". Decision: `build_deploy.yml` builds the SEO pages into `site/`, builds the Framework app, then runs `scripts/assemble_site.py --out site` (`atlas.build.assemble`): the Framework build is copied over the classic site, so its `index.html` is the home page; `/app/<page>` (and `/app/`), `grants.html` and `sem.html` become noindex redirect stubs that keep the query and hash (to `/<page>`, `/funding`, `/institution`); the new home page carries the classic canonical, Open Graph and JSON-LD head plus a script that sends classic `#<tab>?<params>` links to `/<tab>#<params>`; `experts/index.html` and `institutions/index.html` stubs cover hosts that serve the SEO folders for `/experts`. `expert.html`, `status.html`, `feed.xml`, `data/`, `assets/` and the SEO pages stay. The best-effort contract is kept: if the Framework build or check fails, the classic site stays the root. `atlas.js` `siteRoot()` resolves `data/` from the root or, for the side-by-side preview, from `/app/`. The header "Classic site" link is removed; sitemap and llms.txt list the root routes. Supersedes the "classic stays the root" part of ADR-AT5-SHELL-2026-11-12; question H16-STUBS records the redirect map.

## ADR-S9.4-SIGMA-2026-11-14: Network page renders with sigma.js; networkx is a dependency
Owner asked for a more interactive network (ipysigma or pyvis; S9.4-DEP "do it"). ipysigma is a Jupyter widget around sigma.js and pyvis emits vis.js HTML; neither fits a static Framework page, so the page uses sigma.js 3.0.3 + graphology 0.26.0 + graphology-layout-forceatlas2 0.10.1 (MIT, Framework `npm:` imports self-hosted at build; the S9.4 spec's named fallback). Positions start from the seeded networkx spring layout in `network.json`; ForceAtlas2 runs only on request. networkx is a declared dependency (`networkx>=3.4`, BSD-3-Clause); the daily ingest rebuilds `network.json`. Supersedes ADR-S9.4-VIEW-2026-11-13.

## ADR-REL-2-2026-11-14: Chemicals-in-plastics works are an auxiliary topic
Owner REL-TIER2 answer (2026-11-13): keep BPA and phthalate studies, tag them as plastic-associated chemicals, and say they are auxiliary with less coverage than particle studies. Decision: the label rule adds domain tag `plastic_associated_chemicals` when the plastic decision tier is `chemicals-in-plastics` (no seed matching); `topics.js` marks it `auxiliary` (grey hatch, dashed italic chip, coverage tooltip); the glossary and the Evidence map carry the disclaimer. Relevance precedence is unchanged (ADR-REL-1).

## ADR-S9.3-BADGES-2026-11-14: Expert badges restate public records only
`site/data/expert_badges.json` (daily ingest): funding = plastic-related grants linked through an OpenAlex award ID on the expert's works, or whose PI name key (first given name + family name, accents folded) matches exactly one expert at a California organisation (question S9.3-NAMES); data stewardship = plastic-related DataCite datasets the expert authored via ORCID, versions collapsed. The page decides "active" from the grant end date. The expertise sentence is a fixed template over top topics and settings; no generated text.

## ADR-VD-SPEC-2026-11-14: Visual design refresh follows docs/VISUAL_DESIGN_SPEC.md ("Pacific Contour")
Owner request 2026-11-14: the Framework site "lacks any meaningful design elements" and should have colour and components that look modern and comfortable. Decision: the assessment and spec in `docs/VISUAL_DESIGN_SPEC.md` (TODO section VD, VD-1..VD-13) are the contract, with `docs/design/style_tile.html` as the binding visual reference for token and class names. Rules: presentation only (as ADR-UX-SPEC-2026-11-12), light theme only (UX-26), no runtime requests to font or CDN hosts (vendored fonts with licences recorded in `docs/REUSE.md`), no new dependencies, Framework stays 1.13.4. Topic colours in `site/assets/topics.js` are unchanged; other categorical sets must pass the dataviz palette validator. The direction extends the classic expert.html profile (deep-teal band, tiles on a mint page). The owner accepted VD-D1..VD-D8 on 2026-11-14.

## ADR-VD4-ICONS-2026-11-15: Complete the stated 24-icon sprite with an Atlas external-link icon
- **Context:** `docs/VISUAL_DESIGN_SPEC.md` and the style tile describe 24 Atlas-drawn symbols, but the binding sprite in `docs/design/style_tile.html` contains only 23 (`i-home` through `i-menu`). Section 8 also requires an external-link icon for Policy sources.
- **Decision (lead default):** preserve the 23 style-tile symbols byte-for-byte and add `i-external`, a matching 24 x 24 line icon, as symbol 24. The focused test locks both the original paths and the unique 24-name set. This resolves the internal count discrepancy without adopting a third-party icon set or delaying eligible visual-design work.

## ADR-NET-1-2026-11-15: Research networks are linked, not mirrored, with an owner disclosure
- **Context:** the owner asked that the UC Davis Land to Sea Microplastics Consortium be linked from the Atlas with its logo. The consortium lists 14 contributors (including the owner); 8 have no Atlas profile yet, and its page is all rights reserved.
- **Decision (lead default, QUESTIONS NET-1-NAME/LOGO/SURFACES):** a registry `config/research_networks.yml` drives a host card (UC Davis), member pointers (institutions of listed contributors), expert badges (only contributors with Atlas profiles, by author_id), link-out LO-13 and SEO `subOrganization`. The roster is not copied; the steward's aim and focus headings are quoted verbatim; the page-title name form is used; the logo is self-hosted (no hotlinking) pending permission; every surface carries the disclosure that the owner is a listed contributor (A2 section 0 rule 7 precedent, LO-8).
- **Consequences:** new contributors appear only when their author_id is added; declining the logo means deleting the `logo` block (the page falls back to text).

## ADR-VD9-PALETTE-2026-11-16: One Okabe-Ito secondary set; six colours where all pairs meet
- **Context:** VD-9 (spec Section 7) needs one secondary categorical set for non-topic categories, validated with the dataviz `validate_palette.js`. The 7- and 8-slot Okabe-Ito sets pass adjacent pairs but fail `--pairs all` (`#7A4E9B`/`#0072B2` deutan ΔE 3.8, normal 14.0), which maps and node-link views need; the first six pass all pairs (CVD warn 7.6, so legends/tables are required). The monitoring map has eight matrices.
- **Decision (lead default):** `framework/src/components/shared/palette.js` is the single JS source. Bars and lines use 7 slots (`SECONDARY`); maps and the network use the first 6 (`SECONDARY_ALL_PAIRS`); everything else folds into one `OTHER` grey `#8a969c`. Monitoring: atmospheric deposition and both snow matrices share one colour as a deposition group (the legend still names each matrix). Funding: the seven listed agencies take the slots in their existing order, the rest fold into Other; Sankey agencies and sectors stay neutral so topics carry colour. Heatmaps: zero = sunken fill, any non-zero count starts at seq-200 (`countFill`), because seq-100 is the deliberate near-zero step that fails the ordinal light-end contrast check (1.15:1).
- **Consequences:** network colours only the six largest communities. The classic `site/index.html` monitoring palette is unchanged (outside the Framework app); the drift test compares matrix keys only.

## ADR-VD25-PLANE-POSTER-2026-11-16: Replace the Pacific Contour look with the Plane Poster world
- **Context:** H25 round 2. The owner asked for an Impeccable-designed intro page as an option. Impeccable's direction round (seed d6d6c0290ca009e1) assigned "The Sorting Tray"; the owner chose the competitive challenger "Plane Poster" (Ikko Tanaka flat-plane posters): California drawn from four flat planes, one per task.
- **Decision (owner, 2026-11-16):** adopt the Plane Poster world site-wide (VD-25). The owner likes the four task colours. The current design is preserved first as git tag and GitHub release `design-pacific-contour-2026-11-16`.
- **Consequences:** `design/tokens.css` and the shell get a new palette and display face (Archivo, self-hosted; no CDN per C5). The colour law binds every page: researchers vermilion, monitoring indigo, funding gold, evidence ink. DESIGN.md is written from the built world at the end of VD-25.

## ADR-CREDIT-2026-11-17: A creator credit replaces the disclaimer and the About disclosure
- **Context:** the footer and About page carried the G-12 disclaimer ("Independent project; not an official OEHHA or State product.") and the EM-14 owner disclosure (Plastiverse co-founder, GOV-B 2026-11-10).
- **Decision (owner, 2026-11-17):** remove both statements everywhere they appeared (Framework footer, About, classic expert/status pages, redirect stubs and the old classic index) and show only "Created by Scott Coffin" linking to https://scottcoff.in (footer and the end of About). Link-out and research-network disclosures on Related resources, institution pages and SEO pages are separate statements and stay. Footer links are larger (1rem; 0.9375rem and may wrap on the narrowest phones).
- **Consequences:** `scripts/check_s3_5.py` now checks the credit; the classic pages' no-external-host tests allow the one outbound credit link; PRODUCT.md Brand Commitments updated. EM-14's disclosure item (A2-D8) is answered by this decision.

## ADR-VD30-MAP-INTRO-2026-11-17: Homepage map intro is a sampled spring, no animation library
- **Context:** the owner asked for the four map planes to start at the page edges and join, and chose the springy option (Motion was proposed). The Visual Design Spec 3.3 limits motion to short hover transitions.
- **Decision (owner request; lead implementation choice):** an owner-approved exception to spec 3.3 for the homepage map only. Motion 14.9.0 (MIT) was built and measured at about 64 KB gzip (motion-dom), which breaks the S3.7/C5 hero budget, so the spring (damping ratio 0.55, 10 rad/s, 1.1 s, 120 ms stagger, small tilt) is sampled in the page and played with the Web Animations API. Plays once per browser session; off under prefers-reduced-motion; any pointer or key input finishes it.
- **Consequences:** no dependency or REUSE entry; transforms only (no CLS); the hero clips horizontal overflow only while the intro runs (the site-search listbox lives in the hero).

## ADR-PLAT2-SPECTRAL-STORY-2026-11-17: Plastiverse Live brand and a scroll-story global landing
- **Context:** the platform pivot (PLAT-1..4) needs a global landing page and a platform-wide look. The owner iterated on Impeccable directions and prototypes during 2026-11-17 and approved the result ("love the concept, finalize it").
- **Decision (owner):** the site is "Plastiverse Live". The Spectral Match direction (seed 2c42143eccc874ce), recoloured by the owner's logo (`src/Plastiverse Live_ From Pollution to Progress.png`), replaces Plane Poster across the platform (ADR-VD25 is superseded once VD-SM ships). The landing is a scroll story after Hartmann, Mennekes and Wagner (2026): a picnic shatters into microplastics, particles become papers and knowledge, a bulb lights, then the real global record (works per year, evidence map, network, world map) and a closing local-knowledge beat with a local-ambassador invitation. Text never overlaps images. Paper first pages are CC BY only, with download stamps removed and credits in the footer.
- **Consequences:** build spec `docs/PLAT_2_LANDING_SPEC.md`; direction contract version 2 in `.impeccable/surfaces/framework-src-index-md.md`; prototype and sources in `.impeccable/sketches/`. New fonts (Schibsted Grotesk, Martian Mono, OFL) are self-hosted. Illustrative beats (evidence counts until PLAT-2b, the network) carry visible labels. Logo variants come only from `src/plastiverse_logo_gen_prompt.md`.

## ADR-PLAT1-LAYOUT-2026-11-17: California under /california/ with a clean break; site/ stays at the root
- **Context:** PLAT-1 frees the site root for the global Plastiverse Live page (PLAT-2). The landing spec reads `site/data/trend_global.json`, `site/data/global/` and `site/assets/landing/`, so the shared data and assets must stay at `/data/` and `/assets/`.
- **Decision:** Framework pages move to `framework/src/california/` and deploy to `/california/<page>`; `framework/src/index.md` is the global page. `site/` is unchanged at the root except the classic profile, now `site/california/expert.html`, and the deploy-built SEO pages, now `site/california/{experts,institutions}/<id>/`. Header, footer and top-nav links are written root-relative (`./california/...`) because Framework re-resolves them per page; `atlas.js` `siteRoot()` climbs one level from `/california/` pages and `pageUrl()` links files in the page's own folder; `postbuild.mjs` `nestAssets` rewrites the config head's `./assets/` to `../assets/` for nested pages (Framework leaves head text alone). Search-index hrefs carry the `california/` prefix. Clean break (owner, 2026-11-17): no redirect stubs; `assemble.py` removes `app/`, `grants.html`, `sem.html`, root `expert.html` and root `experts/`/`institutions/` from the output. The feed stays at `/feed.xml` (frozen ids); its links point at `/california/`.
- **Consequences:** old URLs 404; the owner resubmits the sitemap after deploy (H32). PLAT-3 can add regions as sibling folders (`check_at5.py` `REGIONS`). The sidebar home link is now the global page; "California overview" is the first sidebar entry.

## ADR-PLAT2-BUILD-2026-11-17: Landing build choices that differ from the spec
- **Context:** PLAT-2 ports the approved prototype to `framework/src/index.md` + `components/landing_story.{js,css}` (spec `docs/PLAT_2_LANDING_SPEC.md`). Acceptance (`scripts/check_plat2.py`) and Lighthouse forced a few deviations.
- **Decisions:** (1) `--pv-coral-ink` is #c53e39, not #D9443F (4.06:1 on `--pv-ground` fails AA for 14 px links; #c53e39 gives 4.6:1). (2) The opening shows the offline composed picnic (`picnic_first_paint{,_800}.webp`, `srcset`, `sizes="100vw"`) as the LCP element; the canvas engine loads after `load` + a painted frame + idle, cuts shards in yielded chunks, and takes over on the first scroll. The prototype's item-by-item fade-in on load is dropped. (3) Framework must find static `<img>` files under `src/`, so `framework/scripts/sync_shared.mjs` copies the landing's static images from `site/assets/landing/` into gitignored `framework/src/assets/landing/`; the engine fetches everything else at runtime from `site/`. (4) Bitmaps are decoded with `createImageBitmap` (fetch + blob) to keep decodes off the main thread. (5) The country counts and the world raster refresh in the daily ingest (`build_global_counts.py`, cached 7 days; `build_landing_assets.py --raster-only`). (6) Evidence-grid counts and the network stay labelled illustrative (PLAT-2b gated on H30).
- **Consequences:** same-machine Lighthouse (mobile): landing 85 vs California overview 84 locally; live numbers are checked after deploy. `window.__landingDebug` (visualRects, captionRects, timings) is the test hook for the no-overlap rule.

## ADR-GA-LAYOUT-2026-11-18: Global data app = one shell with a scope ladder
- **Context:** the owner asked for the Global site's interactive app (non-region data) designed with Impeccable on the landing's post-story light look, landing untouched, California deferred. Answers: countries first; views countries + profile, evidence map + trend, experts + institutions, network + works; one shell with a scope switch that regional atlases reuse.
- **Decision:** Impeccable surface round (seed:2fe7429ad86b7253) dealt three structures; the owner locked "Scope ladder" and steered it: the ladder is a sticky breadcrumb bar under the header on desktop (World > continent > country > regional atlas, each step a disclosure; "Find a country" on the right) and a left drawer only on phones; the live California atlas and the Norway atlas in preparation appear inside the map (callouts in open water, coral cells, dashed cell-traced outline) and inside the country table (a coral sub-row under the United States, a dashed badge on Norway) and as the last ladder step; the world map spans the content width. The seven view tabs stay fixed while every view re-scopes; the map's viewBox zooms (450 ms ease-out) on scope changes.
- **Consequences:** prototype `.impeccable/sketches/global_app.html` is the composition GA-2 builds in Framework; VD-SM should reuse this shell for California. Continent totals are sums of country counts (overlapping) and say so. Per-country profiles need PLAT-4 data; the prototype shows honest empty states outside the US, China and Norway.

## ADR-A3-INTEGRATION-2026-11-18: Add-on A3 (BQ tasks) integrated into the roadmap

- **Context:** the owner supplied `docs/add_on_spec_3.md` (Add-on A3: corpus quality, global-denominator trends, collaboration structure, topic evolution, evidence-gap heatmap, Sigma.js views, search vocabulary and taxonomy, terminology, precision-goal-driven labelling; task prefix BQ-). It cites repo facts read on 2026-11-18 and marks drift-prone ones `[VERIFY]`.
- **Decision:** 52 BQ tasks in `TODO.md` section "BQ" (A3 §10 order, with three dependency-driven changes: BQ-S2/S6/S3/S7 come before the BQ-1 module because BQ-1.3 and BQ-1.5 need the anchor sets; BQ-1.2 and BQ-1.6 depend only on BQ-0, so they become eligible early; PubMed stage 2 is the separate ID BQ-S9b). The A3 decision table is copied below as A3-D0..D24 with status; conflicts with repo facts or earlier ADRs are A3-C1..C14; open owner items are QUESTIONS A3-Q1..Q15; owner steps are HUMAN_TASKS H36-H40. `scripts/check_a3_scaffold.py` (CI) asserts every ID exists once and BQ dependencies are listed in order. Quote-verification sources are in `docs/A3_SOURCES.md` (Zotero item and attachment keys).
- **Owner rule (2026-11-18):** for OpenAlex, depend on the repo's verified facts, not on the spec's claims (A3-C1).
- **Pre-checked premises (2026-11-18):** `pmid` is not stored anywhere; the shared OpenAlex client already throttles >5-operator searches and retries their 429 (`atlas.ingest.openalex._throttle`); `requests` is not a dependency; code is MIT (`LICENSE`, ADR-002) and derived data CC BY (`LICENSE-DATA.md`), only the `pyproject.toml` string is stale.
- **Consequence:** the 2026-11-18 handoff queue (PLAT-2b, VD-SM, PLAT-3, PLAT-4) is interleaved with A3 (A3-Q1 default). A3 does not change any A1/A2 gate, the active query, the frozen guide or the gold files.
- **Decided by:** lead at integration; owner decisions marked in the register.

## Add-on A3 decisions (register)

Copied from `docs/add_on_spec_3.md` §3. "Owner" = decided by the owner per the spec; "Proposal" = awaiting owner approval (nothing ships on a proposal).

| ID | Decision | Status |
|---|---|---|
| A3-D0 | Terminology: "Authors", never "Experts" (BQ-R1) | Owner |
| A3-D1 | Engine: Sigma.js + graphology, precomputed layouts; stay on sigma 3.0.3 unless BQ-V.0 requires a change | Owner |
| A3-D2 | Views: Authors, Institutions, Works in the seven-tab shell | Owner |
| A3-D3 | Scope ladder Worldwide > Country > Region; generic subregion schema; California = RWQCB + offshore (A2); Norway subregions open (A3-Q12) | Owner (Norway open) |
| A3-D4 | Pollution-core = v3.1 pollution terms as the starting set (A3 §5.3) | Owner |
| A3-D5 | Label budget: 150 CA-eval + up to 350 global, precision-goal-driven, 350 is a ceiling; needs ADR-GOLD-GLOBAL | Owner (ADR proposed below, A3-Q3) |
| A3-D6 | Second reader: Claude 20% per ADR-GATES, reported as LLM-owner agreement; optional 40-work intra-rater retest stored separately | Owner |
| A3-D7 | Topic series use only owner-approved tags | Owner |
| A3-D8 | Person-level metrics aggregate only; node size = work count | Owner (scope vs existing features: A3-C5, A3-Q2) |
| A3-D9 | New dependencies need owner approval + a DECISIONS entry | Owner. Standing approval 2026-11-18 (A3-Q13): add any dependency a task needs unless it has a major workflow, reusability or security impact; still record each in DECISIONS with licence and pin |
| A3-D10 | Query changes go to candidate plastic-v3.2; promotion by the existing precision rule | Owner |
| A3-D11 | Gold publication: IDs, labels, short excerpts; licence open (A3-Q9) | Owner (licence open) |
| A3-D12 | Lifecycle-and-society scope included with the boundary defaults (bioplastics, packaging, SSbD) | Owner |
| A3-D13 | Tier name `lifecycle_and_society` | Owner |
| A3-D14 | Waste colonialism: topic tag + `analytic_lens[]` facet, explicit framing with quoted excerpt only | Owner |
| A3-D15 | The 13 labelled CA works are checked against A3; lens and centrality default `not_assessed` | Owner |
| A3-D16 | Tier name confirmed | Owner |
| A3-D17 | `culture_media_and_discourse` optional, low weight, outside P1-P6 | Owner |
| A3-D18 | Scope gate loosened via `plastics_centrality`; definition wording is a proposal | Owner (wording: A3-Q5) |
| A3-D19 | No new label budgets beyond the 350 ceiling and the >= 30 reserve | Owner |
| A3-D20 | Lens/tag reconciliation (two new lens values; other candidates folded) | Owner 2026-11-18 (A3-Q7): implement and test now to prevent regression; ship publicly only after approval |
| A3-D21 | Review-derived facets (A3 §5.10.3) are candidates; evidence-quality scores not adopted | Owner 2026-11-18 (A3-Q8): adopt the review-derived facets. Each facet is benchmarked against the reviews' included-study lists (abstract-level matching for now); a facet ships with a clear on-site precision/accuracy caveat, or does not ship if results are truly poor. Evidence-quality scores stay out |
| A3-D22 | BERT-based title classifier is precedent for certification arithmetic only | Owner |
| A3-D23 | PubMed coverage QC: Python port on NCBI E-utilities (ADR-A3-PUBMED) | Owner |
| A3-D24 | PubMed results are coverage against a reference set, never recall | Owner |

## Add-on A3 conflicts (register)

Each row is an adopted rule; status stays Open until the implementing task's acceptance passes.

| ID | Issue | Resolution | Tasks | Status |
|---|---|---|---|---|
| A3-C1 | A3 §0 rule 12 and §5.9 cap agent-written OpenAlex queries at 5 boolean operators, from a 429 seen in a research tool; the repo verified on 2026-11-11 that >5-operator searches are rate-limited to 5 req/s (429 "wait 1s"), cost 10 credits, and are throttled and retried by the shared client. Splitting OR lists breaks count queries (split counts cannot be summed). | Owner 2026-11-18: verified repo facts govern OpenAlex, not the spec. Count queries (PLAT-2b cells, trend, language probe, per-theme counts) stay one fully parenthesised query on the throttled path. Splitting is allowed only for ID retrieval with dedupe by work ID. Any new OpenAlex behaviour is smoke-tested and recorded in `docs/api_notes/` before it is relied on. | BQ-S8, BQ-S2, BQ-S4, BQ-S10, BQ-2.2, PLAT-2b | Open |
| A3-C2 | BQ-V.2 (global ingest) duplicates PLAT-4 | One implementation: PLAT-4 carries BQ-V.2's acceptance (cost estimate first, "unscreened query hits", `ids.pmid`, budget guard USD 0.95/day, no paid filters); BQ-V.2 is checked when PLAT-4 passes. PLAT-4 keeps its PLAT-3 dependency (A3-Q15). | PLAT-4, BQ-V.2, BQ-G3, BQ-S9b, GX-1 | Resolved 2026-11-18 (A3-Q15 split: PLAT-4a raw global fetch early, PLAT-4b partition + publish after PLAT-3) |
| A3-C3 | A3 §0 rule 2 forbids touching VD/PLAT/NOR/MAIL/GA inside a BQ task, but BQ-R1 must change explorer tabs and email copy | BQ-R1 is the named exception: public strings only, no layout change. Run it before VD-SM. | BQ-R1, VD-SM, MAIL-1, GA | Resolved 2026-11-18 (BQ-R1 done before VD-SM) |
| A3-C4 | BQ-R1 asks for /experts -> /authors redirects; ADR-PLAT1-LAYOUT made the root -> /california move a clean break without redirects | PLAT-1's rule covers that move only. BQ-R1 adds redirect stubs for renamed routes; `expert.html`, data keys and file names stay unchanged (A3-Q4 confirmed 2026-11-18). | BQ-R1 | Resolved 2026-11-18 |
| A3-C5 | A3-D8 / rule 8 "no person-level rankings" vs shipped person-level features (m-quotient and rising score on expert pages, ADR-EXPERT-METRICS; GX-SEO top-20,000 selection) | A3-D8 governs new A3 outputs only; owner 2026-11-18 (A3-Q2): keep every shipped person-level feature (m-quotient, rising score, GX-SEO top-20,000). | BQ-3.4, BQ-V.4; ADR-EXPERT-METRICS; GX-5 | Resolved 2026-11-18 |
| A3-C6 | A3 §0 rule 14 (no publisher full text) vs the S6 full-text pipeline | Compatible: S6 already processes only selected copies with CC BY/CC0 evidence (G-8). BQ tasks store no full text; Zotero PDFs are read locally into gitignored `scratch/pdfmd/` for quote checks only. | S6.x, all BQ | Open |
| A3-C7 | A3 lists code and gold licences as pending (from `pyproject.toml`) | Code is MIT (`LICENSE`, ADR-002) and derived data CC BY (`LICENSE-DATA.md`); BQ-0 fixes the stale pyproject string; new code (PubMed port) is MIT; gold licence default CC BY (A3-Q9). | BQ-0, BQ-S9, BQ-G6 | Open |
| A3-C8 | PubMed port "via the standard library or requests"; `requests` is not a dependency | Standard library `urllib` only; no new dependency, so A3-D9 is not triggered. | BQ-S9 | Open |
| A3-C9 | A3 §5.9 says `fetch_trend_global.py` does not handle 429 | False: it uses the shared `_request_json` path (throttle, per-second 429 retry, budget guard charges rejected 429s). The real gap is plan refusals returned as 429 that defer quietly (TODO ING note); BQ-2.2 adds a stale flag and surfaces them. BQ-S8 verifies and documents. | BQ-S8, BQ-2.2 | Open |
| A3-C10 | A3 Module V names graphology JS layouts (layout-noverlap, communities-louvain); the repo precomputes ForceAtlas2 positions and communities in Python (`build_network.py`) | Precompute in Python with networkx (Louvain is in networkx); new npm packages fall under the A3-D9 standing approval (A3-Q13), recorded per package. | BQ-V.1 | Open |
| A3-C11 | Overlapping work: BQ-V.4 Works view vs AT-9; BQ-V Authors graph vs GX-7; BQ-6.1 vs S5.2/S5.4; BQ-6.2 vs EM-8; Module 2 vs EM-7 and PLAT-2b | AT-9 is delivered by BQ-V.4; GX-7 by BQ-V.1/V.4; BQ-6.1 reuses S5.2/S5.4 (no second extractor); BQ-6.2 shares the EM-8 heatmap component (A2-C4); BQ-2.x extends `trend_global.json` and shares PLAT-2b's fetch path. | AT-9, GX-7, S5.2, S5.4, EM-8, EM-7, PLAT-2b | Open |
| A3-C12 | A3 §0 rule 10 test baseline (1,702 passed, 9 skips) comes from NET-1 and is stale | BQ-0 records the current baseline; later BQ checkpoints compare against it. | BQ-0 | Open |
| A3-C13 | ADR-GOLD-EVAL-SET limits owner gold labels to the 150 CA-eval works; A3-D5 adds up to 350 global labels | ADR-GOLD-GLOBAL extends it (owner confirmed 2026-11-18, A3-Q3). | BQ-G3, BQ-G4 | Resolved 2026-11-18 |
| A3-C14 | A3 §6 places new files directly in `site/data/`; PLAT-3 introduces `site/data/<region>/` | Global outputs go in `site/data/global/`, California outputs stay in `site/data/` until PLAT-3 moves them; every A3 file is listed in `build_metadata.json`. | all BQ data tasks, PLAT-3 | Open |

## ADR-GOLD-GLOBAL-2026-11-18: global evaluation labels under Add-on A3

- **Status:** Accepted 2026-11-18 (owner confirmed, QUESTIONS A3-Q3).
- **Decision:** extends ADR-GOLD-EVAL-SET. Besides the 150 California evaluation works, the owner labels up to 350 global works chosen by the A3 §4.3 adaptive design (round 0 of >= 10 per stratum, rounds of 25, checkpoints at 100/200/300/350, stop early once P1 is met at a checkpoint); 350 is a ceiling, not a quota. Strata and inclusion probabilities are frozen before labelling (`curation/gold_global_frame_v1.csv`); labels are never repeated; works with `role=guide_example` are excluded from every frame and test set. Claude double-labels 20% (ADR-GATES), reported as LLM-owner agreement. Labelling uses the Streamlit app from BQ-G4.
- **Consequence:** gold_v1 covers both blocks and is immutable after release (BQ-G6).

## ADR-A3-PUBMED-2026-11-18: PubMed coverage QC as a Python port (A3-D23 / A3-D9)

- **Decision (owner, 2026-11-18, per A3-D23):** add `src/atlas/qc/pubmed.py` and `scripts/qc_pubmed_coverage.py` (Python, NCBI E-utilities, standard library only; A3-C8). Purpose: coverage check against PubMed reference sets; not a query source or authority (A3-D24). Licence: new code under the repo's MIT licence (A3-C7); no code is copied from the GPL-3.0 R package `pubmedsearchworkflow` (the owner holds its copyright; easyPubMed is not used). Etiquette: tool name sent, optional API key and contact email only from the environment (A3-Q14). Live calls only behind an explicit flag; tests offline.

## ADR-LICENSE-PFNC-2026-11-18: code licence PolyForm Noncommercial 1.0.0 (supersedes ADR-002's MIT choice for code)

- **Decision (owner, 2026-11-18):** all Atlas code and configuration is licensed under the PolyForm
  Noncommercial License 1.0.0, copied verbatim from polyformproject/polyform-licenses tag 1.0.0 into
  `LICENSE` with the line `Required Notice: Copyright (c) 2026 Scott Coffin (https://plastiverse.live)`.
  SPDX id `PolyForm-Noncommercial-1.0.0` (`pyproject.toml`, `CITATION.cff`); Zenodo vocabulary id
  `polyform-noncommercial-1.0.0` (`.zenodo.json`, checked against the Zenodo licences API 2026-11-18).
  The owner asked that no commercial use be allowed under any circumstances.
- **What the licence does and does not do (told to the owner):** it permits only noncommercial
  purposes, personal research/study uses, and use by charitable, educational, public research, public
  safety or health, environmental protection and government organisations "regardless of the source of
  funding". It grants no commercial use. It cannot reach: (1) versions already released under MIT
  (every commit and release before 2026-11-18, including Zenodo v2026.11.11), which stay MIT for anyone
  who has them; (2) third-party and vendored code (MiniSearch, sigma.js, graphology, Observable
  Framework, fonts under OFL), which keeps its own licence; (3) derived data, which remains CC BY 4.0
  (commercial reuse allowed) until the owner decides otherwise (QUESTIONS LICENSE-DATA-NC); (4) fair
  use. It is not an OSI open-source licence. Enforcement is the copyright holder's.
- **Consequences:** contributions from others need the contributor's agreement to these terms;
  `check_at10.py` compares the Zenodo and CFF licence ids case-insensitively; tests pin the verbatim
  licence text by hash (`tests/test_ux10_about.py`).

## ADR-LICENSE-DATA-NC-2026-11-18: Atlas-made data under CC BY-NC 4.0 (supersedes ADR-002's CC BY choice)

- **Decision (owner, 2026-11-18, QUESTIONS LICENSE-DATA-NC):** data the Atlas produces (`site/data/`,
  `site/feed.xml`, gold and split files in `curation/`, release snapshots) is licensed CC BY-NC 4.0.
  Gold publication follows `LICENSE-DATA.md` (A3-Q9), so gold is CC BY-NC 4.0 too.
- **Limits (told to the owner):** data released before 2026-11-18 (including Zenodo v2026.11.11) stays
  CC BY 4.0. Third-party content keeps its own terms: monitoring rows from CC BY 4.0 sources stay CC BY
  4.0 (the NC term covers only the Atlas's contribution, never the licensed material itself), OpenAlex
  metadata is CC0. Monitoring and glossary text that describes a source's CC BY licence is unchanged.

## ADR-GOLD-DESIGN-HT-2026-11-22: Horvitz-Thompson weights for the California gold pool (BQ-G2)

- **Decision (lead, 2026-11-22):** `curation/gold_design_v1.json` weights the 500-work California pool with
  Horvitz-Thompson inclusion probabilities, not the within-stratum ratio N_h/n_h. The S4.2 sampler visits the
  873 pool strata once each in a seeded random order and takes one work per stratum, so only 500 strata are
  sampled. A work's inclusion probability is (500/873) x (1/N_h) and its design weight is 1.746 x N_h (range
  1.75 to 47.1). N_h/n_h would give weights summing to about 837 instead of the pool size of 1,456, leaving the
  619 works in unsampled strata with no weight. A 200-seed simulation gives a mean HT total of 1,460.5 (se 4.3).
  The within-stratum values are kept as `incl_prob_within_stratum` and `weight_within_stratum`.
- **Consequences:** BQ-1.1 treats the design as two-stage (strata as primary units, one work per sampled
  stratum), so its variance uses between-stratum variation (or the cluster bootstrap over author groups that A3
  §4.3 already requires), not the usual stratified formula, which needs two or more draws per stratum. The
  freeze is label-blind: it reads pipeline outputs at HEAD and at bc3abefa (the first commit with owner labels),
  never the gold sheet. The source snapshot was recovered from git by its manifest hashes, and the 500-work
  selection was reproduced exactly.

## ADR-BQS2-REVIEW-2026-11-25: lead review of the candidate plastic-v3.2 (BQ-S2, `[E]`)
- **Context:** BQ-S2 builds `config/queries_v32_candidate.yml` from the BQ-S1 register. The owner asked that
  every bounded task go to Haiku workers (2026-11-25), so a Haiku worker implemented this `[E]` task and the
  lead reviewed it term by term, with one correction round and a live per-term probe.
- **Decision:** (1) Microfibre uses the v3.1 microfiber context list (A3 §5.1 says so verbatim). (2) Register
  rows with `handling: co_term` in the lens_evidence group are query terms (anchored), in theme
  `waste_colonialism_lens`; rows with `handling: lens_evidence` stay evidence-only. (3) Terms that share one
  context list are factored per theme at render time in `atlas.query_v32` (`((t1 OR ...) AND (anchors))`,
  truth-table tested); the YAML keeps the per-term schema and `atlas.query` is unchanged. (4) Policy, trade and
  justice terms stay co_term as registered; BQ-S3's isolated probes decide demotion to title-only (A3 §5.2).
  (5) "recycler" is removed: OpenAlex stems it to "recycl", so it matched 23,264 anchored works alone.
- **Consequences:** the combined candidate is one 5,175-character request; it adds about 1,800 records (+1.3%)
  to v3.1. Not promoted: promotion follows only the existing precision rule after BQ-S3 (A3-D10).

## ADR-PLAT3-DATA-PATH-2026-11-25: California data moves to site/data/california/
- **Context:** PLAT-3 slice 3 kept California at `site/data/` by default (no public URL change). The owner chose
  the per-region layout instead.
- **Decision (owner, 2026-11-25):** move California's payloads to `site/data/california/` as a clean break (like
  PLAT-1; old JSON URLs return 404). Lead defaults for mixed files: trend_global, language_probe and denominators
  go to `site/data/global/`; release.json and status.json stay at the root. Layout and rules: docs/DATA_LAYOUT.md.
- **Consequences:** one helper per side (Python `region_data_dir()`, front end `regionDataUrl()`); the daily ingest
  commits the new paths; the release snapshot packages root, california and global top-level JSON.

## ADR-GOLD-GLOBAL-SAMPLER-2026-11-25: global gold frame and adaptive sampler (BQ-G3, BQ-G4; lead review of `[E]` work)
- **Context:** the first frame left 18,327 zero-score works undrawable, used 32 strata (round 0 = 263 labels, above
  the A3 §4.4 global ceiling of 200), and the simulated adaptive Neyman allocation showed a -1.18% relative bias
  (-2.6 SE over 500 runs) against A3 §4.3 item 7 ("label once").
- **Decision (lead):** (1) every query hit is drawable: zero-score works join the low band, and the frame is stored as
  `curation/gold_global_frame_v1.csv.gz`; (2) strata collapse to 16: global English keeps theme (pollution-core,
  lifecycle-and-society, other) x band (low incl. zero, medium, high) plus one lens-candidate stratum (10); the
  California-region and global non-English blocks keep theme only, with lens merged into lifecycle-and-society
  (3 + 3); round 0 = 10 per stratum = 160, leaving 40 for adaptive rounds inside the 200 ceiling; (3) the adaptive
  allocation stays (A3 §4.3 item 3) with its bias documented (under a quarter of the 0.05 half-width target); within
  strata, draws follow the frozen random order, so item 7 holds within strata; BQ-1.1 reports the simulated bias next
  to the estimate; (4) P3 for global works is the low band including zero-score works (global works are not
  auto-excluded).
- **Consequences:** BQ-G3 rebuilds the frame and BQ-G4 reruns round 0 before anything is committed; the owner labels
  round 0 (H39) only after that.


## ADR-AMB-DEPLOY-2026-11-25: ambassador API live at api.plastiverse.live

- **Context:** AMB-1 backend slices 1, 2a, 2b and 2c passed 126 local Worker tests; the owner set the Worker
  secrets and AMB_EXPORT_TOKEN, gave the owner ORCID iD, and said "create the D1 database" and "deploy the Worker".
- **Decision:** D1 `plastiverse-ambassadors` (id in `worker/wrangler.toml`, region ENAM); migrations 0001-0004
  applied remotely; Worker deployed with the custom domain api.plastiverse.live (only that host is proxied; the
  site stays on GitHub Pages) and the nightly cron 17 3 * * *. OWNER_ORCID is the owner's iD; the owner role is never
  read from the database.
- **Verification (live, 2026-11-25):** /orcid/start redirects to ORCID with redirect_uri
  https://api.plastiverse.live/orcid/callback and ORCID serves the authorize page; /me and /export/approved return
  401 without credentials; CORS preflight allows only https://plastiverse.live (others 403).
- **Consequences:** the public front end still says "Sign-in opens soon" until the sign-up screens ship. Future
  migrations go through `wrangler d1 migrations apply plastiverse-ambassadors --remote` and redeploys through
  `wrangler deploy`, each only with the owner's go-ahead. Resend must have plastiverse.live verified for mail to send
  from ambassadors@plastiverse.live.

- 2026-11-26 addendum to ADR-AMB-DEPLOY-2026-11-25: owner sign-up exposed two gaps (trailing-slash 404, fixed and redeployed as version b270e988; OEHHA and the State Water Board filed under CalEPA by OpenAlex). Owner approved migration 0005 and a redeploy (version c5ce5c3c): approved institution proposals carry region, domain and type and join the eligible list; oehha.ca.gov and waterboards.ca.gov added to the CalEPA entry via regions/california/ambassador_domains.csv. University gateways may hold mail from a new .live domain (UCR delivered but held); DMARC p=none added by the owner.
- 2026-11-26: owner approved migration 0006 (additive only, after the lead rejected a 13-table rebuild) and a redeploy (version 1ba0be5b): unlisted-institution sign-up with region trusted email suffixes (QUESTIONS AMB-UNLISTED-EMAIL). Live row count checked before and after (1 active ambassador).

## ADR-A4-INTEGRATION-2026-11-26: Add-on A4 (community groups layer, CG tasks) integrated into the roadmap

- **Context:** the owner supplied `docs/BFFP.md` (Add-on A4 v5: Break Free From Plastic member organisations plus ambassador-suggested groups, tagged by volunteer ambassadors with evidence; organisations only; geography-first tree, network and coverage views; task prefix CG-). The owner stated on 2026-11-26 that the project has explicit permission from BFFP to use its data, and that where the spec conflicts with decisions already made (licences, infrastructure and the like) the existing decisions apply, because the spec was written without full knowledge of the project.
- **Decision:** CG-0..CG-16 plus optional CG-X1/CG-X2 in `TODO.md` section "CG" (spec §12 order). The spec's decision table is copied below as A4-D0..D24 with status; conflicts with repo decisions are A4-C1..C11 (the repo decision wins in each); open owner items are QUESTIONS A4-Q1..Q8; the permission record is HUMAN_TASKS H53. `scripts/check_a4_scaffold.py` (CI) asserts every ID exists once and CG dependencies are listed in order. The spec file was normalised to LF with trailing whitespace removed; its text is unchanged.
- **Consequence:** the ambassador knowledge form's group kinds (community_group, volunteer_group, research_network) move to A4's record and suggest-a-group path when CG-6 lands (QUESTIONS AMB-KNOWLEDGE-EXTRAS). No A1-A3 schema, gate, query or gold file changes.
- **Decided by:** owner (spec decisions and the precedence rule); lead at integration.

## ADR-GLOBAL-PARITY-2026-11-26: the main site gets every California Atlas feature, for every region

- Status: accepted (owner 2026-11-26); work not started (TODO section GP).
- Context: the California Atlas has author profiles, the author network, the policy tracker, the funding Sankey, topic tags and full cross-navigation between works, authors and institutions. The project outgrew a single region (ADR-A4-INTEGRATION, A4-C11).
- Decision: fold all of it into the main Plastiverse Live site. A region filter on the main site gives the same functionality as the California Atlas, for every region with data. Nothing the California Atlas does today may be lost or degraded; GP-1 records a California regression contract that every slice must pass. The owner wrote "plastiverse.org"; the site is plastiverse.live, which is what this ADR means.
- Relation to earlier decisions: builds on PLAT-3/PLAT-4 and GX-1..7. The California design freeze (owner 2026-11-25, VD-SM deferred) still holds for the California pages until a GP slice replaces a page, and then the replacement must match its function.

## ADR-AMB-POOL-2026-11-26: no visible leases in the group pool

- Status: implemented and deployed (owner 2026-11-26, TODO AMB-POOL, H57).
- Decision: drop "Renew lease" and "Return this group to the pool". A tagged group leaves every pool. Simultaneous work on one group never shows an error: the first tag wins and a later one is kept as a blind second tag for agreement (CG-7). A short invisible hold keeps simultaneous claims apart. Supersedes the 30-day renewable lease of CG-6a (spec §5.2 lease proposal).
- Each open form silently refreshes its two-hour hold every 15 minutes. Expired drafts are accepted from active regional members using a same-region hold, prior tag, or current roster entry. An accepted tag stays out of the primary pool after moderation rejection. The first accepted tag is the canonical candidate and later tags from different ambassadors retain a private link to it. Same-account retries return the original receipt.
- H57 shipped AMB-POOL and the existing name-correction backend in Worker version be02af19-ebc2-4425-bc43-17a887aaf563. D1 0007 was sufficient.
- H58 (owner roster review) becomes optional: AMB-ROSTER-QC moves duplicate and name checks into the ambassadors' tagging form.

## Add-on A4 decisions (register)

Copied from `docs/BFFP.md` §2. Status as of integration; "Owner" means confirmed or resolved by the owner in the spec or on 2026-11-26.

| ID | Decision | Status |
|---|---|---|
| A4-D0 | Groups layer is an add-on module; no change to A1-A3 paper-level schemas | Owner (spec: confirmed) |
| A4-D1 | Roster extraction is built by the agent; BFFP gave the owner permission for retrieval from its site (owner 2026-11-26: "We have EXPLICIT PERMISSION from BFFP to use their data"); discovery precedes extraction | Owner. Permission record (owner 2026-11-26, H53): verbal permission from BFFP to use all of their data, with no conditions; scope includes every region on BFFP's member map and all listed groups, read from BFFP's own data host `coremember.breakfreefromplastic.org` (docs/bffp_roster_discovery.md). Individuals stay excluded by the project's own rule (A4-D20) |
| A4-D2 | Individuals are excluded from all outputs | Owner (see A4-D20) |
| A4-D3 | Groups without a plastics focus are shown in a separate, clearly named adjacent layer; Ambassadors can fill in details | Owner |
| A4-D4 | Taxonomy facets F1-F14 (spec §3); Tier 1 required, Tier 2 optional | Owner 2026-11-26 by deferral to the spec (QUESTIONS AMB-KNOWLEDGE-EXTRAS) |
| A4-D5 | Evidence rule: URL + date + quote of at most 25 words, or not_stated / cannot_determine | Owner 2026-11-26 by deferral to the spec |
| A4-D6 | Group-level plastics_centrality reuses A3's graded values with group rules (spec §6.2) | Owner 2026-11-26 by deferral to the spec |
| A4-D7 | BFFP membership is provenance only | Owner |
| A4-D8 | Auto-prelabel + review design (v1) | Superseded by A4-D11 |
| A4-D9 | New dependencies, paid services or backends need owner approval (except A4-D22) | Superseded in this repo by the standing approval A3-Q13 (A4-C7) |
| A4-D10 | Other directories are link-only; no bulk reuse without a licence check | Owner |
| A4-D11 | Tagging by volunteer Ambassadors, assigned by region; no scraping- or crawling-based tagging | Owner |
| A4-D12 | BFFP membership may be shown publicly: "Listed as a BFFP member as of <date>" | Owner |
| A4-D13 | Submission and queue platform = the existing Ambassador infrastructure (Worker + D1); the CSV contract (§8.3) is the export seam | Owner; interface in docs/ambassador_infrastructure.md (CG-5) |
| A4-D14 | Ambassador attribution: aggregate by default; named only with consent | Superseded by the existing contribution terms v1 (A4-C4) |
| A4-D15 | incidental and none go to the adjacent layer | Owner |
| A4-D16 | Untagged roster entries appear in a searchable roster table with "Help tag this group"; not drawn as graph nodes by default | Owner |
| A4-D17 | Contributor licence for Ambassador-entered data | Resolved by existing decisions: contribution terms v1 and CC BY-NC 4.0 (A4-C1) |
| A4-D18 | Visualisation module (§9) | Owner |
| A4-D19 | Tree default hierarchy geography-first; function-first and centrality-first alternatives ship; each group once under its principal activity, "all activities" toggle shows distinct counts | Owner |
| A4-D20 | Organisations-only rule (§4.4): positive admission; individuals and single-person practices excluded; excluded entries not retained | Owner |
| A4-D21 | All extra views in scope: V-SANKEY, V-PART, V-COOC, V-LANG, V-TREE, V-NET, V-COV, V-MAP, V-HEAT, V-COMP, V-EVID | Owner |
| A4-D22 | The agent may add one small permissively licensed Sankey layout package and one map geometry/centroid asset; log name, version, licence and source here before use | Owner (map asset: reuse the Natural Earth assets already in the repo, A4-C8) |
| A4-D23 | Raw-cache retention 30 days (or sooner once parsing is verified) | Owner |
| A4-D24 | No public display or committed record of the count of entries excluded as individuals or single-person practices; methods may state the rule but not a number | Owner |
| A4-D25 | Sector value `joint_power_authority` added after `government` (not in the spec; for joint-powers authorities) | Owner 2026-11-26 (guide review H55) |
| A4-D26 | Primary activities: one to five values (spec: one to three); V5 enforces at most 5 | Owner 2026-11-26 (guide review H55) |
| A4-D27 | No conflict-of-interest rule for tagging (spec §5.2 and §5.4); the guide has no such section and CG-6 builds no COI return; the reason value `conflict_of_interest` stays in the vocabulary, unused | Owner 2026-11-26 (guide review H55) |

## Add-on A4 conflicts with repo decisions (register)

| ID | Spec says | Repo decision that applies |
|---|---|---|
| A4-C1 | A4-D17 proposes a contributor licence ("CC BY 4.0 candidate"). | The repo already decided: data licence CC BY-NC 4.0 (ADR-LICENSE-DATA-NC) and the ambassador contribution terms v1 (docs/AMBASSADOR_TERMS.md, owner-approved H48). Group tags are ambassador contributions under those terms. |
| A4-C2 | §5.5 and CG-5 assume the Ambassador infrastructure is unknown. | It is the repo's own Cloudflare Worker + D1 at api.plastiverse.live (ORCID sign-in, institutional email, Resend, moderation queue, daily export pull request; docs/AMBASSADORS_SPEC.md). CG-5 documents it from the repo; CG-6 extends the Worker (new D1 tables need an additive migration and an owner-approved deploy, as before). |
| A4-C3 | §5.2 proposes UN M49 sub-regions with US-CA as a subnational area. | Ambassador regions are `regions/_registry.yml` (california, norway, belgium, more as they open). Assignment uses those; M49 sub-region is a display level for countries without a region, and region_unknown stays for missing countries (the spec itself says to adopt an existing scheme). |
| A4-C4 | A4-D14: aggregate credit by default. | Contribution terms v1: public credit is on by default and the ambassador can switch it off ("Confirmed by a local ambassador" otherwise). The existing terms win; the opaque ambassador_id is never published (V9 holds). |
| A4-C5 | §8.1 puts files under `data/groups/`. | Repo layout (docs/DATA_LAYOUT.md): published files in `site/data/global/groups/` (roster.json, groups.json, derived files, roster_manifest.json); local-only material under ignored `data/raw/bffp/<date>/` and `data/interim/bffp/` (roster_manifest.local.json, roster_quarantine.csv, submissions, audit log). |
| A4-C6 | §9.0 says derived files are built by Observable Framework data loaders. | The repo builds data with Python scripts that commit JSON (`scripts/build_*.py [--check]`) and the Framework pages read it; keep that pattern. |
| A4-C7 | A4-D9 requires owner approval for every new dependency. | Standing approval A3-Q13 (2026-11-18): add any dependency a task needs unless it has a major workflow, reusability or security impact; record each with licence and pin here. A4-D22 stays as an explicit approval. |
| A4-C8 | §9.4 V-MAP asks to choose a map asset. | The repo already ships Natural Earth 1:50m countries (world-atlas `countries-50m`, public domain, `site/assets/world/world.json`) with Natural Earth's default view of disputed lines and a credit line; V-MAP reuses it and the same neutrality note. |
| A4-C9 | §4.3 asks for a User-Agent with a contact address. | Agent policy: no personal email in requests to outside services without the owner's explicit say-so. The extractor identifies itself as the project with its public site URL; A4-Q2 asks whether BFFP requires an address. |
| A4-C10 | The spec cites with numbered references. | Repo docs cite (Authors Year) (A3 rule 13); the spec file is kept as delivered. |
| A4-C11 | §5.2 puts California first in batch priority and CG-15 pilots a California batch. | The project is global since 2026-11-26 (owner: depart from California-only scope); California stays first in the pilot as the region with the most ambassadors, without excluding others. |

## ADR-GRP-NAME-FIX-2026-11-26

The optional public name correction uses the stable group ID and goes through the normal group tag approval workflow. It is available for any organisation tag status. A non-organisation report omits the name. An approved removal also clears any existing correction for the same ID, so the export keeps only the removal record for that entry.

## ADR-A4-POLICY-2026-11-26

- The owner chose a short public acknowledgement that Break Free From Plastic informed the list of organisations, with permission. Keep the existing Atlas independence statement.
- The owner confirmed removal within 14 days for requests from a group's own domain. Report inter-ambassador agreement at 10 usable pairs per facet. Review each ambassador's first 25 primary group tags, then a random 20%.
- CG-7b will sample 10% of primary tags per region for an independent blind second tag. This is the planned pilot fraction. AMB-POOL overlap records alone do not constitute the planned sample. Both agreement export CSVs are still header-only.
- The owner requested weekly BFFP updates. Add new organisations under stable identities and preserve earlier tags and reviewed corrections.

## ADR-BFFP-REFRESH-2026-11-26

- The owner's weekly refresh request supersedes the quarterly cadence proposed in the add-on. Run Sundays at 08:43 UTC ahead of the normal Pages build. A manual dispatch runs the same checks.
- Preserve established group IDs, original record dates, and prior roster identity fields. Match exact IDs and unambiguous normalised country/name aliases. Honour reviewed same/different decisions and approved removals. Apply curated name changes by stable ID. The scheduled job publishes only changed roster and derived JSON after validation and ENABLE_DATA_COMMITS approval. An ordinary Git push protects against a stale concurrent branch update.
- Playwright for Python 1.65.2 (Apache-2.0) is pinned for the existing browser extractor in the scheduled workflow. The browser requests the public About page and its organisation-list API. Raw inputs and local review data stay inside the job.
- Hosted run 45916544490 timed out on the initial browser timing. Run 45917107414 passed after switching navigation readiness to the first committed response and adding page/API diagnostics. The successful run found no public data changes.

## ADR-CG7B-QA-2026-11-26

- Migration 0008 adds five additive tables: `group_qa_blocks`, `group_tag_samples`, `group_tag_pairs`, `group_review_picks` and `group_tag_reviews`. AMB-POOL stays first-wins. The first tag is the canonical candidate, and every later tag keeps the private `second_tag_for` link.
- Randomisation is by block, so the shares are exact. One random position is drawn for each consecutive block of 10 usable primary tags in a region (10%). After an ambassador's first 25 usable primary tags, one position is drawn for each block of 5 (20%). A usable tag has status `ambassador_tagged` and is not marked `not_an_organisation`. The first draw for a block is kept (`INSERT OR IGNORE`). Selection runs inside the tag's insert batch, so a retry or a concurrent tag cannot skip a selection or select twice.
- A sampled group is held for a different active member of the same region. It appears as an ordinary group in that member's batch: at most 5 per batch, behind the same two-hour hold, and counted toward the 25-group cap. A primary rejected in moderation is not offered. The first usable second tag of a usable primary becomes the pair, with basis `sample` or `overlap` kept privately. Both bases feed the agreement CSV, as TODO CG-7b specified. A cannot_determine second tag reopens the sample.
- Reviewer checks: owners and leads use `GET/POST /groups/reviews`. They review approved picked tags only, never their own, and check all five Tier-1 facets at once. An edit stores the original value, the reviewed value and a `review_reason` code (new taxonomy list). The insert is one guarded statement, so the first complete review wins.
- `/export/approved` adds `group_pairs` and `group_reviews` without ambassador ids, names or the pair basis. `scripts/ambassador_export_pr.py` writes the CG-7a CSVs. `build_groups.py` ignores curated rows for groups that have since left the records; those rows stay in the CSVs as the audit trail. Production use waits for H59.

## ADR-GRP-ENRICH-2026-11-26

- Owner answers (H61, written into docs/GROUP_ENRICHMENT_OPTIONS.md): Wikidata and official-register lookups shown to an ambassador as suggestions, each confirmed with evidence, are not "scraping- or crawling-based tagging"; A4-D11 stands unchanged and nothing is tagged automatically.
- Attribution lines are approved for CC0 (Wikidata), public-domain (IRS EO BMF), OGL (UK Charity Commission, Canada CRA) and CC BY 3.0 AU (ACNC) sources. No OpenCorporates bulk data and no Wikipedia text enter the dataset (share-alike). Candid/GuideStar (paid) is declined.
- Roster cleanup (duplicates, suspect names, country artefacts such as form-default AF entries) comes before any country-filtered matching; until then GRP-ENRICH treats AF as an unknown country. The agent verifies the Belgium, Norway, India and Charity Commission terms on their live pages before using those registers.

## ADR-GP-GROUPS-2026-11-26

- Owner direction: the Community groups map should be interactive like the main app's map (drill-down; every view responds to the region shown) and be the first thing on /groups, ahead of the per-region progress list; the groups data and interface should share the look, shell and navigation of the rest of the site (/explore) instead of a separate style.
- Recorded as TODO GP-GROUPS inside the global-parity queue (owner: "record these aspects and integrate with the California Atlas feature port"), with a row in docs/GLOBAL_PARITY.md. The CG-12/CG-12b views stay as built until that slice; their pure helpers (coverage rows, anchors, heatmap and flow builders) are the inputs the scoped views reuse.

## ADR-GRP-PLASTICS-QUOTE-2026-11-26

- Owner rule (2026-11-26) overriding A4-D5 for one field: the plastics-focus quote in the group tagging form is 10 to 50 words (at most 600 characters), with a live word counter; when plastics are not part of a group's work, the quote may be general "about" text from the group's pages. Not stated is no longer accepted for that field on a tagged group. Every other quote stays at most 25 words.
- Enforcement: form and Worker apply 10-50 words; the Python export and schema apply only the 50-word maximum, so stored data validates tolerantly. Deploy order: the Worker first (H63), then the form, so no window rejects 26-50-word quotes.

## ADR-GP-REGION-EXPORT-2026-11-26

- Decision (lead): port California features to registry regions by writing California-schema payloads per region from the global partition and making `regionDataUrl()` region-aware, instead of building new region components. California-only fields are null outside California. Registry regions (Norway, Belgium) ship first because they fit in Pages; every-country scale keeps the GX/R2 path. Details: docs/GLOBAL_PARITY.md section 3b. Owner priority 2026-11-26: the California feature port comes first.

## ADR-ATLAS-PLATFORM-DESIGN-2026-11-27

- The owner lifted the California design freeze and confirmed the main global site's typography and colors are the source for Atlas styling. Preserve the `--pv-*` visual definitions, Schibsted Grotesk and Martian Mono. Apply them to the Atlas through the regional shell and VD-SM while keeping route, dataset and interaction contracts intact.

## ADR-GP-SCALE-2026-11-28

- Owner 2026-11-28: build regions so that every country on the world map can get an Atlas, ultra-small countries included ("They're important!"), and keep hosting at $0; template after GP-10b.
- Decision (lead): one region page set in `framework/region_templates/`, rendered per registry region by `scripts/build_region_routes.py [--check]` into `framework/src/<slug>/` (committed, CI-checked). The generator also writes `framework/src/components/region_registry.js`, the single region list for the front end, Framework config and postbuild. Python reads the same list through `atlas.regions.atlas.atlas_regions()`. A region is in the Atlas when its registry entry has `site_data_dir` and an exported `index.json`.
- Rejected: Framework parameterized routes (`[region]/page.md`). Framework 1.13.4 substitutes `observable.params` only into JavaScript cells, so region names would render client-side and be missing from the static HTML that search engines, the link check and `check_public_text.py` read.
- Hosting tiers decide WHERE files live, never WHICH features a country gets: every country gets the full page set. Small countries are cheapest (77 countries with < 20 works need a few hundred KB each). Measured 2026-11-28: about 15 KB of region data per work (Norway 1,402 works = 22 MB), about 2.2 GB for the whole world, which exceeds the 1 GB Pages budget, so the largest countries' profile and search files move to R2 (GX-3).
- R2 stays $0 only if writes are sharded and incremental (1 M Class A per month), reads stay within 10 M per month (serve through the Cloudflare cache on the custom domain), and storage stays under 10 GB. R2 has no hard spend cap: the build must count its own R2 writes against a ceiling (like the OpenAlex budget guard), and the owner sets a Cloudflare billing alert (HUMAN_TASKS).
- GP-SCALE-4 (lead, 2026-11-28): the Worker's `REGIONS` and bundled allowlists are generated by `build_region_routes.py` into `worker/src/regions.generated.ts` (every atlas region with an `ambassador_institutions.json`; about 1-26 KB each, so 200 regions stay well under the Worker size limit). Because the live Worker only changes on an owner deploy, the ambassadors page and sign-up offer the regions in hand-kept `worker/deployed_regions.json`, never the generated list, so no page invites a sign-up the live Worker refuses. Any per-region Worker loop must use a constant number of D1 queries (the free plan allows about 50 per invocation); the case export now uses two. The region menu becomes a searchable list above 20 regions (`MENU_SEARCH_AT`), with a link to /explore.

## ADR-SITE-HARMONIZE-2026-11-28

- Owner 2026-11-28: "Fine to change California - we should depart from the bespoke Atlas style design and harmonize styling throughout the entire site. We are now scaling to every region!"
- Decision: one design system for the landing page, global views (/explore, /groups, /ambassadors), every region page and California: the Plastiverse Live shell (`site/assets/region_shell.css`) and the `--pv-*` tokens, Schibsted Grotesk and Martian Mono (ADR-ATLAS-PLATFORM-DESIGN-2026-11-27). California's bespoke Atlas component styling (Archivo, `framework/src/design/tokens.css` Plane Poster/Pacific Contour remnants, page-specific CSS) is migrated to shared components; region pages and California render the same components.
- GP-1 keeps guarding California's routes, data, URLs, features and interactions; a new GP-1 baseline is recorded (`check_gp1_contract.py --record`) only for intended visual changes, with Chromium screenshots at 1440 and 390 px in the checkpoint evidence.
- Same day the owner answered UXD-4..9 (QUESTIONS): "Authors" throughout the site, UXD-5/6/7 defaults, non-commercial open licence wording on About, CI accessibility audits approved (UX-17).
- Supersedes the California design freeze in owner-priorities (2026-11-25) and VD-12/H25's "keep the current California design for now".

## ADR-EVIDENCE-MAP-SCOPES-2026-11-29

- Owner 2026-11-29: "our site really is a Living Systematic Evidence Map and Bibliometrics Dashboard - less of an Atlas really"; asked for a critical review of the region page design for every-country scale (UI/UX first, data/server/speed and the $0 goal second; keep every California feature, not married to the current design). Answer H72: "agree with defaults".
- Decision: `docs/EVIDENCE_MAP_IA.md` D1-D7 defaults. One evidence base with scopes (world, continent, country, region) on one template; global Methods/About/Glossary/Search written once; data views carry only a one-line provenance link; new works are flagged rows with a "New" filter chip (14 days by date added), not a breakout box; per-view payload budgets (first data at most 500 KB on the wire, 2 MB parsed, about 5,000 DOM nodes) enforced in CI; shared work/author detail shards; scopes under 50 works render as one page; public "Atlas" wording becomes "evidence map"; Cloudflare cache rule on the data host (owner step); GP-SCALE-2 holds the five largest remaining countries until the data-diet slice lands.
- Owner constraint (same day): "definitely DO NOT delete the storymap component on the landing page" (`framework/src/components/landing_story.js`).
- Network (section 10, owner review same day): the global author graph is unusable at 20,000 nodes; adopt selection rules (fade non-neighbours, fit camera to the neighbourhood), Focus (ego) view above about 1,500 authors, and a community-map overview with drill-down.
- Supersedes the per-region mini-atlas layout (REG-1 region pages with their own About, Glossary and Search).

## ADR-OWNER-2026-11-29-REVIEWS

- H75: scope-shell prototype approved with conditions: every scope matches California's interconnectivity (author and institution names link to full profiles; work metadata tags are clickable), the Authors page keeps the full California design (filters, sorting, tags, rising authors, drawer) rather than the prototype's lean list, and the evidence-table year column must not overflow.
- H74: global wording defaults approved, including the two story-map captions and the ambassador-terms wording (no "Atlas").
- H71: California before/after visuals approved; SITE-HARMONIZE slice 35 closed with the committed GP-1 contract unchanged.
- Network round 4 (owner): the global viewer must keep California's re-draw-on-current-view, full screen and node dragging; author search must work in the community view; Focus must show which communities co-authors belong to; greyed nodes must never cover highlighted ones; the global layout must show heterogeneous, interconnected clusters, not uniform circles.
- Tooling: "use whatever tools necessary to do this work right. install whatever software/packages you need. don't compromise." Installing pinned packages for quality is pre-authorized; record each in pyproject/package.json or a tools README and here.

## ADR-ALERTS-GLOBAL-DESIGN-2026-11-30

Status: accepted (owner H69, 2026-11-30).

The global "Get updates" design in `docs/ALERTS_GLOBAL_DESIGN.md` (prototype `.impeccable/sketches/alerts.html`) is approved, with section 10 decisions 1-7 as recorded there and the recommended defaults for 8 (journal screening off by default; optional minimum OpenAlex two-year mean citedness, suggested 1.0; works with no metric stay eligible unless their journal is excluded; up to 20 excluded journals) and 9 (abstract excerpts up to 80 words and 1,200 UTF-8 bytes with a Read more link). ALERTS-GLOBAL is built in the section 9 slices.

## ADR-ALERTS-S2-PRIVACY-2026-11-30

Status: accepted by the lead (2026-11-30, ALERTS-GLOBAL slice 2).

- The alerts migrations live in `worker/migrations_alerts/`, never in `worker/migrations/`, so the ambassador database cannot receive them. The production `ALERTS_DB` binding gets that folder as its own `migrations_dir` when the owner creates the EU database (H76).
- Until the binding exists every `/alerts/*` route answers 503 `alerts_not_open`, so ambassador Worker deploys stay safe.
- Voluntary unsubscribe erases the subscriber and keeps a 90-day keyed-hash record that does not block a fresh double opt-in; hard bounces and complaints block mail. A live settings (manage) link can also unsubscribe.
- Settings use rotating single-use manage links (1 hour) until a cookie session and CSRF design exist.
- Region tags in the weekly feed come from every non-retired registry region; California uses the committed institution registry.

## ADR-GLOBAL-CLOUD-REFRESH-2026-12-02

Status: accepted by the owner (2026-12-02: "accept all defaults"; answers written into section 6 of `docs/GLOBAL_CLOUD_REFRESH_DESIGN.md`).

- Build path B (weekly delta pull in GitHub Actions, rebuild changed regions plus shared outputs), with A (full rebuild from the restored store) as the parity and recovery reference. C (slim derivative) only after measurements show a need.
- Raw snapshots, fetch state and build inputs live in a separate private R2 bucket (`plastiverse-global-private`, no public access, own bucket-scoped token `GLOBAL_R2_*`); the public bucket and Pages hosting split stay as they are.
- Update window: 30-day publication-date overlap, rotating historical and ID checks, 2,000 credits/week cap, never `from_updated_date`/`from_created_date`; at least 2,000 credits of daily headroom stay for other work.
- The existing Actions watchdog alone at first; a Worker cron heartbeat only if independent detection is needed.
- Releases pause at the R2 guardrails (800k Class A, 8M Class B, projected 9.5 GB-month) with an issue.
- Slice 1 (cloud dry run, one-time private seed upload from the owner PC, up to 200 probe credits) is approved; slices 2-4 follow as separate checkpoints. Recurring PC runs retire only after two healthy cloud deployments.

## ADR-EM-SCOPE-1-EVIDENCE-2026-12-02

Status: lead decision within the approved IA (ADR-EVIDENCE-MAP-SCOPES-2026-11-29, `docs/EVIDENCE_MAP_IA.md` section 6); Codex Sol reviewed five rounds before the R2 publish.

- Region Evidence first data = `views/evidence_core.json` (columns in bit-set order) + the visible page's 100-row detail shard + the bit-sets from `views/evidence_bundle/<bundleVersion>/`. Titles, table search, Title sort and CSV load their files only when used.
- Positional files (bit-sets, titles) get an immutable per-build folder named by their hash, because R2 overwrites keys in place and a 5-minute-old core must never meet another build's bit-sets. Shards and `works_detail.json` are keyed by work id, so they keep fixed names; the table merges only title, authors, doi and oa_url from them.
- Pointer files (summaries, the core, index.json, the manifest) get a 300 s cache TTL and upload after everything they name.
- Budget: first data per view at most 2 MB raw and 500 KB gzip (gzip stands in for brotli), measured per file. CI checks committed scopes; the R2 publisher checks every scope it uploads.
- California keeps its existing Evidence path and data unchanged (GP-1).
- Residual accepted: for up to five minutes after a refresh, a byline from the newer `works_detail.json` can disagree with the cached core's author count. Old R2 keys are retained until EM-SCOPE-RETAIN adds a 30-day retirement step.

## ADR-GLOBAL-SITE-2026-12-02

- Context: owner review of the EM-SCOPE-3 local preview (H80) found it inferior to the live country pages, because the preview built only 2 of 10 views and no global pages; the owner also found the landing map's countries were not clickable and that "California is live, Norway is in preparation" text remained.
- Decision (owner): "This site has MOVED OUT of just California! We are global now." (1) Keep the live country region design (e.g. /brazil/) for every scope; no preview rebuild or design review; EM-SCOPE-3 slice 3 is a parity refactor and World/continent scopes reuse that design once their view data exists. (2) Remove region-by-region status wording sitewide and make every country on the landing map open its region page (GLOBAL-WORDING). (3) Federal funding calls and awards become part of the plan, lower priority (FUND-GLOBAL, docs/FUNDING_GLOBAL_PLAN.md).
- Consequences: no "live/in preparation/first" region labels in any UI; funding and other data sources are planned nationally/globally, not CA-only; the `framework/preview/` tooling stays a developer aid only.

## ADR-ALERTS-FEED-RECOVERY-2026-12-07

- The pilot missed its first send window because the primary Actions run had not started. The daily watchdog also counted failed upload attempts for the prior publication week toward the cooldown.
- Add a Monday 13:47 UTC watchdog run, 30 minutes after the primary feed schedule and 13 minutes before sends open. The upload artifact must name the current publication week. Retry timing applies to attempts made in the current week. The regular daily watchdog still checks for later recovery.

## ADR-ALERTS-DIGEST-2026-12-07

- The owner asked for a full-width digest with topic and place detail and more visible papers, and a confirmation after stopping updates. Keep the confirmed settings and withdrawal workflow.
- Count distinct matching works for each selected topic and place rule. Broad rules add observed topic and affiliation-country pairs. Label overlap and show the number of papers displayed.
- Render up to 40 compact paper entries within 80 KiB HTML and 20 KiB plain text. Keep titles, available author names and venues, tags, and short excerpts. Add the optional author field with a default empty array. Deploy the migration before the Worker and preserve existing staged feed checksums.
- The owner approved the synthetic layout. Start the quoted abstract excerpt directly in HTML and plain text.

## ADR-UPD-HUB-2026-12-08
- Context: owner asked for one site-wide Get updates page offering email, a feed and phone alerts with the same granular filters, name-based pickers instead of OpenAlex IDs, and California's own updates section removed.
- Decision: the feed is a stateless public Worker route (`/alerts/atom`) built from stored weekly works with the digest matcher; phone alerts use first-party ntfy topics registered per anonymous rule (option a of the Sol contract), not an RSS-to-ntfy bridge, because a bridge needs third-party setup. Topics hold no personal data (rule hash, canonical rule, random topic, dates); caps 500 topics, 100 pushes/day, 365-day expiry with renewal. Name search goes from the browser to OpenAlex (disclosed in the privacy notice). The frozen California feed and topic stay for existing subscribers.
- Consequences: Worker deploy, D1 0006 and the ALERTS_NTFY_KEY secret are owner steps (H81); channels stay hidden behind `ALERTS_CHANNELS_OPEN` until then.

## ADR-GCR-CUTOVER-2026-12-12 — Automatic country refresh goes live from GitHub Actions

- **Status:** accepted by the owner 2026-12-12 (H93), with one condition on item 2.
- **Decision:**
  1. Actions publishes changed regions to the existing live R2 keys, after a drill on two small countries.
  2. The bot may commit generated data to `main` weekly **only while it conforms to GitHub's limits for the repository**.
  3. The lead uploads the laptop author caches to the private bucket.
  4. Weekly run on Wednesday 15:30 UTC, at most 2,000 OpenAlex credits.
  5. The agent may undo a failed two-country drill; larger rollbacks need the owner.
- **Limits applied to item 2:** GitHub blocks files over 100 MB and recommends a repository under 1 GB. The release job
  stops, commits nothing and opens an issue when any file exceeds 50 MB, when the commit adds more than 25 MB packed, or
  when the repository would pass 900 MB.
- **Measured 2026-12-12:** repository 328 MB; a full rewrite of the weekly files is 20 MB packed (12 Pages countries about
  10 MB, global files 9.8 MB); the Pages artifact is 96 MB. Daily ingest commits grow the repository faster:
  `data/interim/works_raw.parquet` alone holds 84 MB in 26 versions.
- **Consequence:** REPO-GROWTH (TODO) moves that file out of Git history growth; the 12 Pages countries may move to R2 to halve
  the weekly commit.
- **H92:** the public launch waits for the automatic refresh. The 80-reader cap on email updates stays (not answered, default).

## ADR-GIT-GROWTH-2026-12-14 — Weekly citation counts now, no file move yet
- **Owner (H96):** citation counts weekly instead of daily; generated files to private storage after a small trial.
- **Decision:** the weekly rule sits in the fetch, not in the file writer, so that all pages show the same number. The trial passed, but the
  gain is 3 to 7 MB a week for California instead of the 50 MB expected, and the move would make builds, tests and Dependabot pull requests depend on private
  storage. The lead holds the move until four weeks are measured (2027-01-11). Threshold: 40 MB a week.
- **Evidence:** `docs/DATA_STORAGE.md`, section "Result, 2026-12-14".

## ADR-H39-AI-DRAFT-2026-12-15: AI-drafted global gold labels with a blind owner check
- **Owner (2026-12-15):** the agent labels the global gold round and the owner checks; "blind first", then "I label, you check unsure".
- **Decision:** pilot of 32 drawn works (2 per stratum) in `curation/annotations/annotations_global_CL.csv`, each with a
  confidence and a reason. The owner gives the key answer (relevance and tier) blind in `scripts/review_claude_labels_app.py`
  before seeing the draft; the first answer is never overwritten (`curation/annotations/claude_label_check_SC.csv`).
  Gate: at least 29 of 32 key answers match. Then the agent drafts the other 128 without seeing the stratum names, and the
  owner checks low and medium confidence plus a random 10% of high. Precision numbers built from these labels say on the
  Methods page that the labels were drafted by AI and checked by the owner, and report the pilot agreement.
- **Caveat:** the pilot labels were drafted with the stratum names visible (they encode the score band); later drafts hide them.
- **Pilot result (2026-12-15):** final key answers matched on 30 of 32, blind first answers on 20 of 32; all 10 changes
  went toward the draft (8 core vs lifecycle tier, 4 relevance overlap) and the owner said the cause was learning the schema,
  not deference. The two remaining differences (a bioplastic nanofabrication paper and an Expression of Concern on a
  microplastic paper) are both "core" for the owner: notices take their subject's label. Owner: "go ahead with the remaining
  128". The 128 were drafted without stratum names; 87 are flagged `needs_check` (all low and medium, 4 of 45 high by seed
  20261215). Merge rule for the gold sheet: the owner's answer and fix note win.
- **Spot check (2026-12-15):** 87 flagged works checked: final key answers 77 of 87, blind first 61 of 87 (low 17 of 19,
  medium 56 of 64, sampled high 4 of 4). All 10 differences were drafts of "not plastic-related" (or core) that the owner
  counts as plastic, mostly lifecycle: litter means trash, waste collection and recycling count, EPR schemes that cover
  plastic packaging count, and a list that names plastics counts. Because the drafts were stricter than the owner on
  exactly this point, the 11 unflagged high-confidence "not related" drafts with any plastic mention were requeued for
  the owner (the 5 left are other senses of the word: metal microplasticity, leaf and poultry litter, fatigue, an
  unrelated editorial). Redrafts carrying the owner's answers are in `curation/annotations/annotations_global_redraft_CL.csv`;
  `scripts/merge_claude_labels.py` writes the gold sheet and refuses while any flagged work is unchecked or any redraft
  disagrees with the owner.
- **Round 0 merged (2026-12-16):** the 11 requeued works all agreed with the drafts. Gold sheet: 159 complete, 1 adjudication
  hold (W276668908, no abstract). Internal, unpublished preview of E1g (global precision, stratified ratio over 159): 0.832,
  95% interval 0.739 to 0.926; the weak stratum is global_english|pollution-core|low (2 of 10). Publication stays blocked
  until the CA gold is complete (`build_quality_json.py` rule). `build_quality_predictions.py` now reads the gzipped frame
  and keeps zero-score hits, which ADR-GOLD-GLOBAL-SAMPLER made drawable (11 drawn works had no prediction before).
  Round 1 (25 works) drawn and drafted; 17 flagged for the owner (seed 20261216 for the high sample).
- **Round 1 merged (2026-12-16):** key answers 14 of 17 (blind 12). Owner rules from the differences: bioplastic and
  plastic-degradation or recycling material work is lifecycle_and_society even when the introduction frames pollution;
  polymer science that only mentions recycling or upcycling is not plastic-related. Preview E1g 0.847 (0.761 to 0.934),
  184 complete. Round 2 drawn and drafted with these rules; 14 flagged (seed 20261217).
- **Round 2 merged; round 3 with a Gemini second reader (2026-12-16):** round 2 matched 14 of 14. Preview E1g 0.859
  (0.778 to 0.940, 208 complete); P1 half-width 0.05 not met, so rounds continue to the 300 checkpoint. From round 3,
  Gemini 4 Hydrogen (`/snap/bin/agy`, low effort, structured output, title and abstract only) gives an independent key
  label first; any Claude-Gemini disagreement is flagged for the owner on top of low and medium confidence and a 10%
  high sample (seed 20261218). Round 3: 25 of 25 agreed; 9 flagged. Gemini output kept in ignored `scratch/h39/`.
- **Round 3 merged (2026-12-16):** 9 of 9 matched. Preview E1g 0.864 (0.788 to 0.939, 233 complete). Round 4: Gemini
  agreed on 24 of 25 (it saw only the first 1,500 characters and missed a plastic-ban paper inside a long editorial); 9
  flagged (seed 20261219).
- **Round 4 merged (2026-12-16):** 8 of 9 matched; owner rule: wood-plastic and similar composite materials engineering
  without a waste or recycling frame is not plastic-related. Preview E1g 0.868 (0.797 to 0.938, 258 complete). Round 5:
  Gemini now sees up to 6,000 characters of each abstract; it agreed on 25 of 25; 8 flagged (seed 20261220).
- **Round 5 merged (2026-12-16):** 5 of 8 matched. Owner rules: EPR or waste policy about non-plastic products (tobacco)
  is not plastic-related; micro- and nano-particles in a plastics study are plastic (core); a record whose title and
  abstract do not match (OpenAlex error, W2127391942) is labelled from the abstract. Preview E1g 0.871 (0.805 to 0.937,
  283 complete). The half-width (about 0.066) shrinks roughly with the square root of n, so P1 (0.05) is unlikely to be
  met by the 350 cap; the sampler keeps spending toward P1 as designed. Round 6: Gemini agreed on 24 of 25; 11 flagged
  (seed 20261221).
- **Round 6 merged (2026-12-16):** 10 of 11 matched; owner rule: a paper about BPA leaching from polycarbonate is
  chemicals-in-plastics even when it is a side point. Preview E1g 0.859 (0.790 to 0.928, 306 complete, 4 holds). 300
  checkpoint reached without P1. Asked the owner whether to finish the last 40 draws (expected half-width about 0.065). Owner: "finish" (the frozen design
  runs to 350). Round 7: Gemini agreed on 23 of 25; 7 flagged (seed 20261222).
- **Round 7 merged (2026-12-16):** 5 of 7 matched; owner rules: e-waste management that only mentions additives in
  plastic waste is lifecycle (EPR), and a keywords-only record is not plastic-related. Round 8 (last, 15 works, 350
  draws): Gemini agreed on 15 of 15; 4 flagged (seed 20261223).
- **Global gold complete (2026-12-16):** 350 drawn, 346 complete, 4 holds without abstracts. Owner check over all
  rounds: 209 works answered, final key match 187 (89%), blind first answers 148 (71%). Internal, unpublished preview of
  E1g (stratified ratio): 0.870 (0.807 to 0.933, half-width 0.063); P1 (0.05) not met at the cap. Blocks:
  registry_region 0.758 (0.680 to 0.836), global English 0.872, non-English 0.860, pollution-core 0.898 (0.866 to
  0.931), other 0.832, low band 0.685 (global_english|pollution-core|low only 6 of 18). Publication stays blocked until
  the CA gold is complete (`build_quality_json.py`).
- **Holds resolved (2026-12-16, owner "H39: 1 not, 2 drop, 3 not, 4 drop"):** W276668908 and W2036113680 are not
  plastic-related; W4413659352 and W4396837860 stay adjudication holds and are left out of every estimate. Final: 348
  complete. Preview E1g 0.869 (0.806 to 0.932); registry_region 0.753 (0.676 to 0.831).

## ADR-BQ-G5-SECOND-READER-2026-12-16: Gemini, not Claude, is the global gold second reader
- **Context:** ADR-GATES and A3-D6 name Claude as the 20% second reader of owner labels. The global gold labels are now
  Claude drafts checked by the owner (ADR-H39-AI-DRAFT-2026-12-15), so a Claude re-read would partly grade its own
  drafts. Owner standing request (2026-12-16): delegate to Gemini 4 Hydrogen where sensible.
- **Decision (lead):** the second reader is Gemini (`gemini-4-hydrogen-low` through `/snap/bin/agy`), blind, on a seeded
  random 20% of the complete global gold rows (70 of 348, seed 20261216). It answers five per-criterion yes/no
  questions with a reason; the key is derived by fixed rules (`atlas.second_reader`); strict parsing; re-asks only
  unparsed items, at most 5 attempts, then `extraction_error`, counted in the report. Reasons are not committed
  (they can quote abstracts). Results: `curation/second_reader_global_v1.csv`; report `docs/BQ_G5_SECOND_READER.md`
  (kappa, PABAK, Gwet's AC1 with bootstrap intervals, plus the owner's blind first answers against the drafts).
- **Result:** 70 of 70 parsed, 0 extraction errors. Relevance: agreement 0.912, kappa 0.757, PABAK 0.824, AC1 0.862.
  Key: 0.809, kappa 0.713, AC1 0.756. Every disagreement involves the lifecycle_and_society tier (7 to core, 6 to not
  related, 2 to adjudicate), so that boundary is the least reproducible; 12 of the 15 works were already owner-decided,
  the other 3 are queued for the owner (H99). Owner blind vs draft (202 checked works, not random): relevance 0.866,
  kappa 0.523, AC1 0.815.
- **Caveat:** the reader's questions encode rules refined from the owner's corrections of the same gold set, so the
  numbers measure reproducibility from the written rules by another model, not a fully independent human double-label.
- **H99 (2026-12-16):** the owner kept the gold label on all 3 unchecked disagreements (W2222453917 core; W3198559517
  and W7161605799 lifecycle_and_society, both first answered core blind), so the gold sheet is unchanged.

## ADR-LABEL-RULINGS-2026-12-16: Owner rulings from the global gold set become a dated guide addendum
- **Context:** BQ-G5 found every second-reader disagreement on the lifecycle_and_society boundary. The owner asked to
  tighten those rules (2026-12-16).
- **Decision (lead):** `docs/LABELING_GUIDE_RULINGS_2026-12.md` records the owner's H39/H99 rulings as worked cases
  with gold work IDs (relevance boundary, core vs lifecycle, chemicals, records and notices, centrality); guide_v3
  is unchanged. Eight gold rows the owner kept as plastic-related lifecycle carried centrality `incidental`, which the
  taxonomy addendum reserves for not-related works; they are now `substantial`, and `scripts/merge_claude_labels.py`
  refuses a plastic-related row with `incidental` or `none`.

## ADR-CA-GOLD-AI-DRAFT-2026-12-16: California pool gold labels drafted by the agent, owner-checked
- **Context:** `bq1_estimate._gold_gate` withholds every quality estimate until all 500 California pool works and
  all global draws are labelled. The global block is done (BQ-G4). The CA sheet had 38 of 500 pool works labelled.
  The lead offered to finish the remaining 462 with the H39 method; the owner answered "do both" (2026-12-16).
- **Decision (owner, 2026-12-16):** the 462 unlabelled CA pool works (dev/test first, then the 350 train works) are
  drafted by the agent, read blind by Gemini (key label only), and checked blind by the owner in
  `scripts/review_claude_labels_app.py -- --block ca`: every low- and medium-confidence draft, every Gemini
  disagreement and a seeded 10% of the high ones. The owner's answer wins; differences become redrafts in
  `annotations_redraft_CL.csv`. This supersedes ADR-GOLD-EVAL-SET-2026-11-11's "train works get no owner gold
  labels" for these labels; the dev/test/train split and the F3 test-set rule stay. The 80 leak-check works stay
  for S5.7.
- **Guide:** the CA sheet stays `guide_v2` (BQ-G0), read with the taxonomy addendum and
  `docs/LABELING_GUIDE_RULINGS_2026-12.md`; the lifecycle tier and centrality are set as in the global block. No
  analytic lens is drafted for CA works.
- **Merge:** `scripts/merge_claude_labels.py --block ca` writes label fields into the existing blank pool rows of
  `annotations_SC.csv` with `atlas.gold_label_review.update_row`; it refuses unchecked flagged works, leak-check
  works, and any draft for a work the owner already labelled that differs from the owner's row.
- **Fix found on the way:** the CA sheet still has the pre-BQ-S5 header. `gold_label_review._parse` read those rows
  with the current column names, so every cell after `domain_tags` shifted (all 38 owner rows read as unlabelled in
  the review app), and widening the header on a save appended blank cells instead of moving them. Legacy rows are
  now read by their own header and moved to the current column order on widening (`_widen_record`); the estimator
  reads with `csv.DictReader` and was not affected.
