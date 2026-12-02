# Weekly cloud refresh for global data

Proposal for owner approval, 2026-12-01. All 208 regions keep their features, including countries with zero or very few works.
California keeps its daily update. A weekly GitHub Actions run updates the other 207 regions and the global products.
The design targets $0 using the existing public repository, standard runners, GitHub Pages and R2 Standard.

## 1. What runs today

1. `fetch_global_raw.py` uses the active OpenAlex query in `config/queries.yml` (`plastic-v3.1` at this checkpoint).
   `--estimate` spends one count request. A normal run pages by publication year and writes compressed raw pages,
   the query identity and resumable cursors under `data/raw/openalex_global/`. `--dry-run` makes no requests.
   A budget pause can exit zero with unfinished work. The saved cursor state, rather than the exit code, shows coverage.
2. `partition_global.py` reads the raw pages and writes `works`, `work_regions`, `authorships` and `institutions`
   Parquet under `data/processed/global/`. Latest fetched records win. Region assignment uses the existing
   affiliation rules, and a work can belong to multiple regions. The rows are unscreened query hits.
3. `build_tier_b.py` reads the works and memberships plus place names from `explore.json`. It writes
   `site/data/global/countries.json`, including registry-region aggregates. `build_region_pages.py` consumes it
   and creates `region.json`, including a zero-work page for a registered country without hits.
4. `build_region_batch.py --region <slug>` (repeatable) runs the regional export, overview, topics, network,
   ambassador data, and paged scope views. The export needs the partition and raw abstracts, topics and access
   fields. It writes the index, detail, serving bundle, institution and author files, and redacted drawer text.
   Region career metrics and ambassador domain caches are additional inputs. The batch then builds routes and
   profiles, runs each search index after routes, and builds groups and ambassador eligibility with their existing
   roster, curation, and deployed-region inputs. Its JSON size report covers the selected regions.
5. In parallel with region work, `build_global_graphs.py` reads raw works and writes institution and author graphs,
   phone versions, layouts and their manifest. The documented full build took about 11 minutes locally.
   `build_global_works_graph.py` reads raw titles and abstracts and uses the BGE-small embedding cache to write
   the work graph, phone version, layout and manifest. The warm local run took 225 seconds; the cold run was untimed.
   `build_graph_exports.py` turns desktop graphs and the California network into GEXF and GraphML downloads.
6. `publish_region_r2.py` validates R2-tier exports, reads prior manifests for a remote plan, uploads changes,
   then writes each manifest. Existing keys are overwritten in place. `publish_r2.py` serves the separate GX-3
   author-shard pipeline, which builds author records from the partition and uses the global enrichment cache.
   Both publishers share a local attempted-PUT counter in `data/interim/r2_writes.json`.
7. `build_deploy.yml` builds the Pages site from Git. The daily bot commits California and selected global files,
   including counts, explore, evidence cells, denominators and `regions.json`. The raw-derived countries, country
   exports and graphs run separately on the owner's machine. No full-region batch or publish time was recorded in the sources reviewed.

Sources for the current chain and timings are [Data layout](DATA_LAYOUT.md), [Region hosting tiers](GP_SCALE_3_TIERS.md),
[Network build](NETWORK_BUILD.md), and the [daily ingest](../.github/workflows/ingest_works.yml) and [Pages](../.github/workflows/build_deploy.yml) workflows.

## 2. Measurements and option estimates

**Measured on the owner's PC, 2026-12-01.** The raw store was 437 MB in 1,415 files, the global partition
365 MB and global enrichment 300 MB. The write counter recorded 77,455 attempted PUTs in November and
95,513 on December 1 alone for a full 208-region publish. These were separate observations. The counter
covers its publishers, while provider usage can include other R2 activity and operations.

**Measured from Git at `8c6cbc664`.** `git count-objects -vH` reported 235.58 MiB packed plus 28.30 MiB loose,
including history and objects shared by the worktree. `git ls-files site/data` counted 13,103 files.
Summing `git ls-tree -rlz HEAD -- site/data` blob sizes by immediate folder gives 264,383,801 bytes total.
California holds 62.13 MB and `global/` 26.99 MB, including 15.15 MB for graphs and 0.44 MB for `countries.json`.
The 207 other directories total 175.25 MB, with a median of 160 KB. Norway has 18.69 MB, Belgium 14.84 MB,
Thailand 14.52 MB and Guinea-Bissau 11 KB. These are tracked bytes. The full R2 exports are larger.

