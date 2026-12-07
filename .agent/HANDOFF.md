# Handoff — 2026-12-07 — ALERTS-DIGEST copy

## In progress

- REGION-CAREER Kenya and Costa Rica. The full isolated Python gate stalled at 80% near the site-wide privacy scan. The run was stopped, and the R2 guard prevented publication. The exact 103-file patch is `scratch/dec07_career_candidate.patch`. The selected build, local verification, isolated gate and R2 plan receipts are in `scratch/` with the `dec07_career` or `dec07_region_career` prefix.
- The two-region fetch spent 107 credits and saved all results in `data/interim/region_author_metrics.json`. Membership matches the live exports. Kenya has 99 known career starts and 44 early-career matches. Costa Rica has 22 and 13. The 38 targeted tests passed and the privacy scanner found no matches in the 103 modified files. The read-only R2 plan listed 29 writes. Both regions still await the full gate and deployment.

## Done

- ALERTS-DIGEST (`318acb359`, seal `cc3a45974`) added the full-width compact digest, topic and geography counts, optional author names and visible stop confirmation. D1 migration 0005 and the Worker release are live. Live stop confirmation passed at 1440 and 390 px with a synthetic token and API response.
- The owner approved the synthetic layout and asked to remove the excerpt label. Gemini drafted the scoped copy and test edits. Luna checked the fixture procedure. Both formats now start the excerpt with the quoted text. The normal and stress synthetic fixtures passed at 1440 and 390 px and under both byte caps. Worker typechecking passed, the three integration timeouts passed on serial retry and all 30 digest tests passed separately. Worker `2b4095ab-16f2-4331-b026-ee5f4aa72575` is deployed and the live alerts status API responded. The revised sample is `scratch/dec07-digest-browser/digest.html`.
- ALERTS-FEED-RECOVERY (`ebe18bfda`) restored the original pilot email at 08:15 Pacific and the owner confirmed receipt. The Monday 13:47 UTC watchdog checks the specific feed week and the hosted replay did not dispatch a duplicate.
- San Marino and group scopes are live (`096fd322a` plus registry receipt `cc3a45974`). R2 applied 29 writes with zero on replay, and 18 San Marino route and viewport combinations passed.

## State of the repo

- H78 still needs a revised inbox test. The owner's original unsubscribe was recorded. Current flags are `UPDATES_OPEN = false` and `ALERTS_OPEN = "pilot"`.
- OWNER-FIXES-2 is live (`6139a2190`, `d630aa9e3`, `14601ec89`, seal `076657a7e`). All 207 non-California regions were rebuilt and 195 R2 regions published. Author profiles check current region membership.
- Norway's career years are already published. The prior interrupted run saved 600 lookups. The latest local inventory counted 75,624 distinct profile IDs and 73,483 due after the 107-credit batch.
- Local owner edits to AGENTS.md and CLAUDE.md and the supplied example email PDF are outside release commits.

## Next task

1. Resume Kenya and Costa Rica under REGION-CAREER. Inspect the saved patch against the current HEAD and the existing data cache. Re-run the exact isolated full gate with test progress visible and diagnose its slow check. Publish Costa Rica only after the gate, replay the manifest comparison, commit the scoped Pages data and verify both Authors pages at 1440 and 390 px.
2. Continue REGION-CAREER in budgeted batches. Keep cloud career fetches on GLOBAL-CLOUD-REFRESH.
3. EM-SCOPE-3 slice 3, then GLOBAL-CLOUD-REFRESH slice 2. Use the named plans in `.agent/RESUME_PROMPT.md`.

## Gotchas

- Use the Windows account with network access for hosted checks and real Git status. Restricted Git can list tracked bundle directories as missing.
- The isolated Framework gate needs physical dependencies inside its worktree. The build resolves real paths through junctions.
- Keep the saved career patch and R2 payload together. The main worktree contains neither parked tracked data diff. Reapply or rebuild before any publish.

## Needs owner input

- H78 step 3c, followed by H39, H28, H42 and optional H58. H78 is the revised inbox check. “Test send OK” triggers actual Worker CPU measurement. “Open updates” triggers the approved flags, deployment and Buttondown draft.

## Large files

- Inspect regional payloads with targeted queries. Report counts and checksums, and keep raw credentials and subscriber records out of output.
