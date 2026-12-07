# Handoff — 2026-12-07 — ALERTS-DIGEST

## In progress

- H78 remains in pilot mode. The owner received the original recovered digest and successfully withdrew. Check the revised email in an inbox and record actual Worker CPU when the owner says “test send OK.”

## Done

- San Marino is live (`096fd322a`). R2 published 29 objects with zero writes on replay and Chromium passed 18 route and viewport combinations. The group scopes are staged by the weekly workflow.
- ALERTS-FEED-RECOVERY (`ebe18bfda`) restored the November 30–December 6 feed via Actions run 47863432525. Resend accepted one delivery at 16:15:09 UTC. The Monday 13:47 UTC watchdog checks the exact publication week. Its hosted replay completed without a duplicate dispatch.
- ALERTS-DIGEST (`318acb359`) expanded paper coverage and topic and place totals, added compact author, venue, tag and abstract metadata, and improved stop confirmation. D1 migration 0005 preceded Worker `88009fa6-5dff-444e-be31-9d512f08888f`. Live API and all 209 deployed regions verified. Hosted CI and Pages passed. Live Chromium used a synthetic token and response to confirm both 1440 and 390 px show and focus the success message. See `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`.
- Five Luna assignments covered the digest, metadata, unsubscribe, browser and review work. A bounded structured Gemini pass cross-checked the Windows worktree dependency repair and migration order.

## State of the repo

- `UPDATES_OPEN` is false and `ALERTS_OPEN` is `"pilot"`. No second pilot send was triggered. The original owner-supplied PDF and local AGENTS.md and CLAUDE.md edits are outside the release commits.
- OWNER-FIXES-2 is deployed (`6139a2190`, `d630aa9e3`, `14601ec89`, seal `076657a7e`). All 207 non-California exports were rebuilt and 195 R2 regions published. Regional profiles check current author membership.
- The interrupted December 3 career fetch saved 600 lookups in `data/interim/region_author_metrics.json`. Norway is published. No December 3 career batch was published.

## Next task

1. REGION-CAREER, starting with a bounded Pages and R2 batch. Check authenticated OpenAlex allowance, count due IDs, fetch, rebuild and publish only the selected regions. The browser helper is `scratch/check_region_career_batch.py`.
2. EM-SCOPE-3 slice 3. Verify the country parity refactor at the two live viewport widths. Use `docs/EM_SCOPE_3_PHASE3_PLAN.md`.
3. GLOBAL-CLOUD-REFRESH slice 2. Use `docs/GLOBAL_CLOUD_REFRESH_S2_PLAN.md` and keep cloud career work on that roadmap.

## Gotchas

- Restricted Git can list tracked bundle directories as missing. Check real status with the Windows account before any Git mutation.
- The career script saves its cache every 100 lookups. Check the persisted cache and current regions before resuming.
- Framework's build follows node_modules realpaths. Use physical dependencies within the isolated worktree.

## Needs owner input

- H78 step 3c, then H39, H28, H42 and optional H58. H78 covers inbox rendering for the revised digest and the normal owner-triggered production CPU check.
- “Test send OK” triggers the real CPU measurement. “Open updates” triggers approved flags, deployment and a Buttondown draft for the owner to send.

## Large files

- Inspect region data with targeted queries. Keep credentials, subscriber records and raw private store data out of output.