### Options

All three options use the bounded weekly pull described below. A rebuild means regenerating outputs from the
restored corpus. Pulling the entire corpus weekly would cost about 13,600 credits before cursor overhead
(`136,074 / 100`, rounded up, times 10) and would compete with daily ingest across at least two days.

| Option | Runner minutes per week | OpenAlex credits per week | R2 Class A per month | R2 Class B per month | R2 storage, GB-month | New automated Git data per month |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A. Restore raw from R2 and rebuild all 207 every week | 90–240 | 700–1,950 | 10–25k normally; 478k if every run rewrites everything | About 1.21M | About 9.1 | 0 MB |
| B. Restore raw, pull a delta and rebuild changed regions plus shared outputs | 40–125 | 700–1,950 | 10–25k normally; about 121k with one full rewrite in a peak month | About 1.21M | About 9.1 | 0 MB |
| C. Keep a slim derivative in R2 and use Actions cache for fast restore | 35–110 warm; 40–130 on a cache miss | 700–1,950 | 10–25k normally, like B | About 1.21M | About 8.6 | 0 MB |

All table values are planning estimates for the global refresh. Storage includes an allowance for the existing
GX-3 data. The Class B estimate includes visitor traffic. Other workflows' Class A totals and Git growth are separate.
Use five weekly runs for R2 planning in a long month. The weekly runner totals include setup and normal publish work.

- **Minutes.** A allows 6–12 minutes for checkout, install, restore and fetching, 8–20 for the full
  partition and aggregate scan, 207 × 0.25–0.75 for country builds, 15–30 for warm graphs and exports,
  and 8–20 for verification and normal publishing. B budgets the same setup, scan and graph work, but assumes
  20–60 affected countries and 5–15 minutes for verification and publish. Big countries can dominate. C assumes
  4–10 minutes to set up with warm dependencies and 3–10 for scans with the indexed store. Allow 6–20 for
  cold setup and 8–20 for scans if recovery needs a full scan. Add B's other steps. Cold embedding time and a
  95k-object upload are outside the normal ranges.
- **OpenAlex.** Budget 40–100 recent search pages and 20–50 older pages at 10 credits each, 20–40 ID-list
  pages at 1, 80–160 credits for suspect-ID confirmations or query rechecks, and up to 250 for existing author
  metrics. That is 700–1,950 credits. The hard limit is 2,000 including retries and count probes.
- **Class A.** If 2–5% of the December 1 attempted-PUT footprint changes, `95,513 × 0.02–0.05` gives
  about 1,900–4,800 per week. Reserve another 100 requests per run for shared files, state, manifests and
  bookkeeping, and round the five-run result to 10–25k. A and B should ship the same changed bytes given
  the same inputs. A costs more runner time. Five full rewrites cost `5 × (95,513 + 100)` or about 478k.
  One extra rewrite plus five normal runs rounded to 5k apiece would be about 121k. As an illustrative stress case, even
  478k + 77,455 (a separate prior month of tracked usage) is about 556k. Neither figure is a quota guarantee.
- **Class B.** `200,000 visits × 20 data requests × 25% cache misses` gives 1M reads, using the hosting
  plan's traffic assumptions. Allow 0.2M for GX-3 and additional catalog/download reads (unmeasured),
  plus up to `5 × (207 previous manifests + 20 archive/control reads + 500 verification reads) + 200`
  for Pages hydration and watchdogs, yielding about 1.21M rounded conservatively. Use direct manifest GETs.
  Count inventory/list operations as Class A and include retries and multipart calls in the actual plans.
- **Storage.** Estimate 2.2 GB current region data from the hosting plan, 0.35 GB of replaced public objects
  retained for rollback, two complete public Pages overlays at up to 0.20 GB each, and up to 4 GB for GX-3.
  A/B also budget `2 × (0.437 + 0.300)` GB for raw and enrichment snapshots, 0.50 GB for model, embeddings,
  region metrics and other inputs, and 0.15 GB for staging overhead. Total is about 9.1 GB if held for a month.
  Rebuild the 365 MB partition on the runner. C assumes a tested 0.50 GB per compact snapshot, saving about
  `2 × (0.737 − 0.50)` GB. In the public repository, limit Actions cache to public dependencies such as pinned
  wheels and model weights. A cold cache reinstalls them. Restore the derivative and private state from R2 on
  every run. Measure all live buckets and rollout overlap before allocating space. Old fixed-key region objects
  can make migration peak higher.
