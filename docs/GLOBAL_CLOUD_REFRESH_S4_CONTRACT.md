# GLOBAL-CLOUD-REFRESH slice 4: cutover and watchdog contract

Status: design only. No production cutover is authorized by this document.
The goal is fresh country pages without the owner's PC or a paid service.
Keep California's daily path. Keep every registry country, including zero-work countries.
Use the accepted weekly delta build, with a full build for recovery.
Require two healthy cloud deployments before retiring PC refreshes (ADR-GLOBAL-CLOUD-REFRESH).

## Measured facts and code constraints

- The 2026-12-12 full shadow build took 79 minutes. Its plan was 134,525 object PUTs and 204 manifest PUTs. With 32 workers upload took about two hours, then a full object reread took much longer. The job has 330 minutes.
- The live publisher wrote 80,470 PUTs in 85 minutes with one worker from a laptop. This is a different candidate and is not a cloud timing guarantee.
- R2 holds about 5.2 of 10 GB. Reserve to 800,000 monthly PUTs and 8 million reads. OpenAlex has 10,000 daily credits; ingest uses about 2,000.
- The 2026-11-25 country corpus has 136,074 works; Explore shows 143,223. The new registry has 213 countries.
- Readers choose Pages or `https://data.plastiverse.live/regions/<slug>/` from the registry. They do not resolve shadow `HEAD` ([atlas.js:21,61-85](../framework/src/components/atlas.js)). The live publisher uses those fixed R2 keys ([publish_region_r2.py:521](../scripts/publish_region_r2.py)).
- The shadow publisher rereads every object before writing manifests ([shadow.py:568-600](../src/atlas/publish/shadow.py)). The live publisher writes dependent objects before pointers and manifests ([r2.py:754-788](../src/atlas/publish/r2.py)).
- The current shadow workflow is dispatch-only, uses one 330-minute job, and serializes `global-refresh` and `global-publish` ([global_refresh_shadow.yml:3-43](../.github/workflows/global_refresh_shadow.yml)). The Pages handoff is a dispatch-only PR, with no auto-merge ([global_refresh_pages_pr.yml:3-27,123-132](../.github/workflows/global_refresh_pages_pr.yml)).

## Input preservation gate

The private inventory lists region author metrics, global author metrics, and GX-6 enrichment as **optional** ([global_store_inventory.yml:21-35](../config/global_store_inventory.yml)). The seed pack omits absent optional paths, and restore verifies only members present or paths marked required ([global_store_r2.py:136-150,357-377](../scripts/global_store_r2.py)). The cloud workflow restores `CURRENT`; it never fetches these metrics itself ([global_dryrun.py:263-291,381-393](../scripts/global_dryrun.py)). **ASSUMED:** the private seed's current member list has not been inspected here. A checked-in inventory entry does not prove the cloud has the file.

| Input | Evidence and consequence if absent | Slice 4 requirement |
| --- | --- | --- |
| Region author metrics | Ignored `data/interim/region_author_metrics.json` ([.gitignore:31](../.gitignore)); the reader returns `{}` when absent ([region_export.py:1195-1200](../src/atlas/build/region_export.py)). Career year, early-career flag, h-index, m-quotient and yearly citation series become null or empty in rebuilt pages ([region_export.py:1060-1075,1155-1180](../src/atlas/build/region_export.py)). | Upload a fresh private snapshot, make it required for production, and compare metric coverage per region against live. Do not publish a regression. |
| Global author metrics | Ignored `data/interim/global_author_metrics.json`; global records read it and otherwise emit null h-index and citation count plus empty yearly counts ([build_global_author_records.py:131-153,189](../scripts/build_global_author_records.py)). | Restore and require a versioned snapshot before rebuilding global author records. Check coverage. |
| GX-6 enrichment | Ignored `data/interim/global_enrichment/authors.json`; GX-3 shard builder uses it only when present ([build_global_author_shards.py:47-51,79-88](../scripts/build_global_author_shards.py)). | Preserve the cache before any future GX-3 rebuild. The current global dry run does not invoke this shard builder ([global_dryrun.py:213-223](../scripts/global_dryrun.py)); do not claim current live GX-3 is refreshed. |
| Ambassador domains and graph embeddings | The private inventory marks `data/interim/ambassador_domains` and `data/interim/embeddings/global_works_bge_small.npz` required ([global_store_inventory.yml:36-45](../config/global_store_inventory.yml)); both are under ignored `data/interim/` ([.gitignore:31](../.gitignore)). | Keep the current required restore check and verify their hashes before build. |
| Suppressions | `curation/suppressions.csv` is tracked; the GX-3 builder names it explicitly ([build_global_author_shards.py:58,86](../scripts/build_global_author_shards.py)). | Keep checkout as source; fail if absent or malformed. It is not a laptop-only cache. |
| Photos | `curation/expert_photo_review.csv`, `data/processed/expert_photos.parquet`, and `site/data/global/author_photos.json` are tracked; the optional fetch cache is ignored ([build_author_photos.py:9,31-32](../scripts/build_author_photos.py)). | Preserve committed photos. Do not regenerate from an absent fetch cache or silently erase approved photos. |

