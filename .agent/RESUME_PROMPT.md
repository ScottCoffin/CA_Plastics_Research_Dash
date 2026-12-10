You are the lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash`. Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, and Safety sections of `CLAUDE.md`. Use Git Bash on Windows, `py -3.14` (or `C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe`), and `PYTHONIOENCODING=utf-8`. Use a network-enabled sandbox for pushes, hosted checks, or authorized R2 publishing. Keep secrets out of output.

## Entry reads

- Run `git status --short | grep -v site/data/ | head -40` and `git log --oneline -8`.
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md`.
- Check `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of the `.agent/HUMAN_TASKS.md` "Do now" items: H89, H86, H87, H88, H39, H28, H42, and optional H58. Optional cleanup: delete the Buttondown list and the `BUTTONDOWN_API_KEY` GitHub secret.

## Routing

Read `.agent/TODO.md` and the selected task contract before editing. Complete one dependency-satisfied checkpoint at a time, then continue with the next eligible TODO task. Delegate as much as possible:

- Bounded code goes to Codex Luna:
  - Run `codex exec --sandbox workspace-write -m gpt-6-luna -C 'C:\codexws\atlasNN' - < brief.md`.
  - Use a fresh `git worktree add --detach C:/codexws/atlasNN HEAD` per dispatch; atlas97 was the last used.
  - Launch each `codex exec` on its own shell line in the background, not chained after `&&`.
- Security, auth, design contracts and pre-deploy reviews go to Codex Sol.
  - Always pass `-m gpt-6-sol`: the config default is Luna.
  - Confirm the `model:` line at the top of the log.
- For Worker tests, copy `worker/node_modules` into the worktree.
- Bounded analysis and second reviews go to headless Gemini (`/c/Users/scoff/AppData/Local/agy/bin/agy.exe -p ... --model gemini-4-hydrogen-medium --effort medium --output-format json --json-schema scratch/agy/review_schema.json`). Validate the `SUCCESS` status and `structured_output`.

Review every diff, gate it in a clean worktree (`npm ci` in framework; `--basetemp` outside the tree; no known failures), and commit, push and live-verify after every TODO item. Preserve unrelated work and stage only the current checkpoint; never stage the owner's `AGENTS.md`/`CLAUDE.md` edits. When main moved under a dirty tree, rebase in a fresh worktree, push from there, then `git reset --keep origin/main`.

For Worker deploys, D1 queries and secrets, use `env -u CLOUDFLARE_API_TOKEN -u CLOUDFLARE_ACCOUNT_ID npx wrangler ...` from `worker/`. The lead may deploy the Worker when the owner approves the change. Never print subscriber addresses: compare inside SQL. OpenAlex spend may reach the free daily limit; leave about half the day for CI.

## State on 2026-12-10

- Search Console fix live (S3.8 SEO-INDEX): canonicals, noindex on empty and id-less pages, sitemap 1,410 URLs. The owner validates it (H89).
- GX-6 privacy fix live: contact scrubber, HTTPS links, 268 photos, live shards 0 emails.
- FUND-GLOBAL 5b live: `/united-states/funding` (714 awards) from the Pages data folder; the weekly job rebuilds modules, routes and profiles.
- GP-SCALE-6: all 208 regions carry rising scores in git. The R2 publish (55,810 PUTs) was running at handoff; see HANDOFF "In progress".
- GX-6 DataCite fetch running (about 12,100 of 35,600).
- Gemini quota is out until about 2026-12-14: route second opinions to Codex Sol.

## Next logical batch

1. Finish the R2 rising publish: replay `publish_region_r2.py --all --remote` must plan 0 PUTs, then a live check of an R2 region's Rising sort.
2. When DataCite ends: rebuild shards, run the leak scans (`scratch/gx6_strict_scan.py`, `scratch/gx6_idem_scan.py`), `publish_r2.py --apply`, then a replay with 0 PUTs.
3. REGION-CAREER batch 7 after 2026-12-11 00:00 UTC (due list from `scratch/dec08_career_due.py`; check `/rate-limit`). Flow:
   - Fetch with `fetch_region_author_metrics.py --career --region ... --max-credits N`.
   - Build with `build_region_batch.py --region ... --jobs 3`, then revert timestamp-only JSON (`scratch/ts_only.py`, strip `\r`).
   - Publish with `publish_region_r2.py --region ... --remote`, then `--apply`; the replay must plan 0 PUTs.
4. After H86: the slice 3 live shadow trial. After H88: deploy the Worker and run a live smoke. After H87: commit the decisions.

## Owner-triggered and dated side tasks

- After Monday 2026-12-14:
  - Confirm the first ntfy push and the first open digest (counts only).
  - Re-read the Worker CPU P99.
  - Close UPD-HUB.
- After any front-end deploy, run a live Playwright smoke of the changed pages.

Work continuously; commit and push after each completed task.
