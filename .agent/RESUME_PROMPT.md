You are the lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash` (possibly on a NEW laptop: the folder, `.env` and ignored data were copied over). Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, Cross-machine handoff and Safety sections of `CLAUDE.md`. Use Git Bash on Windows, `py -3.14` and `PYTHONIOENCODING=utf-8`. Keep secrets out of output; never print `.env`.

## First, if this is a new machine

1. Follow CLAUDE.md "Machine bootstrap" (codex + caveman plugins, `/codex:setup`) and "Cross-machine handoff" (toolchain: Python 3.14 with `pip install --user -e ".[dev]" streamlit playwright`, `playwright install chromium`, Node LTS, `gh auth login`, `cd framework && npm ci`).
2. Copy `.claude/memory/*` to `~/.claude/projects/<project-slug>/memory/`.
3. Run `git worktree prune` (the old machine's `C:\codexws\*` worktrees do not exist here), then `mkdir -p /c/codexws`. Codex needs a worktree outside the user profile: `git worktree add --detach C:/codexws/atlas130 HEAD`, then copy `framework/node_modules` into it.
4. Check that `py -3.14 -c "import sys;print(sys.executable)"` prints a path, and use that path in Codex briefs (the `py` alias fails in the Codex sandbox).
5. Smoke test: `py -3.14 -m pytest -q -p no:cacheprovider` (green baseline: 4,892 passed, 20 skipped).

## Entry reads

- `git status --short | head -20` (expect only the owner's `AGENTS.md`/`CLAUDE.md` edits; never stage them) and `git log --oneline -8` (HEAD was 627d3c145 plus the handoff seal).
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md`.
- `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of HUMAN_TASKS "Do now": H89, H87, H39, H28, H42; optional H58.

## Routing (owner: "make sure you're delegating to Codex as much as possible")

Every implementation step goes to Codex Luna: `codex exec --sandbox workspace-write -m gpt-6-luna -C 'C:\codexws\atlasNN' - < brief.md`. Use one fresh worktree per dispatch, check that the name is free first, and write the brief before dispatching (not chained after the worktree add). Security, auth and pre-deploy reviews go to Codex Sol with `-m gpt-6-sol`. The lead writes briefs, reviews diffs, gates in a fresh worktree (`scratch/gate_perf.sh` with the path swapped; copy `framework/node_modules`), browser-checks, commits and pushes. Network or ignored-data steps (OpenAlex fetches, R2 publishes, data builds) are run by the lead.

## First task

GLOBAL-CLOUD-REFRESH baseline apply:
1. Run `gh workflow run global_refresh_shadow.yml -f mode=full -f baseline=true -f apply=true`. The plan run 48718043902 planned 134,525 object PUTs and 204 manifest PUTs; the local December counter is 309,168 of the 800k ceiling.
2. When it is green, run the replay; it must plan 0.
3. Work through the slice 3 verification matrix (`docs/GLOBAL_CLOUD_REFRESH_S3_VERIFICATION.md`).
4. Then do EXPLORE-DEEPDIVE slice 5.

After that, do HANDOFF "Next task" items 2-3 (region yearly-series backfill about 260 credits, REGION-CAREER batch 8) on a fresh UTC day with budget left. Check the budget for free with `py -3.14 scratch/dec08_rate_limit.py scratch/<log>.jsonl`. OpenAlex may use up to the free daily limit; leave about half for CI.

Work continuously; commit, push and live-verify after each completed task.
