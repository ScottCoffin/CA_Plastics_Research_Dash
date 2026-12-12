# REPO-GROWTH slice 2: paper store contract

Date: 2026-12-12. Scope: future commits only. History rewriting is out of scope.
The GitHub repository is 328 MB; warn at 900 MB and treat 1 GB as the recommended ceiling (`.agent/TODO.md:424`, `.agent/DECISIONS.md:1082-1088`). MB below means decimal million bytes.

## Measurement

Method: `git rev-list --objects --since=2026-10-13T00:00:00+00:00 HEAD`, unique blob IDs by first path, joined to `git cat-file --batch-check` object type, uncompressed size, disk size, and delta base. This checkout has no commits before the 60-day cutoff, so the table covers all reachable blob history, including one-time additions. Disk bytes are Git's local packed representation, not a forecast of GitHub's exact pack. Ratio is uncompressed bytes / disk bytes; delta count is delta-backed blobs / versions. A repeated path with identical content has one blob.

| Path | Packed MB | Raw MB | Versions | Deltas | Ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| `data/interim/works_raw.parquet` | 83.77 | 196.74 | 26 | 19 | 2.3 |
| `data/processed/author_metrics.parquet` | 17.24 | 17.48 | 26 | 1 | 1.0 |
| `data/processed/gazetteer_ca.sqlite` | 11.63 | 30.93 | 1 | 0 | 2.7 |
| `data/processed/normalized/works.parquet` | 10.84 | 38.31 | 32 | 26 | 3.5 |
| `data/processed/geo/ca_state_waters.parquet` | 6.59 | 8.47 | 1 | 0 | 1.3 |
| `data/processed/normalized/authorships.parquet` | 4.80 | 14.05 | 27 | 21 | 2.9 |
| `data/processed/normalized/authors.parquet` | 4.46 | 5.82 | 26 | 6 | 1.3 |
| `curation/gold_global_frame_v1.csv.gz` | 3.47 | 3.47 | 1 | 0 | 1.0 |
| `.impeccable/sketches/scene/blanket.png` | 3.45 | 3.56 | 1 | 0 | 1.0 |
| `.agent/TODO.md` | 2.38 | 67.70 | 459 | 441 | 28.4 |
| `.impeccable/sketches/scene/picnic_items.png` | 2.31 | 2.32 | 1 | 0 | 1.0 |
| `.impeccable/sketches/scene/web/picnic_items.png` | 2.20 | 2.20 | 1 | 0 | 1.0 |
| `site/data/california/index.json` | 2.01 | 38.81 | 14 | 11 | 19.3 |
| `site/data/california/work_text/abstracts.json` | 1.83 | 28.51 | 11 | 9 | 15.6 |
| `site/data/bundle/parquet/works.parquet` | 1.72 | 2.33 | 15 | 4 | 1.4 |
| `src/plastiverse_live_static.png` | 1.60 | 1.60 | 1 | 0 | 1.0 |
| `site/data/belgium/index.json` | 1.37 | 13.45 | 8 | 5 | 9.8 |
| `.impeccable/reference/tanaka-hero.png` | 1.36 | 1.36 | 1 | 0 | 1.0 |
| `site/data/california/bundle/parquet/works.parquet` | 1.35 | 1.60 | 10 | 2 | 1.2 |
| `site/data/global/graphs/exports/institutions.gexf.gz` | 1.33 | 1.33 | 1 | 0 | 1.0 |
| `site/data/index.json` | 1.30 | 53.44 | 25 | 23 | 41.2 |
| `site/data/thailand/index.json` | 1.28 | 9.10 | 6 | 4 | 7.1 |
| `site/data/global/graphs/exports/authors.gexf.gz` | 1.28 | 1.29 | 1 | 0 | 1.0 |
| `data/processed/normalized/institutions.parquet` | 1.20 | 1.42 | 19 | 2 | 1.2 |
| `.impeccable/reference/tanaka-board.png` | 1.20 | 1.20 | 1 | 0 | 1.0 |

The raw file accrued 83.77 MB across 26 versions from 2026-11-07 to 2026-12-12, or about 72 MB per 30 days. Author metrics accrued 17.24 MB since 2026-11-11, about 17 MB per 30 days; normalized works about 10 MB per 30 days. These three explain about 99 MB per month at observed pace. Other normalized tables add about 10 MB per month. ASSUMED: future daily update frequency and delta ratios remain similar. The roadmap's 3 to 5 MB per day implies 90 to 150 MB per 30 days (`.agent/TODO.md:424`). ASSUMED: the proposed weekly country release actually commits up to 21 MB packed each week, including 8.3 MB of `site/data/global/graphs`; that is up to 90 MB per 30 days and is distinct from daily ingest. From 328 MB, 900 MB is 572 MB away: about 3.8 to 6.4 months on daily ingest alone, or 2.4 to 3.2 months with the weekly maximum. The weekly figure is a ceiling, not an observed trend. The separate region-export untracking in slice 1 removes future rewrites, not old packed bytes (`.agent/TODO.md:424`).