- **Git.** Zero recurring global-refresh data bytes means zero generated data commits and zero push conflicts
  with daily ingest. The existing bot's Git growth continues. The one-time code/configuration changes and the
  decision to retain or remove tracked fallback data affect the checkout. Past blobs stay in Git history.

The supplied limits are six hours per job and roughly 14 GB of free runner disk, plus 1M Class A, 10M Class B
and 10 GB-month account-wide on R2. Use standard public-repo runners and short-lived, small reports. Reserve
space for model installation, working copies and output, and target four hours per job and 10 GB peak disk.

**Failure modes.** A has a predictable dependency chain, but a full build or runaway timestamp churn can use
the time and write allowance. B can leave a scope stale if dependency tracking misses a change. Compare B
against A on the same snapshot, fall back to A when dependencies are uncertain, and do periodic full comparisons.
C can lose cache entries or omit a field needed for abstracts, labels, author views or graphs. Prove feature and
output equivalence on a cold restore before retiring raw snapshots. C's storage saving alone is too small to lead with.

## 3. Recommendation and weekly data policy

Use B with private raw snapshots in R2, and build A as the first measurement and recovery path. Keep the
existing Pages/R2 hosting split for readers and publish a validated snapshot per week. Consider C after usage
and time measurements show which bottleneck a compact store would address.

### Additions, corrections and the watermark

- Schedule Wednesday at 13:37 UTC after the usual California ingest and outside the Sunday deep sweep.
  Check that any same-key daily work has finished. Seal a publication-date cutoff of yesterday (UTC), and use
  `from_publication_date` and `to_publication_date` with the active query and type filters. Start 30 days before
  the prior completed cutoff. For a first run, start with a 30-day overlap from the seed's proven coverage.
- Persist the active query hash, last *completed* publication cutoff, pending date chunks and cursor identity,
  and historical/ID sweep positions in private R2. Record source and fetch times and content hashes per ID.
  Read older chunks on rotation to discover late indexing and date corrections. At 100 records per page,
  a 136k-work corpus and 20–50 historical pages per week imply roughly 28–69 weeks of search-page work
  before overhead or repeated pages. This is coverage work, with no guarantee on maximum correction lag.
- Make chunks small, cursor-page through each, and save immutable page batches with checksums before
  saving cursor progress. Replay an expired or unstable cursor's whole date chunk and deduplicate by canonical
  OpenAlex ID. On a partial recent window, keep the live release and completed cutoff, and resume after reset.
  Historical and ID work get their own cursors and resume independently. Prioritize recent completion if capped.
- Use no `from_updated_date` or `from_created_date`. Read full records for new and changed IDs and rotate
  ordinary ID-filter lookups over known works, roughly 2,000–4,000 IDs/week at 100 per list call. Where
  supported, check source dates or hashes and fetch confirmed differences. This refreshes affiliation, citations,
  type and metadata on old works. Test the batch ID filter, rate-limit data and response semantics in Slice 1.
- A missing search hit only queues verification. On suspect IDs, use singleton checks and follow confirmed
  canonical redirects, with a second check after a separate successful sweep for unresolved missing IDs.
  Use query-plus-ID/date membership rechecks on confirmed edits when needed. A timeout, 429, partial list,
  or single missing result does not remove anything. Queue overflow for later runs and show its age.
- Keep an alias for a confirmed merge and fetch/recheck the target. Count the surviving work once and retain
  provenance. Record a tombstone for confirmed deletion, confirmed loss of query membership or retraction.
  Preserve the retraction flag and audit reason privately, and remove the work from the active unscreened corpus
  to match today's coverage. The existing raw list left retractions out, so report discovery coverage and avoid a
  population-wide retraction rate. Test retractions, moved publication dates, reappearance and merge chains.
- Calculate affected regions from both old and new memberships, including those that become empty. Hash all
  effective inputs, including shared author/institution fields, curation, reference caches, and code and config.
  Rebuild all affected scopes if any shared dependency changes, and all 207 when its reach is unknown. Rebuild
  countries, global graphs and exports as needed for corpus changes. A query revision requires a bounded cloud
  rebaseline with its own state. Continue serving the prior release until coverage is proven for the new query.

### Share the credit allowance with California

