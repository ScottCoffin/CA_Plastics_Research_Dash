# GLOBAL-CLOUD-REFRESH slice 3 shadow publish contract

Status: design contract only. Slice 3 adds an isolated public-data release path. It does not authorize production cutover.

## 1. Invariants and release model

Keep recurring builds on GitHub Actions and hosting on GitHub Pages, Cloudflare R2 and Cloudflare Workers free tiers. A run must never require the owner's PC. Preserve the California daily pipeline and do not let an unfinished global candidate alter live data.

Treat a release as a complete set of region and aggregate manifests plus a release index. Build and validate the candidate before any public R2 write. Upload immutable content-hashed objects first, per-scope manifests next, and the release index or live handoff pointer last. A pointer names one internally consistent manifest set; readers must not combine manifests from different releases.

## 2. Public R2 namespace and isolation

Use the existing public bucket with a reserved prefix `global-refresh/shadow/<namespace>/`. The initial namespace is `trial-<github.run_id>-<revision_id>` and each retry resumes that same namespace. Keys beneath it are immutable except the namespace's append-only ledger and mutable `HEAD` control record. Never write to live keys such as `regions/<slug>/manifest.json` during trial.

Place candidate region objects under `global-refresh/shadow/<namespace>/regions/<slug>/objects/<content-sha256>`. Place per-region manifests at `global-refresh/shadow/<namespace>/regions/<slug>/manifest.json`. Place aggregate objects and manifests under `global-refresh/shadow/<namespace>/aggregates/<scope>/`. Shared objects use `global-refresh/shadow/<namespace>/shared/objects/<content-sha256>`.

Write `global-refresh/shadow/<namespace>/releases/<release-id>.json` only after every referenced object and manifest has been uploaded and verified by HEAD or GET plus checksum. `HEAD` points to the verified candidate release only inside the shadow namespace. No public site URL, Worker binding, Pages artifact or production manifest points to this shadow `HEAD` during trial. The prefix may be addressable on the data host, so the release must contain public data only and be treated as an unannounced preview.

For the first cloud build, create a `baseline` release by uploading every candidate object, not by assuming that current live R2 is equivalent. The existing publisher's live manifest capture can still seed comparison for diagnostics, but it cannot suppress the initial shadow upload. Record the full baseline PUT plan and compare the uploaded shadow manifests to the built candidate. Replays compare against this shadow baseline and should plan zero object PUTs and zero manifest PUTs when inputs and bytes are unchanged.

## 3. Publish ledger, retries and retention

Store the ledger in the same namespace at `global-refresh/shadow/<namespace>/ledger.json`; use conditional writes or a single-writer lease so concurrent retries cannot lose updates. Schema `global-publish-ledger.v1` contains namespace, schema version, creation time, current candidate release ID, prior verified release ID, retention deadline, and ordered run entries. Each run entry contains GitHub run ID and attempt, private revision ID, query hash, input/build digest, release ID, status (`planned`, `uploading`, `verified`, `handed_off`, `failed`), timestamps, per-key expected checksum and byte count, verified-key set, PUT attempts by Class A/B category, and last error code without credentials.

Use the idempotency key `sha256(namespace | private_revision_id | build_input_digest | publisher_schema)`. A repeated key resumes the matching run: verified objects are skipped after checksum verification; absent or mismatched objects are uploaded; manifests and release index are written only after all objects verify. Never advance `HEAD` on a partial upload. A new input digest creates a new immutable release, even when the private revision is unchanged.

Retain the previous verified release and every object it references for at least 30 days after its replacement. Do not delete during shadow trial. Production retirement, if later enabled, must wait until the 30-day overlap expires, prove no retained manifest references a key, preflight delete counts, and remain a separate single-writer operation. Record storage bytes and oldest eligible release in the ledger.

## 4. Pages and Worker handoffs

Lead correction (2026-12-09): of the 208 non-California regions, 196 are already R2-tier and only 12 are Pages-tier (`site/data/global/regions.json` `hostingTier`), plus the committed shared files under `site/data/global/`. Recommendation: keep the 12 current Pages-tier regions and the shared global files as Git-managed data for the first production-capable implementation, and use a bot branch plus pull request for their `site/data/<slug>/` and shared `site/data/global/` changes. Do not push generated data directly to `main`. A reviewed merge triggers `.github/workflows/build_deploy.yml` through its existing `push` on `main`; the PR is the human release gate and the owner's PC is not involved. The trial uses a bot branch/PR or an Actions artifact only and never changes the live Pages artifact.