Before any live step, inspect the **actual** private revision index and runner filesystem. Require SHA-256, byte count, snapshot age, schema, author counts and non-null field coverage for both metric caches. Refresh the private snapshots from the current laptop caches once, then keep them current through a bounded cloud fetch or a separate source workflow. Fail closed until that recurring source works without the laptop. Never print private payloads in logs.

## Decisions for implementation

| Topic | Recommendation and reason |
| --- | --- |
| Cutover | **A: publish changed rebuilt regions to existing live keys from Actions.** No reader change, second full copy, or release-pointer migration. A reuses the measured live path and existing Pages split. Its risk is a partial, mixed release; control it with per-scope backups, write ordering and watchdog checks. B would need every reader to resolve one release, plus a second full public copy. Current 5.2 GB usage leaves under 4.8 GB before the 10 GB limit, so B has no proven capacity. **ASSUMED:** a complete shadow copy would exceed that headroom; measure bytes before choosing B later. |
| Write order | Build and validate the whole candidate. Save the prior manifest and every object that will be overwritten under a bounded rollback prefix. Verify backups. Per R2 scope, upload new leaf objects, then dependent files, then short-TTL pointers and `manifest.json` last. Verify every new object against local checksums before that manifest. For Pages, merge and verify deployment before R2 promotion; a Pages failure leaves R2 old. Publish R2 scopes one at a time with a durable completed-scope journal. A dead run leaves prior manifests for unpromoted scopes and a recoverable list of promoted scopes. A reader may see old or new across scopes. Reject any scope whose old manifest would point to overwritten incompatible bytes during a cache TTL; retain versioned objects or block that scope. |
| Pages and shared files | Recommend a tightly scoped bot **direct-main** commit for the 12 Pages-tier countries and generated `site/data/global/` files. The owner needs weekly delivery without a human. Rebase and retry against daily bot commits; stage only the candidate allowlist, never California files. Use the existing ingest pattern: after a `GITHUB_TOKEN` push, explicitly dispatch `build_deploy.yml` and wait for the deployment tied to the exact commit ([ingest_works.yml:271-321](../.github/workflows/ingest_works.yml)). Keep the existing PR path for dry runs and exceptional review. A GitHub App token is an alternative, but adds setup. Explore, registry, search and routes must be in the same candidate as Pages data; compare generated `region_registry.js` and Worker registry files against the main checkout, and include only required changes. |
| Schedule | Recommend Wednesday 15:30 UTC. Ingest starts daily 10:17 UTC and has a 30-minute timeout; Pages builds at 10:15, watchdog at 11:47, and Monday feed recovery is at 13:47 ([ingest_works.yml:4-5,39](../.github/workflows/ingest_works.yml), [build_deploy.yml:7-8](../.github/workflows/build_deploy.yml), [watchdog.yml:4-6](../.github/workflows/watchdog.yml)). Check those jobs completed, rather than trusting cron timing. Reserve at most 2,000 OpenAlex credits for the weekly run and at least 2,000 for daily ingest; never start fetch when remaining daily grant cannot cover both. |
| Jobs and time | Separate fetch/build/verify from publish. Persist the candidate as an artifact with checksums and a fixed revision ID. Give build 180 minutes, live upload 180 minutes, Pages handoff 30 minutes, and watchdog 10 minutes. These are proposed ceilings; trial timings must prove them. The full shadow upload plus reread is too close to 330 minutes. Stream bounded per-scope verification and checkpoint it. Do not rerun the 134,525-object full reread after every scope or on an unchanged replay. Keep each publish job below its cap and make retry resume by checksum. |
| Shrink and schema guards | Block before live writes on any schema error, missing registry slug, missing zero-work page, missing Pages/search/route file, or broken manifest reference. Compare candidate against the last verified live release. Block unexplained corpus loss over 1% or 500 works, whichever is smaller; per-region loss over 5% or 20 works; author loss over 5% or 20 authors. A true removal needs a reviewed exception with source evidence. Block any drop in non-null career year, h-index or yearly citation coverage for an affected region. Block a previously populated required field becoming empty. Track new regions separately so zero is valid. |
| Quotas | Use a **shared monthly attempted-PUT ledger** in private R2, keyed by UTC month, with a single writer lease or conditional version. Both laptop and Actions publishers reserve planned attempts before writing and report actual attempts, including retries, manifests, ledger writes, backups and deletes. Reconcile against provider account usage before each run; unknown usage blocks publication. Stop if projected account-wide PUTs exceed 800,000, reads exceed 8 million, or projected storage exceeds 9.5 GB-month. The local `r2_writes.json` counter is insufficient across machines ([publish_region_r2.py:448](../scripts/publish_region_r2.py), [publish_r2.py:30](../scripts/publish_r2.py)). Include GX-3 and California writers in the ledger. |
| Watchdog | Extend the Actions watchdog, not a new Worker cron. Check Wednesday run freshness, success, revision, source watermark, two cache digests, Pages deployed commit, 213 registry entries, every candidate R2 manifest and sample object, quota ledger, and live page smoke probes. Alert by one issue with exact failed gate and last good release. Retry only an idempotent failed step with available quota and unchanged candidate. Never start a full rebuild or promote a pointer from the watchdog. Confirm recovery and close the issue only after probes pass. |
| Rollback | Stop future promotion, preserve logs and candidate, restore the previous Pages commit with a new revert commit and wait for deployment. For each promoted R2 scope, restore backed-up changed objects in dependency order, verify, then restore its old manifest last. Confirm the previous release's probes and metric coverage. Retain backups at least 30 days, including cached old references. Exercise the procedure first against disposable keys, then two small live scopes. A plain manifest rollback is unsafe where fixed object keys were overwritten. |