## Readers and required Git contents

The daily job checks out Git, then reads raw to incrementally merge, normalizes, labels, exports and runs a required raw/normalized guard (`.github/workflows/ingest_works.yml:47-50,64-90,109-129,197-200`). It force-adds the raw, high-water mark, normalized tables, labels and author metrics in one commit (`.github/workflows/ingest_works.yml:271-319`). Raw is state between ingest runs, but local review, ORCID, grants, label and release commands also read it (`src/atlas/work_relevance_review.py:35`, `scripts/fetch_orcid_author_ids.py:50`, `scripts/build_work_grant_links.py:41`, `scripts/label_works.py:26-32`, `src/atlas/release.py:35-36`). Those commands need an explicit hydrate step after migration.

Author metrics are incremental state for the fetcher and a site-export input (`scripts/fetch_author_metrics.py:281-282`, `scripts/build_export_site.py:29,64`); a fresh daily job needs yesterday's metrics. Normalized tables and labels feed the export, analytics, checks and local research scripts (`scripts/build_export_site.py:14-29`, `scripts/build_analytics.py`, `scripts/build_gold_design.py:47-51`, `src/atlas/build/status.py:55-57`). Keep these in Git for now so a fork and CI can build and inspect the same published inputs without R2 secrets. Reassess author metrics after raw migration because its 1.0 compression ratio is poor.

CI runs tests, build and a site payload guard from checkout with `contents: read` (`.github/workflows/ci.yml:10-20,76-106`); Pages checks out and builds the committed `site/` tree without private credentials (`.github/workflows/build_deploy.yml:16-35,73-101`). The current release methods card counts raw and normalized rows when present and records a missing-input reason otherwise (`src/atlas/release.py:114-128,190-215`). The S10.3 snapshot explicitly excludes `data/interim`, including raw, while packaging published files (`scripts/build_release_snapshot.py:55,80-84,234-240`, `tests/test_s10_3.py:56-62`). A release or Zenodo record must name the source commit, raw pointer digest and a separately archived public, screened reproducibility package; a private pointer alone cannot let fork users reproduce raw-based analysis. ASSUMED: the current raw OpenAlex store is eligible for public archival after suppression review; do not publish it until checked.

## Options and costs

All options must keep the high-water mark tied to the exact input version and must fail closed if bytes or checksum differ.

