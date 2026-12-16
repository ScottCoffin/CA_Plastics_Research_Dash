# Session Log

| Date | Task | Outcome | Commit |
|---|---|---|---|
| 2026-11-05 | S0.1 | Completed; test/lint/build pass | `024fc66` |
| 2026-11-05 | S0.2 | Implementation and Actions checks complete; live Pages blocked by private-repo plan | `3f5e832` |
| 2026-11-05 | S0.2 | Completed; manual Pages deploy and live URL verified | `8a80fca` |
| 2026-11-05 | S1.1 | Completed; live OpenAlex/ROR contracts and cost logging verified | `0950ffe` |
| 2026-11-05 | S1.2 | Implementation and machine acceptance complete; owner review pending 0/100 | `aa1b64f` |
| 2026-11-05 | S1.2 | Completed; owner review 100/100 and 22 type corrections applied | `0cec765` |
| 2026-11-05 | S1.3 | Completed; land/state-waters polygons and known-point acceptance pass | `68828c3` |
| 2026-11-05 | S1.5 prep | Integrated owner-supplied candidate query/taxonomy evidence; no live query run | `b25c2df` |
| 2026-11-05 | S1.4 | Completed; GeoNames SQLite subset, aliases, blacklist, tests, and acceptance pass | pending commit |
| 2026-11-06 | S1.5 | Completed; versioned query renderer/cache, live count, precision/recall audit, tests, and acceptance pass | `cb2ef4f` |
| 2026-11-06 | S2.1 | Completed; resumable OpenAlex works ingester, filter smoke, fixture, tests, and acceptance pass | `15321be` |
| 2026-11-06 | S2.2 | Completed; C3 normalization, CA flags, QC report, fixture, tests, and acceptance pass | `7c80e60` |
| 2026-11-06 | S2.3 | Completed; deterministic provisional labels, topic joins, coverage QC, fixture, tests, and acceptance pass | `2ea7253` |
| 2026-11-06 | S2.4 | Completed; guarded daily workflow, typed 429/budget deferral, output commit guard, hosted smoke, and acceptance pass | `b3a315c` (implementation `3c31bd0`, smoke-input `4307477`) |
| 2026-11-06 | S3.1 | Completed; deterministic static-site exporter, schema/size contract, fixture payloads, acceptance, and full suite | pending commit |
| 2026-11-06 | S3.2 | Completed; accessible responsive app shell, hash filters, keyboard tabs, CSV export, stub tabs, acceptance, and full suite | `b701058` |
| 2026-11-06 | S3.3 | Completed; Experts filters, virtualized list, researcher drawer, browser screenshot smoke, acceptance, and full suite | pending commit |
| 2026-11-06 | S3.4 | Completed; institution leaderboard, sparklines, type chips, clustered map, Experts links, acceptance, and full suite | `f5877c3` |
| 2026-11-06 | S3.5 | Implementation and acceptance complete; 49 tests, Ruff, Chromium desktop/mobile and regression path pass; sealed in this Git checkpoint | sealed in this Git checkpoint |
| 2026-11-07 | S3.6 partial | Pages deployment and fixture C5 measurements verified; full-data performance DoD remains unmet pending approved query and representative export | pending commit |
| 2026-11-07 | S4.1 partial | Draft `guide_v1`, independent edge-case review, and preparation checks recorded; exact guide hash presented for owner approval; no annotation authorized | pending commit |
| 2026-11-07 | S4.2 partial | Deterministic fixture sampling/splits and author-group isolation verified; production sample remains gated on authorized export and leak-hit source | pending commit |
| 2026-11-06 | S4.3 | Tooling complete; synthetic CSV round-trip, Cohen's kappa, 15 focused tests and 71-test suite pass; human annotation gates remain pending | pending commit |
| 2026-11-06 | S4.4 | Evaluation harness complete; synthetic reproducibility, full 83-test suite, Ruff, and diff checks pass; corpus metrics remain gated | pending commit |
| 2026-11-06 | S6.1 partial | License-aware metadata locator and synthetic acceptance implemented; full 89-test suite, Ruff, diff check, and bounded Europe PMC HTTP 200 smoke pass. Eight synthetic rows (2 XML, 4 PDF, 2 none) are not candidate-corpus coverage; S6.1 remains unchecked pending corpus | pending commit |
| 2026-11-07 | S6.2 | Europe PMC JATS parser/cache complete; ten real CC BY article fragments and ten synthetic fixtures pass; 148 tests, Ruff, and diff checks pass; fixture-only section coverage is documented | pending commit |
| 2026-11-07 | S6.3 | GROBID/pdfminer PDF extraction and 30-PDF text-level spot check complete; 0 technical failures, 21 GROBID no-target, six fallback recoveries, 15 final no-target; 163 tests, Ruff, and diff checks pass; convenience sample only | `0c0293d` |
| 2026-11-07 | L1 | Inserted SPK-1..SPK-7 and AT-1..AT-11 in section 5 order with adoption levels and section 9 acceptance row references; focused roadmap validation and git diff --check pass | pending integration |
| 2026-11-07 | L1 retry | Corrected SPK/AT dependencies against add-on sections 5 and 8; recorded AT-3/AT-5 gate differences; SPK-7 has no direct section 9 cost row; focused diff review and `git diff --check` pass | pending integration |
| 2026-11-07 | L2 | Added gate markers to the 8 L2 and 6 L3 entries; verified all 18 SPK/AT adoption flags and marker assignments; `git diff --check` passes | pending integration |
| 2026-11-07 | L3 | Added a namespaced 15-entry Add-on A1 open-conflict register with section-2-derived task mappings and explicit unknown markers | pending integration |
| 2026-11-07 | L3 retry | Corrected Add-on A1 mappings: C4 S3.1/S11.2, C6 S3.6, C7 S3.2-S3.6; verified C1-C15 each once, Open, and concretely mapped; copied conflict/rule text and prior ADR prefix unchanged; `git diff --check` passes | pending integration |
| 2026-11-07 | L4 | Added A1-D1..A1-D7 with exact add-on defaults and proceed-with-default status; focused table validation and git diff --check pass | pending integration |
| 2026-11-07 | L5 | Created inactive Appendix A `config/query_v2.txt` and constant-only `src/atlas/query_v2.py`; no activation or API call. | Query 821 bytes SHA-256 `3b6d707346262437f6d5eb2f14dae814fd6d24a890782002e350ec1e2c842de1`; module 29 bytes SHA-256 `334c2798f81da267179fc00057ade956bb9cd9ae4c2135e03b2db84c9b760c3b`; exact checks and compile passed. |
| 2026-11-07 | L6 | Appended the Add-on A1 §0/§7 licence ledger with 28 named tools/projects, explicit unknowns, and the required reuse rules; prior REUSE entries preserved; handoff updated; `git diff --check` passed. | pending integration |
| 2026-11-07 | L7 | Added reciprocal base/add-on spec links, a dependency-free offline Markdown target checker, and a CI check. Repository scan, isolated missing-target failure, Python compile, existing CI steps, and diff check verified. | pending integration |
| 2026-11-07 | L8 | Added the exact 11 empty Add-on A1 acceptance stubs, zero-row fixture placeholders, offline scaffold checker, and CI step; positive and negative scaffold checks, compile, and diff check verified. | pending integration |
| 2026-11-07 | L9 | Completed the L1-L8 formatting and consistency pass; identifier, dependency, adoption, gate, mapping, default, hash, link, scaffold, compile, Ruff, and diff checks passed | pending integration |
| 2026-11-07 | L9 retry | Corrected the session-log table to one contiguous table; `git diff --check` passed | pending integration |
| 2026-11-07 | Orchestrator final review | Link/scaffold checks, 170 tests, build, Ruff rule checks, and diff check passed; Ruff format-check failed on both new checker scripts, triggering the two-failed-review stop | blocked pending owner direction |
| 2026-11-09 | L9 resume | Applied Ruff formatting; format, Ruff, compile, link, and script whitespace checks passed; scaffold check found a pre-existing `__pycache__` under acceptance stubs | pending integration |
| 2026-11-09 | L9 resume retry | Scoped the scaffold exception to a real `__pycache__` directory; exact 11-stub set, unexpected entry rejection, empty-stub enforcement, Ruff, compile, and diff checks passed | pending integration |
| 2026-11-09 | Orchestrator final acceptance | Link and scaffold checks, full Ruff rule/format checks, 178 tests, build, and diff check passed; Add-on A1 integration accepted locally | ready for owner review |
| 2026-11-09 | SPK-7 | Closed measured OpenAlex cost and S2.1 budget checkpoint from `79301e7`; 100/100 calls, free-only authorization, USD 0.026 metadata vs. USD 0.028 conservative account decrement retained; 199 tests, Ruff, and network-forbidden final rerun recorded by task verification. HTTP 500 without accounting metadata stops before retry; known-credit HTTP 500 retry remains accepted. AT-1 audit/promotion stays open. | `79301e7` |
| 2026-11-09 | AT-1 partial | Isolated audit query/cache path and identity validation, bounded resumable runner and partial outputs; recorded all 20 strata (405 rows, 354 unique, 51 repeated IDs, 95-row shortfall), four baseline counts within 10%, 240 credits / USD 0.024 metered cost; owner kept sample unsupplemented and left 500-row gate open. Labels remain blank; query not promoted. Network-blocked full suite: 222 passed; Ruff and format checks pass. | partial checkpoint; AT-1 unchecked |
| 2026-11-09 | S7.1 reconciliation | Reconciled unchanged registry implementation `46e58e7`; 24 records, 15 distinct eligible seed identities, required provenance/tier/URL/last_checked fields documented; prior independent focused and full-suite acceptance evidence retained. Records-only closure. | closure commit |
| 2026-11-09 | S7.2 | Verified all 15 eligible monitoring source identities and documented access, format, license, cadence, tier rationale, and field-map state. Only SF Bay / 5 Gyres is Tier A; raw particle count and sample volume remain separate, with concentration and size/mesh normalization deferred. Focused: 11 passed; network-blocked full suite: 226 passed; Ruff and diff checks pass. | pending checkpoint commit |
| 2026-11-09 | S7.3 partial | Added local-only SF Bay / 5 Gyres normalization and QC; reviewed 315 sample rows / 314 identities, 44,226 particle rows, 63 computed / 251 null concentrations, raw/unique invalid-volume counts 15/14, and one duplicate-conflict category. Focused 10 tests, offline full 232 tests, Ruff, and diff checks pass per executor/tester. Rights remain unresolved (ODC BY package metadata, empty resource license, historical CC BY 4.0 note, official redirect HTTP 403); no raw or normalized data committed/published; S7.3 remains unchecked. | pending partial checkpoint commit |
| 2026-11-09 | S7.4 | Added DataCite DOI candidate discovery, caller-supplied JATS data-availability extraction, CLI, fixtures, and real 50-record review. Results: 5 positive, 40 negative, 5 unresolved; resolved precision 5/45 (11.1%), all-candidate positive share 5/50 (10.0%), and five positive DOI candidates across three apparent dataset families. Candidate-level agent labels are not owner labels or verified paper links; historical per-record query membership is unavailable and future collection now records it. No payload downloads or auto-ingest. Focused 5 tests, full 237 tests, Ruff, and diff checks accepted by executor/tester. S7.4 complete; S7.3 rights gate remains. | pending checkpoint commit |
| 2026-11-09 | S7.5 partial | Added cited monitoring catalogue, filterable sample table, schematic clustered map, and sample-derived matrix/region/year coverage view. Public catalogue contains 24 records (15 verified seeds, 9 discovery) and zero observations; private local preview contains 314 rows / 277 valid coordinates. Focused six tests and runtime CI wrapper accepted; browser measurements were 314 rendered / 277 mapped, 37 valid-coordinate unknown-matrix rows, and 240 unknown-matrix filter rows / 206 with valid coordinates. Public output and private alias rejection checks passed. S7.5 remains unchecked pending rights-cleared observations for public map/gaps acceptance. Node.js 20+ runtime requirement recorded for later S10 environment pinning. | partial checkpoint |
| 2026-11-09 | A2 integration | Integrated Add-on A2 into TODO (EM-1..18), DECISIONS (ADR-A2-OWNER, A2-C1..C15), QUESTIONS (A2-D1..D11, A2-INT-1..3), spec.md, REUSE.md, CLAUDE/AGENTS/MEMORY, and an A2 scaffold checker plus CI step; links/scaffolds/lint/build pass; 246 tests pass, 2 pre-existing UTC-date failures in test_openalex_budget fixed separately in 4b2154f; owner accepted all pending defaults | this commit |
| 2026-11-09 | EM-1 | A2 vocabularies, keyword rules, Need Ledger XLSX→CSV validator/QC (70/70, 0 hard errors), local-only quote checker, draft guide_v2 addendum; check_em1 and full gate pass (367 tests) | this commit |
| 2026-11-09 | EM-2 partial | Fetched Regional Board layer (9 features), committed simplified GeoParquet, offshore rule vs CDFW state waters, EAT-12 real test; full gate 407 passed; unchecked pending S5.4 and view wiring | this commit |
| 2026-11-09 | S8.1 | Grant C3 schema, frozen grant_key, normalization/validation/Parquet writer, provisional rule labels; 64 tests; full gate 471 passed | this commit |
| 2026-11-09 | EM-1 follow-up | Quote regression 69/70 (+1 accepted exception) vs Zotero PDFs; checker handles elisions and one layout interruption; N2.9/N4.1 shortened (N3.2 source typo accepted as owner exception); guide_v2 approved; A2-D11 confirmed; SPK-1..4 authorized; gate 477 passed | this commit |
| 2026-11-10 | SPK-1 partial | Opt-in Pages deploy of 5/25/100 MB synthetic Parquet: 206 + CORS *, lazy DuckDB-Wasm reads (1.2 MB for 100 MB); G-HOST = Pages only ≤25 MB; R2 leg pending owner | this commit |
| 2026-11-10 | SPK-2 partial | Parquet writer×option×DuckDB-Wasm matrix all 15/15 (lead re-ran); G-PARQ = DuckDB 1.1.1 + zstd; Framework leg deferred to SPK-3 | this commit |
| 2026-11-10 | SPK-4 | Bit-mask vs Mosaic at 30k/100k × 5 runs: bit-masks win cold start and meet budgets with exact counts; G-FACET = bit-masks main page; Mosaic correctness to AT-6 | this commit |
| 2026-11-10 | S8.2 | NIH RePORTER ingester (CA + terms-only sweeps, backfill/incremental, defer pattern); live backfill 196 grants; 505 tests pass | this commit |
| 2026-11-10 | S10.4 partial + CI repair | Lock/Dependabot/SECURITY.md; fixed CI-only failures (S3.5 link to ignored file; untracked A1 release .gitkeep); CI now fails only on owner S7.6 WIP test/lint | this commit |
| 2026-11-10 | S8.4 | USAspending ingester with pagination ceiling defer, CA sweeps, bulk path, noise notes; live backfill 66 grants; 537 tests pass | this commit |
| 2026-11-10 | SPK-3 + SPK-2 | Shell bake-off (clean lead re-run): G-SHELL = Framework 1.13.4; SPK-2 part (a) 5/5 so SPK-2 complete | this commit |
| 2026-11-10 | S8.9 | Grants Portal open-calls panel + daily deploy refresh; lead tightened keywords (all 9 initial hits were water recycling); browser smoke ok | this commit |
| 2026-11-10 | S8.3 | NSF ingester; lead ran incremental (25) and backfill (316 grants, 936 free requests) | this commit |
| 2026-11-10 | S10.1 | Status page + drift alarms + run-history log; lead fixed spend matching (since job start), works_added floor, `/build/` ignore anchor, export_site format; 565 tests | this commit |
| 2026-11-10 | S8.6 | OPC/Delta adapters, cross-source dedupe (593→514 clusters) + overlap report, manual curation CSV; COAST/SCC gaps documented | this commit |
| 2026-11-10 | S8.5 | Sea Grant scraper; 14 relevant projects; all 5 OPC microplastics projects cross-checked | this commit |
| 2026-11-10 | S9.1 | Work-grant links: 17 exact award-ID links, all spot-checked (0 incorrect); questions S9.1-A/B with defaults | this commit |
| 2026-11-10 | S8.10 | Funding awards UI + grants export (514 grants); perf ≤64 ms; lead all-tab smoke clean | this commit |
| 2026-11-10 | S9.2 | Work-dataset links (1 DataCite link), drawer/registry evidence display, opt-in export; site payloads unchanged | this commit |
| 2026-11-10 | S11.4 | Atom digest feed (2 papers + 30 awards) rebuilt on deploy; lead added a future-date cutoff | this commit |
| 2026-11-10 | Overnight handoff | All ungated tasks done; HANDOFF owner actions + RESUME_PROMPT written; REUSE spike licences; MEMORY gate line | this commit |
| 2026-11-10 | S7.6, S10.4, SPK-1 | S7.6 watch fix + CI green (96d09e5); S8.9 test date pinned; R2 leg measured at data.plastiverse.live; owner defaults confirmed | this commit |
| 2026-11-10 | Domain move | Site on plastiverse.live; feed links updated (ids frozen); R2 CORS verified from live origin | this commit |
| 2026-11-10 | S8.7 | NOAA Marine Debris awards FY2015+ via USAspending ALN 11.999 (22 awards, 8 new) | this commit |
| 2026-11-10 | S7.3 | SF Bay / 5 Gyres closed: owner CC BY 4.0; license object on outputs; REUSE row | this commit |
| 2026-11-10 | S7.5 | 314 cleared SF Bay / 5 Gyres observations public; clearance file gates publication | this commit |
| 2026-11-10 | S8.8 | SWRCB awards via FAAST public search (2 awarded rows; contacts never stored) | this commit |
| 2026-11-10 | S7.7 | Sierra snow literature rows (40) published; S7.8 CEDEN task added | this commit |
| 2026-11-10 | S7.8 | CEDEN concentrations joined (63 kept, 78 filled); 56 QA samples removed from public map; weekly CEDEN watch | this commit |
| 2026-11-10 | AT-1 | Owner labels complete (82.8%); v3 candidate + ingester support; 76-work repeat sample; licenses; Zenodo release v2026.11.10; review app fixes | this commit |
| 2026-11-10 | S2.2 / S10.2 | Near-duplicate collapsing; governance gaps (issue link, REUSE, disclosure, suppression/overrides/merges) | this commit |
| 2026-11-11 | AT-1 | Owner scope: plastics LCA/recycling/alternatives added to v3; repeat sample regenerated (143) | this commit |
| 2026-11-11 | S10.3, EM-16, EM-18, S7.5 | Zenodo DOI 10.5281/zenodo.24124016; link-out registry + checker; DTSC timeline; monitoring paging | this commit |
| 2026-11-11 | AT-1, S2.1-B, S8, S7.5, S10.2, EM-16 | Query v3.1 promoted; grant relevance review; monitoring basemap + matrices; CI experts export; GOV-B | this commit |
| 2026-11-11 | S2.1-B, S3.6, S7.5-UX, S11.3 | Real v3.1 backfill live; owner labels + Haiku work relevance at export; experts filter 519->5.5 ms; interactive monitoring map; grant review app | this commit |
| 2026-11-11 | AT-2 | Institution types carried forward to v3.1 ranking (168 rows, 52 new top-100 entrants queued); labeled_works count fix | this commit |
| 2026-11-11 | S3-UX, S8 | Experts topics/sort/citations; interactive institutions map + topic bars; institution evidence maps; author auto-merges; grant strong-term rule; owner grant review applied; works review app | this commit |
| 2026-11-11 | S8-VIZ, S3-UX2, gates | Grants Sankey suite; map labels; topic sort; drawer abstracts; whole-record plastics citations; fallback OpenAlex key; owner clears A1 gates | this commit |
| 2026-11-11 | ADR | Observable Framework deferral recorded with CI-checked revisit triggers | this commit |
| 2026-11-11 | S9.3-UX, S9.4 (spec) | Drawer metrics strip and collapsible sections; frequent co-authors; first-click bug fix; collaboration network written up | this commit |
| 2026-11-11 | S4.2 | splits_v2: 500-work stratified v3.1 pool + 80 leak-test works; size-aware author-group splits | this commit |
| 2026-11-11 | S2-COVERAGE | Karapetrova forensics; raw-affiliation and carry-forward CA inference; raw-affiliation scope and author-anchored ingest; CA-only export; corpus 1,896 works | this commit |
| 2026-11-11 | S1.2-AGENCIES, S5.1-AL, S8-TABLE | State agencies differentiated; owner top-100 review restored and protected; active-learning relevance app; sortable funding table | this commit |
| 2026-11-11 | S3-INST, topics, specs | Collaborator clarity (Doñana), top experts per institution, Risk assessment topic (hatched), grant tags recomputed at export; specs S9.5 bios/photos, S9.6 outreach, S3.8 SEO | this commit |
| 2026-11-11 | handoff | Context at 80%: handoff to a fresh orchestrator via RESUME_PROMPT.md | this commit |
| 2026-11-11 | AT-3 | SQL analytics (DuckDB 2.0.0): fractional counts, bootstrap stability, year x tag, co-occurrence; `works.is_retracted`; owner confirmed two state-agency overrides | this commit |
| 2026-11-11 | AT-4 | Serving bundle: Appendix C bit-sets, facets.js, title search, abstract-free Parquet, institution tiers; wired into ingest_works and CI | this commit |
| 2026-11-11 | AT-11 | CI guards: raw/normalized schema and payload checks before the daily commit; failure-mode tests | this commit |
| 2026-11-11 | AT-10 (partial), AT-4 UI | Release pipeline (methods card, checksums, release.json, About DOI); Institutions tiers view; check_s10_3 abstract check made key-based | this commit |
| 2026-11-11 | S2.5 (partial) | Europe PMC recall benchmark 51.0%; DOI ingest deferred by the budget guard | this commit |
| 2026-11-11 | S2.5c, S9.5 (partial) | ORCID enrichment (employments, carry-forward evidence, bios) and Wikidata photo metadata | this commit |
| 2026-11-11 | S2.5d (partial) | DataCite outputs by expert ORCID (98 plastic-related, 84 not in corpus) | this commit |
| 2026-11-11 | handoff | Usage window at 91%: handoff via RESUME_PROMPT.md; audit script gains --extra-dois | this commit |
| 2026-11-11 | review-apps | Search-term highlighting in the three review apps; Streamlit watcher off (torchvision traceback); .agent/HUMAN_TASKS.md; photo review sheet | this commit |
| 2026-11-11 | review-apps | Owner rule: >10-case reviews get Streamlit apps; institution-type and expert-photo review apps; atlas.csv_review | this commit |
| 2026-11-11 | topic | Plastisphere topic (taxonomy seeds, topics.js per-topic hatch); labels, site data, analytics, bundle rebuilt | this commit |
| 2026-11-11 | relevance-rules | Plastisphere narrowed; micro-nano plastics always relevant; mis-attached OpenAlex abstracts blanked; stale author files pruned | this commit |
| 2026-11-12 | S2.5/S6.1/S9.5 | ORCID DOI ingest (+117), eScholarship evidence + basis (+19), S6.1 corpus report (PMCID fix), drawer profiles (worker), email redaction in committed tables | this commit |
| 2026-11-12 | S2.5/S5.1/S6 | Owner decisions committed; 146 additions queued; S5.1 dev eval (closed via gap); S6.2/S6.3 closed; gold-labelling app; ROR researcher ingest (+1) | this commit |
| 2026-11-12 | S9.3/H5/AT4/S9.6a | Expert full page + metrics (m-quotient, rising, histogram, primary affiliation); H5 answers applied; MiniSearch; Framework installed; outreach contact builder; gateway-504 budget fix | this commit |
| 2026-11-12 | AT-5 | Framework app: all five tabs + Overview ported lift-and-shift (4 Haiku workers), deployed under /app/ beside the classic site; check_at5, preview + headless smoke | this commit |
| 2026-11-12 | EM-5 | Evidence Map shell as Framework page (facets, hash, drawer, link-out strip); linkouts.json export with trigger rules (2 Haiku workers) | this commit |
| 2026-11-12 | EM-16/EM-18 | Related Resources page and DTSC timeline (Policy) page in Framework; linkouts.json fields extended; dtsc_timeline.json export (2 Haiku workers) | this commit |
| 2026-11-12 | EM-6/EM-7 | Evidence Map V-3 pipeline flow (methods card) and V-4 trend panel (topic trends + CA share of global output, 1 OpenAlex request) (2 Haiku workers) | this commit |
| 2026-11-12 | UX-0/UX-1/UX-21 | Owner UX spec integrated (TODO UX section, ADR-UX-SPEC, UXD-1..9); live Playwright+axe+Lighthouse audit (spec Section 1A); Classic-site link fixed, new-version banner, lang/viewport via postbuild | this commit |
| 2026-11-12 | UX-2 | expert.html: parseExpertId (hash, ?author=, ?id=), plain missing/malformed/not-found messages (1 Haiku worker) | this commit |
| 2026-11-12 | UX-3 | Internal vocabulary removed from public text (classic + Framework + DTSC labels); check_public_text.py in CI and deploy (1 Haiku worker) | this commit |
| 2026-11-12 | UX-22 | Contrast and link underlines (style.css), ported pages as light panels in dark theme, sidebar toggle aria-label (postbuild); axe 0 contrast nodes light+dark | this commit |
| 2026-11-12 | UX-4 | Evidence map: one in-development notice, placeholders removed, intro matches controls, loaded/failed status with Retry (1 Haiku worker) | this commit |
| 2026-11-12 | UX-23 | One h1 on Experts and Funding; heading skips removed on every /app/ route (1 Haiku worker) | this commit |
| 2026-11-12 | UX-24 | Monitoring CLS 0.52 -> 0.04 (static quality-note lead), no headings inside summary; grants.html aria/dl/th/nested fixes (1 Haiku worker) | this commit |
| 2026-11-12 | UX-6 | Institution counts explained (211 any work vs 161 plastic-related) and defined on Overview, About and Institutions (lead inline) | this commit |
| 2026-11-12 | UX-8 | Funding: headline dollar sum removed (app + grants.html), per-source subtotals with caveat, rows-per-page default stated (1 Haiku worker) | this commit |
| 2026-11-12 | UX-9 | Monitoring: filtered CSV download with citations and licences, ISO dates, unit headers, licence glosses (1 Haiku worker) | this commit |
| 2026-11-12 | UX-11 | Related resources: single reuse badge, unstated fields hidden, NCEI and Plastiverse stewards with source links (lead inline) | this commit |
| 2026-11-12 | UX-12 | Policy timeline: '1 Oct 2026' dates in <time>, acronyms expanded on first use (1 Haiku worker) | this commit |
| 2026-11-12 | UX-14 | Overview: refresh time '12 Nov 2026, 17:09 UTC' in <time>, duplicate Labeled works tile hidden, Start here row (lead inline) | this commit |
| 2026-11-12 | UX-10 | About: How to cite, licence statement from the committed licence files, developer sentences rewritten, Glossary link (lead inline) | this commit |
| 2026-11-12 | UX-7 | Glossary page linked from every footer; inline term links on Experts and Institutions (1 Haiku worker) | this commit |
| 2026-11-12 | UX-25 | Mobile and metadata: 375 px overflow gone, favicon 404 fixed, meta descriptions, 24 px targets (1 Haiku worker) | this commit |
| 2026-11-12 | UX-18 | Naive-user Playwright task scripts; 6/6 tasks pass locally (1 Haiku worker) | this commit |
| 2026-11-12 | UX-15/UX-16 | Experts list loading/failed/no-results states and axe-clean rows (1 Haiku worker); volume-not-strength captions on Experts, Funding, Evidence (lead) | this commit |
| 2026-11-12 | S2.5 | eScholarship fetch complete (72 remaining items, no 403); evidence parquet updated for the next export | this commit |
| 2026-11-12 | UX-26 | Owner batch: light theme, drawer/header fix, bylines + named co-authors, proportional topic chips, Spring photo, reactive Evidence map (table, heatmap, trends, 2-week callout, collapsed flow) | this commit |
| 2026-11-13 | REL-1, UX-27, UX-28, UX-29, S9.4 (partial), S3.8 (partial) | Relevance audit + plastic-only Evidence map with heatmap-driven table; funding viz merged into Framework; current-affiliation filter; collaboration network page; SEO pages/sitemaps; Spring photo credit | 6 commits |
| 2026-11-14 | AT-5 (H16 root switch), UX-30, UX-31, REL-2, S9.3 (partial), S9.4 (sigma.js, networkx), S3.8 (AI crawlers), UX-19, UX-20 | Framework app at the site root with redirect stubs; Evidence map selection feedback; institution page; auxiliary chemicals topic; expert badges; sigma.js network; robots allows AI crawlers; WCAG failure table; session materials refreshed; daily ingest date-cap fix (failed 2026-11-12/13) | this commit |
| 2026-11-14 | VD-0 | Visual design assessment (ux_audit + Lighthouse on 12 live routes, design probe, palette validator, contrast) and spec `docs/VISUAL_DESIGN_SPEC.md` ("Pacific Contour"), style tile, baseline JSON, motif script; TODO section VD (VD-1..VD-13), ADR-VD-SPEC, VD-D1..D8, H24/H25 | this commit |
| 2026-11-14 | VD-1 | Pacific Contour design tokens, Framework mappings, five page palette aliases, CSS-literal ratchet/test/CI; 1 Luna agent; 1565 tests and all-route axe/browser inspection | this commit |
| 2026-11-14 | VD-2 | Self-hosted Barlow Semi Condensed 600/700, Pacific Contour type scale and surfaces, relative preload; all-route platform-font/axe inspection, Policy CLS 0 median; 1 Luna agent; 1570 tests | this commit |
| 2026-11-15 | VD-3 | Grouped icon sidebar, accessible responsive header/menu/hash search, footer and coastline mark; Framework list/region violations closed on all routes; Resources CLS guard; 1 Luna agent; 1574 tests | this commit |
| 2026-11-15 | VD-4 | Section 5 shared component layer, unlisted/noindex living styleguide, 24-symbol accessible icon sprite; axe-clean responsive reference with actionable targets >=24 px; 2 Luna agents; 1577 tests | this commit |
| 2026-11-15 | VD-6a | Experts adoption complete; 1,595 passed, 9 expected placeholder skips; local assembled desktop/mobile browser acceptance | this commit |
| 2026-11-15 | VD-6b | Collaboration network adoption; 19 focused tests, 1,595 passed with 9 expected skips, 13-page build, local assembled desktop/mobile acceptance | this commit |
| 2026-11-15 | S2.6 | Null OpenAlex author IDs repaired (ORCID / name+institution / curated); Jeff Wagner restored; +21 experts; 1,655 passed, 9 expected skips | this commit |
| 2026-11-15 | UX-28 follow-up | Funding Sankey click drill-down restored (owner request); built-page click test + axe clean; 1,659 passed, 9 expected skips | this commit |
| 2026-11-15 | NET-1 | Land to Sea Microplastics Consortium linked: UC Davis host card with logo, member pointers, expert badges, LO-13, SEO subOrganization, owner disclosure; 1,702 passed, 9 expected skips | this commit |
| 2026-11-16 | VD-7a | Monitoring visual adoption deployed: shared caution/disclosures/filter/map surface, 320 px reflow and complete marker/filter/details interactions; 1,702 passed, 9 expected skips; live Lighthouse 97/100 with CLS 0 | implementation `6e89d172` + this records commit |
| 2026-11-16 | VD-7c | Evidence visual adoption deployed: four callouts, topic dots, chart cards, UX-30 preserved; one details load and row-derived trend; 1,706 passed/9 expected skips; live Lighthouse median 92, a11y 100, CLS .088 | implementation chain through `435ba318` + this records commit |
| 2026-11-16 | VD-8 | Policy/Resources/About/Glossary visual adoption deployed; 1,706 passed/9 expected skips; eight exact-viewport route checks axe clean; live Lighthouse performance 100/100/99/100, a11y 100, CLS 0 | implementation `47b0e56a` + this records commit |
| 2026-11-16 | VD-10 | Display labels for vocabulary slugs: shared/labels.js on Experts, Institutions, Institution, Funding, Evidence and Network; no F10 slug on screen, URL values unchanged; clean-worktree pytest 1,706 passed (+28 rerun outside the repo temp root) | this commit |
| 2026-11-16 | VD-13 | Overview entry-card counts in build_metadata.json (awards, monitoring samples/sources, network experts/links, plastic-related works); cards match their pages; clean-worktree pytest 1,719 passed | this commit |
| 2026-11-16 | VD-9 | Chart and map colour system: shared/palette.js (Okabe-Ito 7/6 + Other, teal ramp, chrome), monitoring/funding/network/heatmap sets replaced; full gate 1,728 passed/13 skipped; found pre-existing /network CLS 0.421 (VD-14) | this commit |
| 2026-11-16 | VD-14 | /network CLS fix: static page header and callout instead of a runtime display() cell; local CLS 0.42 -> 0 | this commit |
| 2026-11-16 | VD-6c | Institutions/Institution visual adoption: headers, callouts, segmented toggle, tier cards, icon map controls, reserved chip row; CSS on tokens | this commit |
| 2026-11-16 | VD-7b | Funding visual adoption: single head, caution/info callouts, filter panel + More filters, Chart/Table on all five charts; CSS on tokens | this commit |
| 2026-11-16 | VD-11 | Classic expert profile and SEO template on Atlas tokens and local Barlow fonts; S3.8 abstract guard ignores DOIs | this commit + `S3.8` fix commit |
| 2026-11-16 | UX-32 | Accessibility rows fixed; axe 0 on 14 routes; remaining rows are accepted 2.5.8 exceptions; pass-script false positives fixed | this commit |
| 2026-11-16 | VD-17 | Framework stylesheets have 0 hex literals outside tokens.css; ratchet cap 0 | this commit |
| 2026-11-16 | VD-15 | Context pages (Policy, Resources, About, Glossary) get the shared page header and icons | this commit |
| 2026-11-16 | VD-16 | Evidence map Trends, Heatmap and Pipeline flow get Chart/Table controls with table panes | this commit |
| 2026-11-16 | VD-12 (partial) | design_snapshots.py and global acceptance record; Evidence eyebrow icon; owner review H25 pending | this commit |
| 2026-11-16 | records | Handoff and memory for the VD-9..VD-17 / UX-32 run | this commit |
| 2026-11-16 | VD-18/VD-19/VD-20 | H25 owner feedback: visual polish, site-wide search, network layout and cluster labels; H26 closed; H27 waits on certificate | 4a01550b, 1f11d4ac, this commit |
| 2026-11-16 | VD-21..VD-24 | H25 round 2: top nav, Overview rework, Monitoring map tools, headings/page heads/tooltips; Impeccable intro option and owner decision to adopt Plane Poster (VD-25) | this commit |
| 2026-11-17 | VD-25 | Plane Poster world site-wide (tokens, shell, Overview, task colours, Archivo); Pacific Contour kept as release design-pacific-contour-2026-11-16 | this commit |
| 2026-11-17 | VD-27 + EM-17 (partial) | Owner feedback round 3 (favicon/mark, full-width notices, Funding heatmap filtering, Experts/Network filters, Overview pipeline, About rewrite with living flow) and the OPC Solutions track panel with review app; owner review H28 | this commit |
| 2026-11-17 | VD-28 | Network mobile search, full-screen details sheet, exit button | this commit |
| 2026-11-17 | VD-29 | Tooltips clamped to the viewport, smaller help icon, boxed text full width, favicon encoding fix; owner switched Pages back to GitHub Actions | this commit |
| 2026-11-17 | VD-29 follow-up | Page titles no longer self-links (postbuild unwraps h1 anchors) | this commit |
| 2026-11-17 | VD-29 fix + VD-31 | Favicon as base64 (live icon was a black square: Framework double-escaped %23); creator credit replaces disclaimer and About disclosure; larger footer links | this commit |
| 2026-11-17 | VD-30 | Homepage map spring intro (Web Animations, no library); About section text full width | this commit |
| 2026-11-17 | VD-32..VD-35, ING-LOOKBACK/403/SAFETY | Resources icons and links, no repo links (mailto corrections), Evidence journal filter and 2-yr mean citedness, owner logos and compact page heads; daily ingest fixed (paid from_updated_date filter) with lookback, deep sweep and alert issue | this commit |
| 2026-11-17 | end of session | NOTIFY-AB, platform plan, Impeccable global-landing structure locked (Tile cartogram + steer), MAIL-1 partial (cron off); PLAT-1/PLAT-2a not started (workers stopped for budget) | this commit |
| 2026-11-17 | PLAT-2 design | Landing scroll story approved (Plastiverse Live, logo palette); build spec docs/PLAT_2_LANDING_SPEC.md, direction contract v2, ADR-PLAT2-SPECTRAL-STORY; agent state tracked for cross-machine handoff | 1ed81e31, 2e53fb02, this commit |
| 2026-11-17 | MAIL-1 fix | Digest "new this week" also requires pub_date within 60 days (19 works, not 1,565); Monday cron re-enabled (no-op without secret); owner accepted PLAT2 defaults (ambassador page describes the role) | this commit |
| 2026-11-17 | PLAT-1 | California moved to /california/ (clean break, no redirects; expert.html and SEO pages under site/california/; search, feed, ntfy, llms retargeted); 6/6 UX tasks, axe 0 on 14 routes | this commit |
| 2026-11-17 | PLAT-2a | World geometry and global country counts for the landing (40 credits); release design-plane-poster-2026-11-17 cut before the PLAT-1 deploy (owner request) | this commit |
| 2026-11-17 | PLAT-2c | /ambassadors placeholder with the owner role list (QC institutions/experts, community groups, monitoring data, policy goals); axe 0 | this commit |
| 2026-11-17 | PLAT-2 | Plastiverse Live landing: scroll-story engine port, offline assets, self-hosted fonts, check_plat2 0 failures, finish review 6 fixes, DESIGN.md; Lighthouse 85 local (control 84) | this commit |
| 2026-11-18 | GA-1 | Global data app design (Impeccable): Scope ladder chosen with owner steer; prototype with real OpenAlex sample (350 credits); finish review fix -> ship (8/8); axe 0; DESIGN.md merged | this commit |
| 2026-11-18 | GA-2 | /explore built in Framework from the GA-1 prototype (Haiku x2 + lead); explore data pipeline in the daily ingest; axe 0, no console errors; Haiku finish review fix -> ship (5/5) | this commit |
| 2026-11-18 | GA-3, PLAT-2d | Phone Menu drawer and 70-82% phone map on /explore; landing links /explore; network label removed; /explore in sitemap and llms.txt; global expert profile assessment ($0 plan GX-1..7) | this commit |
| 2026-11-18 | LOGO-1 | Landing footer logo animation (MP4 near-viewport, poster fallback, Pause/Play); Explore agent on Haiku; GX owner decisions recorded; handoff for a fresh orchestrator | this commit |
| 2026-11-18 | A3-INT | Add-on A3 integrated: 52 BQ tasks, A3-D/C/Q registers, ADR-GOLD-GLOBAL (proposed), ADR-A3-PUBMED, H36-H40, REUSE ledger, docs/A3_SOURCES.md, scripts/check_a3_scaffold.py in CI; owner rule: OpenAlex verified facts over spec | this commit |
| 2026-11-18 | PLAT-2b | Live global evidence-map counts (30 cell queries/day, 300 credits), landing table + canvas use them; owner A3 answers recorded (A3-ANSWERS + Q8/Q11/Q15, PLAT-4a split) | this commit |
| 2026-11-18 | BQ-0 | A3 [VERIFY] recon (root is global; no pmid stored; PubMed cap 10,000; NCBI 3/10 rps + tool/email registration, H41; T10753 via primary_topic.id; ca_basis/ca_any_author provenance); pyproject licence MIT; baseline 2,283 passed | this commit |
| 2026-11-18 | BQ-S8 | Operator-limit test (burst 429 retried, 0.25 s throttle) + caller table; gap: run_at1_audit.py bypasses the client (manual --live) | this commit |
| 2026-11-18 | BQ-3.1 | Network build documented (constants, layout, communities, schema s9.4-v1.1); possible select_nodes docstring/code mismatch noted | this commit |
| 2026-11-18 | BQ-G1 | Gold status: 38/150 evaluation works labelled (dev 17, test 21), no gold release; scripts/report_gold_status.py | this commit |
| 2026-11-18 | BQ-1.2 | Failure taxonomy (20 classes, 2 pending BQ-S9 placeholders) seeded from REL-1 and A3 | this commit |
| 2026-11-18 | BQ-1.6 | Count reconciliation: 1,919/1,583/1,849/2,037/1,749 traced to fields; possible bugs: >=10 curation exclusions match no work, Now line omits 70 works | this commit |
| 2026-11-18 | BQ-R1 | "Authors" rename: /california/authors + redirect stub, visible text, glossary term, terminology lint (text, attributes, JSON method); Haiku review found the /explore PANELS bug (fixed) | this commit |
| 2026-11-18 | BQ-G0 | Guide addendum A3 (guide_v3): candidate sets, anchor rule, lifecycle tier + tie-break, scope list, tags, centrality, lenses, 6 template fields, calibration cases with OpenAlex IDs, CA backfill; Haiku review (14 findings) applied; owner approved | this commit |
| 2026-11-18 | LIC-1 | Code licence PolyForm Noncommercial 1.0.0 (owner); data licence question LICENSE-DATA-NC | this commit |
| 2026-11-18 | PLAT-2b v2 | Stricter evidence cells (owner): topic terms in titles only, title vocabulary per row; live grid refreshed (300 credits) | this commit |
| 2026-11-18 | LIC-2 | Atlas-made data licence CC BY-NC 4.0 (owner); third-party rows keep their terms | this commit |
| 2026-11-19 | LAND-1 | Landing stage full bleed above 1440 px; Regions nav unboxed; evidence-table contrast (70% ramp) | this commit |
| 2026-11-19 | LAND-2 | Landing logo intro (MP4 once, hold on poster), 2x scroll cue with arrow, 2x skip link | this commit |
| 2026-11-19 | LAND-3 | Logo intro 2x (100vh box, 105vw on phones), continuous loop, toggle hidden until keyboard focus | this commit |
| 2026-11-19 | LAND-4 | Intro logo 20% faster, plays once and holds on the full logo, tagline clipped, no toggle | this commit |
| 2026-11-22 | NET-2 | select_nodes counts only Atlas co-authors; network rebuilt; stale networkx comments fixed | this commit |
| 2026-11-22 | CNT-2 | California Now line remainder entry and population label | this commit |
| 2026-11-22 | OA-2 | run_at1_audit routed through the shared OpenAlex client | this commit |
| 2026-11-22 | BQ-G7 | Boundary cases recorded with verified quotes | this commit |
| 2026-11-22 | BQ-S1 | Search vocabulary register (163 terms) with schema test | this commit |
| 2026-11-22 | BQ-V.0 | Sigma benchmark spike, N_MAX proposal | this commit |
| 2026-11-22 | BQ-S6 | Theme anchor sets (42 anchors) | this commit |
| 2026-11-22 | CNT-1 | Unmatched exclusions classified; 2 carried to duplicate keepers | this commit |
| 2026-11-22 | BQ-G2 | Gold design freeze with HT weights | this commit |
| 2026-11-22 | BQ-S9 | PubMed coverage stage 1, payload, triage app | this commit |
| 2026-11-22 | BQ-2.1 | Denominator series definitions and builder | this commit |
| 2026-11-22 | BQ-S4 | Language probe (16 term sets, USD 0.064) | this commit |
| 2026-11-22 | BQ-3.2 | Collaboration network metrics payload | this commit |
| 2026-11-22 | BQ-2.2 | Denominator fetch/cache, pollution-core v0, R2 rerun | this commit |
| 2026-11-22 | BQ-1.5 | Anchor overlap probes (no large independent set) | this commit |
| 2026-11-22 | BQ-S10 | Review-string replay (2 of 3) | this commit |
| 2026-11-22 | BQ-2.3 | Trend metrics with CAGR CIs | this commit |
| 2026-11-23 | BQ-S5 | Taxonomy crosswalk + owner proposal (D1-D10); open for H40 | this commit |
| 2026-11-22 | BQ-3.4 | Collaboration panel on the network page | this commit |
| 2026-11-22 | BQ-R2 | Glossary entries and Further reading | this commit |
| 2026-11-25 | BQ-1.3 | Language and theme recall probes (Wilson CIs, anchors 37/42, T10753 82%); new machine onboarded | this commit |
| 2026-11-25 | BQ-2.4 | denominators.json + C/A share on V-4 + B/A on /explore Trend | this commit |
| 2026-11-25 | PLAT-4a (partial) | Global raw fetch tooling + estimate; paging blocked on OpenAlex key (H43); budget guard 401/403 reserve | this commit |
| 2026-11-25 | BQ-S2 | Candidate plastic-v3.2 (64 terms, +1.3% records), recycler removed after per-term probe | this commit |
| 2026-11-25 | PLAT-3 (slice 1) | Region registry, loader and region-name ratchet; no behaviour change | this commit |
| 2026-11-25 | PLAT-3 (slice 2) | Scope constants from the registry, --region on pipeline CLIs; outputs unchanged | this commit |
| 2026-11-25 | UX-13 (part a) | Monitoring filters saved in the URL hash; PLAT3-DATA-PATH question recorded | this commit |
| 2026-11-25 | PLAT-3 (slice 3) | Region data folder from the registry; California stays at site/data (default PLAT3-DATA-PATH) | this commit |
| 2026-11-25 | PLAT-4 (slice 1) | Local partition of the global raw store (unscreened, pmid, regions); data/processed/global ignored | this commit |
| 2026-11-25 | PLAT-4 (slice 2) | Institution-registry join for region predicates; shared ca_flag rule | this commit |
| 2026-11-25 | PLAT-4a (fix) | OpenAlex request spacing 0.6 s (free keys: 2 boolean-heavy req/s); H43 done | this commit |
| 2026-11-25 | PLAT-4a (backfill day 1) | 80,795 global works fetched; network errors defer instead of crashing | this commit |
| 2026-11-25 | BQ-3.3 | Degree-preserving null model for collaboration metrics (worker hit its turn limit; lead finished --check and caveats) | this commit |
| 2026-11-25 | PLAT-3 (slice 3b) | California data moved to site/data/california (owner); 0 failed data requests on 15 routes | this commit |
| 2026-11-25 | PLAT-4a | Global backfill complete (136,086 works); data move live | this commit |
| 2026-11-25 | PLAT-4 (slice 3) + BQ-V.2 + BQ-S9b | Tier B country aggregates; global PubMed coverage 99.1% / 97.3% (one commit: shared doc files) | this commit |
| 2026-11-25 | Owner decisions | H40 approved (BQ-S5-APPLY queued); H25 design kept, VD-SM deferred; REG-1 Norway+Belgium and AMB-1 ambassadors added; H42 reminder | this commit |
| 2026-11-25 | REG-1 | Norway and Belgium region pages (global theme, placeholders to confirm) | this commit |
| 2026-11-25 | AMB-1 (spec) | Ambassador spec with owner decisions (Workers + D1, Resend, region leads, institutes eligible); H44 setup steps | this commit |
| 2026-11-25 | AMB-1 (design) | Ambassador prototype, 12 screens, for owner review (H45) | this commit |
| 2026-11-25 | AMB-1 (step 1) | Eligibility allowlists with domains (150 institutions) + case queues; spec sections 8-9 (map, search, region proposals, time estimates) | this commit |
| 2026-11-25 | SPK-DEET (queued) | Owner asked for a DEET evaluation spike before the first D9 facet | this commit |
| 2026-11-25 | AMB-1 (design round 2) | Map-first landing, place search + zoom, region proposals, splits, time estimates | this commit |
| 2026-11-25 | AMB-1 (map foundation) | 50m world map in Natural Earth I, small-country markers, place index, Palau zoom fix; landing raster and explore grid realigned | this commit |
| 2026-11-25 | AMB-1 (design round 3) | Spec section 10 + prototype: institution type-ahead, NE disputed/Pacific lines, in-map zoom, badges, emails, co-author invitations | this commit |
| 2026-11-25 | AMB-1 (live map round 3) | /explore: NE disputed + Pacific lines, in-map zoom, cooperative gestures; H46 phone check | this commit |
| 2026-11-25 | H46 | Owner confirmed touch gestures on /explore | this commit |
| 2026-11-25 | AMB-1 (design round 4) | Badge, aligned place/institution, ORCID, workspace map, share monitoring data, bigger proposal map | this commit |
| 2026-11-25 | Daily wiring | Denominators + network metrics (reuse-null) in the daily ingest; weekly null-model workflow; global builds stay local (GLOBAL-RAW-HOME) | this commit |
| 2026-11-25 | Landing h1 | Screen-reader h1 on the landing page; first caption is h2 (same size); check_plat2 0 failures | this commit |
| 2026-11-25 | BQ-V.1 (slice 1) | Global institution graph within benchmarked budgets (picked up after the worker stopped) | this commit |
| 2026-11-25 | BQ-S5-APPLY (slice 1) | Approved taxonomy applied to config and code (tags, tier, lens, centrality, origin, facets registered) | this commit |
| 2026-11-25 | BQ-S5-APPLY (slice 2) | Guide addendum + labelling-app fields; template keeps the A3 block contiguous | this commit |
| 2026-11-25 | BQ-V.1 (slice 2) | Global author graph within benchmarked budgets; public names only | this commit |
| 2026-11-25 | BQ-V.6 | GEXF/GraphML exports of the global and California graphs | this commit |
| 2026-11-25 | AMB-1 (owner answers) | Design questions answered; spec section 12; three items need explanation | this commit |
| 2026-11-25 | AMB-1 (terms) | Draft contribution terms; credit on by default with opt-out; split rule ambassador + 50 works; H48 | this commit |
| 2026-11-25 | AMB-1 (sign-off) | H45 design signed off; H48 terms approved | this commit |
| 2026-11-25 | AMB-1 (backend slice 1) | Local Worker: magic-link sign-in, sessions, D1 schema, 43 tests; not deployed | this commit |
| 2026-11-25 | BQ-V.3 | Reusable graph viewer for the global graphs | this commit |
| 2026-11-25 | BQ-1.1 | Quality estimators (hand-value tested); real output waits for gold labels and a predictions export | this commit |
| 2026-11-25 | AMB-1 (sign-up) | ORCID-first sign-up flow, spec section 13 | this commit |
| 2026-11-25 | AMB-1 FE slice 1 + BQ-1.4 | Public ambassadors landing and terms; quality payloads and pages (no numbers until gold); shared nav/footer target sizes | this commit |
| 2026-11-26 | AMB-1 FE slice 3 | Add local knowledge, notification settings and co-author invitations screens; mail links open settings and the reminder's case | this commit |
| 2026-11-26 | BQ-V.1 slice 3 | Global works similarity graph (15,000 works, k=5 bge-small, 60,000 edges); BQ-V.1 complete | this commit |
| 2026-11-26 | BQ-V.4 Works view + owner answers | Works graph in /explore Network (works.json now shares the institution file shape); BQ-V.4 complete; owner answers recorded (H52/H51 done, three AMB questions answered, AMB-COAUTHORS-GLOBAL and REG-CA queued) | this commit |
| 2026-11-26 | CG-0 | Add-on A4 (community groups, docs/BFFP.md) integrated: CG-0..CG-16, A4-D0..D24, A4-C1..C11 (repo decisions win), A4-Q1..Q8, H53, scaffold check in CI | this commit |
| 2026-11-26 | REG-CA, CG-5, AMB-COAUTHORS-GLOBAL (built) | California region.json; docs/ambassador_infrastructure.md; global co-authors route (deploy waits for H54) | this commit |
| 2026-11-26 | CG-1, CG-4 | BFFP discovery doc (member API found, no stop condition); cg-v2 taxonomy and V1-V14 validator | this commit |
| 2026-11-26 | WORKS-FILTER; H53/H54 | Works view slider and year range; Worker deployed (cbc9e050); BFFP permission recorded | this commit |
| 2026-11-26 | CG-2, CG-3 | BFFP roster extractor and organisations-only admission; first roster published (2,708 organisations, 143 countries) | this commit |
| 2026-11-26 | CG-9 | groups.json (cg-v2) and five derived files from the BFFP roster | this commit |
| 2026-11-26 | CG-13 | Public /groups page: coverage, roster table, group card | this commit |
| 2026-11-26 | AMB-NAV, AMB-CHOICE-CUES, AMB-FULLWIDTH | Owner UI requests: nav links, chosen-button cues, full-width ambassador pages | this commit |
| 2026-11-26 | CG-6b | Approved group tags flow from the Worker export into curation CSVs and the groups build | this commit |
| 2026-11-26 | CG-6c | Group-tagging workspace, retry and browser gates, matching public roster rebuild | this commit |
| 2026-11-26 | CG-10 | Keyboard tree, distinct counts, hash and roster integration, desktop and phone browser gate | this commit |
| 2026-11-26 | H56 | D1 migration 0007 applied, Worker cb95ec35 deployed, group routes verified live; CG-6 closed | this commit |
| 2026-11-26 | CG-11, AMB-GROUPS-UX, GRP-NAME-CLEAN, GRP-ROSTER-QC, GRP-NAME-FIX (backend) | Network view; under-a-minute tagging form; roster name cleaning, auto-merge and the owner review app; name-correction backend (deploy pending H57) | this commit |
| 2026-11-26 | Owner notes, CG-7a, CG-14 | Roadmap gets AMB-POOL, AMB-ROSTER-QC, FAVICON-MAIN, GP; agreement stats and precision card v2; groups methods section and correction link; clean-worktree pytest 3,829 passed, 18 skipped; handoff to Codex | this commit |
| 2026-11-26 | AMB-POOL and H57 | Two-hour holds and first-wins blind tags; 211 Worker tests, clean 3,829 passed / 18 skipped, browser and live no-session probes passed; Worker be02af19 deployed without a D1 migration | this commit |
| 2026-11-26 | GRP-NAME-FIX | Optional name field and privacy guard for non-organisation removals; 98 focused tests, clean 3,830 passed / 18 skipped, Framework build and desktop/mobile Chromium checks passed | this commit |
| 2026-11-26 | A4-POLICY | Published short BFFP permission acknowledgement and recorded removal, agreement and review thresholds. Focused 95 passed. Clean 3,830 passed / 18 skipped. | this commit |
| 2026-11-26 | BFFP-REFRESH | Weekly additive roster and guarded publication implemented. Focused 202 passed. Clean 3,835 passed / 18 skipped. Local BFFP browser probe passed. GitHub manual run pending. | this commit |
| 2026-11-26 | BFFP-REFRESH retry | Hosted run 45916544490 timed out before publication. Earlier navigation and page/API diagnostics pass local live and full clean gates. | this commit |
| 2026-11-26 | BFFP-REFRESH and Claude Code handoff | Hosted run 45917107414 fetched and checked the roster and six derived group files. No data changes. Weekly schedule active. CG-7b and H59 are next. | this commit |
| 2026-11-26 | CG-7b (local) | Migration 0008, group_qa.ts, /groups/reviews, export group_pairs/group_reviews, CSV writers. Worker 239 passed; clean-worktree gate below. Deploy waits for H59. | this commit |
| 2026-11-26 | CG-7c reviewer screen | Group tag checks on the Moderation page; runtime + pytest + mocked browser smoke passed; live once H59 deploys. | this commit |
| 2026-11-26 | H59 deploy | D1 0008 applied; Worker 5a5f52e9 deployed; new routes 401 without session. CG-7 closed. | this commit |
| 2026-11-26 | GRP-REVIEW-APPLY | Complete reviewer checks publish edited values, status reviewed and reviewed_at; group_reviews.csv gains reviewed_value. 136 focused tests; build --check identical. | this commit |
| 2026-11-26 | FAVICON-MAIN | Logo-derived favicons on every page (sun at small sizes, full mark at 180/512); 26 dist pages share one icon set. | this commit |
| 2026-11-26 | GRP-ENRICH spike | docs/GROUP_ENRICHMENT_OPTIONS.md: Wikidata 64/300 matched (51 correct), domain matches 42/47 correct; registers surveyed; H61 asks the owner. | this commit |
| 2026-11-26 | H60-H62 answers | H62: owner merges committed, roster_qc 213 pairs; H61: enrichment suggestions approved (ADR-GRP-ENRICH); H60 approved (deploy after slices C, D). | this commit |
| 2026-11-26 | AMB-ROSTER-QC done | Slices C (form question, lazy roster, walk 39/39, axe 0) and D (answers -> dupe_answers.csv -> group_merges rows). | this commit |
| 2026-11-26 | GRP-ENRICH slice 1 | suggestions.json from Wikidata (319 groups; name matches filtered by organisation type labels after review); register licences verified where reachable. | this commit |
| 2026-11-26 | GRP-ENRICH slice 2 + CG-12 | Form hints + register links; coverage/map and composition/evidence views on /groups; real-browser checks with a 60-group fixture found and fixed treemap NaN layout, ignored Plot lineWidth, overflow and contrast. | this commit |
| 2026-11-26 | GP-0 | docs/GLOBAL_PARITY.md parity inventory (21 rows) and GP-2..GP-10 slice plan. | this commit |
| 2026-11-26 | GRP-ENRICH slice 3 | IRS EO BMF register suggestions for 190 US groups (NTEE hints), offline-cached; form display is slice 3b. | this commit |
| 2026-11-26 | CG-12b + GP-1 | Flows/participation/combinations/languages views (browser-verified); California regression contract recorded (17 routes, 257k links, 0 broken). | this commit |
| 2026-11-26 | GP-GROUPS recorded | Owner: groups map first and interactive like /explore, scoped views, shared look; recorded in TODO, GLOBAL_PARITY slice plan, ADR-GP-GROUPS. | this commit |
| 2026-11-26 | GRP-ENRICH slice 3b | IRS register hints shown in the tagging form's suggestions box; browser walk 63/63. | this commit |
| 2026-11-26 | GRP-LLM research | docs/GROUP_LLM_ENRICHMENT.md: LLM web-search tagging cost (full roster ~$60-$130; pilot ~$10-$25) and self-evolution pilot design; TODO GRP-LLM gated on H64. | this commit |
| 2026-11-26 | H63 deploy | Worker 665d4543 (plastics quote 10-50 words), then the held form commit pushed; H64 deferred (no budget). | this commit |
| 2026-11-26 | GP-5 step 1 | regionDataUrl region-aware (REGION_SLUGS checked against the registry); GP-1 contract passed. | this commit |
| 2026-11-26 | PLAT-4 slice 4 | Global authorships (771,948 rows) and institutions (19,206) partition tables, local and ignored. | this commit |
| 2026-11-26 | GP-5 (registry regions) | Norway and Belgium institution lists and profiles from the region export, reusing California components; browser 0 errors / axe 0 at 1440+390; GP-1 passed. | this commit |
| 2026-11-27 | GP-2 (registry regions) | Norway/Belgium author lists and profiles from the region export; profile pages generated from the California page; links verified; GP-1 passed. | this commit |
| 2026-11-27 | GP-3 (registry regions) | Norway/Belgium collaboration networks from the region export; profile links verified; GP-1 passed. | this commit |
| 2026-11-27 | GP-4 (registry regions) + GP-1 settle fix | Region topic tags (NO 70%, BE 54%); GP-1 waits for counts to settle (network page flake). | this commit |
| 2026-11-27 | GP-8 (registry regions) | Norway/Belgium works table and evidence map; GP-1 passed; selected-state contrast issue found pre-existing on California (EV-A11Y-SELECT). | this commit |
| 2026-11-27 | GP-8b | Region evidence table author links (name match) and abstract wording; GP-1 passed. | this commit |
| 2026-11-27 | Wrap-up for Codex | Handoff and resume prompt; next GP-10a. Claude weekly limit nearly used. | this commit |
| 2026-11-27 | GP-10a | Regional topics and search for Norway and Belgium. Both data builders check current. GP-1 passed and all 4,993 assembled California route and data files matched. | this commit |
| 2026-11-27 | EV-A11Y-SELECT | Improved evidence map contrast across California, Norway and Belgium. Both heatmap modes passed Chromium at desktop and mobile widths with zero axe violations. | this commit |
| 2026-11-27 | GP-SHELL | Branded Norway and Belgium feature pages with the global shell, regional navigation and scoped search. Verified the California and global HTML bytes. | this commit |
| 2026-11-27 | GP-GROUPS | Added the map-first groups view and scope-aware roster, coverage, tree, composition, flows and network. Verified Chromium with published and populated fixture data. | this commit |
| 2026-11-28 | VD-SM | California adopted the owner-approved regional shell and global typography/colors; Funding accessible names and keyboard scrolling fixed. GP-1 passed 17 routes/257,655 links/zero broken; AT-5, production SEO generation/check, whole-repo Ruff and doc links passed; selected global pages and regional data matched baseline. | integrated verification |
| 2026-11-28 | GP-10b | Norway and Belgium About and Glossary pages, region menus/search/profile links to them, and a region link checker (22 pages, 1,374 links, 0 problems). GP-1 passed; full gate and clean-worktree gate run before push. | this commit |
| 2026-11-28 | GP-SCALE-1 | Region pages rendered from one template set by `build_region_routes.py` (CI `--check`); generated region_registry.js drives atlas.js, config and postbuild; Python checks read `atlas_regions()`. 43/45 built pages identical, 2 intended wording changes; GP-1 and region links passed. Scale ADR, GP-SCALE-2..4, GP-SCALE-TIER default, H65 billing alert. | this commit |
| 2026-11-28 | GP-SCALE-2 slice 1 | Ten pilot countries (Thailand to South Sudan, 0-1,556 works) via `build_region_batch.py`; default local sections, zero-work pages, small-number notes; measured 8-13 KB/work (GLOBAL_PARITY 3c); ambassadors page gated on Worker regions. GP-1, region links (132 pages, 0 problems), 192-load Chromium smoke passed. |
| 2026-11-28 | GP-SCALE-4 | Size-band smoke script (72 loads, 0 problems), searchable Regions menu above 20 regions, Worker regions and allowlists generated from the registry with a constant-query export, sign-up/invite lists from the registry; ambassadors page waits for owner Worker deploy (H66, GP-SCALE-4d). GP-1, region links, Worker vitest 246, full gate passed. |
| 2026-11-28 | GP-SCALE-2 slice 2 | Region author files keep only read keys and omit nulls: 28.7 to 19.7 MB over 12 regions; GP-1, region links, 72-load band smoke, drawer check (Thailand, Norway, Fiji at 1440/390), full gate passed. New GP-SCALE-6 for always-null region profile fields. |
| 2026-11-28 | GP-SCALE-4d | H66 approved: Worker 1f02591c deployed (13 regions, live probe confirmed); deployed_regions.json and ambassador_regions.json list all 13; ambassador tests follow the deployed list; Chromium 1440/390 OK; GP-1, region links, full gate passed. |
| 2026-11-28 | GP-SCALE-5, GP-SCALE-6 slice 1, AMB-MAIL-STYLE | One eligibility file read once by three pages (Haiku + Luna); region journal/OA from raw pages (+1.6 MB), abstract cost measured; branded ambassador mails (Luna), deploy is H67. GP-1, region links, batch check, Chromium 1440/390, full gate passed. |
| 2026-11-28 | GP-SCALE-6 slice 2, GRP-ENRICH slice 4 | Region abstracts file + lazy drawer load; eligibility failure message; UK/AU register suggestions with verified licences (GRP-ENRICH done); Codex sandbox recipe in CLAUDE.md and memory. GP-1, region links, Chromium 1440/390, full gate passed. |
| 2026-11-28 | GP-SCALE-6 slice 3a | Region drawers use region wording, drop California-only counts and labels, hide empty stats; California drawer byte-identical (Luna, one retry). GP-1, links, Chromium 1440/390, full gate passed. |
| 2026-11-28 | H67 + Codex worktree | Sol reviewed the mails (1 Outlook fix, 2 pre-existing auth issues -> AMB-AUTH-PREFETCH); Worker 83954fa0 deployed; Codex now builds, assembles and runs GP-1 from C:/codexws/atlas; routing: Codex first. |
| 2026-11-28 | Codex-first round | H67 live; AMB-AUTH-PREFETCH built (Sol, H68 pending); GP-SCALE-6 slice 3b metrics; UX-17 CI axe audit; UXD answers applied; GX-1 measured; ALERTS-GLOBAL design for H69; SITE-HARMONIZE plan (35 slices). GP-1, links, Chromium, full gate passed. |
| 2026-11-29 | Codex-first round 2 | SITE-HARMONIZE slices 2-33 (axe baseline empty), GX-2..GX-5 live (20,000 SEO author pages), GX-6 code + funders, GP-SCALE-3 R2 tiers, GP-SCALE-2 stage 1 (20 countries live on R2). All gates green; Codex usage limit hit once (Haiku fallback). |
| 2026-11-29 | Evidence-map scopes round | Stage 2 live (78 regions, R2 + views); H68/H70 Worker deploy; H72 scope model, H73 edge cache, H71/H74/H75 reviews; global About/Methods/Glossary + wording; data diet; flagged new rows; scope shell phase 1; NET-SCALE a-d (community map, bridges, focus, re-draw/drag/fullscreen, community-aware layout); CI conftest fix; Codex out of credits -> Haiku/Sonnet |
| 2026-12-01 | Stage 3 + research updates | GP-SCALE-2 stage 3 live (132 regions, R2, Worker ece04102, ambassadors 132); ALERTS-GLOBAL slices 1-3 (feed, subscriptions, upload/match/send) deployed closed on EU D1; workflow fetch live-verified, upload blocked by empty GitHub secret (H77). Gates and CI green; live Chromium smoke clean. Haiku/Sonnet workers (Codex out of credits). |
| 2026-12-01 | Stage 4 + updates slice 4 + evidence fixes | H77 confirmed (week 2026-11-23 ready); /updates pages, purge, entry points (closed); Explore region links; evidence notice, journal overlap, top-3 filters, heatmap colours/fit, table width/sort; regions menus from regions.json; 359 open-licence author photos; GP-SCALE-2 stage 4 (208 regions, R2 66,749 PUTs) | Haiku/Sonnet (Codex out until 17:00) |
| 2026-12-01 | ALERTS-LAUNCH + AUTHOR-PHOTOS-2 | Owner H78 steps 1-2 done; launch gates built by Codex (Sol review + fix), migration 0003, Worker 4b5e507b live in pilot mode; cloud feed watchdog; 405 author photos with a name check; ALERTS-HARDEN and GLOBAL-CLOUD-REFRESH opened |
| 2026-12-02 | ALERTS-HARDEN + cloud refresh slice 1 | Owner H78 3a/3b done; ALERTS-HARDEN (Codex Sol + Sol review HOLD + fix round + re-review DEPLOY; Luna watchdog) live: migration 0004, Worker c41fbc9b pilot; GLOBAL-CLOUD-REFRESH design approved (all defaults), slice 1 code (store seed/restore, dry-run workflow, probe 31 credits); H79 opened |
| 2026-12-02 | EM-SCOPE-1 done + manage save fix | Owner H78 3c (manage save had no feedback: fixed live); H79 key wrong (SignatureDoesNotMatch, fix steps); EM-SCOPE-1 phase 2: region Evidence core + shards + immutable bundle, journal rows on demand, CI/publish budget, R2 2,535 PUTs; China first data 19.6 MB -> 1.76 MB, DOM 10,976 -> 1,888; Codex Luna x3, Sol x5 |
| 2026-12-02 | H79 + EM-SCOPE-RETAIN + EM-SCOPE-2 + EM-SCOPE-3 prototype | Seed uploaded/verified; dry-run fix; hosted full dry run 5 h 23 m measured; retention (Luna x3, Sol x3) live, 0 deletes; Topics folded into Evidence, region first_seen/added_by_day live (R2 390 PUTs); scope-3 plan + World/continent overviews + local [scope] preview (H80); chart label fix live; S2 cloud plan (Sol) |
| 2026-12-02 | GLOBAL-WORDING + H80 | Owner: keep live country design, global site; landing map country links (222), region status wording removed sitewide (Luna x2 + lead), FUND-GLOBAL plan (SERDP/EPA/Grants.gov findings) |
| 2026-12-02 | Owner fixes batch | Topic Show more, breadcrumb 404, topics heatmap + metric notes, glossary shell, region career metrics (Norway 389/1,458 early career); Codex Luna x4 parallel; REGION-CAREER opened |
| 2026-12-03 | OWNER-FIXES-2 | 6139a2190, d630aa9e3, 14601ec89; all 207 non-California regions rebuilt; 83,470 PUTs on 195 R2 regions; 4,534 Python and 411 Worker tests on the final code gate; hosted CI and Pages green and live checks passed at 1440/390 |
| 2026-12-07 | GP-SCALE-2 prerequisite | 096fd322a added San Marino, restored group scopes and fixed their weekly staging. R2 added 29 objects with zero writes on replay. Hosted CI 47925302043 and Pages 47925302019 passed. |
| 2026-12-07 | ALERTS-FEED-RECOVERY | Recovered the missed pilot feed via run 47863432525 (540 works), verified one provider-accepted delivery at 16:15:09 UTC, and added a Monday recovery check keyed to the publication week. The owner confirmed receipt. |
| 2026-12-07 | ALERTS-DIGEST | Five Luna assignments and bounded Gemini review. Full-width compact digests, richer summaries and visible withdrawal confirmation. D1 0005 and Worker 88009fa6 deployed. Local 4,537 Python, 415 Worker and clean Framework gate. Revised inbox check remains with H78. |
| 2026-12-07 | ALERTS-DIGEST copy | Owner approved the synthetic layout and requested unlabeled excerpts. Gemini drafted the scoped source and test edits. Chromium passed both synthetic fixtures at both widths. The three timed-out integration tests passed on serial replay. Worker 2b4095ab deployed. The Kenya and Costa Rica career candidate is preserved pending the regional full gate. |
| 2026-12-08 | REGION-CAREER Kenya/Costa Rica | Isolated gate 4,546 tests (no stall, slow tail only). Costa Rica 29 R2 PUTs, replay 0; Kenya on Pages (d664ee3fa). Live: Kenya 44/99 and Costa Rica 13/22 early-career at 1440/390. Batch 1 fetch 4,475 credits over 114 regions (due 73,483 -> 69,010). |
| 2026-12-08 | GLOBAL-CLOUD-REFRESH slice 2 code | Contract-first parallel Codex Luna workers 1+2 (atlas15/16), Gemini review (4 findings fixed), lead integration test and active_work fix; isolated gate 4,586 passed. Hosted cases pending. |
| 2026-12-08 | EM-SCOPE-3 slice 3 + SITE-GLOBAL-LENS slice 7 | [scope] routes with exact parity (2,113 pages), 7 hidden test regressions fixed, stack gate 4,581, live 18 route/width checks + China/Kenya Evidence smoke; profiles say Plastiverse Live. Pushed fbf5851a0, 4e0a624d0. |
| 2026-12-08 | REGION-CAREER batch 1 + SITE-GLOBAL-LENS close | 114 regions released with career years (Pages 4, R2 110: 5,335 PUTs, replay 0), gate 4,582; feed/llms/robots/CSV renamed, live verified; EM-WORDING closed. |
| 2026-12-08 | REGION-CAREER batch 2 + GLOBAL-CLOUD-REFRESH first live delta | 6 regions released (R2 2,015 PUTs, replay 0); EM-SCOPE-3 slice 4 builders (42/42 budgets); delta bootstrap + recheck persistence fixes; first live delta revision r20261208T0855Z-852362dc (500 credits). |
| 2026-12-08 | EM-SCOPE-3 slice 6 code (routes off) | Aggregate readers, switchable routes, topic payloads; 4 Luna workers + 3 correction rounds, Sol + Gemini reviews; real flag-on browser checks fixed 9 bugs; gate 4,639 + harness fix; next: aggregate R2 publish + activation |
| 2026-12-08 | EM-SCOPE-3 slice 6 release | Aggregate R2 publish 28,318 PUTs (replay 0); routes activated (deploy 48070426428); 84/84 live probes clean; CI registry check fixed (unset flag keeps the committed state); hosted delta dry run recorded (California drift, 4 h 20 m first delta). |
| 2026-12-08 | GLOBAL-CLOUD-REFRESH California phase + handoff | Delta/replay dry runs rebuild California (Luna); handoff and resume prompt for a new session. |
| 2026-12-08 | UPD-PICKERS, ABOUT-FLOW-GLOBAL, UPD-HUB S1/S2 | Name pickers + citedness explainer; global flow on /about; one /updates page with feed/phone section (open-soon fallback); Worker Atom/ntfy built and Sol-reviewed, owner deploy H81 |
| 2026-12-08 | UPD-HUB after H81 | Live channels checked; Worldwide cap fix (owner redeploy H82); sign-up Send fix live after owner report |
| 2026-12-08 | UPD-RESUB-NTFY-WELCOME | Already-subscribed manage-link email and ntfy welcome/test push built and Sol-reviewed; owner redeploy H83; delta dry run 48152192746 still running past 120 min at 22:57 UTC |
| 2026-12-08 | H83 | Owner redeploy; phone test message OK; gmail added to pilot list (key rotated); confirm + already-subscribed manage mail verified in D1 |
| 2026-12-08 | ALERTS-OPEN | Test send OK; CPU P50 2.36/P99 10.33 ms recorded; Worker f338e42f + site opened for all readers; Buttondown note drafted (H85) |
| 2026-12-08 | ALERTS-GLOBAL close | Owner: no Buttondown readers; weekly_digest.yml schedule removed (manual only); ALERTS-GLOBAL closed |
| 2026-12-09 | GLOBAL-CLOUD-REFRESH speed fix | Run 48152192746 recorded (3 h 25 m, failed in aggregate_views); prefilters, --jobs regions, author records + global_flow phases; 4,651 passed |
| 2026-12-09 | REGION-CAREER batch 3 | 6 regions, 2,361 credits, 906 early-career; R2 2,545 PUTs, replay 0 |
| 2026-12-09 | REGION-CAREER batch 4 | 5 regions, 2,224 credits, 798 early-career; R2 2,426 PUTs, replay 0 |
| 2026-12-09 | EM-SCOPE-AGG-FIELDS | Journal, domain tags, Topics and totals for World + 6 continents; R2 153 PUTs, replay 0; deploy 48346516673; live smoke 14/14 clean |
| 2026-12-09 | EM-SCOPE-4 slice 1 | Module payload builder from confirmed region.yml items; 0 payloads today; 10 tests |
| 2026-12-09 | EM-SCOPE-4 slice 2 | Registry module presence, module routes and generic page; local e2e with sample Belgium payload clean |
| 2026-12-09 | SCOPE-SEO | Canonical links and sitemap entries for every built country scope page (~2,000 URLs) |
| 2026-12-09 | FUND-GLOBAL slices 1-2 | Federal calls feed (Grants.gov, EPA page, SERDP) + canaries; live run 2 plastics calls |
| 2026-12-09 | GLOBAL-CLOUD-REFRESH | Region pages read authorships from the partition side table (209 regions byte-identical, --check 21 s); dry run 48345286472 green in 1 h 49 m |
| 2026-12-09 | FUND-GLOBAL slice 3 | Weekly federal funding calls workflow with canary issue + watchdog recovery; full gate 4,686 passed (known scope_preview basetemp clash) |
| 2026-12-09 | FUND-GLOBAL slice 5a | Global /funding page (federal open calls), sitemap + canonical; gate 4,690 passed (scope_preview basetemp clash; vd21 race from a mid-run rebuild, passes alone) |
| 2026-12-09 | GLOBAL-CLOUD-REFRESH slice 3 | Shadow publish code (publisher shadow mode, dispatch-only shadow workflow, Pages bot-PR handoff); gate 4,715 passed; live trial waits for H86 |
| 2026-12-09 | REGION-CAREER batch 5 | Greece, Belgium, Russia, Nigeria, Bangladesh: 2,765 credits, 3,011 profiles, 1,244 early-career; R2 2,386 PUTs, replay 0 |
| 2026-12-09 | FUND-GLOBAL slice 4A-C | National sweeps for USAspending (with DoD contracts), NIH, NSF; gate 4,732 passed |
| 2026-12-09 | FUND-GLOBAL slice 4D | National awards export (funding-awards-v1) + national email scrub fix; gate 4,739 passed; not published (relevance follow-up) |
| 2026-12-09 | FUND-GLOBAL relevance queue | 113 national strong-term-only awards queued for owner review (H87); relevance tests 87 passed |
| 2026-12-09 | FUND-GLOBAL slice 4E | Weekly national awards job + review hold (130 published, 112 held); full gate in a clean worktree |
| 2026-12-09 | FUND-GLOBAL slice 4F | National awards carry-forward + backfill dispatch input; full gate in a clean worktree |
| 2026-12-09 | FUND-GLOBAL slice 5a | /funding awards section (130 national awards); local build + browser check at 1440/390 |
| 2026-12-09 | AMB-PARENT-REGION contract | Design contract for derived parent-region ambassador access; LESSON: Sol needs -m gpt-6-sol |
| 2026-12-09 | GLOBAL-CLOUD-REFRESH | Cold recovery recorded (95 min build green; publish plan needs H86); Sol review fixes for slice 3 |
| 2026-12-09 | FUND-GLOBAL backfill | Backfill run 48418382150 (721 published, 483 queued for H87); review issue names the run window; SEO: page titles name the brand once |
| 2026-12-09 | AMB-PARENT-REGION | Worker + workspace code for "United States (through California)"; deploy waits on H88 |
| 2026-12-10 | REGION-CAREER batch 6 | Mexico, Pakistan, Thailand, Iran, Turkiye, Poland: 4,156 credits, 4,393 profiles, 1,443 early-career; R2 3,726 PUTs, replay 0 |
| 2026-12-10 | NET-SCALE polish | Community-map labels never overlap or clip; 62 runtime checks |
| 2026-12-10 | S3.8 SEO-INDEX, GX-6 privacy, FUND-GLOBAL 5b, GP-SCALE-6 rollout | Search Console canonical/soft-404 fix live; enrichment scrubbed and republished; US funding module live; 208 regions rebuilt with rising (R2 publish running) |
| 2026-12-10 | AMB-PARENT-REGION deploy (H88), H86 shadow plan dispatch, new tasks | Worker 2ef20ad1 live; shadow trial run 48586622997 (plan only); opened A11Y-DESIGN-2, AUTHOR-PROFILE-ONE, EXPLORE-DEEPDIVE |
| 2026-12-10 | FUNDING-PARITY done, AUTHOR-PROFILE-ONE L5, shadow full-mode fix | Funding app on every region (US awards, others acknowledged funders, R2 393 PUTs); one author profile live; shadow baseline re-dispatched as run 48663462153 after skipping the credentialed harness plan |
| 2026-12-11 | REGION-CAREER batch 7, PERF-1 live check | netherlands/portugal/canada/malaysia/australia career years (5,345 credits, R2 5,568 PUTs, replay 0); /groups map fills live (68/46/21) |
| 2026-12-11 | AUTHOR-PROFILE-ONE hydration | static /authors/<id>/ pages hydrate in place; /author redirects only to existing pages, else mounts in place; batch 7 live check ALL_OK |
| 2026-12-11 | AUTHOR-PROFILE-ONE fallback + owner fixes, H90 | thin profiles on R2 (281,811), GX-3 citations by year, collapsible sections, co-author names, works topic filters; shadow full run 48718043902 dispatched |
| 2026-12-11 | Handoff for machine transfer | shadow plan 134,525 PUTs recorded; HANDOFF/RESUME_PROMPT rewritten for a new laptop; nothing running |
| 2026-12-12 | LINUX-PORT, INGEST-COMMIT, CI-RED | Ubuntu laptop set up (gate 4,898 passed; CI parity 4,851 passed); daily ingest commit step and CI jsdom failure fixed; push waits for H91 |
| 2026-12-12 | Ingest, regions, global refresh | Daily ingest works again; parallel shadow publisher and baseline verified; every scope page has its own title; yearly citations for all regions; REGION-CAREER batch 8; four small countries added; GX-6 and AUTHOR-PROFILE-ONE closed; launch kit and slice 4 contract drafted; regression guard |
| 2026-12-13 | GLOBAL-CLOUD-REFRESH live, REPO-GROWTH, CORPUS-SWEEP | Two-country drill and first full country release from Actions passed; menu totals fixed; raw paper store out of Git; daily sweep of older papers; README and citation files describe the global site |
| 2026-12-13 | RV (external engineering plan), H95, SCHEDULE-DRIFT, LAUNCH-GAPS | Plan checked claim by claim; link previews, safe links, live deploy check, browser journeys, payload check; late page jumps removed; zero heatmap of World and continents repaired; H96 asked |
| 2026-12-14 | RV-2.1, SCHEDULE-DRIFT, UPD-HUB | Weekly citation counts; storage trial and corrected growth numbers; four schedule faults fixed, one waits for the Worker deploy (H97); Gemini used as worker and reviewer |
| 2026-12-16 | H39, BQ-G4, BQ-G5, H99, label rulings, CA gold round 1 | Global gold finished and second-read; rulings addendum; CA merge/app mode; legacy-header read fix; 112 CA drafts out for owner check (H100) |