## Release gates and trial order

1. Offline: verify actual private snapshot members and coverage; compare full cloud output to a current laptop build. Test the registry's 213 countries, including zero-work entries. Test malformed inputs, quota stops, shrink limits, journal resume, stale-main retry, Pages deploy failure, and rollback with disposable keys. Use a fake R2 client and a disposable Pages artifact. No live page changes.
2. Shadow: run a changed candidate and identical replay. Record object counts, elapsed time, bytes, ledger totals and no-op PUT count. Finish the slice 3 matrix; its hosted cases were still marked not run in [S3 verification](GLOBAL_CLOUD_REFRESH_S3_VERIFICATION.md). A full baseline may need an upload job separate from build and bounded verification jobs. Its 134,729 baseline PUTs need an explicit monthly reservation.
3. First live step: choose two small R2-tier regions with different features and no California overlap. Back up, publish, compare page JSON, authors, yearly series, Evidence and search in browser, and restore one region as a rollback drill. Record before and after hashes. **ASSUMED:** the chosen regions and their sizes must be confirmed from the current plan.
4. Then publish one normal changed-region release and its Pages candidate. Wait for exact Pages deployment before R2 promotion. Probe all changed scopes and the shared global files. Require a second healthy weekly cloud deployment before disabling recurring PC publication. Run an identical replay expecting zero object and manifest PUTs. Record failures as a blocked release, never as success.

## Codex worker slices for later implementation

| Worker | Owned files | Acceptance checks |
| --- | --- | --- |
| 1: inputs and guards | `config/global_store_inventory.yml`, `scripts/global_store_r2.py`, `scripts/global_dryrun.py`, input/guard tests | Required cache snapshot restored by hash; 213 slugs; metric and shrink regressions stop before writes; full and delta fixtures pass. |
| 2: live publisher | `scripts/publish_region_r2.py`, `src/atlas/publish/{r2,region_r2}.py`, ledger/rollback tests | Shared lease and monthly reservations; object order and verified backups; interruption/resume; two-scope rollback; no-op replay. |
| 3: Actions handoff and watchdog | `.github/workflows/global_refresh_{shadow,pages_pr}.yml`, `.github/workflows/watchdog.yml`, `.github/workflows/build_deploy.yml`, `scripts/global_pages_handoff.py`, workflow tests | Timed jobs; exact-commit Pages deploy; stale-main retry; failed deploy blocks R2; watchdog alerts and idempotent recovery. Lead assigns any conflicting file explicitly. |

