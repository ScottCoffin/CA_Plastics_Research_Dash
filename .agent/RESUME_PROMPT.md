You are the lead for Plastiverse Live in `C:\Users\scoff\CA_Plastics_Research_Dash`. Follow `AGENTS.md` and `spec.md` Part B. Read the Commands, Checkpoint seal, and Safety sections of `CLAUDE.md`. Use Git Bash on Windows, `py -3.14` (or `C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe`), and `PYTHONIOENCODING=utf-8`. Use a network-enabled sandbox for pushes, hosted checks, or authorized R2 publishing. Keep secrets out of output.

## Entry reads

- Run `git status --short | grep -v site/data/ | head -40` and `git log --oneline -5`.
- Read `.agent/MEMORY.md` in full and `.agent/HANDOFF.md`.
- Check `git diff HEAD -- .agent/QUESTIONS.md`.
- Remind the owner of `.agent/HUMAN_TASKS.md` "Do now" items in order: H85 (send the California Buttondown switchover note from `docs/ALERTS_BUTTONDOWN_NOTE.md`, or say "no Buttondown readers"), H39, H28, H42, and optional H58.

## Routing

Read `.agent/TODO.md` and the selected task contract before editing. Complete one dependency-satisfied checkpoint at a time, then continue with the next eligible TODO task. Delegate as much as possible:

- Bounded code goes to Codex Luna: `codex exec --sandbox workspace-write -m gpt-6-luna -C 'C:\codexws\atlasNN'` with exact owned files and tests. Make a fresh worktree per dispatch with `git worktree add --detach C:/codexws/atlasNN HEAD`, because the older ones are dirty and cannot be reset.
- Security, design contracts and pre-deploy reviews go to Codex Sol.
- Bounded analysis and review go to headless Gemini `agy`, called at `/c/Users/scoff/AppData/Local/agy/bin/agy.exe`, with an explicit model, a timeout, a JSON schema and envelope validation.

Review every diff, gate it in a clean worktree, and commit, push and live-verify after every TODO item. Preserve unrelated work and stage only the current checkpoint; never stage the owner's `AGENTS.md`/`CLAUDE.md` edits. The full pytest run stalls at about 80% in the main tree (ignored local data), so run it in a clean worktree with `framework/node_modules` (`npm ci`).

## State on 2026-12-08 (evening)

- UPD-PICKERS and ABOUT-FLOW-GLOBAL are done and live.
  - `/updates` finds authors, institutions and journals by name, and explains citedness against the JIF with a reference table.
  - `/about` shows the global flow (`scripts/build_global_flow.py --check`, local data).
- UPD-HUB:
  - Front end is live: one site-wide `/updates` page, and California About only points there. The feed and phone section is live.
  - Worker `/alerts/atom`, `/alerts/ntfy/register`, the Monday publisher and D1 0006 are live since H81 (2026-12-08). Fix f96237b16 (topic prefilter, cap 1,000, one-week default) is live since H82; Worldwide feeds return 200 and /updates shows the feed and phone cards.
  - Sign-up Send fix d423be8b9 is live. The owner is an active, confirmed pilot subscriber.
  - UPD-RESUB-NTFY-WELCOME is live and owner-verified (H83, 2026-12-08). A repeat sign-up of an active address emails a 1-hour manage link. Phone registration pushes a welcome or test message, and /updates offers "Send a test message".
  - The pilot list now holds the owner's test address and gmail. The key was rotated 2026-12-08 and is stored nowhere. To add a pilot reader, rotate again: hash the active addresses read from D1 plus the new one, then `wrangler secret bulk` from stdin.
  - Evidence: `docs/UPD_HUB_VERIFICATION.md`.
- GLOBAL-CLOUD-REFRESH: delta dry run 48152192746 was dispatched 2026-12-08 20:18 UTC and was still running at 22:57 UTC, past the 120 min target. Read its result first and record the overrun.
- EM-SCOPE-3 complete. REGION-CAREER batches 1-2 live (162 of 208 regions). About 6,926 OpenAlex credits spent on 2026-12-08.
- Alerts are OPEN since 2026-12-08 (owner "open updates"):
  - `UPDATES_OPEN = true`, `ALERTS_OPEN = "true"` (Worker f338e42f), `ALERTS_CHANNELS_OPEN = "true"`, reader cap 80.
  - Real CPU over 7 days: P50 2.36 ms, P99 10.33 ms, no exceeded-CPU errors. Re-read after Monday 2026-12-14; if "Exceeded CPU" appears, cut `BATCH_SIZE` to 2 in `worker/src/alerts_send.ts`.

## Next logical batch

1. GLOBAL-CLOUD-REFRESH:
   - Record run 48152192746: checks including California, and time against <=120 min.
   - Run an identical replay (0 region and aggregate PUTs), then cold recovery. Record both in the S2 verification note.
   - Add `build_global_flow.py` to the refresh so `/about` stays current. Then start slice 3 (shadow publish).
2. EM-SCOPE-AGG-FIELDS: World and continent scopes need a journal filter, Topics and author/institution counts.
   - Get a Codex Sol contract first for a work-id side table of `journal`/`domain_tags` (see `src/atlas/build/region_export.py`).
   - Then Luna workers. Republish (replay 0), re-add `topics` to `AGGREGATE_VIEWS` and the sitemap, deploy, and live-verify.
3. REGION-CAREER batch 3: czechia, vietnam, south-africa, singapore, denmark, hong-kong (about 400 credits each). Check `/rate-limit` first.

## Owner-triggered side tasks

- After Monday 2026-12-14: confirm the first ntfy push (cron `41 * * * 1`) in Worker logs or D1 `last_published_week`, then close UPD-HUB.
- On "close Buttondown" (two weeks after the owner sends the H85 note) or "no Buttondown readers": disable the `weekly_digest.yml` cron, live-check that California entry points go to `/updates?place=california`, and close ALERTS-GLOBAL. Then the owner deletes or exports the list in Buttondown.
- After Monday 2026-12-14: ask the owner to re-read the Worker CPU P99 and exceeded-CPU errors.
- After any front-end deploy, run a live Playwright smoke (Haiku). Mocked tests missed four live bugs this session.

Finish with a committed, pushed, clean worktree and live verification of every change. Then overwrite `.agent/RESUME_PROMPT.md` with the prompt for the next orchestrator in the same shape, including entry reads, routing, state, the next logical batch, owner-triggered side tasks, and this closing instruction. End your final message with that prompt verbatim.
