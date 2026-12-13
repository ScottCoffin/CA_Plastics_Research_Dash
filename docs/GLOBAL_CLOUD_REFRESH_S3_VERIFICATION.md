# Global cloud refresh slice 3 verification

This is the verification record for the isolated shadow trial. No case is
marked complete until it has been run against the trial implementation and its
evidence has been recorded. The cases do not authorize production cutover.

| Case | Expected | Evidence to record | Status |
| --- | --- | --- | --- |
| 1. Baseline establishment | A clean namespace uploads and verifies all required shadow objects and manifests; no live key or pointer changes. | Full PUT plan, ledger entry, shadow manifest inventory, and live-pointer before/after digests. | **passed** 2026-12-12 (run 48915285006, below) |
| 2. Identical repeat | The same revision and input digest plan zero object, manifest, and release-index PUTs; shadow `HEAD` is unchanged and the ledger records an idempotent completion. | Structured plan and provider operation counts. | **passed** 2026-12-12 (replay in run 48949961158) |
| 3. Changed candidate | One changed fixture object uploads with its manifest and release metadata; the prior release remains retained. | Per-key checksums and exact PUT counts. | **passed** 2026-12-12 (run 48949961158) |
| 4. Interrupted upload | Retry resumes the same release without re-uploading verified bytes, and `HEAD` does not advance before verification. | Both run-attempt ledger entries and checksums. | **passed** 2026-12-12 (live drill) |
| 5. Concurrent California run | California and shadow runs do not cancel each other or overwrite shared keys; a changed candidate path causes stale-base rejection. | Actions timelines, changed-file list, and live manifest digests. | partly run: region publishing and an ingest overlapped the baseline without conflict; stale-base refusal passed in a local rehearsal; hosted handoff open |
| 6. Deploy failure | A failed Pages build or deploy leaves existing Pages and live R2 pointers unchanged and records a failed handoff. | Workflow summary, deployment URL/version, and pointer digests. | not run |
| 7. Rollback | A disposable test pointer returns to the prior verified manifest set and retained objects remain readable. | Before/after pointer values and checksum probes. Do not use the production pointer. | **passed** 2026-12-12 (live drill) |
| 8. Quota stop | Each fixture plan above a guardrail stops before any public write and reports the reason. | Operation-class totals, projected storage, and Actions summary. | **passed** 2026-12-12 (live drill) |
| 9. Retention | A replaced release remains retained through day 30 and becomes eligible only after expiry and reference checks. | Ledger deadlines and deletion dry-run plan. | partly: the 30-day deadline is recorded; no retirement code exists, so nothing can be deleted early (slice 4) |
| 10. Pages/Worker isolation | The trial release is absent from live Pages paths and Workers continue resolving live manifests. | Artifact manifest, live file hashes, and Worker configuration diff. | **partly passed** 2026-12-12: no reader or Worker code names the shadow prefix and live pointers are unchanged; the Pages candidate was not packaged |

## How to run the cases

1. Use a clean, isolated shadow namespace for the first baseline. Save the
   complete publisher plan and record public live-pointer digests immediately
   before and after the run.
2. Re-run the same candidate with the same revision and digest. Compare its
   structured report, provider operation counts, and shadow `HEAD` with case 1.
3. Change one fixture object's bytes and the corresponding candidate manifest
   in a disposable candidate. Publish it in the test namespace and inspect the
   key checksums, PUT totals, and retained prior release.
4. Interrupt a fixture upload after a known subset of objects, then retry the
   same release. Check both ledger attempts and verify that `HEAD` advances
   only after all referenced bytes pass checksum verification.
5. Overlap a California workflow run and a shadow run. Compare run timelines,
   touched paths, and live manifest digests. Separately move `main` on a
   candidate path and verify that the Pages handoff refuses its stale base.
6. In a disposable workflow configuration, force the Pages build/deploy step
   to fail after candidate generation. Record the failed run and verify the
   previous Pages deployment and live R2 pointers remain in service.
7. Point only a disposable test pointer at a verified release, select the
   retained prior release, and probe the manifest and referenced object
   checksums before and after rollback.
8. Use fixture plans that independently exceed the Class A, Class B, and
   storage guardrails. Confirm each run stops with zero public writes and
   captures its plan and summary.
9. Replace a disposable release, advance the test clock to day 30 and beyond,
   and run the retention dry-run/reference checks. Do not perform deletion in
   this verification.
10. Inspect the assembled candidate artifact and production reader
    configuration. Compare live Pages hashes and Worker configuration with
    the state before the trial; confirm no trial `HEAD` or namespace is read.

## Pages pull request behavior

The Pages candidate handoff creates a bot branch and a pull request for human
review. The workflow's branch push uses `GITHUB_TOKEN`; GitHub does not trigger
downstream workflows from that token-authenticated push. A human merge of the
pull request updates `main` and triggers the existing Pages workflow through
its `push` trigger. The handoff does not enable auto-merge.

## Offline review record (2026-12-09)

Built by three Codex Luna workers (publisher shadow mode; shadow workflow and orchestration; Pages bot-PR
handoff) against one lead-fixed interface, then reviewed before any live use:

- Codex Sol pre-deploy review fixed two high findings (releases now reference immutable content-addressed
  manifests, with a verified rollback that conditionally moves shadow `HEAD`; every write is confined to
  `global-refresh/shadow/<namespace>/` and shadow mode never deletes) and two medium findings (separate ledger
  entries per retry, corrected ordering and class counts; Pages packaging rejects symlinks and bad slugs).
- Gemini review found two workflow bugs, both fixed: the Pages candidate was packaged even after a failed shadow
  publish, and `--force-with-lease` had no remote-tracking ref for an existing bot branch.
- The lead fixed shell quoting (Markdown backticks in a double-quoted `echo` and in an unquoted heredoc) and made
  the orchestrator print the publisher's own output.
- Full gate in a clean worktree: 4,715 passed (one known basetemp clash in `test_scope_preview`).

Open risks to check on the first live run:

- R2 must honour `If-None-Match: *` and `If-Match` on `PutObject`; a 409 or 412 maps to exit 4 (fail closed).
- The ledger is read with a GET and then a HEAD for its ETag; the `global-publish` concurrency group is what
  prevents a writer from slipping between them.
- Opening the pull request with `GITHUB_TOKEN` needs the repository setting "Allow GitHub Actions to create and
  approve pull requests" (enabled; checked 2026-12-09), and checks do not run on a PR opened with that token; a
  human merge still deploys Pages.
- Live publish needs the public-bucket `R2_*` Actions secrets (owner task H86).

## Pre-deploy review fixes (2026-12-09)

The six offline findings were repaired before any hosted shadow release:

1. Pages slugs now use a strict lowercase hyphenated pattern in packaging and handoff. Candidate and checkout deletion targets must resolve inside their Pages data roots. Crafted `.`/`..`/invalid slug artifacts are rejected before deletion (`test_rejects_crafted_pages_slug_before_deletion`).
2. The shadow workflow packages only applied runs. Packaging checks the publish report's verified applied release and identity, then records `shadow_release_verified` in the candidate manifest; the PR workflow and handoff reject missing or false verification (`test_pack_pages_rejects_planned_shadow_release`, `test_validates_release_metadata`).
3. Object verification checkpoints the v1 ledger every 500 objects or 30 seconds, at the object phase end, and on upload failure. A 28,000-object fake R2 baseline used at most 65 ledger writes (`test_baseline_ledger_writes_are_bounded`).
4. `HEAD` advances before the ledger marks a run verified or changes its current and prior release IDs. Retry reconciles the ledger to `HEAD`, including a legacy forward ledger with a failed pointer write (`test_failed_head_keeps_prior_ledger_until_retry`).
5. Rollback updates the ledger after the conditional `HEAD` write, so the next publish retains the restored release as its prior ID (`test_rollback_updates_ledger_and_next_publish_chain`).
6. A candidate matching main now inspects the existing branch. The PR workflow closes it only when its exact diff against main is empty and all branch commits have the bot author name and email (`test_matching_main_refuses_non_bot_existing_branch`, `test_matching_main_retains_changed_bot_branch`).

Offline acceptance: 65 focused/publisher tests passed. Ruff check, Ruff format check, `git diff --check`, and both workflow YAML parses passed. No hosted release was attempted; live verification cases above remain open.

## First live baseline (2026-12-12, run 48915285006, commit 7b2cecd54)

Inputs: mode `full`, baseline and apply on, namespace `trial-48915285006-legacy-7b2cecd54679`.

| Measure | Value |
| --- | --- |
| Build and checks | 79 min (01:50 to 03:10 UTC); regions 47 min, aggregates 9 min; peak memory 3.3 GB |
| Publish step | 143 min (03:10 to 05:33 UTC) with 32 workers: planning about 25 min, upload about 100 min, final reread about 15 min |
| PUTs | 134,525 objects, 204 manifests, 1 release index, 185 ledger saves, 1 `HEAD`: 134,916 in total |
| Reads | 538,700 |
| Stored in the namespace | 2.00 GB (the public bucket is now 5.26 GB in 315,792 objects; the private bucket 0.54 GB) |
| Sent | 9.96 GB, because the 43 MB ledger was saved 185 times. This is traffic, not storage |
| Release | `ab317795336a...`, ledger status `verified`, 134,525 of 134,525 objects verified |

**Case 1 passed.** The manifests of 218 live R2 scopes were hashed while the shadow upload was running (after the
separate region publish of the same night) and again after it finished. All that could be read are identical. Eleven do
not exist by design; five timed out in the second pass and were read again with the same hashes.

**Case 2 is open.** The in-run replay stopped at once: the step did not pass the required `--summary`. The Pages candidate
was skipped because it depends on the replay. `test_workflow_publish_commands_satisfy_the_real_parser` now runs every
publish command in the workflow through the real argument parser.

**This release must not be promoted.** The cloud store still holds author caches from 2026-12-02. The new
`scripts/check_region_regression.py` compared the shadow copy of France with the live page: authors with a career
start year fall from 1,854 to 0, and authors with a citation count from 1,848 to 146. The check exits 1. See the lead
amendments in `GLOBAL_CLOUD_REFRESH_S4_CONTRACT.md`.