## Owner decisions (one-line answers)

1. Approve direct live-key publication with backups? Recommended: yes, after the two-region drill and all input gates pass.
2. Allow bot direct-main generated-data commits and explicit Pages dispatch each week? Recommended: yes, with allowlist and stale-main retry. Otherwise human PR merge remains necessary.
3. Approve a one-time upload of current laptop metric caches to the private bucket, followed by cloud upkeep? Recommended: yes; block live promotion until verified.
4. Approve Wednesday 15:30 UTC and the 2,000-credit weekly cap? Recommended: yes, subject to daily grant preflight.
5. Permit automatic rollback of a failed two-region trial, then require a human for larger rollbacks? Recommended: yes.

## Open risks

- **ASSUMED:** current private revision contents, metric cache freshness and exact GX-6 coverage are unknown until the revision index and runner are inspected.
- **ASSUMED:** backup bytes, account-wide R2 usage and Class B reads leave enough room; block until measured. A full live rewrite may exceed the monthly reserve after backups and other writers.
- Fixed-key readers can see a short mixed state while scopes promote. Prove old-reference safety for every dependent file and check cache TTLs before any live write.
- Direct-main commits may race the daily bot. Exact-commit deployment checks and rebasing are required. A failed Pages deploy must leave R2 unpromoted.
- New registry slugs need generated routes, hosting tiers, search and Pages data. Treat missing files as a release failure, even for zero works.

## Lead amendments (2026-12-12; these override the text above where they differ)

1. **The private store was inspected, and its author caches are stale.** `seed/LATEST` points to `seed/2026-12-02`:

   | File | In the cloud seed | On the laptop, 2026-12-12 |
   | --- | --- | --- |
   | `region_author_metrics.json` | 293,470 bytes | 54,707,309 bytes, 75,576 authors |
   | `global_author_metrics.json` | 3,379,114 bytes | 29,827,537 bytes, 52,162 authors |
   | `global_enrichment/authors.json` | 17,393,228 bytes | 28,971,944 bytes |

   A live publish from today's cloud build would remove most career years, h-index values and yearly citation series
   from country pages. The input gate is therefore the first slice, and it blocks everything after it. The private bucket
   holds 0.54 GB, so a new seed fits.
2. **The slice 3 shadow release was built from the stale caches.** It proves the publishing path. It must never be
   promoted to live readers.
3. **Backups must fit the write budget.** Copying every overwritten object doubles the PUTs of a run. The region rebuild
   of 2026-12-12 changed 80,470 objects; with copies, four such weeks would use about 644,000 of the 800,000 monthly PUTs.
   Cap a scheduled run at 60,000 PUTs including backups. A larger plan stops and asks for a manual release. Files
   that differ only in `generated_at` must not count as changed, so worker 2 also makes the publisher ignore them.
4. **The shadow reread is not part of the live path.** Objects are verified once, when they are written.
5. **The regression guard exists.** `scripts/check_region_regression.py --before <dir or https base> --after <dir>` covers
   works, authors, corpus and metric coverage. On the 2026-12-12 shadow copy of France it reports the loss described in
   amendment 1. Worker 1 wires it into the release job; exit 1 and exit 2 both block.
6. **The stale-base check will fire often.** The daily ingest commits files under `site/data/global/`, and a refresh takes
   three hours. Worker 3 must rebuild or leave out the global files that the ingest owns, instead of refusing the release.
7. **Repeated builds are nearly identical.** The second full build changed 1,119 of 134,625 objects, so a weekly release
   writes roughly what the new data changes. The 60,000 PUT cap in amendment 3 leaves ample room.
8. **The owner approved this contract on 2026-12-12** (ADR-GCR-CUTOVER-2026-12-12). Direct commits to `main` are allowed only inside
   GitHub's limits. The release job commits nothing and opens an issue if any file exceeds 50 MB, if the commit adds more than
   25 MB packed, or if the repository would pass 900 MB (`gh api repos/<repo> --jq .size`, in KB).

## Lead addendum: data sources of a live release (2026-12-12; overrides the text above where it differs)

Reading the code and the private store before the first live release found three gaps.