Reserve at least 2,000 credits of primary-account headroom for other work after the global job. California is
usually small, but the shared key also serves evidence cells (~300/day), alerts (~53/week), and periodic
explore, counts, journal, author and denominator requests. Measure real spend rather than subtracting only
the usual CA ingest. Read authenticated `/rate-limit` for the actual key and reset time, and log request credits
and provider cost. The per-day grant for global work is at most `min(2,000, 9,500 − used − 2,000)`, floored
at zero, and also constrained by the persisted 2,000-credit weekly ceiling. Recheck before each batch and use
a shared cloud reservation for concurrent same-key callers or make their request windows mutually exclusive.
Missing provider telemetry or inconsistent counters defer the pull. ALT is a 429 fallback only, after a separate
allowance check, under the same weekly cap. Never resume against prepaid or paid capacity. Use the repository's
existing request accounting with retry attempts confirmed or charged conservatively. See [OpenAlex costs](api_notes/openalex_costs.md).

## 4. Release, permissions and recovery

- Seed a **private** R2 bucket once with checksummed raw pages, fetch state, and the current build inputs.
  Bundle the seed and subsequent checkpoint batches into a few archives with indexed checksums. Inventory
  regional metrics, ambassador domain inputs, enrichment and model/cache separately. Pin the model and
  runtime, and preserve raw text and provenance privately. Only the existing redacted public extract goes into
  the public release. Validate the restore before enrolling the schedule.
- Put changed region files in immutable R2 keys using content hashes, with a manifest mapping existing paths
  to file keys. Reuse unchanged objects. Keep the old release readable while uploading and validating a candidate.
  Point Pages at one verified release catalog. Use the common region data loader to read the pinned manifest
  and its objects, including downloads. Confirm cache headers, CORS, and all existing reader routes at cutover.
- R2 is the handoff for `countries.json`, the graphs and downloads, small regional metadata and complete pilot
  data. The Pages workflow fetches a checked overlay before its builders, combines the weekly country registry
  rows with fresh California metadata, and preserves the existing Pages paths and pilot size limits. Use the
  latest checked-out CA inputs for any CA-specific graph download, and keep daily-owned global files out of
  the overlay. Keep the previous successfully deployed release for rollback. A failed hydration stops that deploy.
- Refresh runtime group and ambassador files from their source versions, preserving the existing Worker
  enrollment contract. Inventory country inputs embedded at Worker build time, including eligibility records.
  Make a cloud-only handoff to the existing Worker release or its versioned data reader and verify compatibility
  before cutover. Keep that handoff gated until feature parity is proven. No global job pushes to Git. Pages deploys
  under its existing `pages` group. Country R2 writers share one publish group with cancellation disabled.
- Replace the local write tally with an account-wide UTC-month cloud ledger, shared by the region and GX-3
  publishers. Seed current-month usage from the counter and provider metrics. Reserve attempts before each
  batch, including retry allowance, and hold reservations for crashes. Use conditional updates or a single
  publisher to prevent double spending. Reconcile provider operations and storage before publishing, and fail
  closed on unknown usage. Proposed stops are 800k Class A, 8M Class B and a projected 9.5 GB-month.
  Class B includes visitor reads. Freeze new releases when burn forecasts approach the stop. Before cutover,
  prove the data host can throttle abusive traffic and suspend origin reads within the remaining headroom,
  including direct endpoints that bypass cache. Check telemetry lag under load. If hard spend protection
  requires changing the delivery path, validate its free limits and feature parity before enabling the schedule.
- Keep the current and previous versions and a short cache grace period. Clean unreferenced objects from an
  inventory of retained manifests. Budget simultaneous live, previous and staged bytes before starting uploads.
  Retry with the same candidate IDs. After publish, record Pages deployment and public schema/health checks
  before marking the release healthy. A verified no-change week can refresh the public heartbeat against the
  existing release. Roll back by selecting the previous catalog and redispatching deployment.

**Secrets and permissions.** `OPENALEX_API_KEY`, `OPENALEX_API_KEY_ALT`, `R2_ACCOUNT_ID`,
`R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` for existing public publishing, and proposed
`GLOBAL_R2_ACCESS_KEY_ID`, `GLOBAL_R2_SECRET_ACCESS_KEY`, `GLOBAL_R2_BUCKET` for private state.
Scope each credential to its bucket, and use a separate read-only credential for any private Pages input.
`GITHUB_TOKEN` needs `contents: read` and `actions: write` to dispatch Pages. Pages retains `pages: write`
and `id-token: write`. The watchdog needs `actions: write`, `contents: read`, and `issues: write` only in its
recovery job. Run publishing from trusted default-branch code, with secrets absent from logs and PR jobs.

