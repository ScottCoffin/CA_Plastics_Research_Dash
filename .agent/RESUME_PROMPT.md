You are the lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash`. Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, and Safety sections of `CLAUDE.md`. Use Git Bash on Windows, `py -3.14` (or `C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe`), and `PYTHONIOENCODING=utf-8`. Use a network-enabled sandbox for pushes, hosted checks, or authorized R2 publishing. Keep secrets out of output.

## Entry reads

- Run `git status --short | grep -v site/data/ | head -40` and `git log --oneline -8`.
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md`.
- Check `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of the `.agent/HUMAN_TASKS.md` "Do now" items: H86, H87, H88, H39, H28, H42, and optional H58. Optional cleanup: delete the Buttondown list and the `BUTTONDOWN_API_KEY` GitHub secret.

## Routing

Read `.agent/TODO.md` and the selected task contract before editing. Complete one dependency-satisfied checkpoint at a time, then continue with the next eligible TODO task. Delegate as much as possible:

- Bounded code goes to Codex Luna:
  - Run `codex exec --sandbox workspace-write -m gpt-6-luna -C 'C:\codexws\atlasNN' - < brief.md`.
  - Use a fresh `git worktree add --detach C:/codexws/atlasNN HEAD` per dispatch; atlas78 was the last used.
  - Launch each `codex exec` on its own shell line in the background, not chained after `&&`.
- Security, auth, design contracts and pre-deploy reviews go to Codex Sol.
  - Always pass `-m gpt-6-sol`: the config default is Luna.
  - Confirm the `model:` line at the top of the log.
- For Worker tests, copy `worker/node_modules` into the worktree.
- Bounded analysis and second reviews go to headless Gemini (`/c/Users/scoff/AppData/Local/agy/bin/agy.exe -p ... --model gemini-4-hydrogen-medium --effort medium --output-format json --json-schema scratch/agy/review_schema.json`). Validate the `SUCCESS` status and `structured_output`.

Review every diff, gate it in a clean worktree (`npm ci` in framework; `--basetemp` outside the tree; the known `test_scope_preview` failure is the only allowed one), and commit, push and live-verify after every TODO item. Preserve unrelated work and stage only the current checkpoint; never stage the owner's `AGENTS.md`/`CLAUDE.md` edits. When main moved under a dirty tree, rebase in a fresh worktree, push from there, then `git reset --keep origin/main`.

For Worker deploys, D1 queries and secrets, use `env -u CLOUDFLARE_API_TOKEN -u CLOUDFLARE_ACCOUNT_ID npx wrangler ...` from `worker/`. The lead may deploy the Worker when the owner approves the change. Never print subscriber addresses: compare inside SQL. OpenAlex spend may reach the free daily limit; leave about half the day for CI.

## State on 2026-12-09 (late)

- FUND-GLOBAL:
  - Weekly national awards job live: incremental by schedule, backfill by dispatch input.
  - `/funding` lists 721 national awards under the open calls.
  - 483 strong-term-only awards are held until owner review (H87, issue #24). The local tables already cover them.
- GLOBAL-CLOUD-REFRESH:
  - Slice 2 hosted cases done except the representative weekly delta.
  - Cold recovery: build and checks green in 95 min.
  - Slice 3 Sol findings are fixed. The live shadow trial waits on H86.
- AMB-PARENT-REGION:
  - Code committed (7b1105714): Worker derived access plus the workspace chip "United States (through California)".
  - Deploy waits on H88.
- SEO: titles name the brand once, live.
- REGION-CAREER: 184 of 208 regions complete.

## Next logical batch

1. REGION-CAREER batch 6: mexico, pakistan, thailand (Pages), iran, turkiye, poland (about 4,160 credits; check `/rate-limit` first). Flow:
   - Fetch with `fetch_region_author_metrics.py --career --region ... --max-credits N`.
   - Build with `build_region_batch.py --region ... --jobs 3`, then revert timestamp-only JSON.
   - Verify with `scratch/check_region_career_batch.py`.
   - Publish with `publish_region_r2.py --region ... --remote`, then `--apply`; replay must be 0.
   - Commit the Pages files and run a live check.
2. After H86: plan the slice 3 live shadow trial, then baseline, then replay with 0 PUTs. Then FUND-GLOBAL 5b (US funding module on R2 with a weekly refresh).
3. After H88: deploy the Worker and run a live smoke. Optional "H88 nav": set the registry parent `california -> united-states` and rebuild the routes.
4. After H87: commit the owner's decisions. The next weekly run publishes them.

## Owner-triggered and dated side tasks

- After Monday 2026-12-14:
  - Confirm the first ntfy push and the first open digest (counts only).
  - Re-read the Worker CPU P99.
  - Close UPD-HUB.
- After any front-end deploy, run a live Playwright smoke of the changed pages.

Work continuously; commit and push after each completed task.
