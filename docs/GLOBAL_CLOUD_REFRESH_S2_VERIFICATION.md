# GLOBAL-CLOUD-REFRESH slice 2 verification

The plan is in [GLOBAL_CLOUD_REFRESH_S2_PLAN.md](GLOBAL_CLOUD_REFRESH_S2_PLAN.md). Slice 2 has three workers. This
note records each one as it lands. Slice 2 is not complete until three hosted cases have passed: an identical
replay, a representative weekly delta and a cold recovery.

## Worker 3: normalised parity and secret-free publish plan (2026-12-08)

- `scripts/global_refresh_parity.py --before TREE --after TREE --out DIR` (logic in `src/atlas/publish/global_parity.py`)
  writes canonical JSON comparisons. It normalises only the stamps allowlisted in plan section 3. Diffs are capped at
  1 MiB and 200 lines per file. The summary has uncapped added, removed, changed, stamp-only and omitted counts, plus
  binary path, size and hash rows. The command exits non-zero when unexplained differences remain.
- `scripts/publish_region_r2.py --region SLUG --capture-previous-manifests DIR --report-json FILE` GETs
  `https://data.plastiverse.live/regions/<slug>/manifest.json` anonymously, with 1 to 5 bounded retries on 429 and 5xx
  responses. It records the sha256 and cache headers in `capture.json` and plans against that baseline with no
  credentials. A missing or invalid baseline marks the plan incomplete (exit 1). A scope that is new to R2 would also
  report as incomplete, so add an explicit new-scope allowance before slice 3 publishes any new scope. The JSON
  report lists PUTs, bytes, changed objects, removed references and timestamp-churn candidates per slug. Without
  prior object bytes, churn stays a candidate list.
- Codex Luna wrote the change (atlas14). The lead removed one dead branch. Codex added 20 fixture tests: no-op,
  changed, removed-only, missing and malformed manifests, stamp-only versus real diffs, graph checksums and diff
  caps. The isolated full gate passed: links, four scaffolds, ruff, compileall, `git diff --check` and 4,549 tests.
- Live check: after the Costa Rica release, an anonymous capture plus the plan gave 0 PUTs and 0 bytes, matching
  the credentialed `--remote` replay. This closes the slice 1 gap noted as "publish_plan needs public manifests
  over HTTPS".
- Not yet wired into `scripts/global_dryrun.py` or the workflow. Worker 2 owns that change.

## Workers 1 and 2: delta fetch, private revisions, affected regions and delta dry run (2026-12-08)

- Interface: [GLOBAL_CLOUD_REFRESH_S2_CONTRACT.md](GLOBAL_CLOUD_REFRESH_S2_CONTRACT.md). The lead wrote it before
  dispatch and revised it three times from worker feedback:
  - Batches no longer carry revision IDs, which removes a circular hash.
  - A `shadow/ACTIVE_QUERY` pointer tells a query change apart from missing prior state.
  - Credit reservations are reconciled, and one that cannot be reconciled is charged in full.
  - A fresh runner rebuilds the "before" membership by restoring `PARENT` and partitioning it.
  - `countries` builds before `regions`.
- Worker 1 (Codex Luna, atlas15):
  - `scripts/global_delta_fetch.py --max-credits N [--dry-run]` caps credits at 2,000 per UTC week and uses the
    daily grant formula. The ALT key is used only after a 429 and a separate allowance check. The weekly ledger is
    kept outside rollback.
  - `scripts/global_store_r2.py restore --revision CURRENT|PARENT|<id>` restores `zdelta_<batch_id>_<NNNNN>` pages
    and cumulative tombstones. A `PARENT` restore followed by a `CURRENT` restore is additive and idempotent.
  - One tombstone- and alias-aware reader (`atlas.ingest.global_delta.active_work`) is shared by the partition,
    region export, region pages, ambassadors, and both graph builders.
- Worker 2 (Codex Luna, atlas16):
  - `scripts/global_affected_regions.py` and `atlas.regions.affected` select the affected regions.
  - `global_dryrun.py --mode full|delta|replay` (`full` is unchanged) and `build_region_batch.py --regions-file`.
  - The workflow has a `mode` input and stays dispatch-only, with no `--apply`. Replay fails if the plan has any
    region PUTs. When no reference build exists, the parity step is recorded as skipped.
