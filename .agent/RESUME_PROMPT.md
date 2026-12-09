You are the lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash`. Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, and Safety sections of `CLAUDE.md`. Use Git Bash on Windows, `py -3.14` (or `C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe`), and `PYTHONIOENCODING=utf-8`. Use a network-enabled sandbox for pushes, hosted checks, or authorized R2 publishing. Keep secrets out of output.

## Entry reads

- Run `git status --short | grep -v site/data/ | head -40` and `git log --oneline -5`.
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md`.
- Check `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of the `.agent/HUMAN_TASKS.md` "Do now" items: H39, H28, H42, and optional H58. Optional cleanup: delete the Buttondown list and the `BUTTONDOWN_API_KEY` GitHub secret.

## Routing

Read `.agent/TODO.md` and the selected task contract before editing. Complete one dependency-satisfied checkpoint at a time, then continue with the next eligible TODO task. Delegate as much as possible:

- Bounded code goes to Codex Luna:
  - Run `codex exec --sandbox workspace-write -m gpt-6-luna -C 'C:\codexws\atlasNN'` with exact owned files and tests.
  - Make a fresh worktree per dispatch with `git worktree add --detach C:/codexws/atlasNN HEAD`. atlas38 and 39 were the last used.
  - For Worker tests, junction `worker/node_modules` and run vitest with `--configLoader runner`.
- Security, design contracts and pre-deploy reviews go to Codex Sol.
- Bounded analysis and review go to headless Gemini `agy`, called at `/c/Users/scoff/AppData/Local/agy/bin/agy.exe`, with an explicit model, a timeout, a JSON schema and envelope validation.

Review every diff, gate it in a clean worktree, and commit, push and live-verify after every TODO item. Preserve unrelated work and stage only the current checkpoint; never stage the owner's `AGENTS.md`/`CLAUDE.md` edits. The full pytest run stalls at about 80% in the main tree (ignored local data), so run it in a clean worktree with `framework/node_modules` (`npm ci`).

For Worker deploys, D1 queries and secrets, use `env -u CLOUDFLARE_API_TOKEN -u CLOUDFLARE_ACCOUNT_ID npx wrangler ...` from `worker/`. The lead may deploy the Worker when the owner approves the change. Never print subscriber addresses: compare inside SQL.

## State on 2026-12-08 (night)

- Research updates are OPEN to everyone (owner "open updates", 2026-12-08).
  - Worker f338e42f runs with `ALERTS_OPEN = "true"`; the site has `UPDATES_OPEN = true` (dca3d57ff); `ALERTS_CHANNELS_OPEN = "true"`; the reader cap is 80.
  - Live `/alerts/status` reports open. A Haiku Playwright smoke passed: entry links on `/`, a country page, California and `/groups`; the form on `/updates`; California preselected.
  - Real Worker CPU over 7 days: P50 2.36 ms, P99 10.33 ms, no exceeded-CPU errors. Each send tick handles at most `BATCH_SIZE = 3` digests.
  - ALERTS-GLOBAL is closed. The owner has no Buttondown readers, so `weekly_digest.yml` is manual-only.
- UPD-PICKERS, ABOUT-FLOW-GLOBAL and UPD-RESUB-NTFY-WELCOME are done and live.
  - `/updates` finds names, explains citedness, and has the feed and phone cards.
  - The phone "Send a test message" works, and a repeat sign-up emails a 1-hour manage link. Both were verified by the owner (H83).
- UPD-HUB stays open only for the first Monday ntfy push (cron `41 * * * 1`, 2026-12-14).
- Pilot list: the key was rotated 2026-12-08 and is stored nowhere. It is no longer used now that sign-ups are open.
- GLOBAL-CLOUD-REFRESH: delta dry run 48152192746 was dispatched 2026-12-08 20:18 UTC and was still running at 23:00 UTC, past the 120 min target. Read its result first and record the overrun.
- EM-SCOPE-3 complete. REGION-CAREER batches 1-2 live (162 of 208 regions). About 6,926 OpenAlex credits spent on 2026-12-08.
- Evidence:
  - `docs/UPD_HUB_VERIFICATION.md`;
  - `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`, sections "Real Worker CPU and opening";
  - `docs/ALERTS_BUTTONDOWN_NOTE.md` (not sent).

## Next logical batch

1. GLOBAL-CLOUD-REFRESH:
   - Record run 48152192746: checks including California, and time against <=120 min. If it is still too slow, have Codex Sol diagnose the slow step before the replay.
   - Run an identical replay (0 region and aggregate PUTs), then cold recovery. Record both in the S2 verification note.
   - Add `build_global_flow.py` to the refresh so `/about` stays current. Then start slice 3 (shadow publish).
2. EM-SCOPE-AGG-FIELDS: World and continent scopes need a journal filter, Topics and author/institution counts.
   - Get a Codex Sol contract first for a work-id side table of `journal`/`domain_tags` (see `src/atlas/build/region_export.py`).
   - Then Luna workers. Republish (replay 0), re-add `topics` to `AGGREGATE_VIEWS` and the sitemap, deploy, and live-verify.
3. REGION-CAREER batch 3: czechia, vietnam, south-africa, singapore, denmark, hong-kong (about 400 credits each). Check `/rate-limit` first.

## Owner-triggered and dated side tasks

- After Monday 2026-12-14:
  - Confirm the first ntfy push. D1 `alert_ntfy_topics.last_published_week` should be set for live topics, and the owner's phone should show it. Then close UPD-HUB.
  - Confirm the first open digest sends: D1 `alert_quota` `send_day` and no new suppressions (counts only).
  - Ask the owner to re-read the Worker CPU P99 and any exceeded-CPU errors. If errors appear, cut `BATCH_SIZE` to 2 in `worker/src/alerts_send.ts`, test, and deploy.
- If the reader count nears the cap of 80 (`SELECT COUNT(*) FROM alert_subscribers WHERE state='active'`), tell the owner: the design's staggered-cohort step raises the ceiling to about 480 at $0.
- After any front-end deploy, run a live Playwright smoke (Haiku). Mocked tests missed four live bugs this session.

Finish with a committed, pushed, clean worktree and live verification of every change. Then overwrite `.agent/RESUME_PROMPT.md` with the prompt for the next orchestrator in the same shape, including entry reads, routing, state, the next logical batch, owner-triggered side tasks, and this closing instruction. End your final message with that prompt verbatim.