The bot branch must contain only generated data for the candidate and a small release metadata file. Preserve `site/data/<slug>/` paths because committed Pages-tier files currently change only through Git commits. Use a stable branch per candidate, compare-and-swap against the target main SHA, and close/rebase a stale PR rather than overwrite California or another bot's changes. Grant `contents: write` only to the publish job; use a GitHub App token if a push must trigger downstream workflows. Prefer the normal PR merge event to trigger Pages. Never assume a `GITHUB_TOKEN` push triggers another workflow.

Trade-offs: a PR preserves today's Pages delivery and avoids moving 12 regions to R2 reads, but adds review/merge latency, Git history growth for each changed data version, and a Pages build/deploy CI run after merge. A direct-main bot commit is simpler and less latent but removes review and can race California; it also needs a token/event design that reliably deploys Pages. Moving these regions to R2 avoids repeated data blobs in Git and Pages data commits, but requires client/Worker manifest hydration changes, cache and fallback validation, adds Class B reads and storage, and may increase deploy complexity. Keep that migration as a separate follow-up if PR review latency or Git growth becomes unacceptable.

For R2-tier regions and aggregate data, the shadow release index is the handoff contract. After approval, update the production release pointer only after all candidate manifests verify. Any Worker that reads global data must resolve one release ID and its manifests for the request; do not change Worker code or bindings in this slice. Record the expected Worker binding/manifest contract and verify that existing readers remain on live manifests throughout the trial.

## 5. Concurrency, failure and quotas

Keep `global-refresh` concurrency with `cancel-in-progress: false` for global Actions runs. Add a separate `global-publish` concurrency group, also non-cancelling, around ledger mutation and pointer updates. California's ingest/deploy concurrency remains intact. Before a Pages PR is created, fetch current `main`; reject or rebase if California or another writer changed the candidate's base. Never let a global refresh hold or cancel the California workflow. A later production pointer swap must use a conditional ETag/version check and fail closed if the expected prior pointer changed.

Interrupted object upload leaves status `uploading`, no release index and no advanced `HEAD`; retry validates and resumes checksummed objects. If checksum verification fails, quarantine that key under a run-specific failed prefix, record the failure, and stop before manifests. If manifest upload or release-index publication fails, retain uploaded immutable objects for retry and keep prior `HEAD`. A failed Pages build/deploy leaves the prior Pages version live; do not advance the R2 production pointer. A failed handoff records `failed` and permits retry after repairing the cause.

Rollback selects the prior verified release ID from the ledger, verifies its manifests and retained objects, then atomically points the applicable production pointer back to that manifest set. For Pages, revert the bot merge with a new commit and let the ordinary Pages workflow deploy it; do not rewrite Git history. Keep the release being rolled back to inside the 30-day retention window.

Use the existing guardrails: pause before planned monthly account-wide Class A reaches 800,000, Class B reaches 8,000,000, or projected storage reaches 9.5 GB-month; open an issue with the measured plan and do not publish. Hard free-tier ceilings are 1,000,000 Class A, 10,000,000 Class B and 10 GB-month. Count retries, ledger writes, manifest GET/HEAD checks, multipart operations and verification against provider classes; reads/listing are Class B or Class A according to the provider operation. S2 recorded zero actual public writes because it was dry-run only; the live Costa Rica manifest replay planned zero PUTs, and the S2 normal-release target was at most 5,000 Class A attempts including retry allowance. The first shadow baseline is a separate one-time cost: forecast from the S2 measured per-object PUT plan and the historical 95,513 attempted PUT observation, then measure actual provider and publisher counts. Require enough headroom for California, GX-3, visitors, retries and a 30-day overlap before starting. Never infer remaining quota from the local counter alone.

## 6. Verification matrix

