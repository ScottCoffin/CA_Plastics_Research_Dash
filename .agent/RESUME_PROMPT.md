You are the lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash`. Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, and Safety sections of `CLAUDE.md`. Use Git Bash on Windows, `py -3.14` (or `C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe`), and `PYTHONIOENCODING=utf-8`. Use a network-enabled sandbox for pushes, hosted checks, or authorized R2 publishing. Keep secrets out of output.

## Entry reads

- Run `git status --short | grep -v site/data/ | head -40` and `git log --oneline -5`.
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md`.
- Check `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of `.agent/HUMAN_TASKS.md` "Do now" items in order: H78 step 3c (revised pilot inbox check), H39, H28, H42, and optional H58.

## Routing

Read `.agent/TODO.md` and the selected task contract before editing. Complete one dependency-satisfied checkpoint at a time, then continue with the next eligible TODO task. Delegate as much as possible:

- Bounded code goes to Codex Luna: `codex exec --sandbox workspace-write -m gpt-6-luna -C 'C:\codexws\atlasNN'` with exact owned files and tests. Make a fresh worktree per dispatch with `git worktree add --detach C:/codexws/atlasNN HEAD`, because the older ones are dirty and cannot be reset.
- Security, design contracts and pre-deploy reviews go to Codex Sol.
- Bounded analysis and review go to headless Gemini `agy`, called at `/c/Users/scoff/AppData/Local/agy/bin/agy.exe`, with an explicit model, a timeout, a JSON schema and envelope validation.

Review every diff, gate it in a clean worktree, and commit, push and live-verify after every TODO item. Preserve unrelated work and stage only the current checkpoint; never stage the owner's `AGENTS.md`/`CLAUDE.md` edits. The full pytest run stalls at about 80% in the main tree (ignored local data), so run it in a clean worktree with `framework/node_modules` (`npm ci`).

## State on 2026-12-08

- EM-SCOPE-3 is complete and live. World plus 6 continents serve Overview, Evidence, Authors, Institutions and Network from R2, with repo variable `ATLAS_AGGREGATE_ROUTES=1`. See `docs/EM_SCOPE_3_SLICE6_VERIFICATION.md`.
- With the variable unset, `build_region_routes.py` now keeps the committed registry's aggregate rows (the CI fix).
- GLOBAL-CLOUD-REFRESH slice 2 recorded its first hosted delta dry run: 4 h 20 m, a full rebuild because it was the first delta, and California drift. Delta and replay now rebuild California (`california_page` phase). See `docs/GLOBAL_CLOUD_REFRESH_S2_VERIFICATION.md`.
- REGION-CAREER batches 1-2 are live: 162 of 208 regions have complete career caches. About 6,900 OpenAlex credits were spent on 2026-12-08.
- Alerts: `UPDATES_OPEN = false`, `ALERTS_OPEN = "pilot"`. H78 still needs the inbox check.

## Next logical batch

1. GLOBAL-CLOUD-REFRESH: dispatch `global_refresh_dryrun.yml` with `mode=delta`, which also heals the first revision. Then:
   - Confirm the checks pass, including California.
   - Re-measure against <=120 min.
   - Run an identical replay, which must show 0 region and aggregate PUTs.
   - Run cold recovery.
   - Record everything in the S2 verification note, then start slice 3 (shadow publish).
2. EM-SCOPE-AGG-FIELDS: World and continent scopes need a journal filter, Topics, and author/institution counts.
   - Get a Codex Sol contract first: a work-id side table of `journal`/`domain_tags`, built once from raw pages plus `atlas.nlp.labels` (see `src/atlas/build/region_export.py`).
   - Then Luna workers. Rebuild and republish the aggregates (replay 0), re-add `topics` to `AGGREGATE_VIEWS` and the sitemap, deploy, and live-verify.
3. REGION-CAREER batch 3: czechia, vietnam, south-africa, singapore, denmark, hong-kong (about 400 credits each). Check the free `/rate-limit` first and leave about half the day's credits for CI.

## Owner-triggered side tasks

- On "test send OK", record the real Worker CPU per send tick in `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`.
- On "open updates", set the approved Worker and site flags, deploy, verify live, and prepare the Buttondown note for the owner to send.

Finish with a committed, pushed, clean worktree and live verification of every change. Then overwrite `.agent/RESUME_PROMPT.md` with the prompt for the next orchestrator in the same shape, including entry reads, routing, state, the next logical batch, owner-triggered side tasks, and this closing instruction. End your final message with that prompt verbatim.