- Reviews and fixes:
  - A Worker 1 end-to-end test (fake OpenAlex and in-memory R2) caught a batch-key collision.
  - Gemini 4 Hydrogen (Medium) reviewed the store diff and raised 4 findings. The lead verified all four and
    Worker 1 fixed them:
    - batches are verified before `CURRENT` advances;
    - a `PARENT` restore uses the parent's seed, and the seed default comes from `seed/LATEST`;
    - restore downloads and verifies everything before writing, and removes pages from other lineages;
    - rollback writes are reserved up front.
  - The lead's integration test (`tests/test_global_refresh_integration.py`) runs a real partition before and
    after, with tombstones, and feeds the result to worker 2's selection.
  - The combined gate exposed an `active_work` bug: with no tombstones, it dropped any work whose ID was not a
    canonical `W…` ID. The lead fixed it so such works pass through unchanged.
- Isolated gate on the combined diff: links, four scaffolds, ruff, compileall and `git diff --check` passed, and
  4,586 tests passed.
- Not yet run: the three hosted cases (identical replay, representative weekly delta, cold recovery). They need
  private R2 writes and about 200–500 OpenAlex credits for the first delta. The same-revision full-reference build
  for parity also comes later.

## Hosted delta dry run on the first live revision (2026-12-08)

Run 48025260851, `global_refresh_dryrun.yml`, mode `delta`, commit `b4952afc5` (before the recheck rotation and
the aggregate phase). Input was the first live revision `r20261208T0855Z-852362dc`: 1,077 works added, 17,072
updated, 1 removed. The job failed after 4 h 21 min, inside the 330 min limit.

| Phase | Seconds | Note |
|---|---:|---|
| restore_parent + partition_before + restore + partition | 577 | two partitions of the corpus |
| affected | 0.8 | the 17,072 updates touched nearly every region |
| regions | 14,518 | `build_region_batch.py` on the affected list; site/data grew from 11,181 to 114,720 files (1.5 GB) |
| scope_overviews, graphs, works_graph, graph_exports | 490 | |
| checks | 43 | **failed**: `build_region_pages.py --check` |
| total | 15,630 | peak RSS 1.6 GB; output 2.67 GB in 117,722 files |

Findings:
- **California drifts from `countries.json`.** The check fails with "california: works_by_year differs from
  countries.json" and "stats.works_total differs". The delta refreshes the global `countries.json`, but the
  cloud never rebuilds California's static `region.json`. Fix before the weekly schedule: either rebuild it or
  limit the equality check to regions the run rebuilds.
- **The first delta behaves like a full rebuild.** Seeding the delta made almost every work "updated", so every
  region was rebuilt (about 4 h). A routine weekly delta should touch far fewer regions. The aggregate phase,
  added later, needs a few minutes more. Re-measure on the next delta, which also heals the first revision.

## Second hosted delta dry run, same revision (2026-12-08/09)

Run 48152192746, `global_refresh_dryrun.yml`, mode `delta`, commit `141356d55` (with the `california_page` phase and
the aggregate phase). No new delta was fetched after the first live revision, so CURRENT was still
`r20261208T0855Z-852362dc` and the input matched run 48025260851. Dispatched 2026-12-08 20:18 UTC; the job failed at
23:45 UTC after 3 h 25 min (12,326 s), against the 120 min target.

| Phase | Seconds | Note |
|---|---:|---|
| restore_parent + partition_before + restore + partition | 466 | 137,150 works |
| affected | 0.7 | 157 regions selected |
| countries + california_page | 15 | California now rebuilt from the refreshed `countries.json` |
| regions | 11,768 | 157 regions one at a time (~75 s each), peak RSS 1.35 GB |
| scope_overviews | 8 | World + 6 continents |
| aggregate_views | 68 | **failed**: `build_network.py --views-root` could not read `data/processed/global/author_records.parquet` |
| total | 12,326 | peak RSS 2.39 GB; output 3.19 GB in 151,350 files |

The phases after `aggregate_views` (graphs, works graph, checks, parity, publish plan) did not run. The compare
step found 2,813 changed and 32 new tracked files under `site/data` (Norway 561, Kenya 135, Belgium 132, Thailand
107; most other regions 15 each).