| Option | Secret-free CI and fresh clone; commit/race safety | Missing object, erasure, $0 |
| --- | --- | --- |
| Private R2 content-addressed object plus committed `{sha256, bytes, key}` pointer | CI and Pages remain secret-free only while they use committed derived files. A fresh clone needs read credentials for raw-only commands. Upload and verify before commit; immutable key plus serialized writer, base-commit check and retry prevent stale pointer races. R2 and Git are not one transaction. | Fail with an exact missing-key error; recover from retained prior object or a public release snapshot, never silently use another version. Delete affected private objects on erasure and stop retention pruning that would remove the active object. Standard R2 is $0 only inside 10 GB-month, 1 million Class A and 10 million Class B monthly free limits; count all buckets and stop before a ceiling. [R2 pricing](https://developers.cloudflare.com/r2/pricing/). |
| Public GitHub release assets | Anyone can download without secrets. Use immutable digest names and verify before committing a pointer; serialize publishers and reject a changed base commit. Upload and Git commit still are separate steps. | Missing asset blocks hydrate; republish from a verified private object or previous snapshot. Public copies cannot satisfy a promise of complete erasure. GitHub documents up to 1000 assets per release, each under 2 GiB, with no total release size or bandwidth quota; no stated public-repository quota, but service policy can change. $0 under current terms. [GitHub releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases). |
| Actions cache or artifact | Cache can be evicted and is not a stable fresh-clone dependency; artifact download uses Actions access and run metadata. Neither is atomic with Git, and concurrent writers can replace the intended retrieval path. | Recovery requires another durable copy. Deletion helps erasure, but public old downloads remain uncontrolled. Default cache retention is 7 days with a 10 GB eviction limit; public artifacts default to 90 days and can be set to 1 to 90 days. Free within included limits, unsuitable as canonical store. [Actions settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository). |
| Sort rows, smaller row groups, partition by month | Git stays fully usable without secrets and commit atomicity is native; serialize merges and verify no lost rows. Sorting and row groups may improve deltas but the measured raw ratio of 2.3 and metrics ratio of 1.0 give no guarantee. Partitions reduce rewritten bytes only if old months stay immutable. | Missing files are normal Git failures; erasure requires updating all affected partitions while old Git history remains. $0 only if pack-growth tests prove the 900 MB budget holds. |
| Monthly full file plus daily delta files | Latest data remains in Git and readable offline if all deltas are present. One commit can atomically add a delta and mark; concurrent writers need merge/rebase checks on the base digest and sequence. | Reconstruct from monthly base and ordered deltas, fail on a gap. Erasure must rewrite the base and every affected delta; old Git history remains. $0 only if bounded compaction and pack-growth tests hold. |

## Recommendation and failure contract

Move only `works_raw.parquet` to private R2 first. Write an immutable content-addressed object, read it back and verify SHA-256 and byte count, then commit its small pointer and high-water mark together. Retain the previous object and pointer through a verified successor and rollback window. Use the existing private client and budget lock, whose immutable upload already verifies read-after-write (`scripts/global_store_r2.py:634-650`, `src/atlas/publish/r2.py:269-290`). Do not use the mutable `LATEST` pointer as a commit's source of truth (`scripts/global_store_r2.py:339,420-425`). Keep the current local raw path as a hydrated, ignored working file so existing readers need minimal change.

The ingest must never advance the high-water mark if the store write, read-back, checksum, budget check or pointer validation failed. Today it advances the mark after the local Parquet write (`src/atlas/ingest/openalex.py:941-964`); move the remote verification before that mark write and before declaring refresh success. A failed upload leaves the committed pointer and mark unchanged, raises a visible error, and the next run re-reads the same lookback window. Guard against a Git push race by fetching the branch, comparing the committed base pointer and mark, then rehydrating and rerunning on a changed base. Never push a stale mark after rebase. The existing workflow serializes its own data commits but does not make R2 and Git atomic (`.github/workflows/ingest_works.yml:31-33,317-319`). An uploaded orphan may be pruned after the rollback window; no missing object may be treated as an empty store.

Migration order: (1) record and verify current raw checksum, rows and high-water mark; check bucket headroom and suppression policy. (2) Add a restore command that verifies the pointer and restores the raw path, with a fixture or public release snapshot as an explicit optional source for fresh forks. (3) Add immutable upload and read-back verification, then bind the mark to that digest. (4) Run old and new paths side by side on fixtures and one bounded ingest without committing. (5) Upload the current store, verify the pointer, change the daily job to hydrate before fetch, remove only the raw file from the staged set, and commit the pointer with the mark. (6) Verify secret-free CI, Pages, fresh clone with documented public snapshot, and two successful daily runs; then stop tracking the raw file in future commits. If the private object is lost, pause ingest and restore the last verified pointer or snapshot; do not advance the mark. Roll back by restoring the prior committed pointer and mark together, rehydrating that exact object and rerunning the missed window. Do not re-add the growing full raw file to routine commits.

Keep in Git: high-water mark, raw pointer, normalized tables, labels, author metrics for now, curation, release metadata, and published Pages data. Monitor monthly packed growth and the 900 MB warning; the weekly graph exports need a separate budget gate before release. For suppression or erasure, stop publication, remove affected live outputs, delete affected private objects and rebuild a clean active snapshot; record that existing Git history and external public archives cannot be retroactively erased.

## Lead decision (2026-12-12)

This section overrides the recommendation above where they differ.

1. Only `data/interim/works_raw.parquet` moves. It becomes an ignored working file at the same path, so its readers do not change.
2. The ingest code (`src/atlas/ingest/openalex.py`, `scripts/run_daily_works.py`) does not change. The high-water mark takes effect only through the Git commit at the end of the job. The job saves and verifies the object before that commit, so a failed save commits neither the mark nor the pointer, and the next run re-reads the same window.
3. One script, `scripts/raw_store.py`, has the commands `restore`, `save`, `check` and `prune`. The committed pointer is `data/interim/works_raw.pointer.json` with `schema_version`, `key`, `sha256`, `bytes` and `rows`. It has no timestamp, so identical data gives an identical pointer.
4. Two commits that change the pointer conflict in `git pull --rebase`, and the job then fails without pushing. This is the intended race guard.
5. Objects live in the private bucket under `interim/works_raw/<sha256>.parquet`. `prune` keeps the active object and the 30 newest, about 250 MB.
6. There is no separate public snapshot. The last tracked copy stays readable in Git history, and a fork can start from it or rebuild the store from OpenAlex.
7. Any local command that changes the raw store must be followed by `raw_store.py save` and a commit of the pointer.
