You are the lead for Plastiverse Live in `/home/raccoon/Documents/atlas/CA_Plastics_Research_Dash` (Ubuntu 24.04 laptop, set up 2026-12-12). Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal and Safety sections of `CLAUDE.md`, but replace its Windows paths with the Ubuntu ones in `.agent/MEMORY.md` ("How to run", first bullet). `export PATH=~/.local/bin:$PATH` first; `py -3.14` works through a shim. Keep secrets out of output; never print `.env`.

## Entry reads

- `git status --short | head -20` (expect only the owner's `AGENTS.md`/`CLAUDE.md` edits; never stage them), `git log --oneline -8` and `git status -sb | head -1` (commits may be waiting for a push).
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md`.
- `git diff HEAD -- .agent/QUESTIONS.md`.
- `gh auth status`: if it is not logged in, H91 blocks pushes and workflow runs. Ask the owner and do offline work meanwhile.
- Remind the owner of HUMAN_TASKS "Do now": H91, H89, H87, H39, H28, H42; optional H58.

## Routing (owner: "make sure you're delegating to Codex as much as possible")

Every implementation step goes to Codex Luna: `codex exec --sandbox workspace-write -m gpt-6-luna -C ~/codexws/atlasNNN - < brief.md`. Use one fresh worktree per dispatch (`git worktree add --detach ~/codexws/atlasNNN HEAD`, then copy `framework/node_modules`), check that the name is free first, and write the brief before dispatching. Security, auth and pre-deploy reviews go to Codex Sol with `-m gpt-6-sol`. The lead writes briefs, reviews diffs, gates in a fresh worktree (`bash scratch/gate_linux.sh <worktree>`), browser-checks, commits, pushes and confirms CI. Network or ignored-data steps (OpenAlex fetches, R2 publishes, data builds) are run by the lead. Gemini (`agy`) is unavailable until about 2026-12-14 and is not installed here.

## First task

HANDOFF "Next task" item 1 (push, CI, one ingest run), then items 2-4 in order. Check the OpenAlex budget for free with `py -3.14 scratch/dec08_rate_limit.py scratch/<log>.jsonl`. OpenAlex may use up to the free daily limit; leave about half for CI.

Work continuously; commit, push and live-verify after each completed task.
