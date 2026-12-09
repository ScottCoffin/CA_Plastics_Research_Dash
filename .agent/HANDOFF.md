# Handoff — 2026-12-08 (night) — Research updates open to everyone

## In progress

- UPD-HUB: everything is live and owner-verified (H81-H83). The only open item is the first Monday ntfy push (cron `41 * * * 1`, 2026-12-14).
- GLOBAL-CLOUD-REFRESH slice 2 follow-up: delta dry run 48152192746 was dispatched 2026-12-08 20:18 UTC and was still running at 23:00 UTC, past the 120 min target. Record the result and overrun. Then run the identical replay (0 PUTs) and cold recovery, recorded in `docs/GLOBAL_CLOUD_REFRESH_S2_VERIFICATION.md`.

## Done

- ALERTS-GLOBAL is closed (2026-12-08). The owner gave test send OK and the CPU reading (P50 2.36 ms, P99 10.33 ms, no exceeded-CPU errors), then said "open updates" and "no Buttondown readers".
  - Worker f338e42f runs with `ALERTS_OPEN="true"` and the site with `UPDATES_OPEN=true` (dca3d57ff).
  - `weekly_digest.yml` is manual-only.
  - A live Haiku smoke passed.
- UPD-RESUB-NTFY-WELCOME: a repeat sign-up emails a 1-hour manage link, and phone registration pushes a welcome or test message ("Send a test message" button). Sol reviewed it with no blockers. Owner-verified live (H83).
  - At the owner's request, the agent cleared same-day rate windows and rotated the pilot key and list (owner test address + gmail). Nothing was printed or stored.
- UPD-PICKERS, ABOUT-FLOW-GLOBAL, UPD-HUB S1/S2: live since earlier on 2026-12-08.

## State of the repo

- Worktrees `C:\codexws\atlas38` and `atlas39` were used last; use a fresh `git worktree add --detach` per dispatch.
- Local owner edits to `AGENTS.md` and `CLAUDE.md` stay outside commits.

## Next task

1. GLOBAL-CLOUD-REFRESH: record run 48152192746, then the replay and cold recovery. Add `build_global_flow.py` to the refresh, then slice 3.
2. EM-SCOPE-AGG-FIELDS (Codex Sol contract first), then REGION-CAREER batch 3.
3. After Monday 2026-12-14: confirm the ntfy push and the first open digest, re-read CPU, and close UPD-HUB.

## Gotchas

- "No email" reports are usually a silent gate. Check the `addr:` (2 a day) and `ip:` (5 an hour) windows in D1 and whether a token was issued (counts only), and watch for browser autofill (LESSONS 2026-12-08).
- `canonicalQuery` (front end) must stay equal to the Worker's `canonicalChannelQuery`.
- In Framework Markdown, leave a blank line before and after every ```js fence that follows HTML.
- The full pytest gate's AT-10 "outside git" test fails if `--basetemp` sits inside the worktree.

## Needs owner input

- H39, H28, H42, optional H58. Optional: delete the Buttondown list and the `BUTTONDOWN_API_KEY` GitHub secret.
