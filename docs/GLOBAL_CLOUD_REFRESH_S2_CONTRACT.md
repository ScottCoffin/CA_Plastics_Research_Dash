# GLOBAL-CLOUD-REFRESH slice 2: worker 1 ↔ worker 2 interface contract

Lead-written on 2026-12-08 from [GLOBAL_CLOUD_REFRESH_S2_PLAN.md](GLOBAL_CLOUD_REFRESH_S2_PLAN.md) sections 1–2 and the
existing code (`scripts/global_store_r2.py`, `src/atlas/ingest/global_partition.py`, `scripts/global_dryrun.py`).
Worker 1 produces everything in sections 1–3. Worker 2 consumes sections 3–4 and owns section 5. Both build
against the examples here and do not depend on each other's code. The lead integrates the two.

## 1. Private R2 layout (bucket `GLOBAL_R2_BUCKET`, all keys under `shadow/<query_hash>/`)

`<query_hash>` is `atlas.ingest.global_raw.query_hash(config)` for the active query. The seed stays where it is
(`seed/2026-12-02`, pointer `seed/LATEST`).

| Key | Content |
|---|---|
| `batches/<batch_id>.tar.gz` | Raw delta pages for one fetch batch (section 2 format), immutable once written |
| `revisions/<revision_id>/index.json` | Revision index (schema `global-revision.v1`), immutable |
| `revisions/<revision_id>/changes.json` | Change set (schema `global-changes.v1`), immutable |
| `PENDING` | Text: the `revision_id` being assembled (written after its batches verify) |
| `CURRENT` | Text: the last verified `revision_id`; advanced only after a clean recent window and candidate checks |
| `shadow/ACTIVE_QUERY` (outside the query prefix) | Text: the `query_hash` of the last verified revision. If it differs from the active query's hash, the run is `query_hash_changed`. If it is absent, or matches but `CURRENT` is missing, the run is `missing_prior_state` |

`revision_id` = `r` + UTC `YYYYMMDDTHHMMZ` + `-` + the first 8 hex digits of the sha256 of the index body with
`revision_id` left empty. Example: `r20261214T0300Z-1a2b3c4d`. IDs sort chronologically. `batch_id` uses the same
form with a `b` prefix, hashing the batch's page bytes. Batches never contain a revision ID: a batch is written and
verified first, and the revision index then names its batches. This avoids a circular hash.

## 2. Raw page format and override rule

Delta pages use the existing format unchanged: gzip JSONL with one `page_header` line, then one unmodified
OpenAlex work per line (`global_raw._write_page`). `partition_global.py` already lets the **later page in file-name
order** win for a work. Delta pages are therefore named `zdelta_<batch_id>_<NNNNN>.jsonl.gz`. Batch IDs sort
chronologically, so newer batches win. After restore they sit in `data/raw/openalex_global/pages/` next to the
seed's `<year>_<NNNNN>.jsonl.gz` pages and sort after them. The page header adds `"batch_id"` only.

