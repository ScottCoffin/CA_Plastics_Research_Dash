# Handoff — 2026-12-08 — One site-wide Get updates page; name pickers; global flow

## In progress

- UPD-HUB: H81 done and the channels are live. Fix f96237b16 is live since H82 (Worldwide feeds 200; cards on /updates). Sign-up Send fix d423be8b9 is live; the owner is an active subscriber. Remaining:
  - a feed URL (301 to canonical, 200 Atom, cache hit, attribution);
  - one ntfy registration (same topic twice);
  - the Monday publish in the Worker logs.
- GLOBAL-CLOUD-REFRESH slice 2 follow-up: delta dry run 48152192746 was dispatched 2026-12-08 20:18 UTC and was still in progress at 22:57 UTC (already past the 120 min target; record that) (OpenAlex had 3,074 credits left). Read its result: checks including California, time against <=120 min. Then an identical replay (0 region PUTs) and cold recovery, recorded in `docs/GLOBAL_CLOUD_REFRESH_S2_VERIFICATION.md`.

## Done

- ALERTS open (2026-12-08):
  - The owner gave test send OK and the CPU reading (P50 2.36 ms, P99 10.33 ms, no exceeded-CPU errors), then said "open updates".
  - Worker f338e42f runs with `ALERTS_OPEN="true"` and the site with `UPDATES_OPEN=true` (dca3d57ff). Live `/alerts/status` reports open.
  - The Buttondown switchover note is ready in `docs/ALERTS_BUTTONDOWN_NOTE.md` (owner H85).
- UPD-RESUB-NTFY-WELCOME (owner request; live and owner-verified after H83 on 2026-12-08; pilot list rotated to the test address + owner gmail): already-subscribed manage-link email; ntfy welcome/test push with a "Send a test message" button. Sol: no blockers. Evidence in `docs/UPD_HUB_VERIFICATION.md`.
- UPD-PICKERS: `/updates` finds authors, institutions and journals by name (anonymous OpenAlex autocomplete in the browser, 0 credits). The citedness explainer plus reference table (OpenAlex values from 2026-12-08) is in place, along with the privacy line.
- ABOUT-FLOW-GLOBAL: `site/data/global/flow.json` (`scripts/build_global_flow.py --check`, local data) renders on `/about`.
- UPD-HUB S2 (front end):
  - California About `#get-updates` is now a pointer to `/updates?place=california`, and every Get updates link goes to `/updates`.
  - `/updates` has a feed and phone section built from the email rule. It falls back to "open soon" plus the earlier California feed and topic.
- UPD-HUB S1 (Worker, not deployed):
  - `/alerts/atom`, `/alerts/ntfy/register`, the weekly publisher and D1 0006 are built.
  - Sol reviewed it twice; every finding is fixed.
  - Vitest 431 passed.
- Evidence: `docs/UPD_HUB_VERIFICATION.md`. Live smoke (two Haiku passes) found and the lead fixed: unbound fetch, dropped names, the `/about` fence in an HTML block, `#updates` links, and coral-on-ink button contrast. Second pass clean; CI, deploy and a11y green.

## State of the repo

- Worktrees `C:\codexws\atlas31` to `atlas35` were used this session (atlas35 has a real `framework/node_modules` from `npm ci`; a junction to the main repo breaks the Framework build). Use a fresh `git worktree add --detach` per dispatch.
- Local owner edits to `AGENTS.md` and `CLAUDE.md` stay outside commits.

## Next task

1. After Monday 2026-12-14: confirm the first ntfy push in Worker logs, then close UPD-HUB.
2. GLOBAL-CLOUD-REFRESH delta, replay and cold recovery, then slice 3. Add `build_global_flow.py` to the refresh so `/about` stays current.
3. EM-SCOPE-AGG-FIELDS (Codex Sol contract first), then REGION-CAREER batch 3.

## Gotchas

- `canonicalQuery` (front end) must stay equal to the Worker's `canonicalChannelQuery`. Both use one rule from `buildRules`, sorted lists, and the parameter order rule, author, institution, exclude, min_citedness.
- In Framework Markdown, a ```js fence directly after an HTML block (no blank line) renders as text. Always leave a blank line before and after.
- The full pytest gate's AT-10 "outside git" test fails if `--basetemp` sits inside the worktree. Use the default temp folder.

## Needs owner input

- H85 (send the Buttondown switchover note, or say "no Buttondown readers"), H39, H28, H42, optional H58.
