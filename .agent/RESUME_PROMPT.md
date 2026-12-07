You are Codex Sol, taking over as lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash`. Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, and Safety sections of `CLAUDE.md`. Use Git Bash or PowerShell on Windows, `py -3.14` (or `C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe`), and `PYTHONIOENCODING=utf-8`. Use a network-enabled sandbox for pushes, hosted checks, or authorized R2 publishing. Keep secrets out of output.

## Entry reads

- Run `git status --short | grep -v site/data/ | head -40` and `git log --oneline -5`.
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md` with any in-progress section first.
- Check `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of `.agent/HUMAN_TASKS.md` items in order. H78 step 3c is the revised pilot inbox check, followed by H39, H28, H42, and optional H58.

## Routing

Use Light unless the owner selects another route. Read `.agent/README.md`, `.agent/TODO.md`, and the selected task contract before editing. Complete one dependency-satisfied checkpoint at a time. Delegate bounded work to Codex Luna with exact files and tests when authorized. Use the headless Gemini `agy` workflow in `AGENTS.md` wherever bounded drafting, analysis, or review helps. Use an explicit low-cost model, timeout, JSON schema and envelope validation. Preserve unrelated work and stage only the current checkpoint.

## State on 2026-12-07

- ALERTS-FEED-RECOVERY is live (`ebe18bfda`). Run `47863432525` uploaded 540 works for November 30–December 6. The owner received the recovered pilot email. The Monday 13:47 UTC watchdog checks the specific publication week.
- ALERTS-DIGEST is live (`318acb359`, seal `cc3a45974`, D1 migration 0005). The owner approved the synthetic layout. Worker `2b4095ab` starts the abstract excerpt directly in both email formats. Chromium passed at 1440 and 390 px. The live stop page shows confirmation. H78 still needs an inbox check. `UPDATES_OPEN` is false and `ALERTS_OPEN` is `"pilot"`.
- OWNER-FIXES-2 is live (`6139a2190`, `d630aa9e3`, `14601ec89`, seal `076657a7e`). All 207 non-California regions were rebuilt and 83,470 PUTs published across 195 R2 regions. Profiles check current regional authorship membership. San Marino and the group scopes were published separately (`096fd322a`).
- REGION-CAREER is in progress. Norway is live. The 107-credit Kenya and Costa Rica fetch completed and the cached years cover all 121 profiles. The full local gate stalled at 80%. Save or reuse `scratch/dec07_career_candidate.patch` and the current cache. No Kenya or Costa Rica career release was published. See `.agent/HANDOFF.md` for the candidate receipt. Local owner edits to `AGENTS.md` and `CLAUDE.md` are outside release commits.

## Next logical batch

1. REGION-CAREER. Inspect the saved candidate and rerun the full isolated gate with visible progress. Publish Kenya on Pages and Costa Rica on R2 after the gate. Verify the two Authors pages at both viewport widths. Recheck OpenAlex allowance and continue the remaining 73,483 due profiles in budgeted batches using `scripts/fetch_region_author_metrics.py --career`. Keep cloud integration tied to GLOBAL-CLOUD-REFRESH.
2. EM-SCOPE-3 slice 3. Refactor country routes for parity with the live country design accepted in H80. Follow `docs/EM_SCOPE_3_PHASE3_PLAN.md` and verify live at both viewport widths.
3. GLOBAL-CLOUD-REFRESH slice 2. Follow `docs/GLOBAL_CLOUD_REFRESH_S2_PLAN.md` for shadow delta, identical replay, the weekly delta, and cold recovery.

## Owner-triggered side tasks

- On “test send OK”, record the real Worker CPU per send tick in `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`.
- On “open updates”, set the approved Worker and site flags, deploy, verify live, and prepare the Buttondown note for the owner to send.

Finish with a committed, pushed, clean worktree and live verification of every change. Then overwrite `.agent/RESUME_PROMPT.md` with the prompt for the next orchestrator in the same shape, including entry reads, routing, state, the next logical batch, owner-triggered side tasks, and this closing instruction. End your final message with that prompt verbatim.