Diagnosis (local profile of one 28-work region, `--check` mode, 2026-12-09): per region, three builders each read
all ~137,000 raw records. `build_ambassador_data.py` took 64 s, 52 s of it a case-insensitive place-name regex on
every raw line; `build_region_export.py` took 38 s, 20 s of it parsing every record as JSON although it needs only
the region's works; `build_region_pages.py` took 13 s. The other four steps took about 1 s each. The cost is fixed
per region, not per work, and the batch ran regions strictly one after another.

`author_records.parquet` is a rebuilt output of `build_global_author_records.py` and is not in the private store,
so the aggregate phase must build it first.

## Speed fix after run 48152192746 (2026-12-09)

- `build_ambassador_data.py`: a line is parsed only if it names a corpus work (tombstone aliases included) and,
  without the country needle, only if a case-folded place name occurs in it before the slow regex runs. The fold
  (with dotted and dotless i mapped to i) is a necessary condition: a check of every Unicode case pair that Python's
  `re.IGNORECASE` treats as equal found 0 pairs that fold differently.
- `build_region_export.py` `read_raw_fields`: only lines that name a wanted work (aliases included) are parsed;
  latest-page fields and the earliest fetch time are unchanged.
- `build_region_batch.py --jobs N` (default 1, unchanged) builds up to N regions at once, prints each region's
  output as one block and stops scheduling after the first failure. The six per-region steps write only
  slug-specific outputs; the shared route, profile, group and eligibility steps stay serial.
  `global_dryrun.py --region-jobs` (default min(4, CPUs)) passes it on.
- The aggregate phase builds `author_records.parquet` (offline; a missing metrics cache counts as empty) before
  `build_network.py`. A new `global_flow` phase after `scope_overviews` keeps `/about`'s `flow.json` current.
- Real data, `--check` against the committed outputs (2026-12-09): Afghanistan export 38 s → 18 s and ambassadors
  64 s → 22 s; Norway, Kenya and Afghanistan pass; Greece reports the same 14 stale author files with the old and
  new code (older career data, unrelated). Norway's ambassadors step stays near 96 s because journal
  `listed_in` tags such as `norway-1` match `\bNorway\b`, so about 73,000 lines still need parsing (unchanged
  semantics).

## Third hosted delta dry run, after the speed fix (2026-12-09)

Run 48244766686, mode `delta`, commit `f6d9d14b2`, same CURRENT revision as run 48152192746 (157 regions selected
again). Dispatched 06:34 UTC; the job failed at 07:49 UTC after 74 min (4,443 s), in the aggregate phase.

| Phase | Seconds | Note |
|---|---:|---|
| restore_parent + partition_before + restore + partition | 569 | 137,150 works |
| affected + countries + california_page | 20 | 157 regions selected |
| regions | 3,680 | `--jobs 4`; was 11,768 s (3.2x faster); user CPU 13,274 s; peak RSS 1.31 GB |
| scope_overviews + global_flow | 33 | `flow.json` rebuilt |
| aggregate_views | 141 | views, author records and network passed; **failed** at `build_scope_overviews.py` (exit 2) |
| total | 4,443 | peak RSS 2.14 GB |

Cause: in `delta` and `replay` modes the `@affected-aggregate-scopes@` marker expansion kept only the arguments
before the marker, so `build_scope_overviews.py` lost its trailing `--out`. Fixed by keeping the arguments after the
marker, with a regression test. The phases after `aggregate_views` did not run, so the full time is still unmeasured.

## Fourth hosted delta dry run, with the raw-fields side table (2026-12-09)

Run 48270810486, mode `delta`, commit `46a04b568`, same CURRENT revision (157 regions). Dispatched 09:26 UTC;
failed at 11:00 UTC after 92 min (5,515 s) in the `checks` phase. Every build phase passed.

| Phase | Seconds | Note |
|---|---:|---|
| restore_parent + partition_before + restore + partition | 747 | each partition now also writes `work_raw_fields.parquet` |
| affected + countries + california_page | 25 | |
| regions | 3,503 | `--jobs 4`, region export reads the side table |
| scope_overviews + global_flow | 44 | |
| aggregate_views | 592 | views, author records, network, overviews, budget check: all PASS |
| graphs + works_graph + graph_exports | 555 | |
| checks | 49 | **failed**: `build_region_pages.py --check` |
| total | 5,515 | peak RSS 3.22 GB |

