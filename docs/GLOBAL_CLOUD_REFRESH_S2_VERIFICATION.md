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
