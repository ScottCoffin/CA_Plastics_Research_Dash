<!-- Codex Sol design, 2026-12-02, from the slice 1 measurements in GLOBAL_CLOUD_REFRESH_S1_VERIFICATION.md. Not yet built. -->

# GLOBAL-CLOUD-REFRESH · Slice 2 shadow delta

Keep the workflow dispatch-only. Write resumable state and raw pages to private R2. The public manifest check uses anonymous HTTPS GETs. Git commits, deployments, public writes, and retirement stay outside the dry run.

## 1. Fetch and checkpoint the delta

- Pin the seed prefix and active query hash. Initialise the completed publication cutoff from the seed’s finished date windows. Seal each run at yesterday UTC and cursor-page from the prior completed cutoff minus 30 days through the sealed date, using the existing query and type filters.
- The probe found 1,843 hits in 30 days, about **190 credits** at 100 works per page. Budget roughly **190–240** for a normal overlapping weekly window, **200–500** for rotating historical searches, and **20–40** for rotating 2,000–4,000 known IDs. Confirm suspects and merge targets with free singletons, and budget query-plus-ID membership rechecks separately. Compare `updated_date` and content hashes locally. [OpenAlex pricing](https://help.openalex.org/access/example-costs/)
- Enforce **2,000 credits per UTC week** across attempts, resumes, and keys. Before each batch, read authenticated `/rate-limit`, reserve the worst-case attempts, and cap the daily grant at `max(0, min(weekly_remaining, 9500 − used − 2000))`. Coordinate same-key callers through a shared reservation or mutually exclusive request windows. Defer on unavailable telemetry. Use ALT only after a 429 and a separate allowance check. [OpenAlex authentication and limits](https://help.openalex.org/api/authentication/)
- Append full responses as checksummed `.jsonl.gz` pages under `shadow/<query-hash>/batches/<digest>.tar.gz`. Keep the seed and `seed/LATEST` as the base. An immutable `revisions/<id>/index.json` names the seed, ordered batches, input digests, and state containing the sealed cutoff, cursors, sweep positions, ID hashes, aliases, and tombstones.
- Write and verify batches before conditionally updating `PENDING`. Advance `CURRENT` and its completed cutoff only after the recent window ends cleanly and candidate checks pass. Replay expired cursors by date chunk and deduplicate by canonical ID. Roll back `CURRENT` to the prior verified revision and restore into a clean directory. Keep credit reservations independent of snapshot rollback.
- Confirm removals through successful rechecks. A missing list entry, timeout, or partial page leaves the work active. Record confirmed merge aliases, deletions, query exits, and retractions privately. Give partition, region overview/export, ambassador, and graph readers a consistent active view. The ambassador builder currently scans historical copies, so an append alone can retain stale affiliations. Preserve original `first_seen` when applying corrections.

## 2. Select and rebuild affected regions

- Partition before and after the delta, or reuse a verified prior membership index. Join effectively changed IDs, including both sides of merges, to **old ∪ new** `work_regions` country rows. Map `region_code` through the registry and include regions that lose their final work. Track changes in shared author and institution records, ambassador affiliation signals, curation, caches, and builder inputs. Expand to dependent regions wherever those changes reach.
- Pass only selected slugs to `build_region_batch.py` in batches of at most 25. Every selected slug runs `build_scope_payloads.py` after its upstream exports. Run routes and profiles before search, and groups and ambassador eligibility after regional data. Run shared steps once. Use scoped page builds and checks, with no standalone all-region `region_pages` pass.
- On a corpus change, rebuild `countries.json`, global graphs, the works graph, and graph downloads. Use the pinned California network input for its download and keep the daily California pipeline outside the regional build.
- Start with **20–60 regions and 55–120 minutes** as a planning estimate. Slice 1 averaged **1.46 minutes per region** and spent **21.5 minutes** outside the regional phase. Measure actual cost by slug, including large regions, cold recovery, and the extra baseline partition when needed.
- Fall back to a full reference build for missing prior state, unbounded dependency changes, or a parity miss. A query hash change requires a separate rebaseline. Run the full reference as a separate dispatch with bounded region shards and one shared-output pass. Slice 1 used **323 of 330 minutes** in one job.

## 3. Explain parity

- Rebuild the unchanged seed against the pinned committed PC release. For delta runs, compare the candidate with Git for review, then compare selective and full builds from the **same** private revision and input digests. Cover R2-only files in the full-vs-selective comparison using the verified predecessor inventory for untouched regions.
- Allowlist `generated_at` on countries and region overviews, regional index/institutions and bundle manifest (`inst_tiers.json` when emitted), network, search, topics, ambassador institutions/cases, and global graph/download manifests. Also normalise regional topic `as_of`, which those builders copy from `region.json.generated_at`.
- Normalise graph export stamps where serialized, including GEXF `lastmodifieddate`. Validate original download hashes and sizes first, then recompute the derivative manifest fields from normalised bytes for comparison. Keep `first_seen`, `added_by_day`, publication dates, `bundleVersion`, and substantive binary changes visible.
- Canonicalise JSON with sorted keys and preserved array order. Save a unified diff capped at **1 MiB and 200 lines per file**, plus uncapped counts of added, removed, changed, stamp-only, and omitted files. Report binary paths, sizes, and hashes. Upload the report and diff even on failure, using public output paths only.

## 4. Plan public PUTs without secrets

- For each selected R2-tier slug, GET `https://data.plastiverse.live/regions/<slug>/manifest.json` with bounded retries and cache revalidation. Validate slug and schema, record the response digest and cache metadata, then pass the captured tree to `publish_region_r2.py --previous-manifests`. CORS is irrelevant for the runner. Require a valid baseline for each existing scope. A missing or invalid response makes the plan incomplete. Live endpoint access could not be verified from this workspace.
- Report exact byte-based PUTs and bytes by slug. Count new or changed objects plus one manifest when its map changes, including removal-only changes. Report removed references and timestamp churn alongside that total. Include Pages/global overlay work in the Slice 3 projection. Retirement stays out under its existing single-writer contract.

## 5. Parallel ownership and Slice 3 gates

| Worker | Owned files and checks |
|---|---|
| 1 · Fetch and private state | `scripts/global_delta_fetch.py`, `scripts/global_store_r2.py`, `config/global_store_inventory.yml`, `src/atlas/ingest/global_*.py`, and the raw-reading modules for region exports, overviews, ambassadors, and graphs. Check seed restore, partial-page recovery, credit caps, expired cursors, merges, retractions, reappearance, and rollback. |
| 2 · Selection and workflow | `scripts/global_dryrun.py`, `scripts/global_affected_regions.py`, `scripts/build_region_batch.py`, and `.github/workflows/global_refresh_dryrun.yml`. Check old/new membership, last-work removal, scope views for every selected slug, fallback, and hosted timings. |
| 3 · Parity and planning | `scripts/global_refresh_parity.py` and `scripts/publish_region_r2.py`. Check stamp-only versus real diffs, graph checksum handling, diff caps, and credential-free manifest fixtures for no-op, changed, removed, missing, and malformed cases. |

- Integrate through the private revision ID, affected-slug list, and structured parity and PUT reports. Run `make test`, payload-budget and privacy checks, and an assembled-site smoke check for a large region, a Pages pilot, and a zero- or low-work region.
- Advance to Slice 3 after **three hosted cases** cover an identical replay, a representative weekly delta, and cold recovery. Target **≤120 minutes** for the representative weekly run, **0 unexplained normalised differences** against the same-input full build, **0 planned region PUTs** on identical replay, and **≤5,000 projected Class A attempts** for a normal release including manifests, shared objects, and retry allowance. Require **0 actual public writes** in every Slice 2 run.