| Gap | Evidence | Consequence |
| --- | --- | --- |
| A revision is tied to its first seed | CURRENT (`r20261208T0855Z-852362dc`) has `seed_prefix: seed/2026-12-02`; every child revision inherits it, and `_restore_revision` restores that seed | A delta build keeps using the stale author caches, whatever `seed/LATEST` says |
| Mode `full` restores only the seed | `global_dryrun.py` runs `restore --prefix latest` | A full build shows the 2026-11-25 corpus and ignores every weekly delta |
| Affected regions are computed against the parent revision | `restore_parent` uses `PARENT` | After a failed release, the next run omits the changes of the failed one |

### Decisions

1. **Author caches have their own snapshot line.** Key layout: `caches/archives/<sha256>.tar.gz` (stored once, reused while unchanged),
   `caches/<UTC stamp>-<id>/index.json` and the pointer `caches/LATEST`.
   It holds the inventory entries of kind `metrics` and the `author-enrichment` cache. A restore with a revision takes raw pages, state
   and models from the revision's seed, and these caches from `caches/LATEST`, or from `seed/LATEST` while no cache snapshot exists.
   The floors are checked after the overlay. Only the changed archive is uploaded after an author batch: about 7 MB of metrics instead of the
   561 MB seed. The newest 10 snapshots and the released one are kept; a prune step removes older ones.
2. **`full` uses `--revision CURRENT`** when a revision exists, and the seed otherwise.
3. **The private pointer `shadow/<query hash>/RELEASED`** holds a JSON record: revision ID, cache snapshot prefix, commit, run ID and time of the last
   complete live release. A delta build compares with RELEASED. While the pointer is missing, the comparison base is the seed, which is
   the corpus that the live pages show today. Changes are the union over the lineage from RELEASED (exclusive) to CURRENT (inclusive).
4. **Author changes also select regions.** A region is affected when one of its authors gained a cache row or a career start year since the released
   snapshot. Changes of citation counts alone do not select a region; they arrive with its next rebuild.
5. **Author upkeep runs in the cloud** in a separate daily workflow. It restores the membership and the caches, fetches missing basic rows first and then missing
   career years, stops at its credit cap, and uploads a new cache snapshot. It also finishes the REGION-CAREER batches
   without the laptop. Author IDs come from the private partition, since the author files of R2-tier regions are not in Git.
6. **A laptop rebuild must start with `global_store_r2.py restore --revision CURRENT`** after the first live release. Without it, a laptop
   publication would put the older corpus back.
7. **One job builds and releases.** Build takes about 110 minutes and a 60,000 PUT release about 55 minutes with 32 workers, which fits the
   330 minute job. Splitting them would move 2 GB of candidate files through an artifact for no gain. Publication credentials are
   given only to the publication steps.
8. **The first full release needs a manual write cap.** Run 49026551819 stopped at the plan, before any write: 97,128 PUTs, about half of them
   backup copies, because the live pages are 17 days behind. The 60,000 cap stays the default for scheduled runs (amendment 3); the first release is
   started by hand with `max_puts=110000`. The shared ledger held about 527,000 PUTs for December, so it stays under the 800,000 limit.
   Backups and their verification now use 32 workers, as publication does, so that the larger run fits the 270 minute publication budget.
9. **Storage projection corrected.** Run 49037348174 stopped at the plan, again before any write: "projected storage exceeds 9.5 GB". The sum added
   the new files and the backup copies to the current use, but a release overwrites fixed keys, so the replaced bytes were counted twice.
   Measured: 6.61 GB in both buckets, 1.52 GB of changed files, so about 8.1 GB after the release. The projection is now current use, plus backups,
   plus the net growth of each region. The 9.5 GB limit is unchanged. Backups stay 30 days, so the second or third weekly
   release may reach the limit; the shadow trial copy in the public bucket (about 2 GB) is the first candidate to remove, with the owner's consent.
10. **Owner decisions of 2026-12-13 (H95).** The scheduled cap is 110,000 PUTs (replaces 60,000 in amendment 8); the monthly 800,000 limit is
    unchanged. Backups stay 14 days instead of 30, and the newest two always stay whatever their age. Expiry runs before the plan, not after
    the promotion, so that the storage projection counts the freed space; at a weekly rhythm this leaves two or three backups of about 1.4 GB
    instead of four or five. The shadow trial copy `trial-48915285006-legacy-7b2cecd54679` (136,058 objects, 2.2 GB) was deleted.
