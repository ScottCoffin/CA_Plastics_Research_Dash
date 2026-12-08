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