Removals cannot be expressed as pages. Restore writes `data/interim/global_refresh/tombstones.json`
(`{"schema": "global-tombstones.v1", "revision_id": ..., "removed": {"W123": {"reason": ..., "alias_of": ...}}}`),
which holds the cumulative removals up to the revision. Worker 1 makes the partition, and every raw reader that
scans pages directly (the ambassador builder and the region export's raw abstract/OA lookup), drop tombstoned
IDs and resolve `alias_of` merges to the canonical ID. Recorded `first_seen` values are preserved.

## 3. Files restore leaves on disk (worker 2's inputs)

`py -3.14 scripts/global_store_r2.py restore --dest . --revision CURRENT` (new flag; `--prefix latest` stays the
seed-only path) restores the seed, applies the revision's batches in order and writes these files:

- `data/interim/global_refresh/revision.json`: a copy of the revision index
- `data/interim/global_refresh/changes.json`: a copy of the change set
- `data/interim/global_refresh/tombstones.json`: as in section 2

`revision.json` (`global-revision.v1`):

```json
{"schema": "global-revision.v1", "revision_id": "r20261214T0300Z-1a2b3c4d",
 "parent_revision": null, "seed_prefix": "seed/2026-12-02", "query_hash": "<hex>",
 "sealed_through": "2026-12-13", "completed_cutoff": "2026-12-13",
 "batches": [{"key": "shadow/<qh>/batches/b20261214T0300Z-....tar.gz", "sha256": "<hex>", "bytes": 1, "pages": 1, "works": 100}],
 "credits": {"spent": 212, "reserved": 240}, "state": {"cursors": {}, "sweep": {}}}
```

`changes.json` (`global-changes.v1`) is the **only** input worker 2 needs from worker 1:

```json
{"schema": "global-changes.v1", "revision_id": "r20261214T0300Z-1a2b3c4d",
 "parent_revision": null, "full_rebuild_required": false, "reason": null,
 "added": ["W5100000001"], "updated": ["W2000000002"],
 "removed": [{"id": "W3000000003", "reason": "merged", "alias_of": "W2000000002"},
             {"id": "W3000000004", "reason": "deleted", "alias_of": null}],
 "counts": {"added": 1, "updated": 1, "removed": 2}}
```

All IDs are canonical short OpenAlex IDs (`W…`) in sorted order. `reason` takes one of these values: `merged`,
`deleted`, `query_exit` or `retracted`. `updated` lists only works whose content hash changed (`updated_date`
alone does not count). `full_rebuild_required: true` (with a `reason` such as `missing_prior_state` or
`query_hash_changed`) tells worker 2 to fall back to a full build.

## 4. Membership before and after (worker 2)

A fresh runner has no partition output, so the "before" membership is rebuilt from the parent state.
`global_store_r2.py restore --revision PARENT` (worker 1) restores the seed plus the batches of `CURRENT`'s
`parent_revision`. When the parent is null, it restores the seed only. A later `restore --revision CURRENT` into the
same folder adds only the missing batches, so it is idempotent. The delta and replay phase order is:

`restore_parent` → `partition` → `save_before` (copy `data/processed/global/work_regions.parquet` to
`data/interim/global_refresh/work_regions_before.parquet`) → `restore` (CURRENT) → `partition` → `affected` →
`countries` → `regions` (selected slugs) → `scope_overviews` → graphs → checks → parity → publish plan.

`countries` runs before `regions` because `build_region_pages.py` reads `countries.json`. When a verified prior
membership file is already present (a warm runner), `restore_parent` and the first partition may be skipped. Changed
IDs are `added ∪ updated ∪ removed.id ∪ removed.alias_of` (when not null).

## 5. Worker 2 outputs

`scripts/global_affected_regions.py --changes FILE --before FILE --after FILE --out affected.json` writes:

```json
{"schema": "global-affected.v1", "revision_id": "...", "full_rebuild": false, "fallback_reason": null,
 "slugs": ["kenya", "norway"], "reasons": {"kenya": ["work_added"], "norway": ["work_removed_last"]},
 "shared_steps": ["countries", "scope_overviews", "graphs"], "counts": {"changed_works": 4, "slugs": 2}}
```

Map `region_code` to slugs through the registry and exclude California. The output includes regions that lose
their final work. `global_dryrun.py --mode delta` runs the section 4 order, with `build_region_batch.py` for the selected slugs only,
in groups of at most 25, then shared steps → checks → parity (`scripts/global_refresh_parity.py`, already on main) → publish plan
(`publish_region_r2.py --capture-previous-manifests`, already on main). `--mode full` keeps today's behaviour.
`--mode replay` runs delta against `CURRENT` with no new fetch and must plan 0 region PUTs.

## 6. Credits (worker 1)

Use at most **2,000 credits per UTC week** across attempts, resumes and keys. Before each batch, read the free
`/rate-limit`, reserve the worst case, and cap the daily grant at `max(0, min(weekly_remaining, 9500 − used − 2000))`.
Use `OPENALEX_API_KEY_ALT` only after a 429 and a separate allowance check. Defer when telemetry is unavailable.
Keep the ledger at `shadow/<qh>/credits/<ISO week>.json` in private R2, outside revision rollback. Each
reservation row holds `run_id`, `reserved`, `spent`, `status` (`open` or `closed`) and `started_at`. A run closes its
row with the spent credits from its cost log. At startup, a run reconciles open rows from earlier runs: if that
run's cost log or receipt is available, set `spent` from it; otherwise keep the full reservation as spent. Then
close the row. A reservation that cannot be reconciled never returns credits to the weekly budget.
