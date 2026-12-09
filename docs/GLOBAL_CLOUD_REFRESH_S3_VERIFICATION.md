# Global cloud refresh slice 3 verification

This is the verification record for the isolated shadow trial. No case is
marked complete until it has been run against the trial implementation and its
evidence has been recorded. The cases do not authorize production cutover.

| Case | Expected | Evidence to record | Status |
| --- | --- | --- | --- |
| 1. Baseline establishment | A clean namespace uploads and verifies all required shadow objects and manifests; no live key or pointer changes. | Full PUT plan, ledger entry, shadow manifest inventory, and live-pointer before/after digests. | not run |
| 2. Identical repeat | The same revision and input digest plan zero object, manifest, and release-index PUTs; shadow `HEAD` is unchanged and the ledger records an idempotent completion. | Structured plan and provider operation counts. | not run |
| 3. Changed candidate | One changed fixture object uploads with its manifest and release metadata; the prior release remains retained. | Per-key checksums and exact PUT counts. | not run |
| 4. Interrupted upload | Retry resumes the same release without re-uploading verified bytes, and `HEAD` does not advance before verification. | Both run-attempt ledger entries and checksums. | not run |
| 5. Concurrent California run | California and shadow runs do not cancel each other or overwrite shared keys; a changed candidate path causes stale-base rejection. | Actions timelines, changed-file list, and live manifest digests. | not run |
| 6. Deploy failure | A failed Pages build or deploy leaves existing Pages and live R2 pointers unchanged and records a failed handoff. | Workflow summary, deployment URL/version, and pointer digests. | not run |
| 7. Rollback | A disposable test pointer returns to the prior verified manifest set and retained objects remain readable. | Before/after pointer values and checksum probes. Do not use the production pointer. | not run |
| 8. Quota stop | Each fixture plan above a guardrail stops before any public write and reports the reason. | Operation-class totals, projected storage, and Actions summary. | not run |
| 9. Retention | A replaced release remains retained through day 30 and becomes eligible only after expiry and reference checks. | Ledger deadlines and deletion dry-run plan. | not run |
| 10. Pages/Worker isolation | The trial release is absent from live Pages paths and Workers continue resolving live manifests. | Artifact manifest, live file hashes, and Worker configuration diff. | not run |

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