**Cloud watchdog.** Add a daily job to [the existing watchdog](../.github/workflows/watchdog.yml). Check the
last fully deployed public release and its covered-through date as well as run status. If the scheduled release
is over six hours late, or a failed attempt is over 20 hours old, dispatch the same week once per UTC day when
no run is queued or active and the budget permits. Retry a failed Pages promotion without repeating the pull.
Open or update one deduplicated issue after a failed run or nine days without a healthy release. Close it after
recovery. A separate Worker cron can monitor the small public heartbeat if independent scheduling is needed.

## 5. Build checkpoints after approval

1. **Cloud dry run.** Seed the private bucket with a read-only rerun identity, then run the current builders
   in a clean standard Ubuntu job. Restore and checksum inputs, partition, build all 207 regions, countries,
   graphs and exports, and run schema, coverage, feature and privacy checks. Compare with the PC release and
   include one large, one pilot and one zero- or very-low-work scope in a Pages preview/build check. Require
   explicit raw and cache coverage in the checks that otherwise print `SKIP`. Generate the offline full PUT plan
   and a read-only compare against retained manifests. No public apply, watermark update or deployment.
   Time each phase with wall clock and `/usr/bin/time -v`. Record Actions job minutes, peak disk/RSS, output
   bytes and object counts. Time real PUT throughput in the isolated publish trial. Run warm, repeat the no-change export to
   count timestamp churn, and time a cold sample of embeddings separately. Log counted R2 GETs and planned
   Class A attempts, and reconcile with available R2 metrics. If authorized, probe recent and old OpenAlex
   chunks and ID lookups with a 200-credit sublimit and record before/after provider use. Separate probe totals
   from full-month extrapolations. Reject a rollout that breaches the time, disk or spend guards.
2. **Shadow delta.** Add private resumable state, shared credit coordination and the reconciliation sweeps.
   Prove retry, no-change, deletion, merge, retraction and multiple-region behavior. Compare the prospective
   full and changed-region outputs and actual runner minutes for several releases, including cold recovery.
3. **Shadow publish.** Add the ledger, retention, manifests and Pages/Worker handoffs. Run a trial on an isolated
   namespace. Verify no-op repeats, interrupted uploads, concurrent CA runs, deploy failure, rollback and quotas.
4. **Cutover and watchdog.** Enable the schedule and recovery after owner review. Verify all 208 reader scopes,
   graphs, downloadable files and alert/ambassador inputs. Record two healthy deployments before retiring
   recurring PC runs. Future changes to the private store format are a separate checkpoint.

## 6. Owner decisions

- Approve Slice 1 and a one-time private seed upload? Default **yes**, with read-only dry-run output and up to 200 probe credits.
- Which build path should follow the dry run? Default **B**, with A as the parity and recovery reference.
- Keep the existing reader hosting split? Default **yes**, with verified Pages overlays and R2 for the other countries.
- Accept the update window and historical correction lag? Default **30-day overlap, rotating older and ID checks, 2,000 credits/week**.
- Use the existing Actions watchdog alone initially? Default **yes**, add Worker cron if independent detection is required.
- Pause releases at the proposed R2 guardrails? Default **yes**, with an issue and origin throttling if traffic threatens the allowance.

## 7. Risks and what remains unmeasured

- Old additions, edits and retractions can lag the public source for months. Report the completed recent cutoff,
  historical sweep age and unresolved IDs so publication-date freshness is clear.
- Timestamp churn, full exports and rollout overlap can exhaust write or storage headroom. An origin-read stop
  can temporarily make uncached data unavailable. Track Cloudflare usage and keep the existing billing alert.
- Cache eviction, missing private inputs and model changes can blow the time budget. Keep the pinned restore path,
  stage work in bounded jobs if needed, and leave the prior release live when validation fails.
- Hosting/route drift can hide features in small countries. Test full feature and data parity before cutover and
  include zero-work cases when a deletion or merge removes the last row. Cloud-only recovery depends on provider
  availability. The Actions watchdog shares GitHub's scheduler, so it cannot detect an Actions-wide outage itself.
- This checkout lacks the ignored corpus and was offline. Hosted minutes, cold embedding cost, actual weekly
  credits and PUTs, live R2 storage and Class B traffic, and the migration peak remain to be measured.