Follow-ups for slice 4: the ledger should not repeat every key at each checkpoint (80% of the traffic), and the storage
guard counts only its own namespace, not the whole account.

## Second release and replay (2026-12-12, commit b7e2b401f)

A plan-only run (48938380207) came first, then the same inputs with apply on (48949961158), both in the namespace of
the baseline.

| Measure | Release 2 | Replay |
| --- | --- | --- |
| Objects written | 1,119 of 134,625 | 0 |
| Manifests, release index, `HEAD` | 207, 1, 1 | 0, 0, 0 |
| Ledger saves | 5 | 0 |
| All PUTs | 1,333 | 0 |
| Reads | 405,423 | 134,838 |
| Time | 58 min | 11 min |

**Case 2 passed:** the replay reports `noop` with zero writes. **Case 3 passed:** only changed objects were uploaded, `HEAD` moved to
`fe96d327709a...`, and the ledger keeps the first release. Live pointers of all 218 scopes are still identical to those
before the baseline.

The build took 101 minutes this time, against 79 minutes for the baseline. Plan for that spread.

**Two faults found after the replay, both fixed:**

- Packaging the Pages candidate failed because the workflow passes a relative folder. The exact command now works on the
  real tree: 12 Pages-tier countries and the global files, 3,518 files, none untracked.
- The Pages pull request workflow unpacked the candidate inside the checkout, and the handoff refuses a worktree with
  untracked files, so it could never have succeeded. It now unpacks to the runner's temporary folder. A rehearsal in a
  disposable clone prepared the bot branch, and refused a base that `main` had changed.

Open for a later hosted run: the packaged candidate artifact, case 5 (hosted handoff) and case 6 (failed deploy). Do not open the pull request from this
release: it holds the stale author caches.

## Live drill (2026-12-12)

`scripts/drill_shadow_publisher.py --apply` runs the failure cases against the real bucket with two made-up scopes of six small
files, in its own namespace. It used 40 PUTs, 148 GETs, 144 HEADs and 22 DELETEs, then removed its 22 keys and confirmed
that none were left.

| Case | Result |
| --- | --- |
| 4. Interrupted upload | Stopped after 5 objects: no `HEAD`, run marked failed, 5 verified keys kept. The second attempt uploaded the other 7 and set `HEAD` |
| 3. Changed candidate | Two changed files, two objects uploaded |
| 7. Rollback | `HEAD` returned to the first release, and all 12 of its objects read back with the right checksum. Publishing the second release again wrote no objects |
| 8. Quota stop | The write cap, the read limit and the storage limit each stopped the run with no PUT |
| 9. Retention | Deadline recorded as 30 days after the replacement. The publisher has no delete path |

## Two-country live drill from GitHub Actions (2026-12-12)

`global_release_weekly.yml` with `apply: true` and `only: uruguay jordan` published both countries to the live keys, checked them, and
restored the old version.

| Run | Result |
| --- | --- |
| 49006679051 | Stopped in the `checks` phase after 77 minutes, before any live write. About 200 regions that the release does not rebuild looked stale, because `works_detail.json` had left Git and the daily counts are read from it. `_added_by_day` in `build_region_pages.py` now falls back to the published `region.json` |
| 49015494661 | `drill_complete` in 108 minutes. Jordan changed 32 files and Uruguay 11; the first publication took 45 PUTs, and 186 were planned for backup, publication and restore |

Checks after the second run:

- The job compared both restored manifests with the originals byte for byte and read back every object with its checksum.
- A separate read from the laptop gave the same hashes for all 218 live pointers as before the drill. Eleven of them do not exist by design.
- `/uruguay/` and `/jordan/` answer 200.

S3 cases 5 (hosted handoff) and 6 (failed deploy) were planned for the shadow pull request, which the weekly release no longer uses: it
commits Pages data directly and waits for the deployment before it promotes R2 data. A failed deployment is covered by offline tests only;
it has not been provoked live.

## First full country release (2026-12-13)

| Run | Result |
| --- | --- |
| 49026551819 | Stopped at the plan: 97,128 PUTs against a cap of 60,000. No live write |
| 49037348174 | Stopped at the plan: the storage sum counted replaced files twice. No live write |
| 49044374218 | Complete in 3 h 24 min: build 103 min, Pages commit and deployment 7 min, backup and publication 87 min |

The release covers 149 R2 regions, 8 Pages regions and 7 aggregates. It wrote 48,561 objects (1.52 GB) and copied the same number as backups. World went from
136,074 to 137,150 works, China from 24,268 to 24,525, Norway from 1,402 to 1,409. The regression check compared all 157 regions: 0 findings.

Live checks afterwards: 157 pointers changed and none was lost; 17 pages at 1440 and 390 px answered 200 without console errors or horizontal overflow.

Found by reading the pages and by the full test run, then fixed:

- The menus kept the old World and continent totals, because the release did not refresh the region registry after the aggregates.
- The California `region.json` was built but not committed, so it disagreed with `countries.json`.
- Commits made by a workflow do not start CI. The release now starts it.