Cause: the `countries` phase rebuilds `countries.json` with a new `generated_at`, and every `region.json` copies
that value. The 157 rebuilt regions matched; the 51 regions the delta did not touch kept their committed copy, so
the staleness check failed on the timestamp alone (reproduced locally by rebuilding `countries.json` and checking
Seychelles). By design an unaffected region keeps its published copy, so the freshness check now passes when only
`generated_at` differs and still fails on any other change. The parity and publish-plan phases did not run.

## Fifth hosted delta dry run: first green end to end (2026-12-09)

Run 48345286472, mode `delta`, commit `560a99bae`, same CURRENT revision (157 regions). Dispatched 16:08 UTC;
**succeeded** at 17:59 UTC: 6,490 s (1 h 48 m) for the harness, every phase passed, peak RSS 3.24 GB.

| Phase | Seconds | Note |
|---|---:|---|
| restore_parent + partition_before + restore + partition | 809 | |
| affected + countries + california_page | 25 | |
| regions | 3,583 | `--jobs 4`; 55% of the run; peak RSS 1.82 GB |
| scope_overviews + global_flow | 43 | |
| aggregate_views | 643 | includes Topics and the subtraction-based leave-one-out |
| graphs + works_graph + graph_exports | 607 | |
| checks | 671 | all PASS, including `build_region_pages.py --check` with the `generated_at` tolerance |
| parity + publish_plan | 108 | 53,487 planned PUTs (no shadow baseline yet; see the slice 3 contract) |
| total | 6,490 | output 5.0 GB, 266,207 files |

Skipped by design: `check_region_links.py` (needs an assembled Framework site). The compare step against the
committed PC release lists 2,830 changed tracked files and 32 new ones; the counts per scope are Norway 561,
Kenya 135, Belgium 132, Thailand 107, Iceland 48, Fiji 34, global 28 and 15 for most other rebuilt regions. The
15-file pattern fits timestamp-only rebuilds; the larger counts are the regions whose works changed in this
revision. Not classified file by file.

Next speed targets: the regions phase. After this run, `build_region_pages.py` reads authorships from the
partition side table (commit 62de510b0: all 209 regions `--check` in 21 s instead of one raw scan per region), and
a one-pass ambassador corpus load is in progress (the first version was slower than the per-region scan and
went back for a fix).

## Identical replay (2026-12-09)

Run 48369618378, mode `replay`, commit `958d1e67d` (includes the partition-authorships change for region pages),
same CURRENT revision. Every build and check phase passed in 4,397 s (73 min; peak RSS 3.23 GB, 266,207 output
files, the same count as the delta run). The regions phase took 2,106 s, down from 3,583 s in run 48345286472,
because `build_region_pages.py` now reads `authorships.parquet` instead of scanning raw pages.

The run failed only at the replay assertion in `publish_plan`: it planned 53,487 PUTs, not 0. The planned count is
identical to the delta run's, so two cloud builds of the same revision produce the same plan. The plan compares
with the live R2 manifests, which the owner's PC wrote, and the cloud build's bytes differ from them (timestamps
and rebuilt payloads). A zero-write replay against live keys is therefore not reachable. As the slice 3 contract
says (section 2), the zero-PUT replay gate applies against the shadow baseline: the first shadow publish uploads
a baseline, and the replay after it must plan 0 object, manifest and release-index PUTs (slice 3 verification
case 2). Slice 2's remaining hosted case is cold recovery; the representative weekly delta needs a real fetch.

## Cold recovery (2026-12-09)

Run 48405772864, mode `full`, commit `1743b68ef`: a fresh runner restored the private seed and rebuilt everything
with no prior output. Every build and check phase passed in 5,674 s (95 min; peak RSS 3.19 GB in
`aggregate_views`; 311,900 output files, 4.85 GB). Phase times: restore 17 s, partition 382 s, regions 3,360 s,
aggregate views 653 s, graphs 401 s, works graph 182 s, checks 611 s. `check_region_links.py` stays skipped (it
needs an assembled Framework site).

The run then failed in `publish_plan` after 0.6 s: in `full` mode the plan compares against live keys with
`--remote`, which needs the `R2_*` credentials ("Publish stopped: Set R2_ACCOUNT_ID, R2_ACCESS_KEY_ID,
R2_SECRET_ACCESS_KEY, R2_BUCKET."). Those Actions secrets are owner task H86. Cold recovery therefore passes for the
build path; its publish plan, like the zero-PUT replay, moves to the slice 3 shadow trial once H86 is done. Slice 2's
hosted cases are complete except the representative weekly delta, which needs a real fetch.
