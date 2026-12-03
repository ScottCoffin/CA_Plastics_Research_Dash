You are Codex Sol, taking over as lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash`. Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, and Safety sections of `CLAUDE.md`. Use Git Bash or PowerShell on Windows, `py -3.14` (or `C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe`), and `PYTHONIOENCODING=utf-8`. Use a network-enabled sandbox for pushes, hosted checks, or authorized R2 publishing. Keep secrets out of output.

## Entry reads

- Run `git status --short | grep -v site/data/ | head -40` and `git log --oneline -5`.
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md` with any in-progress section first.
- Check `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of `.agent/HUMAN_TASKS.md` items in this order. H78 step 3c is the Monday digest check after Mon 7 Dec 14:00 UTC, followed by H39, H28, H42, and optional H58.

## Routing

Use Light unless the owner selects another route. Read `.agent/README.md`, the current roadmap in `.agent/TODO.md`, and the selected task contract before editing. Complete one dependency-satisfied checkpoint at a time. When the owner authorizes delegation, give Codex Luna workers bounded briefs with exact file scopes and tests. Preserve unrelated work and stage only the current checkpoint.

## State on 2026-12-03

- OWNER-FIXES-2 is sealed and deployed. Code `6139a2190`, region data `d630aa9e3`, R2 profile membership fix `14601ec89`. The code, data, and profile gates and hosted Pages deployments passed. The 207 non-California regions and search indexes were rebuilt.
- Regional author indexes require an in-region authorship. R2 profile pages check the current compact author list before fetching a profile, since R2 retains old objects. A5039798807 is absent in Canada and present in the United States. Regional abstracts load from `work_text/abstracts.json`, continent Explore data from `site/data/global/scopes/`, and regional Countries networks use `#graph=countries`.
- R2 published 83,470 PUTs across 195 regions. Live Chromium checks passed at 1440 and 390 px for Canada institution and author pages, North America Explore, California institution and network, and the Australia and China Countries views. See `.agent/HANDOFF.md` for evidence and the batch logs.

## Next logical batch

1. REGION-CAREER. Norway has career years. Use `scripts/fetch_region_author_metrics.py --career` for the remaining regions in budgeted batches, then rebuild and publish the affected region payloads. Follow the OpenAlex budget in the roadmap and keep the cloud integration tied to GLOBAL-CLOUD-REFRESH.
2. EM-SCOPE-3 slice 3. Refactor country routes for parity with the live country design accepted in H80. Use `docs/EM_SCOPE_3_PHASE3_PLAN.md` and verify the live design at both viewport widths.
3. GLOBAL-CLOUD-REFRESH slice 2. Follow `docs/GLOBAL_CLOUD_REFRESH_S2_PLAN.md` for shadow delta, identical replay, the weekly delta, and cold recovery.

## Owner-triggered side tasks

- On “test send OK”, record the real Worker CPU per send tick in `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`.
- On “open updates”, set the approved Worker and site flags, deploy, verify live, and prepare the Buttondown note for the owner to send.

Finish with a committed, pushed, clean worktree and live verification of every change. Then overwrite `.agent/RESUME_PROMPT.md` with the prompt for the next orchestrator in the same shape, including entry reads, routing, state, the next logical batch, owner-triggered side tasks, and this closing instruction. End your final message with that prompt verbatim.
