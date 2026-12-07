# Handoff — 2026-12-07 — ALERTS-FEED-RECOVERY

## In progress

- Data prerequisite `096fd322a` is deployed. Its 29 R2 objects were published with zero writes on replay. Hosted [CI](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47925302043) and [Pages](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47925302019) passed. Live Chromium passed all 18 San Marino route and viewport combinations. The watchdog recovery checkpoint is ready to push.
- The owner received the digest and requested revisions. Luna workers prepared visible unsubscribe confirmation, author metadata, full-width compact paper entries, topic × region summaries, and browser checks. The production database recorded the owner's unsubscribe. The revisions and additive D1 migration 0005 have passed local Python, Worker, Framework and synthetic Chromium verification. Deploy the migration before the new Worker. Gemini confirmed the Framework worktree dependency repair and the compatible deployment order via `agy`.

## Done

- Restored the missed November 30–December 6 pilot feed with a manual dispatch of the existing workflow. It uploaded 540 works and D1 recorded one delivery accepted by Resend at 16:15:09 UTC. [Weekly feed run](https://github.com/ScottCoffin/CA_Plastics_Research_Dash/actions/runs/47863432525)
- Added a Monday 13:47 UTC recovery check. The watchdog checks the publication week in the feed receipt and carries the cooldown only within the current week. See `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`.

## State of the repo

- `UPDATES_OPEN` is false and `ALERTS_OPEN` is `"pilot"`. H78 inbox checks and the owner-triggered CPU measurement remain due.
- OWNER-FIXES-2 is live (`6139a2190`, `d630aa9e3`, `14601ec89`, seal `076657a7e`). All 207 non-California exports were rebuilt and 195 R2 regions published. Regional profiles check current author membership; the Canada and United States regression for A5039798807 passed.
- The interrupted December 3 REGION-CAREER fetch saved 600 lookups in `data/interim/region_author_metrics.json`. Its initial inventory found 75,624 distinct profile IDs across 207 non-California regions, with 74,190 due. Norway is already published. No December 3 career batch was published.

## Next task

1. Resume REGION-CAREER with a bounded regional batch. Count remaining IDs, check the current OpenAlex allowance, and run the existing career fetch, regional rebuild and selected R2 publish. The verification helper is `scratch/check_region_career_batch.py`.
2. EM-SCOPE-3 slice 3. Refactor country routes to match the live design accepted in H80. Use `docs/EM_SCOPE_3_PHASE3_PLAN.md`.
3. GLOBAL-CLOUD-REFRESH slice 2. Run the shadow delta, identical replay, weekly delta and cold recovery from `docs/GLOBAL_CLOUD_REFRESH_S2_PLAN.md`. Keep cloud career integration on this roadmap.

## Gotchas

- Use the Windows account with network access for real Git status, hosted checks and R2. The restricted sandbox can report tracked bundle directories as missing.
- The career fetch saves its cache every 100 completed lookups. Check the cache before restarting or counting missing years. When a gate or fetch is interrupted, check the exit result and receipts before treating it as complete.

## Needs owner input

- H78 step 3c, then H39, H28, H42 and optional H58. H78 checks the recovered digest and asks for “test send OK” or details of any problem.
- “Test send OK” triggers the real Worker CPU measurement. “Open updates” triggers the approved flags, deployment and Buttondown draft.

## Large files

- Inspect region JSON with targeted queries. Summarize scratch logs with `Get-Content -Tail`. Keep credentials, subscriber records and raw store data out of output.
