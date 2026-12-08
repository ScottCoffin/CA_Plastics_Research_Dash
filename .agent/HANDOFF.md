# Handoff — 2026-12-08 — One site-wide Get updates page; name pickers; global flow

## In progress

- UPD-HUB: the Worker part waits on the owner (H81: D1 0006, secret ALERTS_NTFY_KEY, deploy with ALERTS_CHANNELS_OPEN:true). Then set `ALERTS_CHANNELS_OPEN = "true"` in `worker/wrangler.toml` and live-check:
  - a feed URL (301 to canonical, 200 Atom, cache hit, attribution);
  - one ntfy registration (same topic twice);
  - the Monday publish in the Worker logs.
- GLOBAL-CLOUD-REFRESH slice 2 follow-up: delta dry run 48152192746 was dispatched 2026-12-08 20:18 UTC (OpenAlex had 3,074 credits left). Read its result: checks including California, time against <=120 min. Then an identical replay (0 region PUTs) and cold recovery, recorded in `docs/GLOBAL_CLOUD_REFRESH_S2_VERIFICATION.md`.

## Done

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

1. On "H81 done": flip the flag in `wrangler.toml`, live-verify the channels, and close UPD-HUB.
2. GLOBAL-CLOUD-REFRESH delta, replay and cold recovery, then slice 3. Add `build_global_flow.py` to the refresh so `/about` stays current.
3. EM-SCOPE-AGG-FIELDS (Codex Sol contract first), then REGION-CAREER batch 3.

## Gotchas

- `canonicalQuery` (front end) must stay equal to the Worker's `canonicalChannelQuery`. Both use one rule from `buildRules`, sorted lists, and the parameter order rule, author, institution, exclude, min_citedness.
- In Framework Markdown, a ```js fence directly after an HTML block (no blank line) renders as text. Always leave a blank line before and after.
- The full pytest gate's AT-10 "outside git" test fails if `--basetemp` sits inside the worktree. Use the default temp folder.

## Needs owner input

- H81 (new), then H78 step 3c, H39, H28, H42, optional H58.