1. Baseline establishment: use a clean isolated namespace and a current full candidate; expect all needed shadow objects and manifests uploaded, verified checksums, and no live key or pointer changed; evidence is the full PUT plan, ledger entry, shadow manifest inventory, and live-pointer before/after digests.
2. Identical repeat: rerun the same revision and build digest; expect zero object, manifest and release-index PUTs, same shadow `HEAD`, and a completed idempotent ledger entry; evidence is structured plan and provider operation counts.
3. Changed candidate: alter one fixture object's bytes and its manifest; expect only that object, its manifest and release metadata uploaded, with old release retained; evidence is per-key checksums and exact PUT counts.
4. Interrupted upload: stop after a subset of object uploads, then retry; expect no candidate `HEAD` advance before verification and resume to the same release ID without re-uploading verified bytes; evidence is two run-attempt ledger entries and checksums.
5. Concurrent California run: overlap a California ingest/deploy with a global shadow run; expect neither cancellation nor shared-key overwrite, and a stale main base to cause PR rebase/rejection; evidence is Actions run timelines, changed-file list, and live manifest digests.
6. Deploy failure: force a Pages build or deploy failure after candidate generation; expect existing Pages and live R2 pointers to remain unchanged and the release ledger to record failed handoff; evidence is workflow summary, deployment URL/version, and pointer digests.
7. Rollback: after a controlled trial handoff in a disposable test pointer, select the prior manifest set; expect all reads resolve to that set and retained objects remain available; evidence is before/after pointer values and checksum probes. Do not use the production pointer for this test.
8. Quota stop: set a fixture plan above each guardrail in turn; expect zero public writes and a clear stop report; evidence is plan totals by operation class, projected storage, and Actions summary.
9. Retention: replace a test release and advance a test clock across the 30-day boundary; expect the old set retained through day 30 and eligible only after expiry and reference checks; evidence is ledger deadlines and deletion dry-run plan.
10. Pages/Worker isolation: inspect assembled trial artifact and public reader configuration; expect the trial release absent from live Pages paths and Workers to keep resolving live manifests; evidence is artifact manifest, live file hashes and Worker configuration diff.

Slice 3 exits only after the isolated trial passes all cases, the no-op repeat plans zero writes, the initial baseline's measured quota fits the guardrails, and parity against the same private revision has zero unexplained differences. Keep production cutover gated on two healthy cloud deployments as ADR-GLOBAL-CLOUD-REFRESH-2026-12-02 requires.

## 7. Codex Luna worker slices

At most three Luna workers may implement this contract after approval; each has disjoint owned files and must read this contract, its direct dependencies, and the relevant named contract sections only.

Worker 1 owns `scripts/publish_region_r2.py`, `src/atlas/publish/`, and publisher fixtures. Implement namespace-aware immutable object keys, baseline mode, manifest ordering, checksum resume, ledger schema, conditional writes and quota preflight. Acceptance: unit fixtures cover baseline, no-op, changed object, interrupted upload, malformed ledger, concurrent lease and quota stop; existing live mode retains its current CLI behavior.

Worker 2 owns `.github/workflows/global_refresh_dryrun.yml`, a new `.github/workflows/global_refresh_shadow.yml`, and `scripts/global_shadow_publish.py`. Implement dispatch-only isolated trial orchestration, non-cancelling concurrency, summary/artifact evidence and failure states; do not grant publish rights to the dry-run workflow. Acceptance: workflow validation confirms no live writes, permissions are least-privilege, retry uses the same idempotency key, and simulated publish/deploy failures preserve live pointers.

Worker 3 owns the new `scripts/global_pages_handoff.py`, the new `.github/workflows/global_refresh_pages_pr.yml` workflow for the Pages bot branch/PR, and `docs/GLOBAL_CLOUD_REFRESH_S3_VERIFICATION.md`. Do not edit `.github/workflows/build_deploy.yml` unless the lead explicitly reassigns it. Acceptance: candidate contains only generated global data, stale-base detection protects California commits, PR merge triggers the existing Pages workflow, and failed deploy/rollback leaves a reviewable trail. If R2-tier migration is selected instead, Worker 3 owns only its scoped reader/manifest-hydration files and must prove no trial pointer is read by production clients.

The lead integrates by running the new trial through all verification-matrix cases, reviewing the exact file diff, and recording measured operations and any owner-approved handoff. Do not combine production cutover or retention deletion into this checkpoint.

## 8. Owner decisions needed

1. Approve the shadow prefix in the existing public bucket, or require a separate public bucket; recommended default is the prefix because no public pointer changes and it avoids another bucket/token setup.
2. Approve bot branch plus PR for Pages-tier data; recommended default is PR and merge-triggered Pages deploy, preserving review and current hosting while avoiding direct-main races. Decide whether auto-merge is allowed after required checks; default is no auto-merge until two healthy cloud deployments.
3. Confirm that a public but unreferenced shadow prefix may contain public regional payloads during trial; recommended default is yes, with no private inputs or discoverable live link in the prefix.
4. Confirm that moving the 12 Pages-tier regions to R2 remains a separate follow-up; recommended default is defer pending measured PR latency, Git growth, Class B reads and storage headroom.
5. Approve the baseline's one-time write forecast only after the exact shadow PUT plan and current account usage are recorded; recommended default is pause if any account-wide guardrail or 30-day storage projection is uncertain.
