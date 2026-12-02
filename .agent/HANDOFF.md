# Handoff — 2026-12-02 — EM-SCOPE-1 done (live); manage-page save confirmation live; H79 needs a key fix

## Done this session (pushed; hosted CI and deploy green)

- Owner H78 step 3c (sign-up, confirm, manage) done; the owner found that Save choices showed nothing. Cause: the save line sat outside the choices host, so every save message was dropped. Fixed b3517f507: "Saving...", then a "Saved at <time>" box or a marked "Not saved" box, and "changes not saved yet" after a later edit. Live in the deployed JS.
- H79: bucket and token exist, but R2 answers SignatureDoesNotMatch: in `.env`, `GLOBAL_R2_SECRET_ACCESS_KEY` equals the 32-character key ID (the secret is 64 characters). H79 in HUMAN_TASKS now has fix steps a-d. The seed upload, restore/verify and the cloud dry run wait for "H79 fixed".
- EM-SCOPE-1 done (1b274c1e2, 4fb8e7363, b4c788a00, a4fd1fa77, 8529add8c; Codex Luna x3, Sol review x5, lead fixes). Region Evidence loads `views/evidence_core.json` + the visible page's 100-row shard + the immutable `views/evidence_bundle/<bundleVersion>/` bit-sets; titles, table search, Title sort and CSV load on demand; region journal filters build 60 rows then on demand. China live: first data 19.6 MB -> 1.76 MB, DOM 10,976 -> 1,888 nodes. CI budget step (`check_scope_payload_budget.py --committed --require-evidence`), publisher budget/exact-set checks, pointer files uploaded last. R2: 2,535 PUTs across 195 regions. California views byte-identical, GP-1 passes. Evidence: `docs/EM_SCOPE_1_PHASE2_VERIFICATION.md`, ADR-EM-SCOPE-1-EVIDENCE-2026-12-02.

## State of the repo

- Gate on 8529add8c: 4,464 passed, Worker 411, build OK, links/scaffolds/ruff/public text OK. GP-1 passed on the assembled site.
- `UPDATES_OPEN` stays false; `ALERTS_OPEN = "pilot"`.
- New tools: `scripts/smoke_scope_evidence.py --site <assembled> | --base https://plastiverse.live --slug <slug>`.

## Next tasks (suggested order)

1. Owner-triggered: "H79 fixed" -> seed upload, restore + verify, `gh workflow run global_refresh_dryrun.yml`, `docs/GLOBAL_CLOUD_REFRESH_S1_VERIFICATION.md`, plan slice 2. "test send OK" (after Mon 7 Dec 14:00 UTC) -> Worker CPU per tick into `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`; "open updates" -> flip flags, deploy, live check, Buttondown note.
2. EM-SCOPE-RETAIN (S): retire R2 keys absent from the manifest and older than 30 days; Sol review before any delete.
3. EM-SCOPE-2 remainder (M): Topics entry point folded into Evidence; region exports carry `first_seen`/`added_by_day` so region "New" chips and the overview line work.
4. EM-SCOPE-3 phase 3 (XL): parameterised `[scope]` routes with `dynamicPaths`, then continent and world scopes on the same template (prototype on China, Kenya, a 3-work territory at 1440/390 for owner review first).

## Gotchas

- Codex front-end code passed its own model tests three times while broken in the browser: always run `scripts/smoke_scope_evidence.py` (or an equivalent click-through) on California and one region before committing UI changes (LESSONS 2026-12-02).
- Python edit scripts piped through a bash heredoc can write a raw NUL byte; use the Write tool or a script file for byte-literal edits.
- Push races the ingest bot: fetch and merge `origin/main` before pushing. After `wrangler deploy`, wait about a minute before judging live checks.
- Codex worktrees atlas5/6/8/9 hold this session's work (all carried back); reset before reuse.

## Needs owner input

- H79 fix (re-roll the R2 token, put the 64-character secret in `.env` and the GitHub secret), H78 step 3c remainder (Monday digest check, then "test send OK"). Existing: H39, H28, H42; optional H58; H64 deferred.
