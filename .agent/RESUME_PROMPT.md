You are Codex Sol, taking over as lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash`. Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, and Safety sections of `CLAUDE.md`. Use Git Bash or PowerShell on Windows, `py -3.14` (or `C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe`), and `PYTHONIOENCODING=utf-8`. Use a network-enabled sandbox for pushes, hosted checks, or authorized R2 publishing. Keep secrets out of output.

## Entry reads

- Run `git status --short | grep -v site/data/ | head -40` and `git log --oneline -5`.
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md` with any in-progress section first.
- Check `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of `.agent/HUMAN_TASKS.md` items in this order. H78 step 3c is the recovered Monday digest check, followed by H39, H28, H42, and optional H58.

## Routing

Use Light unless the owner selects another route. Read `.agent/README.md`, the current roadmap in `.agent/TODO.md`, and the selected task contract before editing. Complete one dependency-satisfied checkpoint at a time. When the owner authorizes delegation, give Codex Luna workers bounded briefs with exact file scopes and tests. Preserve unrelated work and stage only the current checkpoint.

## State on 2026-12-07

- ALERTS-FEED-RECOVERY restored the missed pilot digest via Actions run `47863432525`. The week beginning November 30 uploaded 540 works and Resend accepted one send on December 7 at 16:15:09 UTC. The watchdog now checks the specific feed week and runs Mondays at 13:47 UTC as well as daily. H78 inbox checks remain due. `UPDATES_OPEN` is false and `ALERTS_OPEN` is `"pilot"`.
- OWNER-FIXES-2 is sealed and deployed (`6139a2190`, `d630aa9e3`, `14601ec89`, seal `076657a7e`). All 207 non-California regions were rebuilt and R2 published 83,470 PUTs across 195 regions. Regional profiles check current author membership. Live checks passed at 1440 and 390 px. See `.agent/HANDOFF.md` and the earlier verification receipts in `scratch/`.
- The interrupted December 3 REGION-CAREER fetch saved 600 OpenAlex lookups in `data/interim/region_author_metrics.json`. The original inventory was 75,624 distinct regional profile IDs with 74,190 due. No December 3 batch was published.
- The owner reviewed the recovered pilot email and requested a visible unsubscribe receipt, full-width digest content, a detailed topic × region summary, and more compact paper entries. Luna workers own the bounded unsubscribe, metadata and renderer revisions. Preserve the supplied `example_email_12-7-2026.pdf` outside commits. The live pilot withdrawal was recorded.

## Next logical batch

1. REGION-CAREER. Norway has career years. Resume with a bounded Pages and R2 regional batch using `scripts/fetch_region_author_metrics.py --career`, then rebuild, publish, and verify the affected payloads. Recount pending authors, check authenticated OpenAlex allowance, and keep the cloud integration tied to GLOBAL-CLOUD-REFRESH. The local export and Chromium check is `scratch/check_region_career_batch.py`.
2. EM-SCOPE-3 slice 3. Refactor country routes for parity with the live country design accepted in H80. Use `docs/EM_SCOPE_3_PHASE3_PLAN.md` and verify the live design at both viewport widths.
3. GLOBAL-CLOUD-REFRESH slice 2. Follow `docs/GLOBAL_CLOUD_REFRESH_S2_PLAN.md` for shadow delta, identical replay, the weekly delta, and cold recovery.

## Owner-triggered side tasks

- On “test send OK”, record the real Worker CPU per send tick in `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`.
- On “open updates”, set the approved Worker and site flags, deploy, verify live, and prepare the Buttondown note for the owner to send.

Finish with a committed, pushed, clean worktree and live verification of every change. Then overwrite `.agent/RESUME_PROMPT.md` with the prompt for the next orchestrator in the same shape, including entry reads, routing, state, the next logical batch, owner-triggered side tasks, and this closing instruction. End your final message with that prompt verbatim.
