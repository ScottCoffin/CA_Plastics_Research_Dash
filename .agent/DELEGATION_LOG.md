# Delegation Log

Owner authorized execution on 2026-11-07. Budget: at most 18 fresh worker
sessions and $0 incremental paid API/model or external-service spend.

| ts | task-id | model | reason | outcome | est. cost/usage if available |
|---|---|---|---|---|---|
| 2026-11-07T11:33:01-08:00 | L1 attempt 1 | gpt-6-luna | Initial mechanical TODO insertion | Review failed: SPK-7 was mapped to unrelated Query regression; SPK-5/SPK-6 dependencies were over-constrained | 1 session; tokens unavailable on Pro |
| 2026-11-07T11:40:22-08:00 | L1 attempt 2 | gpt-6-luna | Correct the review findings from attempt 1 | Accepted: transparent SPK-7 acceptance gap and corrected spike dependencies; focused diff check passed | 1 session; tokens unavailable on Pro |
| 2026-11-07T11:46:25-08:00 | L2 attempt 1 | gpt-6-luna | Add and verify adoption gates | Accepted: 18 adoption flags and exactly 14 L2/L3 owner-decision gates | 1 session; tokens unavailable on Pro |
| 2026-11-07T11:59:00-08:00 | L3 attempt 1 | gpt-6-luna | Copy and map the open conflict register | Review failed: C4, C6, and C7 lacked affected base-task IDs; heading spacing also needed correction | 1 session; tokens unavailable on Pro |
| 2026-11-07T12:05:17-08:00 | L3 attempt 2 | gpt-6-luna | Correct conflict mapping and Markdown findings | Accepted: C1-C15 are open, concretely mapped, and copied without changing prior ADRs | 1 session; tokens unavailable on Pro |
| 2026-11-07T12:14:45-08:00 | L4 attempt 1 | gpt-6-luna | Add open add-on decisions and defaults | Accepted: A1-D1..D7 match section 11 and proceed with defaults while unanswered | 1 session; tokens unavailable on Pro |
| 2026-11-07T12:25:04-08:00 | L5 attempt 1 | gpt-6-luna | Transcribe Appendix A query and version constant | Accepted: literal query file and exact constant; compile and diff checks passed | 1 session; tokens unavailable on Pro |
| 2026-11-07T12:39:10-08:00 | L6 attempt 1 | gpt-6-luna | Extend the reuse and licence ledger | Accepted: sections 0/7 tools are listed without unstated licence claims and required prohibitions are explicit | 1 session; tokens unavailable on Pro |
| 2026-11-07T12:52:44-08:00 | L7 attempt 1 | gpt-6-luna | Add reciprocal spec links and offline link lint | Accepted: local-target checker passes, negative fixture fails, and existing CI commands remain | 1 session; tokens unavailable on Pro |
| 2026-11-07T13:03:02-08:00 | L8 attempt 1 | gpt-6-luna | Add acceptance and fixture scaffolding | Accepted: 11 exact empty stubs, four zero-row fixture placeholders, narrow ignores, and offline scaffold checks | 1 session; tokens unavailable on Pro |
| 2026-11-07T13:15:14-08:00 | L9 attempt 1 | gpt-6-luna | Final formatting and consistency pass | Review failed: blank lines still split the session-log Markdown table into headerless fragments | 1 session; tokens unavailable on Pro |
| 2026-11-07T13:18:35-08:00 | L9 attempt 2 | gpt-6-luna | Correct the session-log formatting finding | Review failed: session log was fixed, but final CI-equivalent review found both new checker scripts fail Ruff format-check; two-review stop applies | 1 session; tokens unavailable on Pro |
| 2026-11-09T07:35:20-08:00 | L9 resume attempt 1 | gpt-6-luna | Owner-authorized formatter-only resume | Review failed: formatting passed, but scaffold validation rejected pytest-generated `__pycache__` as an unexpected stub entry | 1 session; tokens unavailable on Pro |
| 2026-11-09T07:40:58-08:00 | L9 resume attempt 2 | gpt-6-luna | Correct the generated-cache scaffold finding | Accepted: scoped cache handling, full lint/format, 178 tests, link/scaffold checks, build, and diff check passed | 1 session; tokens unavailable on Pro |
| 2026-11-09T20:10:00-08:00 | A2-INT scaffold | claude-haiku (haiku-developer) | Bounded new files: A2 EAT stubs, fixtures, check_a2_scaffold.py, CI step | Accepted: A1/A2 scaffold checks, ruff, 3 negative paths pass; lead reviewed checker and CI diff | 1 session; ~49K subagent tokens |
| 2026-11-09T20:10:00-08:00 | A2-INT REUSE ledger | claude-haiku (haiku-developer) | Single-doc append, quoted ranges only | Accepted: 25 rows, additions only, links pass; lead verified C8 image-permission wording in A2 §2 | 1 session; ~38K subagent tokens |
| 2026-11-09T20:25:00-08:00 | A2-INT audit | claude-haiku (general-purpose) | Read-only fidelity audit of TODO/DECISIONS/QUESTIONS vs A2 §§2, 9, 10 | Accepted: 4/4 checks pass; only intentional Depends rewordings | 1 session |
| 2026-11-09T21:00:00-08:00 | EM-1 W1 ledger | claude-haiku (haiku-developer) | Bounded new module + CLI + tests from quoted §6.3 contract | Accepted: 0 hard errors on real XLSX, 2 quote-length findings; lead reviewed checker diff and QC report | 1 session; ~114K subagent tokens |
| 2026-11-09T21:00:00-08:00 | EM-1 W3 addendum | claude-haiku (haiku-developer) | Single new doc from quoted ranges | Accepted with lead fix: offshore sentence contradicted guide_v1 §3 (partial) | 1 session; ~32K subagent tokens |
| 2026-11-09T21:10:00-08:00 | EM-1 W2 quote check | claude-haiku (haiku-developer) | Bounded module + CLI + 56 offline tests | Accepted: skip path exit 0; never run on real PDFs | 1 session; ~77K subagent tokens |
| 2026-11-09T21:40:00-08:00 | EM-2 module | claude-haiku (haiku-developer) | Bounded module/build/tests on lead-fetched raw file | Hit 30-turn limit before reporting; lead verified output (40 tests, lint, deterministic rebuild, sliver logic) and accepted without resuming | 1 session; ~84K subagent tokens |
| 2026-11-09T22:00:00-08:00 | S8.1 | claude-haiku (haiku-developer) | Bounded new grant schema/normalize modules + tests | Accepted: 64 tests, check_s8_1, lint; lead reviewed column order and key rule; full gate 471 passed | 1 session; ~68K subagent tokens |
| 2026-11-10T06:00:00-08:00 | SPK-2 | claude-haiku (haiku-developer) | Spike harness + matrix run (network authorized) | Accepted after lead end-to-end re-run (12/12 combos 15/15); worker ran ruff format over all of spikes/ by mistake (format-only) | 1 session; ~62K subagent tokens |
| 2026-11-10T07:00:00-08:00 | SPK-4 | claude-haiku (haiku-developer) | Spike harness bit-mask vs Mosaic | Hit 30-turn limit once; resumed to write doc; lead ran final 5-run 30k/100k measurement; Mosaic mismatch unresolved | 2 sessions; ~151K subagent tokens |
| 2026-11-10T07:30:00-08:00 | S8.2 | claude-haiku (haiku-developer) | Ingester with bounded live API use | First pass stopped at smoke cap (misread brief); lead verified syntax (3 requests) and resumed; accepted: 79 tests, live incremental; lead ran backfill | 2 sessions; ~113K subagent tokens |
| 2026-11-10T08:00:00-08:00 | S10.4 | claude-haiku (haiku-developer) | Lock, Dependabot, security runbook, workflow pins | Accepted; lead verified the lock install on CI (ubuntu/3.11) | 1 session; ~46K subagent tokens |
| 2026-11-10T08:30:00-08:00 | S8.4 | claude-haiku (haiku-developer) | Ingester with bounded live API use (44/60) | Accepted: 81 tests, check_s8_4, live incremental+backfill | 1 session; ~125K subagent tokens |
| 2026-11-10T09:00:00-08:00 | SPK-3 | claude-haiku (haiku-developer) | Framework vs single-file bake-off | Accepted after lead clean re-run (worker run overlapped a second run; worker stopped) | 1 session; ~135K subagent tokens |
| 2026-11-10T09:30:00-08:00 | S8.9 | claude-haiku (haiku-developer) | Open-calls builder, panel, deploy step | Accepted with lead precision fix (dropped bare recycl/packaging); 14 tests, site checks, browser smoke | 1 session; ~84K subagent tokens |
| 2026-11-10T10:00:00-08:00 | S8.3 | claude-haiku (haiku-developer) | NSF ingester | Hit turn limit once; resumed; stopped at self-imposed 60-request cap; lead ran full live workload | 2 sessions; ~120K subagent tokens |
| 2026-11-10T10:45:00-08:00 | S10.1 | claude-haiku (haiku-developer) | Status page, history log, drift, workflow steps | Accepted with lead fixes (spend window, floor, ignore rule) | 1 session; ~90K subagent tokens |
| 2026-11-10T11:15:00-08:00 | S8.6 | claude-haiku (haiku-developer) | State funder adapters + dedupe | Accepted; lead renamed curation file (spec name collides with S0.1 label set) | 1 session; ~151K subagent tokens |
| 2026-11-10T11:40:00-08:00 | S8.5 | claude-haiku (haiku-developer) | Robots-compliant scraper + cross-check | Hit turn limit once; resumed to finish tests/check/note; accepted | 2 sessions; ~134K+ subagent tokens |
| 2026-11-10T12:10:00-08:00 | S9.1 | claude-haiku (haiku-developer) | Award-ID matching + spot-check | Accepted (7 live RePORTER requests) | 1 session |
| 2026-11-10T12:40:00-08:00 | S8.10 | claude-haiku (haiku-developer) | Grants export + Funding UI | Accepted; lead reviewed shared hooks and ran all-tab browser smoke | 1 session; ~123K subagent tokens |
| 2026-11-10T13:20:00-08:00 | S9.2 | claude-haiku (haiku-developer) | Dataset links + UI display | Accepted; lead browser smoke clean | 1 session; ~126K subagent tokens |
| 2026-11-10T13:50:00-08:00 | S11.4 | claude-haiku (haiku-developer) | Atom feed + deploy step | Accepted with lead future-date fix | 1 session; ~68K subagent tokens |
| 2026-11-10T16:40:00-08:00 | S8.7 | claude-haiku (haiku-developer) | USAspending ALN 11.999 program mode | Accepted after one resume (turn limit); lead reviewed grants.json delta (+8, -0) | 2 sessions; ~101K subagent tokens |
| 2026-11-10T17:30:00-08:00 | S8.8 | claude-haiku (haiku-developer) | FAAST awarded-proposal adapter | Accepted after one resume; lead added amount caption | 2 sessions; ~115K subagent tokens |
| 2026-11-10T17:35:00-08:00 | S10.2 | claude-haiku (haiku-developer) | Governance package + checklist | Accepted (prepared; owner sign-off pending) after one resume | 2 sessions; ~107K subagent tokens |
| 2026-11-10T17:35:00-08:00 | S10.3 | claude-haiku (haiku-developer) | Fixture rebuild, snapshot, Zenodo prep | Accepted (prepared; owner Zenodo step pending) after one resume | 2 sessions; ~116K subagent tokens |
| 2026-11-10T18:10:00-08:00 | S7.8a | claude-haiku (haiku-developer) | CEDEN fetch, SampleID join, QA flags | Accepted; lead set rel_tol 1e-5 default and wired QA exclusion into export | 1 session; ~90K subagent tokens |
| 2026-11-10T18:15:00-08:00 | S7.8b | claude-haiku (haiku-developer) | Weekly CEDEN watch + workflow step | Accepted; lead stopped a stray second live pass and skipped the failing Parquet resource | 1 session; ~79K subagent tokens |
| 2026-11-10T19:30:00-08:00 | AT-1/S2.2 | claude-haiku (haiku-developer) | Near-duplicate work collapsing | Accepted | 1 session; ~64K subagent tokens |
| 2026-11-10T19:30:00-08:00 | S10.2a | claude-haiku (haiku-developer) | Drawer issue link, REUSE rows, disclosure | Accepted; lead reconciled OpenAlex ledger rows | 1 session; ~62K subagent tokens |
| 2026-11-10T19:35:00-08:00 | S10.2b | claude-haiku (haiku-developer) | Suppressions, work overrides, author merges | Accepted (also edited scripts/build_export_site.py to wire defaults) | 1 session; ~90K subagent tokens |
| 2026-11-11T00:40:00-08:00 | EM-16 | claude-haiku (haiku-developer) | Link-out registry + weekly checker | Accepted after one resume; lead restored LO-12 candidate URL and added outcome classes | 2 sessions; ~83K subagent tokens |
| 2026-11-11T00:20:00-08:00 | EM-18 | claude-haiku (haiku-developer) | Curated DTSC timeline + validator | Accepted | 1 session; ~45K subagent tokens |
| 2026-11-11T07:05:00-08:00 | S11.3 | claude-haiku (haiku-developer) | Grant relevance Streamlit review app | Accepted after one resume (assist_plastic_related column added) | 2 sessions; ~100K subagent tokens |
| 2026-11-11T07:10:00-08:00 | S7.5-UX | claude-haiku (haiku-developer) | Interactive monitoring map + expandable sections | Accepted after one resume; lead browser-smoked in headless Edge | 2 sessions; ~170K subagent tokens |
| 2026-11-11T07:20:00-08:00 | S11.3-works | claude-haiku (general-purpose x3) | Relevance screen of 1,081 unlabelled v3.1 works | Accepted; merged into curation/work_relevance.csv | 3 sessions; ~505K subagent tokens |
| 2026-11-11T07:50:00-08:00 | AT-2 | claude-haiku (haiku-developer) | Institution type carry-forward | Accepted after one resume | 2 sessions; ~108K subagent tokens |
| 2026-11-11T08:20:00-08:00 | S3-UX | claude-sonnet (general-purpose) | Experts topics/sort/metrics + interactive Institutions map, topic bars | Accepted; escalated to Sonnet because one-file scope was larger than Haiku's 30-turn budget earlier today | 1 session; ~146K subagent tokens |
| 2026-11-11T08:20:00-08:00 | S3-SEM | claude-haiku (haiku-developer) | Institution evidence-map page (sem.html) | Accepted after lead stopped a stalled background wait; lead binned pre-2000 years and scrolled to newest | 1 session; ~113K subagent tokens |
| 2026-11-11T09:20:00-08:00 | S8-VIZ | claude-sonnet (general-purpose) | Grants visualization suite (Sankey, linked charts) | Accepted | 1 session; ~127K subagent tokens |
| 2026-11-11T09:40:00-08:00 | S3-UX2 | claude-sonnet (general-purpose) | Map place labels, institution topic sort/filter, drawer abstracts, plastic basis note | Accepted | 1 session; ~111K subagent tokens |
| 2026-11-11T09:55:00-08:00 | S9.3-UX | claude-haiku (haiku-developer) | Drawer collapsible sections + metrics strip | Accepted; lead replaced the raw co-author ID list with named frequent co-authors and fixed a lost-first-click bug | 1 session; ~58K subagent tokens |
| 2026-11-11T10:05:00-08:00 | S4.2 | claude-sonnet (general-purpose) | Real stratified sample, leak-test pull, frozen splits_v2 | Accepted; worker tightened the gazetteer and made split assignment size-aware | 1 session; ~102K subagent tokens |
| 2026-11-11T10:30:00-08:00 | S2-COVERAGE | claude-sonnet (general-purpose) | CA inference, raw-affiliation scope, author-anchored ingest, near-dup prefix; live backfill | Accepted; lead made the export CA-only, limited metrics refresh to stale authors, fixed gate fallout | 1 session; ~133K subagent tokens; ~2,500 OpenAlex credits incl. 770 lost to a 429 bug the worker then fixed |
| 2026-11-11T11:00:00-08:00 | S1.2-AGENCIES | claude-sonnet (general-purpose) | Registry supplement, gov typing, state sub-agency resolver | Accepted; lead restored the owner's wiped top-100 review, protected it from rebuilds, fixed the csun alias rule, corrected the AT-2 sentinel | 1 session; ~173K subagent tokens; ~82 credits |
| 2026-11-11T11:05:00-08:00 | S5.1-AL | claude-sonnet (general-purpose) | Active-learning relevance (bge-small + calibrated LR), Smart queue, accuracy panel | Accepted after one follow-up (audit round, all corpus works) | 2 sessions; ~150K subagent tokens |
| 2026-11-11T11:10:00-08:00 | S8-TABLE | claude-sonnet (general-purpose) | Interactive sortable funding table | Accepted; lead added a collapsible filter panel for phones | 1 session; ~93K subagent tokens |
| 2026-11-11T11:40:00-08:00 | S3-INST | claude-sonnet (general-purpose) | CA-only institutions default, collaborator SEM pages with California connection, per-institution top experts and year view | Accepted; lead added the Risk assessment topic, hatch consumers and single shared SVG defs | 1 session; ~147K subagent tokens |
| 2026-11-11T11:25:00-08:00 | AT-3 | haiku-developer | DuckDB analytics module, build/check scripts, 10-work fixture tests | Accepted first pass; lead did normalize `is_retracted`, dependency/lock, METHODS, ADR, verification doc | 1 session; ~95K subagent tokens |
| 2026-11-11T11:40:00-08:00 | AT-4 | haiku-developer | Bundle builder, facets.js, check_at4, round-trip tests | Accepted first pass; lead re-normalized for is_retracted, wired workflows, docs | 1 session; ~115K subagent tokens |
| 2026-11-11T11:40:00-08:00 | AT-11 | haiku-developer | atlas.guards, check_ci_guards, failure-mode tests (parallel with AT-4) | Accepted first pass; lead wired workflows | 1 session; ~62K subagent tokens |
| 2026-11-11T12:10:00-08:00 | AT-4 UI | claude-sonnet (general-purpose) | Institutions tiers view with ranges in site/index.html | Accepted first pass (browser smoke at 1280/400 px) | 1 session; ~80K subagent tokens |
| 2026-11-11T12:10:00-08:00 | AT-10 | haiku-developer | Release writer, methods card, check_at10, release.json | Accepted; lead fixed DATA_DICTIONARY entry, key-based abstract check, About DOI line | 1 session; ~115K subagent tokens |
| 2026-11-11T12:10:00-08:00 | S2.5b | claude-sonnet (general-purpose) | Europe PMC recall audit and DOI ingest | Partial: benchmark done; ingest stopped at the budget guard as instructed | 1 session; ~82K subagent tokens |
| 2026-11-11T12:30:00-08:00 | S2.5c/S9.5 | claude-sonnet (general-purpose) | ORCID public-API enrichment | Accepted; lead added bio email redaction and fixed the User-Agent URL | 1 session; ~99K subagent tokens |
| 2026-11-11T12:30:00-08:00 | S9.5 | haiku-developer | Wikidata P496/P18 + Commons licence metadata | Accepted first pass | 1 session; ~72K subagent tokens |
| 2026-11-11T12:50:00-08:00 | S2.5d | haiku-developer | DataCite by ORCID | Accepted after one continue message (turn limit; DataCite 502 resumed from cache) | 2 sessions; ~90K subagent tokens |
| 2026-11-11T16:05:35-08:00 | S9.5(4) | haiku-developer | Drawer ORCID bio/keywords/links + owner-approved photos (expert_profiles.py, export plumbing, drawer) | Accepted first pass (lead reviewed escaping, URL filter, approve-only photos, `detail` scope) | 1 session; ~58K subagent tokens |
| 2026-11-11T16:09:00-08:00 | S2.5 (eScholarship) | haiku-developer | eScholarship UC-deposit plastics audit vs corpus (measure only, no merge) | Partial: escholarship.org returns 403 (CloudFront) to this network, confirmed by lead with plain curl; scaffold + 13 offline tests accepted, parser pending a reachable network (worker also made 1 out-of-scope request to example.com) | 1 session; ~58K subagent tokens |
| 2026-11-12 | S2.5 (eScholarship, resumed) | haiku-developer | GraphQL route; told to stop paging | Superseded: its paging run continued after the stop message (lead killed it at 44 cached responses); GraphQL client dropped for the 20-credit OpenAlex route; API note kept | 1 more session; ~83K subagent tokens |
| 2026-11-11T18:13:18-08:00 | S11.3/S2.5 | haiku-developer | Haiku relevance screening of 144 new works (title+abstract) | Running | - |
| 2026-11-12 | S11.3/S2.5 | (result) | Haiku screening of 144 new works | Accepted (144 rows validated; 47 true / 97 false; 93 low confidence) appended to curation/work_relevance.csv as pending | 1 session; ~130K subagent tokens |
| 2026-11-11T18:16:04-08:00 | S4/S5 gold labels | haiku-developer | Streamlit gold-labelling app over the S4.2 sample (owner >10 rule) | Accepted after one continue message (turn limit); lead added metadata fallbacks (leak candidates, raw) so all 580 sample works resolve | 2 sessions; ~131K subagent tokens |
| 2026-11-11T22:16:37-08:00 | H9 gold labels | haiku-developer | Gold app: evaluation-set view (dev+test pool), pre-select prior AT-1 relevance decisions | Running | - |
| 2026-11-11 | H9 gold labels | (result) | Gold app evaluation-set view + prior AT-1 decisions | Accepted first pass (33 focused tests; lead fixed one misattributed comment; full gate 1248 passed) | 1 session; ~56K subagent tokens |
| 2026-11-12T08:42:17-08:00 | S9.3 expert page | haiku-developer | Full-page expert view site/expert.html + assets/expert_page.js (histogram, sortable/filterable works, topic-chip filters) against the new author data contract | Running | - |
| 2026-11-12 | S9.3 expert page | (result) | Full-page expert view | Accepted after one continue message (turn limit); 11 focused tests incl. Node runtime; lead review: no external hosts, histogram signature kept | 2 sessions; ~166K subagent tokens |
| 2026-11-12T08:55:52-08:00 | S9.6a outreach contacts | haiku-developer | Offline contact-list builder to gitignored data/private/ (counts-only output, opt-outs) | Running | - |
| 2026-11-12 | S9.6a outreach contacts | (result) | Offline contact builder | Accepted first pass (22 tests); lead renamed opt-out file to docs/OUTREACH.md name | 1 session |
| 2026-11-12T09:04:20-08:00 | AT4-SEARCH | haiku-developer | Wire vendored MiniSearch into facets.js (ranked) and Experts search | Running | - |
| 2026-11-12 | AT4-SEARCH | (result) | MiniSearch wiring | Accepted first pass (11 tests, check_at4, check_s3_3) | 1 session; ~65K subagent tokens |
| 2026-11-12 | AT-5b Funding page | haiku-developer | Lift-and-shift Funding tab into framework/src/funding.md + components/funding.js | Running | - |
| 2026-11-12 | AT-5c Monitoring page | haiku-developer | Lift-and-shift Monitoring tab (map, facets, helpers) into Framework | Running | - |
| 2026-11-12 | AT-5d Experts page | haiku-developer | Lift-and-shift Experts tab (filters, search, virtual list, drawer) into Framework | Running | - |
| 2026-11-12 | AT-5b Funding page | (result) | Funding port | Accepted after one continue (30-turn limit); runtime test + smoke PASS | 2 sessions; ~125K subagent tokens |
| 2026-11-12 | AT-5c Monitoring page | (result) | Monitoring port + shared svg_map.js | Accepted after one continue; lead removed a duplicate h2; classic helper assertions repeated | 2 sessions; ~135K subagent tokens |
| 2026-11-12 | AT-5d Experts page | (result) | Experts port (search, virtual list, drawer) | Accepted after one continue; deep links verified | 2 sessions; ~159K subagent tokens |
| 2026-11-12 | AT-5e Institutions page | haiku-developer | Institutions port reusing svg_map.js | Running | - |
| 2026-11-12 | AT-5e Institutions page | (result) | Institutions port | Accepted first pass; 161 tier rows in smoke | 1 session; ~139K subagent tokens |
| 2026-11-12T09:59:03-08:00 | EM-5a linkouts strip JSON | haiku-developer | atlas.linkouts strip_entries + site/data/linkouts.json export + staleness test | Running | - |
| 2026-11-12T09:59:03-08:00 | EM-5b Evidence Map page | haiku-developer | Framework evidence.md: bit-set facets, hash state, works drawer, related-resources strip, V-1..V-5 placeholders | Running | - |
| 2026-11-12 | EM-5a linkouts strip JSON | (result) | strip_entries + export | Accepted first pass (37 tests) | 1 session; ~37K subagent tokens |
| 2026-11-12 | EM-5b Evidence Map page | (result) | Framework evidence page | Accepted first pass; lead added nav entry + DATA_DICTIONARY entry | 1 session; ~84K subagent tokens |
| 2026-11-12T10:12:21-08:00 | EM-16 Related Resources page | haiku-developer | Framework resources page + extended linkouts.json fields | Running | - |
| 2026-11-12T10:12:21-08:00 | EM-18 DTSC timeline page | haiku-developer | dtsc_timeline.json export + Framework policy page | Running | - |
| 2026-11-12 | EM-16 Related Resources page | (result) | resources page + export fields | Accepted first pass (52 tests) | 1 session; ~59K subagent tokens |
| 2026-11-12 | EM-18 DTSC timeline page | (result) | timeline export + policy page | Accepted first pass (41 tests) | 1 session; ~57K subagent tokens |
| 2026-11-12T10:25:18-08:00 | EM-6 V-3 flow | haiku-developer | methods_flow.json from AT-10 card + v3_flow.js component | Running | - |
| 2026-11-12T10:25:18-08:00 | EM-7 V-4 trend | haiku-developer | trend_global.json (1 authorized OpenAlex group_by) + v4_trend.js component | Running | - |
| 2026-11-12 | EM-6 V-3 flow | (result) | methods_flow.json + v3_flow.js | Accepted first pass (8 tests) | 1 session; ~55K subagent tokens |
| 2026-11-12 | EM-7 V-4 trend | (result) | trend_global.json (1 request, 10 credits) + v4_trend.js | Accepted after one continue (30-turn limit) | 2 sessions; ~88K subagent tokens |
| 2026-11-12 | UX-2 expert ids | haiku-developer | site/expert.html, site/assets/expert_page.js, tests/test_expert_page_ids.py | Accepted first pass (9 tests; lead browser-checked) | 1 session; ~60K subagent tokens |
| 2026-11-12 | UX-3 public text | haiku-developer | page copy (classic + Framework), dtsc labels, scripts/check_public_text.py + tests | Accepted first pass (13 tests); lead wired CI | 1 session; ~48K subagent tokens |
| 2026-11-12 | UX-4 evidence honest state | haiku-developer | framework/src/evidence.md, components/evidence.{js,css}, tests/test_ux4_evidence.py | Accepted after one continue (30-turn limit); lead fixed V-4 headings under UX-23 | 2 sessions; ~62K subagent tokens |
| 2026-11-12 | UX-23 heading structure | haiku-developer | experts/funding/institutions/resources/about pages + components, tests/test_ux23_headings.py | Accepted first pass (8 tests); lead changed v4_trend.js h4 -> h3 | 1 session; ~73K subagent tokens |
| 2026-11-12 | UX-24 monitoring CLS + grants a11y | haiku-developer | monitoring.md, components/monitoring.{js,css}, site/grants.html, tests/test_ux24_monitoring_grants.py | Accepted after one continue (30-turn limit) | 2 sessions; ~93K subagent tokens |
| 2026-11-12 | UX-8 funding sum | haiku-developer | funding.md, components/funding.{js,css}, site/grants.html, tests/test_ux8_funding.py | Accepted first pass (5 tests) | 1 session; ~56K subagent tokens |
| 2026-11-12 | UX-9 monitoring usability | haiku-developer | monitoring.md, components/monitoring{,_view}.js, monitoring.css, tests/test_ux9_monitoring.py | Accepted after one continue (30-turn limit) | 2 sessions; ~109K subagent tokens |
| 2026-11-12 | UX-12 policy polish | haiku-developer | policy.md, components/policy.js, tests/test_ux12_policy.py | Accepted first pass (3 tests) | 1 session; ~58K subagent tokens |
| 2026-11-12 | UX-7 glossary | haiku-developer | glossary.md, observablehq.config.js, experts/institutions md+css, tests | Accepted after one nudge (parked on a background process); lead removed internal paths from public text | 2 sessions; ~72K subagent tokens |
| 2026-11-12 | UX-25 mobile + meta | haiku-developer | postbuild.mjs, evidence/funding/monitoring/resources css, tests/test_ux25_mobile_meta.py | Accepted first pass; server cleanup denied to the worker (left for owner); lead added text wrapping for About | 1 session; ~86K subagent tokens |
| 2026-11-12 | UX-18 task scripts | haiku-developer | scripts/ux_tasks.py, tests/test_ux_tasks_script.py, docs/UX_18_RESULTS.md | Accepted first pass (8 tests; 6/6 tasks pass) | 1 session; ~75K subagent tokens |
| 2026-11-12 | UX-15 experts states | haiku-developer | experts.md, components/experts{,_model}.js, experts.css, tests/test_ux15_experts_states.py | Accepted first pass; lead updated ux_tasks.py count regex | 1 session; ~70K subagent tokens |
| 2026-11-12 | UX-26 experts pages | haiku-developer | site/expert.html, site/assets/expert_page.js, components/experts{_model.js,.css}, tests/framework_experts_runtime.mjs, tests/test_expert_bylines.py | Accepted after one continue (30-turn limit) | 2 sessions; ~112K subagent tokens |
| 2026-11-12 | UX-26 evidence table | haiku-developer | components/ev_table{,_model}.js, ev_table.css, tests/*ev_table* | Accepted first pass; lead wired it, moved it full width, renamed the abstracts path | 1 session; ~99K subagent tokens |
| 2026-11-12 | UX-26 heatmap | haiku-developer | components/ev_heatmap{,_model}.js, ev_heatmap.css, tests/*ev_heatmap* | Accepted first pass | 1 session; ~64K subagent tokens |
| 2026-11-13 | REL-1 screen | general-purpose (haiku) | scratch only (28 unscreened works) | Accepted; lead appended rows to curation/work_relevance.csv | 1 session; ~54K subagent tokens |
| 2026-11-13 | UX-27 evidence | haiku-developer | evidence*, ev_heatmap*, ev_table*, tests | Accepted after one continue; lead restored a deleted .ev-years rule | 2 sessions; ~135K subagent tokens |
| 2026-11-13 | UX-28 funding | haiku-developer | funding.md, funding*.js/css, funding_viz*, tests | Accepted after one continue | 2 sessions; ~192K subagent tokens |
| 2026-11-13 | UX-29 experts | haiku-developer | experts*, glossary.md, site/index.html, site/expert.html, tests | Accepted after one continue; lead added the glossary id to test_ux7 | 2 sessions; ~126K subagent tokens |
| 2026-11-13 | S3.8 SEO | haiku-developer | seo.py, build_seo_pages.py, check_s3_8.py, robots/llms, deploy step, index.html head | Accepted first pass; lead exempted rel=canonical in test_monitoring_s7_5 | 1 session; ~95K subagent tokens |
| 2026-11-13 | S9.4 page | haiku-developer | network.md, network*.js/css, config, tests | Accepted first pass; lead derived node topics from works | 1 session; ~101K subagent tokens |
| 2026-11-14 | UX-30 evidence selection feedback | haiku-developer | ev_heatmap*, evidence.js/md, ev_table.css, tests | Stopped by an API outage, resumed, then stalled at the turn limit; lead finished (build, smoke, notice) | 3 sessions; ~117K subagent tokens |
| 2026-11-14 | UX-31 institution page | haiku-developer | institution.md, institution*.js/css, institutions.js, tests | Accepted after one resume + one continue; lead added the table hint option | 3 sessions; ~146K subagent tokens |
| 2026-11-14 | S9.4 sigma.js network | haiku-developer | network.md, network*.js/css, tests | Accepted after one resume (API outage) | 2 sessions; ~136K subagent tokens |
| 2026-11-14 | S9.3 badges UI | haiku-developer | expert.html, expert_page.js, test_expert_page.py | Accepted after one continue; lead fixed the 375 px chip overflow | 2 sessions; ~127K subagent tokens |
| 2026-11-14 | VD-1 tokens and foundations | Codex Luna task agent | tokens.css, base/five page stylesheets, design-token checker/test, CI step | Accepted; lead added the specified sequential ramp, updated the stale UX-22 assertion, and ran full/browser gates | 1 session |
| 2026-11-14 | VD-2 typography and surfaces | Codex Luna task agent | token/base CSS, font preload, focused tests; lead owns licensed font assets and records | Accepted; lead added licensed assets/provenance, all-route platform-font and axe checks, Policy CLS reservation, and combined postbuild idempotence fix | 1 session |
| 2026-11-15 | VD-3 app shell | Codex Luna task agent | config, shell CSS, focused shell tests; postbuild only if Framework template requires it | Accepted; lead corrected skip-link overlap and mark colours, reset footer defaults, added Resources CLS guard, and ran full/all-route gates | 1 session |
| 2026-11-15 | VD-4 shared components | Codex Luna task agent | components.css, icons.js, styleguide.md, CSS import, focused test; deployed-head/target corrections | Accepted after three bounded follow-ups; preserved icons, corrected semantics/targets, restored config head and 24 px heading anchors | 4 sessions |
| 2026-11-15 | VD-4 independent verification | Codex Luna tester | read-only Section 5, sprite/API, axe, responsive/target-size and deployed-head audits | Accepted; found packaging/semantics/targets and independently verified the idempotent config-head correction | 2 sessions |
| 2026-11-15 | VD-6a production | Codex Luna task agent | Implement Experts adoption and focused test in assigned Framework files | Accepted after three bounded corrections: row/targets, pixel-safe viewport, duplicate-selector cleanup; 33 focused tests plus Node/Ruff/diff checks | 4 Luna turns/sessions |
| 2026-11-15 | VD-6a browser audit | Codex Luna tester | Independent assembled desktop/mobile browser verification | Could not run: account usage cap; primary agent completed browser verification | 1 failed session |
| 2026-11-15 | VD-6b production | Codex Luna task agent | `network.md`, `components/network.css`, `components/network.js`, `tests/test_vd6b_network.py` | Accepted after accessibility-landmark correction; 19 focused tests plus Node/Ruff/diff checks | 2 sessions |
| 2026-11-15 | VD-6b browser audit | Codex Luna tester | Independent assembled desktop/mobile browser verification | Could not run: account usage cap; primary agent completed browser verification | 1 failed session |
| 2026-11-15 | S2.6 implementation | Claude haiku-developer | Bounded code + offline tests: `atlas.ingest.author_repair`, normalizer hook, ORCID lookup script; lead runs live lookup, rebuild and gate | Accepted; hit the 30-turn limit once and was resumed; lead added the same-work duplicate guard + test | 1 session (resumed once) |
| 2026-11-15 | UX-28 Sankey drill-down | Claude haiku-developer | `funding_viz{,_model}.js`, `funding_viz.css`, funding viz runtime + pytest | Accepted; lead moved the live region out of the hidden bar, then built and click-tested the real page | 1 session |
| 2026-11-15 | NET-1 A registry + SEO | Claude haiku-developer | `atlas.networks`, build script + JSON, link-out disclosure/LO-13, SEO institution pages, tests, DATA_DICTIONARY | Accepted; resumed once at the 30-turn limit; lead added the disclosure to member SEO pages + test | 1 session (resumed once) |
| 2026-11-15 | NET-1 B institution card | Claude haiku-developer | `institution{,_model}.js`, `institution.css`, Resources disclosure, runtime + pytest | Accepted; resumed once; lead verified the built page in Edge (1280/375, axe) | 1 session (resumed once) |
| 2026-11-15 | NET-1 C expert badge | Claude haiku-developer | `expert_page.js`, `expert.html`, `test_expert_page.py` | Accepted; resumed once; touched the inline script (unavoidable), Playwright-checked | 1 session (resumed once) |
| 2026-11-15 | VD-7a production | Codex Luna task agent | Monitoring markup/CSS/JS, shared SVG marker resolver, focused tests | Accepted after bounded interaction and accessibility corrections | 1 session |
| 2026-11-15 | VD-7a browser audit attempt | Codex Luna tester | Independent assembled desktop/mobile/320 px audit | Could not run: account usage cap; later Luna and lead audits supplied evidence | 1 failed session |
| 2026-11-15 | VD-7a target audit and correction | Codex Luna task agent | Marker target geometry, pointer resolution, keyboard and drag regression checks | Accepted after bounded follow-ups | 4 sessions |
| 2026-11-15 | VD-7a independent browser acceptance | Codex Luna tester | Assembled viewports, marker interactions, axe/overflow/error checks | Accepted; final evidence retained under `scratch/ux_vd_batch4_luna_final2/` | 1 session |
| 2026-11-15 | VD-7a independent code review | Codex Luna tester | Read-only contract and regression review | Accepted after requested corrections | 1 session |
| 2026-11-15 | VD-7a verification draft attempt | Codex Luna archivist | Verification record | Could not run: account usage cap; later Luna archivist completed the deployed record | 1 failed session |
| 2026-11-15 | VD-3 skip-link regression | Codex Luna task agent | Skip-link contrast correction and focused regression | Accepted and separately committed as `5bab79a1` | 1 session |
| 2026-11-15 | VD-6a visitor-task regression | Codex Luna task agent | Open secondary Experts filters in the six-task script | Accepted and separately committed as `77fd21cf` | 1 session |
| 2026-11-15 | VD performance reruns | Codex Luna tester | Comparable local and live-pre Lighthouse controls for VD-7a/7c/8 | Accepted as performance evidence; local-server results kept separate from live controls | 1 session |
| 2026-11-16 | VD-7a live acceptance | Codex Luna tester | Live 1440/390/320 axe, interaction and three-run Lighthouse audit | Accepted: performance 97, accessibility 100, CLS 0; LCP increase recorded | 1 session |
| 2026-11-16 | VD-7a deployed verification record | Codex Luna archivist | `docs/VD_7A_VERIFICATION.md` only | Accepted; deployment runs and live evidence recorded | 1 session |
| 2026-11-15 | VD-7c production | Codex Luna task agent | Evidence markup/CSS/JS, table styling and focused tests | Accepted after bounded visual/accessibility corrections | 1 session |
| 2026-11-15 | VD-7c browser audit attempt | Codex Luna tester | Independent assembled Evidence audit | Could not run: account usage cap; later Luna audits completed | 1 failed session |
| 2026-11-16 | VD-7c independent review | Codex Luna tester | Contract, code, test and verification review | Found missing caution treatment and chart-body padding | 1 session |
| 2026-11-16 | VD-7c review fixes | Codex Luna task agent | Fourth callout, three chart bodies and regressions | Accepted; 29 focused tests and build passed | 1 session |
| 2026-11-16 | VD-7c post-fix browser | Codex Luna tester | Desktop/mobile callout, padding, UX-30 and axe audit | Accepted; selection 294, row 452, column 404 | 1 session |
| 2026-11-16 | VD-7c post-fix validation | Codex Luna tester | Read-only diff, focused tests, build and AT-5 | Accepted; identified documentation reconciliation only | 1 session |
| 2026-11-16 | VD-7c verification reconciliation | Codex Luna archivist | `docs/VD_7C_VERIFICATION.md` | Accepted with final local browser evidence | 1 session |
| 2026-11-16 | VD-7c CI formatting | Codex Luna task agent | Ruff-only correction in focused test | Accepted; lint and focused tests passed | 1 session |
| 2026-11-16 | VD-7c initial live acceptance | Codex Luna tester | Live function/axe and three Lighthouse runs | Function passed; performance failed and remained open | 1 session |
| 2026-11-16 | VD-7c Lighthouse report analysis | Codex Luna investigator | Pre/post raw Lighthouse differential | Identified stylesheet/recent-callout shift and main-thread work | 1 session |
| 2026-11-16 | VD-7c performance source review | Codex Luna investigator | Evidence markup/runtime critical-path review | Identified late stylesheet placement as strongest first correction | 1 session |
| 2026-11-16 | VD-7c performance reproduction | Codex Luna tester | Three fresh live Lighthouse runs | Confirmed stable 4 s LCP regression | 1 session |
| 2026-11-16 | VD-7c first-paint correction | Codex Luna task agent | Stylesheet ordering and recent-callout placement | Accepted; focused tests/build passed | 1 session |
| 2026-11-16 | VD-7c first-paint local audit | Codex Luna tester | Assembled desktop/mobile interactions and local Lighthouse | Function passed; local timing kept informational | 1 session |
| 2026-11-16 | VD-7c first-paint live audit | Codex Luna tester | Live function and three Lighthouse runs | CLS race fixed; performance still failed | 1 session |
| 2026-11-16 | VD-7c auxiliary-note LCP correction | Codex Luna task agent | Preserve visible info callout below initial layout | Accepted; focused tests/build passed | 1 session |
| 2026-11-16 | VD-7c auxiliary-note local/live audits | Codex Luna testers | Local and live function, axe and Lighthouse | Function passed; live lead LCP exposed remaining startup work | 2 sessions |
| 2026-11-16 | VD-7c startup paint correction | Codex Luna task agent | Yield a static paint before mounting data views | Accepted; local LCP improved and function passed | 1 session |
| 2026-11-16 | VD-7c startup local/live audits | Codex Luna testers | Initial paint, full interactions and live Lighthouse | LCP fixed; TBT remained above gate | 2 sessions |
| 2026-11-16 | VD-7c trend/table/TBT investigations | Codex Luna investigators | Trend counts, table duplication and raw trace analysis | Found 324 redundant facet queries and duplicate details normalization | 3 sessions |
| 2026-11-16 | VD-7c table row reuse | Codex Luna task agent | Backward-compatible preloaded-row table path and tests | Accepted; default Institution path retained | 1 session |
| 2026-11-16 | VD-7c row-derived trend | Codex Luna task agent | Initial trend from normalized plastic rows and Evidence integration | Accepted; 39 focused tests/build passed | 1 session |
| 2026-11-16 | VD-7c row-reuse integration audit | Codex Luna tester | One-request, trend/filter/table/UX-30/failure browser audit | Accepted; full functional coverage and axe clean | 1 session |
| 2026-11-16 | VD-7c row-reuse live audit | Codex Luna tester | Live desktop/mobile and three Lighthouse runs | Accepted performance 92/92/97; exposed CI-only test dependency | 1 session |
| 2026-11-16 | VD-7c dependency-free CI test | Codex Luna task agent | Replace JSDOM test with DOM-free helper coverage | Accepted locally; fresh CI exposed generated-module import | 1 session |
| 2026-11-16 | VD-7c model-helper CI fix | Codex Luna task agent | Move helper/test to import-free model module | Accepted; final CI and Pages passed | 1 session |
| 2026-11-16 | VD-7c final verification record | Codex Luna archivist | `docs/VD_7C_VERIFICATION.md` only | Accepted; final live and performance evidence recorded | 1 session |
| 2026-11-15 | VD-8 production | Codex Luna task agent | Policy/Resources/About/Glossary markup, CSS and tests | Accepted after bounded review fixes | 1 session |
| 2026-11-15 | VD-8 browser audit attempt | Codex Luna tester | Independent assembled context-route audit | Could not run: account usage cap; later Luna audits completed | 1 failed session |
| 2026-11-15 | VD-8 final browser and code review | Codex Luna testers | Four-route responsive/axe audit and contract review | Accepted after target-highlight correction | 2 sessions |
| 2026-11-16 | VD-8 brand-wash correction | Codex Luna task agent | Glossary target token fix | Accepted; focused tests passed | 1 session |
| 2026-11-16 | VD-8 post-fix validation | Codex Luna tester | Desktop/mobile target color, build, axe and overflow | Accepted; computed brand-wash confirmed | 1 session |
| 2026-11-15 | VD-8 verification draft | Codex Luna archivist | `docs/VD_8_VERIFICATION.md` | Accepted for local evidence; live gate remained pending | 1 session |
| 2026-11-16 | VD-8 live acceptance | Codex Luna tester | Eight route/viewports and four Lighthouse audits | Accepted; all route gates passed, current Resource counts reconciled | 1 session |
| 2026-11-16 | VD-8 final verification record | Codex Luna archivist | `docs/VD_8_VERIFICATION.md` only | Accepted; deployment and live evidence recorded | 1 session |
| 2026-11-16 | VD-10 implementation | Claude Haiku developer | `shared/labels.js`, six component call sites, labels tests | Accepted after lead review; one resume after the 30-turn limit | 1 session |
| 2026-11-16 | VD-13 implementation | Claude Haiku developer | `export_site.py`, `network.py`, `build_network.py`, Overview cards, SITE_DATA, tests | Accepted; lead relaxed `check_s3_5.py` to the index-count subset | 1 session |
| 2026-11-16 | VD-9 implementation | Claude Haiku developer | `shared/palette.js`, chart colour constants, runtime tests | Accepted; lead added `countFill` so non-zero heatmap cells start at seq-200 | 1 session |
| 2026-11-16 | VD-9/10/13 local verification | Claude Haiku developer (as tester) | Build, assembled preview, axe + Lighthouse on 8 routes | Partial (turn limit after the audit); lead ran slug, card, colour and ux_tasks checks and wrote the docs | 1 session |
| 2026-11-16 | VD-6c implementation | Claude Haiku developer | institution pages, CSS, tests | Accepted after lead review and assembled-site check | 1 session |
| 2026-11-16 | VD-7b implementation | Claude Haiku developer | funding page, CSS, chart cards, tests | Accepted; lead fixed ux_tasks task 5 for More filters | 1 session |
| 2026-11-16 | VD-14 implementation | Claude Haiku developer | network.md/css, CLS measurement, tests | Accepted; one resume after the 30-turn limit | 1 session |
| 2026-11-16 | VD-11 implementation | Claude Haiku developer | expert.html CSS/footer, seo.py CSS, tests | Accepted after lead screenshots; lead fixed the S3.8 DOI false positive | 1 session |
| 2026-11-16 | UX-32 implementation | Claude Haiku developer | a11y CSS rows, expert.html, UX-19 doc, tests | Partial (turn limit); lead fixed tier-row grid and award links, rewrote the doc result | 1 session |
| 2026-11-16 | VD-15 implementation | Claude Haiku developer | context page headers, tests | Accepted after assembled-site check | 1 session |
| 2026-11-16 | VD-16 implementation | Claude Haiku developer | Evidence Chart/Table panes, tests | Accepted after lead click-test | 1 session |
| 2026-11-16 | VD-17 implementation | Claude Haiku developer | 84 CSS hex literals to tokens | Accepted; lead set the cap to 0 and fixed two tests | 1 session |
| 2026-11-16 | VD-12 machine part | Claude Haiku developer | design_snapshots.py, doc, Lighthouse | Partial (two resumes); found VD-15/16/17 gaps | 1 session |
| 2026-11-16 | VD-18 implementation | Claude Haiku (general-purpose, no turn cap) | H25 visual polish, About links, trend ticks | Accepted; lead fixed the real brand-square cause and hero icon | 1 session |
| 2026-11-16 | VD-19 implementation | Claude Haiku (general-purpose, no turn cap) | site-wide search index, combobox, /search | Accepted; lead moved the hero form onto it | 1 session |
| 2026-11-16 | VD-20 implementation | Claude Haiku (general-purpose, no turn cap) | FA2 layout, community labels | Accepted; lead added UC/CSU name shortening | 1 session |
| 2026-11-16 | VD-21 implementation | Claude Haiku developer | desktop top nav, shell.css, config header | Accepted | 1 session |
| 2026-11-16 | VD-22 implementation | Claude Haiku developer | Overview bands, Start here, How it works | Accepted | 1 session |
| 2026-11-16 | VD-23 implementation | Claude Haiku developer | Monitoring map toolbar, full screen, filter sidebar | Accepted | 1 session |
| 2026-11-16 | VD-24 implementation | Claude Haiku developer | headings, page heads, shared tooltips | Accepted after one resume (90-turn cap); lead fixed one test and formatting | 1 session |
| 2026-11-17 | VD-25a shell/components | Claude Haiku developer | font face, brand mark, shell, components, tests | Accepted; lead trimmed the font to the budget | 1 session |
| 2026-11-17 | VD-25b Overview | Claude Haiku developer | Overview from reference, live counts | Accepted; lead fixed test_ux14 and a chart marker | 1 session |
| 2026-11-17 | VD-25c page colours | Claude Haiku developer | task colour law, palette.js, page CSS | Accepted; lead remapped expert_page.js, expert.html, SEO CSS | 1 session |
| 2026-11-17 | VD-27 Funding (FUND-UX) | Claude Haiku developer | full-width tables, filter-reactive heatmaps | Accepted; lead added Reset clearing the heatmap selection | 1 session |
| 2026-11-17 | VD-27 Experts/Network (EXN-UX) | Claude Haiku developer | More filters alignment, removed button/pill, slider, status padding | Accepted; lead fixed a label row, input widths and a CSS scope test | 1 session |
| 2026-11-17 | EM-17 panel | Claude Haiku developer | validator, JSON export, Policy panel, full-width Policy text | Accepted; lead re-measured the timeline reservation | 1 session |
| 2026-11-17 | FLOW-1 | Claude Haiku developer | build_metadata flow block + tests + docs | Accepted; lead fixed a test that pinned the old Overview keys | 1 session |
| 2026-11-17 | EM-17b review app | Claude Haiku developer | Streamlit mapping review app, apply at build | Accepted; lead made the status test follow the sheet | 1 session |
| 2026-11-17 | VD-28 network mobile | Claude Haiku developer | combobox search, full-screen panel, details layout, exit button | Accepted after one resume (90-turn cap) and one lead correction (canvas undrawn above the sheet) | 1 session |
| 2026-11-17 | VD-29 tooltips/monitoring | Claude Haiku developer | body-level clamped tooltip, help icon, map text width | Accepted; lead added the site-wide boxed-text rule and the favicon encoding fix | 1 session |
| 2026-11-17 | VD-30 map intro | Claude Haiku developer | per-plane clips, Motion spring intro, tests | Accepted after one resume (90-turn cap); lead replaced Motion (64 KB gzip) with an in-page spring | 1 session |
| 2026-11-17 | NOTIFY-AB | Claude Haiku developer | Get updates panel, ntfy post | Accepted | 1 session |
| 2026-11-17 | MAIL-1 | Claude Haiku developer | Buttondown digest | Stopped for budget near completion; lead committed with cron disabled (selection bug) | 1 session |
| 2026-11-17 | PLAT-1, PLAT-2a | Claude Opus general-purpose; Claude Haiku developer | /california move; world map data | Stopped for budget before any edits | 1 session |
| 2026-11-18 | GA-1 | Impeccable finish reviewer; Impeccable documenter (default model, owner then required Haiku) | Prototype review (fix -> ship 8/8); DESIGN.md merge | Completed | 3 sessions (reviewer resumed once) |
| 2026-11-18 | GA-2a, GA-2b | Claude Haiku developer x2 (parallel, disjoint files) | Explore data pipeline; /explore Framework port | Completed; lead fixed the js fence (page never mounted), California count source, Israel cell, Framework style overrides | 2 sessions |
| 2026-11-18 | GA-2 | Impeccable finish reviewer (Haiku) | /explore vs prototype | recapture -> fix (5) -> ship | 3 rounds, 1 session |
| 2026-11-18 | GA-3a, GA-3b | Claude Haiku developer x2 (parallel, disjoint files) | /explore phone menu and map; landing link, label, sitemap | Completed; lead set the 3:5 portrait and renamed the tooltip class | 2 sessions |
| 2026-11-18 | LOGO-1 | Claude Haiku developer | Landing footer logo animation | Work complete; worker stalled waiting on its own preview server and was stopped; lead verified | 1 session |
| 2026-11-18 | A3-INT-SRC, A3-INT-SCAFFOLD | Claude Haiku general-purpose + Haiku developer (parallel, disjoint files) | Zotero source register; A3 scaffold check + CI step | Completed; lead spot-checked 2 Zotero keys and accepted the heading-match deviation | 2 sessions |
| 2026-11-18 | PLAT-2b fetch, PLAT-2b landing | Claude Haiku developer x2 (parallel, disjoint files) | Cell-count fetcher + tests + workflow line; landing table/canvas wiring | Completed; lead added the file to the workflow commit list, dropped "regulation" after a term probe, reworded one stale string | 2 sessions |
| 2026-11-18 | BQ-0 | Claude Haiku general-purpose | A3 [VERIFY] recon doc + pyproject licence | Completed; lead records the test baseline at seal | 1 session |
| 2026-11-18 | BQ-S8, BQ-3.1, BQ-G1 | Claude Haiku developer x3 (parallel, disjoint files) | Operator-limit test + note; network build doc; gold status script | Completed; lead fixed one scaffold-test regression the BQ-G1 checkoff exposed | 3 sessions |
| 2026-11-18 | BQ-1.2, BQ-1.6 | Claude Haiku developer x2 (parallel) | Failure taxonomy; count reconciliation | Completed; two possible bugs filed as CNT-1/CNT-2 | 2 sessions |
| 2026-11-18 | BQ-R1 tests | Claude Haiku developer | Test expectations after the Authors rename | Hit the 90-turn limit after 25 files; lead audited every changed assertion, fixed 3 real regressions (nav icon selector, classic tier block, landing caption) and wrote test_bqr1_authors.py | 1 session |
| 2026-11-18 | BQ-R1, BQ-G0 review | Claude Haiku general-purpose x2 (read-only) | [E] tasks: independent review | See commit notes | 2 sessions |
| 2026-11-19 | LAND-1 | Claude Haiku developer | Full-bleed stage (body cap), unboxed Regions control | Completed; its check_plat2 run exposed the PLAT-2b evidence-table contrast bug, fixed by the lead (70% ramp) | 1 session |
| 2026-11-19 | LAND-2 | Claude Haiku developer | Logo MP4 intro, 2x cue with arrow, 2x skip link | See commit notes | 1 session |
| 2026-11-19 | LAND-3 | Claude Haiku developer | Logo intro 2x, loop, hidden toggle | Completed; lead lowered the phone cap to 105vw after a screenshot review | 1 session |
| 2026-11-25 | BQ-G3, BQ-G4, BQ-1.1, BQ-1.4, BQ-4.1 | Claude Haiku developer x5 | Gold frame, adaptive sampler, estimators, quality payloads, topic series | Completed; lead finished G3/G4 after a turn limit, fixed the ratchet/About/ruff gate failures | 5 sessions |
| 2026-11-25 | BQ-V.4, AMB-1 slice 2a | Claude Haiku developer x2 | /explore graph views; ORCID-first sign-up Worker routes | Completed; lead security-read signup.ts/orcid.ts, recorded AMB-ORCID-RESIGNIN and AMB-PROPOSALS-ONLY defaults | 2 sessions |
| 2026-11-25 | BQ-4.2, BQ-4.3, AMB-1 ror | Claude Haiku developer x3 | Rising-share flag; tag co-occurrence; ROR in allowlists + ORCID employment match | Dispatched | 3 sessions |
| 2026-11-25 | BQ-4.4, BQ-V.5, AMB-1 slice 2b | Claude Haiku developer x3 | Topics page; graph a11y; submissions + moderation Worker routes | BQ-4.4 and BQ-V.5 completed (lead fixed tag names, early-year spikes and 4 axe rule failures after its own browser pass); 2b dispatched | 3 sessions |
| 2026-11-25 | AMB-1 slice 2b, 2c, export PR job, BQ-G6, AMB-1 FE 2a | Claude Haiku developer x5 | Moderation; emails/reminders; PR job; gold policy; sign-up UI | 2b/2c/PR/G6 completed (lead fixed not_relevant id shifting, owner-ORCID test coupling, flaky signature test); FE 2a dispatched | 5 sessions |
| 2026-11-25 | AMB-1 FE 2a | Claude Haiku developer | ORCID sign-up screens on /ambassadors | Files complete; worker stalled for hours on its own background server and was stopped; lead verified field shapes against the live Worker and re-ran the mocked browser walk and axe | 1 session |
| 2026-11-26 | AMB-1 FE 2b, FE 2c | Claude Haiku developer x2 | Workspace streams A/B with stable item ids; moderation page | Dispatched | 2 sessions |
| 2026-11-26 | AMB-1 proposals-to-allowlist (2 parts), unlisted-institution path (2 parts) | Claude Haiku developer x4 | Approval fields/export; PR job + builder; email-proven proposals Worker + page | First pair completed (lead fixed a workflow path and a test file it damaged while linting); deployed with owner approval; second pair dispatched | 4 sessions |
| 2026-11-26 | AMB-1 unlisted path rework | Claude Haiku developer | Additive migration instead of table rebuilds | Completed; deployed with owner approval | 1 resume |
| 2026-11-26 | AMB-1 dashboard (Impeccable), two-column, sign-up map | Claude Haiku general-purpose (Impeccable skill) + developer x2 | Signed-in dashboard; wide layout + moderation region line; sign-up map highlight | Dashboard completed (lead removed Start on empty streams); two refinements dispatched | 3 sessions |
| 2026-11-26 | AMB-1 FE slice 3 (knowledge forms, settings, invitations) | Claude Haiku developer x3 (parallel, disjoint files) | One module + CSS + node and pytest checks each | All completed; lead fixed a double-listed sent item and wired the screens, mail links and stylesheets; mocked browser walk axe 0 | 3 sessions |
| 2026-11-26 | BQ-V.1 slice 3 (works graph) | Claude Haiku developer | Builder module, script, tests with a fake embedder | Completed; lead ran the real build, added the edge-budget rule and relaxed the degree check to match | 1 session |
| 2026-11-26 | BQ-V.4 Works view | Claude Haiku developer (1 resume) | Works in the viewer and the Network tab | Completed; first pass read files mid-rebuild and added dual-shape code, removed on resume after the lead aligned the file shape; lead fixed the legend label and ran the browser walk | 1 session + 1 resume |
| 2026-11-26 | CG-0 scaffold check | Claude Haiku developer | `scripts/check_a4_scaffold.py` + tests | Completed; lead wrote the registers, TODO section, QUESTIONS, H53 and CI step | 1 session |
| 2026-11-26 | REG-CA; AMB-COAUTHORS-GLOBAL | Claude Haiku developer x2 (parallel, disjoint files) | California region.json; Worker /me/coauthors + invite screen | Both completed; lead hardened the Worker cache use, ran the mocked walk (global list + fallback) and the gate; lead wrote CG-5 inline | 2 sessions |
| 2026-11-26 | CG-1; CG-4 | Claude Haiku developer x2 (parallel) | BFFP discovery (live, capped); cg-v2 schema + validator | Both completed; lead recorded A4-Q9 (admission route) and extended the scaffold | 2 sessions |
| 2026-11-26 | WORKS-FILTER | Claude Haiku developer | Slider and year range for the Works view | Completed; lead removed a double screen-reader announcement and ran the browser walk | 1 session |
| 2026-11-26 | CG-2 + CG-3 | Claude Haiku developer | Roster extractor and admission filter (fixtures only) | Completed; lead ran the live fetch, added the headless page fetcher after the 403 (owner choice), BFFP country spellings, the email-as-name exclusion, and removed excluded counts from comments | 1 session |
| 2026-11-26 | CG-9; CG-8 draft | Claude Haiku developer x2 (parallel) | groups.json + derived files; tagging guide + calibration set | Both completed; lead widened URLs to http(s) (727 sites were being dropped) | 2 sessions |
| 2026-11-26 | CG-13 | Claude Haiku developer | /groups roster page | Completed; lead registered the page in AT-5, fixed the empty table and the phone overflow found in the browser walk | 1 session |
| 2026-11-26 | AMB-NAV, AMB-CHOICE-CUES, AMB-FULLWIDTH | Claude Haiku developer | Nav links, pressed states, full-width text | Completed; lead added the groups link on the ambassador pages and found the two remaining width caps (Framework default and style.css 70ch) in the browser walk | 1 session |
| 2026-11-26 | CG-6b | Claude Haiku developer | Export routing + group ingest | Completed; lead added the group CSVs to the export workflow's staged paths and logged CG-NOT-ORG-REMOVAL | 1 session |
| 2026-11-26 | CG-11 (A) | Claude Haiku developer | Build-time ForceAtlas2 layout in groups_graph.json | Dispatched | 1 session |
| 2026-11-26 | CG-11 (B) | Claude Haiku developer | /groups network view (model, sigma mount, runtime test) | Dispatched | 1 session |
| 2026-11-26 | CG-11 (verify) | Claude Haiku developer | Mocked browser walk of the network view, axe at 1440/390 | Dispatched | 1 session |
| 2026-11-26 | AMB-GROUPS-UX | Claude Haiku developer | Streamlined tagging form, pickers, shared evidence, separate suggest screen | Dispatched | 1 session |
| 2026-11-26 | GRP-NAME-CLEAN | Claude Haiku developer | Display-name cleaning at admission, roster rebuild | Completed; lead checked the 5 changed names and unchanged ids | 1 session |
| 2026-11-26 | GRP-NAME-FIX | Claude Haiku developer | name_correction validator, export CSV, build ingest | Dispatched | 1 session |
| 2026-11-26 | CG-11 (verify) | Claude Haiku developer | Browser walk | Completed: 54/54, axe 0; tester enabled sigma edge events; lead added the http(s) guard on source links | 1 session |
| 2026-11-26 | AMB-GROUPS-UX (verify) | Claude Haiku developer | Browser walk | Completed 104/104 but missed a broken activities grid (geometry-only checks); lead found it in the screenshot and fixed the CSS specificity | 1 session |
| 2026-11-26 | GRP-ROSTER-QC | Claude Haiku developer | Placeholders, auto-merge, review app | Dispatched | 1 session |
| 2026-11-26 | AMB-GROUPS-UX (fix) | Claude Haiku developer | Picker prefix match, not-stated plastics, plain labels | Dispatched | 1 session |
| 2026-11-26 | CG-7a | Claude Haiku developer | Agreement statistics, precision card v2 | Completed; lead checked formulas; 130 focused tests | 1 session |
| 2026-11-26 | CG-14 | Claude Haiku developer | Groups methods section, correction link | Completed; lead reviewed diff; 26 page tests, build ok | 1 session |
| 2026-11-26 | AMB-POOL Worker | Codex Luna | Atomic two-hour holds, blind second tags and routes | Implemented, reviewed and integrated by lead | 1 session |
| 2026-11-26 | AMB-POOL verification | Codex Luna | D1 concurrency, retries and moderation isolation | 46 focused tests passed; lead ran all 211 Worker tests | 2 dispatches |
| 2026-11-26 | GRP-NAME-FIX | Codex Luna | Optional tagging field and runtime coverage | Implemented UI; lead added export guard and ran full gates | 1 session |
| 2026-11-26 | BFFP-REFRESH roster | Codex Luna | Additive ingestion, stable IDs and fixtures | Lead reviewed and tested 202 focused roster/admission/build cases | 1 session |
| 2026-11-26 | BFFP-REFRESH Actions | Codex Luna | Scheduled guarded publication and operator documentation | Lead checked YAML, Bash and live browser extraction | 1 session |
| 2026-11-28 | GP-10b pages | haiku-developer | Norway/Belgium About and Glossary pages | Lead restored "California atlas" wording and the Zenodo title in the citation | 1 dispatch |
| 2026-11-28 | GP-10b code | haiku-developer | Region search terms/pages and `check_region_links.py` with tests | Lead reviewed diff, normalised line endings, rebuilt indexes | 1 dispatch |
| 2026-11-28 | GP-SCALE-1 Python | haiku-developer | Templates, `build_region_routes.py`, `atlas.regions.atlas`, registry-driven Python checks | Lead verified generated pages and built-output comparison | 1 dispatch |
| 2026-11-28 | GP-SCALE-1 JS | haiku-developer | atlas.js, Framework config, postbuild read `region_registry.js` | Lead fixed one postbuild test assertion | 1 dispatch |
| 2026-11-28 | GP-SCALE-2 A (Python) | gpt-6-luna (codex exec, workspace-write) | default_config, zero-work payload, batch command, public-text region list | Code accepted; sandbox could not run py.exe, so the lead ran tests, fixed ruff/LF, rewrote section wording, added the ambassador step | 1 session |
| 2026-11-28 | GP-SCALE-2 B (front end) | gpt-6-luna (codex exec, workspace-write) | region_notes.js, template note slots, runtime test | Accepted; lead added no-author wording, index alignment and a long-name wrap fix found in Chromium | 1 session |
| 2026-11-28 | GP-SCALE-4 A (smoke) | haiku-developer | `scripts/smoke_region_bands.py` + unit tests | Accepted; lead reran against a fresh assembly (72 loads, 0 problems) | 1 dispatch |
| 2026-11-28 | GP-SCALE-4 B (menu, Python) | haiku-developer | `regions_menu` find/none/all rows above `MENU_SEARCH_AT` | Accepted as is | 1 dispatch |
| 2026-11-28 | GP-SCALE-4 B (menu, front end) | gpt-6-luna (codex exec, workspace-write) | `region_menu.js`, region_page hook and CSS, node test | Accepted; lead added the no-match row padding and a 28-region Chromium harness check | 1 session |
| 2026-11-28 | GP-SCALE-4 C (Python) | haiku-developer | Generated `worker/src/regions.generated.ts`, `deployed_regions.json`, ambassadors page reads it | Accepted as is | 1 dispatch |
| 2026-11-28 | GP-SCALE-4 C (Worker + front end) | gpt-6-luna (codex exec, workspace-write) | eligibility from generated module, 2-query export, sign-up/invite region lists | Accepted; sandbox could not start vitest, so the lead ran it (246 passed), fixed a stale comment and widened one fetch-policy test | 1 session |
| 2026-11-28 | GP-SCALE-2 slice 2 scout | Explore (haiku) | Which keys read region author files, writers, consumers | Used for the brief; also found always-null profile fields (GP-SCALE-6) | 1 dispatch |
| 2026-11-28 | GP-SCALE-2 slice 2 | haiku-developer | Slim region author-file works, validator, regenerate 12 regions | Accepted; lead reverted 48 timestamp-only files and checked drawers in Chromium | 1 dispatch |
| 2026-11-28 | GP-SCALE-5/6 scout | Explore (haiku) | Fetch sites, fields read, exporter inputs for GP-SCALE-5 and GP-SCALE-6 | Used for both briefs | 1 dispatch |
| 2026-11-28 | GP-SCALE-5 Python | haiku-developer | Combined ambassador_eligibility.json + --check | Accepted unchanged | 1 dispatch |
| 2026-11-28 | GP-SCALE-5 JS | gpt-6-luna (workspace-write) | Three components read the combined file once | Accepted; lead fixed a memo that cached a failed fetch and a stale comment; build run by the lead (sandbox) | 1 session |
| 2026-11-28 | GP-SCALE-6 slice 1 | haiku-developer | journal/oa_url/is_oa from raw pages, abstract cost measurement | Accepted unchanged (+1.6 MB) | 1 dispatch |
| 2026-11-28 | AMB-MAIL-STYLE | gpt-6-luna (workspace-write) | Branded HTML mail shell | Accepted; lead removed a duplicated "What's next" block; lead ran full vitest 248/248 | 1 session |
| 2026-11-28 | Review of 3 commits | gpt-6-luna (read-only) | Second-opinion correctness review | 1 real finding (eligibility failure looked like "not eligible"), fixed by the lead | 1 session |
| 2026-11-28 | GP-SCALE-6 slice 2 JS | gpt-6-luna (workspace-write) | Lazy region abstracts loader in the drawer | Accepted; lead moved the loader to module scope (it refetched per drawer) | 1 session |
| 2026-11-28 | GP-SCALE-6 slice 2 Python | haiku-developer | Per-region work_text/abstracts.json | Accepted; useful deviations (California shape, has_abstract) | 1 dispatch |
| 2026-11-28 | GRP-ENRICH slice 4 Python | haiku-developer | CCEW + ACNC register matching | Accepted (GB 15, AU 5) | 1 dispatch |
| 2026-11-28 | GRP-ENRICH slice 4 JS | gpt-6-luna (workspace-write) | Register parts + attributions in the tag form | Accepted; lead linked the licence URL | 1 session |
| 2026-11-28 | Codex sandbox probes x4 | gpt-6-luna | Find what blocks py, npm, vitest, build in Codex | Recipe recorded (npm.cmd, & python.exe); build blocked by profile-folder ACL, fix in progress | 4 sessions |
| 2026-11-28 | GP-SCALE-6 slice 3a | gpt-6-luna (workspace-write) | Region drawer wording, hide blank stats | Review failed: duplicated the 40-line drawer and kept a California-only tile; one retry sent | 2 sessions |
| 2026-11-28 | H67 pre-deploy review | Codex Sol (gpt-6.2-sol, read-only) | Outward-facing mail change | 1 new Outlook issue (fixed), 2 pre-existing auth issues -> AMB-AUTH-PREFETCH | 1 session |
| 2026-11-28 | Codex worktree probes x3 | gpt-6-luna | Build/pytest/GP-1 from C:/codexws/atlas | All green outside the profile; recipe recorded | 3 sessions |
| 2026-11-28 | AMB-AUTH-PREFETCH | Codex Sol (workspace-write) | Security: scanner-safe verify, deep-link return | Accepted after lead review; 268/268 vitest; deploy H68 | 1 session |
| 2026-11-28 | GP-SCALE-6 slice 3b scout | gpt-6-luna (read-only) | Metrics sources, costs, SEO | Used for the brief | 1 session |
| 2026-11-28 | GP-SCALE-6 slice 3b | gpt-6-luna (worktree) | Region author metrics fetcher + export fields + labels | Accepted; lead anchored the cache path to REPO_ROOT and ran the live fetch (39 credits) and batch | 1 session |
| 2026-11-28 | GX-1 measure | haiku-developer | Needs ignored local partition | Accepted | 1 dispatch |
| 2026-11-28 | ALERTS-GLOBAL design | Codex Sol | Architecture proposal | Accepted for owner review (H69) | 1 session |
| 2026-11-28 | ALERTS-GLOBAL prototype | gpt-6-luna | Clickable sketch | Accepted for owner review (H69) | 1 session |
| 2026-11-28 | SITE-HARMONIZE plan | Codex Sol | Cross-cutting design plan, 35 slices | Accepted; defaults recorded | 1 session |
| 2026-11-28 | UX-17 | gpt-6-luna (atlas2) | CI axe audit + baseline + workflow | Accepted; lead fixed the Lighthouse server step | 1 session |
| 2026-11-28 | UXD scout + UXD-7 | gpt-6-luna | Check UXD-5/6/7, fix table dates | Accepted unchanged | 2 sessions |
| 2026-11-28 | GX-4 | gpt-6-luna -> Codex Sol | Second failed review (unstyled stats, raw tag keys and ids, self link, shell mark) -> escalated per retry ladder | Sol fixed all five; lead added work-link spacing; accepted | 3 sessions |
| 2026-11-29 | H69 revision | Codex Sol (atlas3) | Apply owner design feedback | Accepted; lead widened section heads | 1 session |
| 2026-11-29 | Slice 35 visuals | Codex Luna (atlas4/5) | California before/after shots | Accepted; lead rebuilt the compare page | 1 session |
| 2026-11-29 | SITE-GLOBAL-LENS p1 | Codex Sol (atlas4) | Global About/Methods + audit | Accepted | 1 session |
| 2026-11-29 | EM-SCOPE-1 | Codex Sol -> Sonnet review -> Haiku fix (atlas5) | Data diet | Sol cut off by credits; Sonnet found 8 issues; Haiku fixed; accepted | 3 runs |
| 2026-11-29 | NET-SCALE a | Codex Luna (atlas3) | Selection rules | Cut off by credits; lead finished labels | 1 run |
| 2026-11-29 | NET-SCALE b/c/d1/d2 | Sonnet (atlas6/atlas3) | Focus, communities+bridges, interactions, layout | Accepted after lead review rounds (ranking, continent layout, inverted layout) | 6 runs |
| 2026-11-29 | EM-SCOPE-2 | Sonnet (atlas3) | Flagged new rows | Accepted; lead fixed ntfy link | 1 run |
| 2026-11-29 | EM-SCOPE-3 | Sonnet (atlas7) prototype + phase 1 | Scope shell | Accepted; lead regenerated 78 regions, fixed clean-checkout counts | 2 runs |
| 2026-11-29 | Wording slices 2-6 | Haiku x3 (atlas3/4/5) | Evidence-map wording | Accepted; lead fixed site title and region-name ratchet | 3 runs |
| 2026-11-30 | ALERTS-GLOBAL slice 1 | Haiku (atlas) | Weekly alert feed | Accepted; lead defaulted the California registry map, tagged planned regions, added a credit print | 1 run |
| 2026-11-30 | ALERTS-GLOBAL slice 2 | Sonnet (atlas2) | Worker subscriptions/privacy | Accepted; lead moved the migration to its own folder, let manage links unsubscribe | 1 run |
| 2026-12-01 | ALERTS-GLOBAL slice 3 | Sonnet (atlas4) | Worker upload, matching, sending | Accepted; lead cut the per-tick batch from 5 to 3 (D1 50-query limit), applied migration 0002 | 1 run |
| 2026-12-01 | ALERTS-GLOBAL slice 3 | Haiku (atlas3) | Python uploader + workflow step | Accepted as delivered | 1 run |
| 2026-12-01 | ALERTS-GLOBAL slice 4a | Haiku (main repo) | /updates pages | Accepted; Sonnet privacy fixes, lead added the header stylesheet | 1 run |
| 2026-12-01 | ALERTS-GLOBAL slice 4b | Sonnet (main repo) | Worker purge job | Accepted as delivered | 1 run |
| 2026-12-01 | ALERTS-GLOBAL slice 4a review | Sonnet (main repo) | Privacy review, data notice, shared header, api_config.js | Accepted; lead fixed a California import path | 1 run |
| 2026-12-01 | ALERTS-GLOBAL slice 4c | Haiku (main repo) | Entry points behind UPDATES_OPEN | Accepted; committed with stage 4 routes | 1 run |
| 2026-12-01 | EXPLORE-REGION-LINKS | Haiku (main repo) | Explore country tabs link to region pages | Accepted; lead kept the California box for the US | 1 run |
| 2026-12-01 | EV-HEATMAP-FIX | Haiku (main repo) | Heatmap fill specificity and fit | Accepted as delivered | 1 run |
| 2026-12-01 | EV-TABLE-FIX | Haiku (main repo) | Sort select, column widths | Accepted; lead removed the 640px table cap | 1 run |
| 2026-12-01 | AUTHOR-PHOTOS | Sonnet (main repo, network) | Open-licence Commons photos | Accepted; name check left for AUTHOR-PHOTOS-2 | 1 run |
| 2026-12-01 | ALERTS-LAUNCH a-d | Codex Sol (atlas5) | Cap/pause, pilot allowlist, Turnstile checks, Resend webhook | Sol review held the deploy (5 fixed now, rest to ALERTS-HARDEN); one Sol fix round accepted | 2 runs + 1 review |
| 2026-12-01 | ALERTS-LAUNCH e | Codex Luna (atlas6) | 80-reader cohort D1 measurement | Accepted as delivered (max 39 statements/tick) | 1 run |
| 2026-12-01 | ALERTS-LAUNCH watchdog | Codex Luna (atlas8) | Cloud rerun + issue for a missed weekly feed | Accepted as delivered | 1 run |
| 2026-12-01 | AUTHOR-PHOTOS-2 | Codex Luna (atlas9) | Surname sanity check | Accepted; lead cut the SPARQL to one label (row blow-up) and excluded particles; online rerun by the lead in background | 1 run |
| 2026-12-01 | ALERTS-HARDEN a-e | Codex Sol (atlas5) | Worker hardening | Sol pre-deploy review HOLD (5 blockers, 5 should-fix); one Sol fix round; Sol re-review DEPLOY; accepted | 2 runs + 2 reviews |
| 2026-12-01 | ALERTS-HARDEN f | Codex Luna (atlas8) | Watchdog requires a ready week | Accepted; lead fixed the immediate-issue case for runs without the artifact | 1 run |
| 2026-12-01 | GLOBAL-CLOUD-REFRESH design | Codex Sol (atlas6) | $0 cloud refresh proposal | Accepted; owner approved all defaults | 1 run |
| 2026-12-02 | GLOBAL-CLOUD-REFRESH s1 store | Codex Luna (atlas6) | Inventory, pack/upload/restore, R2 GET/HEAD | Accepted; lead added global_enrichment to the inventory | 1 run |
| 2026-12-02 | GLOBAL-CLOUD-REFRESH s1 dry run | Codex Luna (atlas8) | Dry-run harness + dispatch workflow | Accepted; lead pinned CPU torch, added parity compare, fixed summary overwrite | 1 run |
| 2026-12-02 | GLOBAL-CLOUD-REFRESH s1 probe | Codex Luna (atlas9) | OpenAlex delta probe | Accepted; lead ran it live (31 credits) | 1 run |
| 2026-12-02 | EM-SCOPE-1 p2 builder | Codex Luna (atlas5) | Evidence core + detail shards, publish validation | Accepted; lead added generation/bundleVersion, author_ids, exact-set checks | 1 run |
| 2026-12-02 | EM-SCOPE-1 p2 front end | Codex Luna (atlas6) | Region Evidence loads core + shards on demand | Accepted with lead fixes (ternary precedence, sort recursion, lazy title paths, author links, guard dodge) | 1 run |
| 2026-12-02 | EM-SCOPE-1 p2 budget | Codex Luna (atlas8) | scope_budget library, CLI modes, CI step | Accepted; lead fixed views/views paths | 1 run |
| 2026-12-02 | EM-SCOPE-1 p2 review | Codex Sol (atlas9) | Pre-publish review x3 | HOLD, HOLD (all fixed by lead), see verification doc | 3 runs |
| 2026-12-02 | EM-SCOPE-RETAIN | Codex Luna (atlas9) | R2 list/delete, ledger retirement, CLI | Accepted after 3 rounds + lead guards (plan age, summary names) | 3 runs |
| 2026-12-02 | EM-SCOPE-RETAIN review | Codex Sol (read-only) | Data-safety review x3 | Ship after fixes x2, then residuals documented | 3 runs |
| 2026-12-02 | EM-SCOPE-2 first_seen | Codex Luna (atlas10) | Region first_seen + added_by_day | Accepted; lead fixed empty fetched_utc crash | 1 run |
| 2026-12-02 | EM-SCOPE-2 Topics fold | Codex Luna (atlas11) | Evidence views sub-tabs, menus, sitemap | Accepted; lead refreshed region_registry copy | 1 run |
| 2026-12-02 | EM-SCOPE-3 plan | Codex Sol (read-only) | Phase 3 plan scout | Accepted as docs/EM_SCOPE_3_PHASE3_PLAN.md | 1 run |
| 2026-12-02 | EM-SCOPE-3 slice 1 | Codex Luna (atlas10) | World/continent overview builder | Accepted | 1 run |
| 2026-12-02 | EM-SCOPE-3 slice 2 | Codex Luna (atlas11) | Local [scope] preview + checker | Accepted after 1 fix round (chrome, copy, chart); worker edited .agent and tried to commit (discarded) | 2 runs |
| 2026-12-02 | GLOBAL-WORDING landing map | Codex Luna (atlas11) | Map country links, landing wording | Accepted | 1 run |
| 2026-12-02 | GLOBAL-WORDING Explore | Codex Luna (atlas10) | Remove ATLAS status model from Explore | Accepted; lead fixed a stale test | 1 run |
| 2026-12-02 | Owner fixes B5-1..4 | Codex Luna (atlas8-11, parallel) | Topic Show more + breadcrumbs; topics heatmap + metric notes; glossary shell; region career metrics | Accepted; lead added the region m-quotient sort option, Norway fetch + rebuild | 4 runs |
| 2026-12-02 | OWNER-FIXES-2 W1 | Codex Luna (atlas8) | Full-width lead-authors table and lazy regional abstracts | Accepted and generated profile pages verified | 1 run |
| 2026-12-02 | OWNER-FIXES-2 W2 | Codex Luna (atlas9) | Require in-region authorship in region indexes | Accepted; all regions rebuilt and Canada/United States example verified | 1 run |
| 2026-12-02 | OWNER-FIXES-2 W3 | Codex Luna (atlas10) | Publish continent Explore data and add the scope-overview dry-run phase | Accepted; lead retained title relevance filtering and scope-aware notes | 1 run |
| 2026-12-02 | OWNER-FIXES-2 W4 | Codex Luna (atlas11) | Regional Authors and Countries network views | Accepted; lead kept the author copy on the Authors view | 1 run |
| 2026-12-08 | EM-SCOPE-3 slice 3 | Codex Luna (atlas12) | Replace generated country Markdown with `framework/src/[scope]/` + `dynamicPaths` | Accepted after 1 correction (title suffix dropped; Markdown-unsafe placeholder rendered bold); lead ran the online before/after builds (atlas13 baseline) | 2 runs |
| 2026-12-08 | EM-SCOPE-3 slice 3 review | Codex Sol (read-only) | Pre-deploy correctness review of the slice 3 diff | No blocking findings | 1 run |
| 2026-12-08 | GLOBAL-CLOUD-REFRESH S2 W3 | Codex Luna (atlas14) | Normalised parity tool + credential-free manifest capture and PUT report | Accepted; lead removed a dead branch; live Costa Rica capture planned 0 PUTs | 1 run |
| 2026-12-08 | GLOBAL-CLOUD-REFRESH S2 W1 | Codex Luna (atlas15) | Delta fetch, private revisions, PARENT/CURRENT restore, tombstone readers | Accepted after 4 follow-ups (contract gaps it raised, PARENT restore, e2e test, Gemini findings); lead fixed active_work passthrough | 5 runs |
| 2026-12-08 | GLOBAL-CLOUD-REFRESH S2 W2 | Codex Luna (atlas16) | Affected regions, delta/replay dry-run modes, workflow input | Accepted after 1 correction (cold-runner before-membership, countries before regions, fallback/no-op/parity-skip) | 2 runs |
| 2026-12-08 | GLOBAL-CLOUD-REFRESH S2 review | Gemini 4 Hydrogen Medium (agy, JSON schema) | Review of the global_store_r2.py revision/pointer diff | 4 findings, all verified by the lead and fixed by W1 | 1 run |
| 2026-12-08 | GLOBAL-CLOUD-REFRESH S2 / EM-WORDING DESIGN.md | Codex Luna (atlas17) | Re-document DESIGN.md atlas/status passages from shipped code | Accepted; Gemini pre-read (prose only, structured field empty) identified the obsolete Explore design | 1 run |
