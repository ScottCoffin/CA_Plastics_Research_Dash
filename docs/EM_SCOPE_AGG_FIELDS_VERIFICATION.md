# EM-SCOPE-AGG-FIELDS verification (2026-12-09)

Contract: [EM_SCOPE_AGG_FIELDS_CONTRACT.md](EM_SCOPE_AGG_FIELDS_CONTRACT.md) (Codex Sol). Follow-up of
[EM_SCOPE_3_SLICE6_VERIFICATION.md](EM_SCOPE_3_SLICE6_VERIFICATION.md) ("Follow-ups").

## What changed

- `partition_global.py` writes `data/processed/global/work_raw_fields.parquet`: one row per corpus work with the
  raw-page fields (abstract, topic names, primary topic, journal, open-access flag and URL, `first_seen`), chosen in
  the same order as `region_export.read_raw_fields` (latest page wins; tombstone aliases resolved). `--check`
  validates the schema, unique ids and id-set equality with `works.parquet`.
- `region_export.read_inputs` reads the side table instead of rescanning every raw page (Afghanistan export
  38 s → 6 s). Real-data `--check`: Afghanistan, Norway, Kenya, Czechia and Singapore pass; Greece and Thailand show
  the same pre-existing failures as the old code.
- World and continent aggregates gain the journal facet, real domain tags (per-scope abstract QC, as for
  countries), the Topics view (`topics_timeseries.json`, `topic_bursts.json`) and overview `authors_total` and
  `institutions_total`. `topics` is back in `AGGREGATE_VIEWS` (routes, registry, SEO, sitemap).
- Speed: one tag cache across scopes plus a 4-process pool, and leave-one-institution-out computed by subtracting
  each institution's works from the totals (randomised parity test against the old recount). `build_scope_views.py
  --all`: 77 min → 8.8 min; output byte-identical to the slow build (`diff -rq`: 0 files). California, Norway
  and Kenya topics `--check`: current.

## Checks

| Check | Result |
|---|---|
| Budget, `check_scope_payload_budget.py --views-root … --all --require-evidence` | 49 PASS, 0 FAIL |
| Full gate in a clean worktree | links, scaffolds, ruff, format, compileall, routes `--check` pass; pytest 4,662 passed, 1 known basetemp clash (`test_scope_preview`, passes with an in-tree basetemp) |
| R2 publish, aggregates | plan 153 PUTs (~60 MB); applied; replay 0 PUTs |
| Deploy | 48270712389 failed (deploy check still excluded Topics from the sitemap; fixed in 560a99bae); 48345272408 and 48346516673 succeeded |
| Live | `/world/topics`, `/europe/topics`, `/oceania/topics` 200; all 7 aggregate Topics URLs (plus California's) in `sitemap-pages.xml`; registry World 136,074 works, 325,070 authors, 19,206 institutions (continents filled too) |
