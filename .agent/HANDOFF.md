# Handoff — 2026-12-10 (night) — funding on every region, one author profile, shadow fix

## In progress

- Shadow baseline run 48663462153 (mode=full, baseline=true, apply=false) on aac1d2407. It takes about 70 minutes.
  - The previous run, 48626363563, built every phase, then stopped at the harness `publish_plan` phase. In full mode that phase runs `publish_region_r2.py --remote`, which needs `R2_*` secrets that the build step deliberately does not hold.
  - aac1d2407 skips that phase in full mode; the "Publish isolated shadow candidate" step plans against R2 itself.
  - When the run ends, read `global_shadow_plan.json` in the `global-refresh-shadow-<run>` artifact and report the planned PUT count to the owner.
- GX-6 DataCite fetch (background; `scratch/gx6_datacite2.log` stays empty until it ends; about 31,900 cached). When it ends:
  - Run `build_global_author_shards.py` (it also carries the citation series).
  - Run the leak scans `scratch/gx6_strict_scan.py` and `scratch/gx6_idem_scan.py`.
  - Run `publish_r2.py --prefix gx3/`: dry run, then apply, then a replay with 0 PUTs.
  - Live-check the GX-3 and US profile histograms.

## Done this session (2026-12-10)

- FUNDING-PARITY done (8716e0338, dd85fe219, 10ae427f9, 2ebe52ff4, f8a194bb0, 4b6263801).
  - Every region has a Funding tab.
  - The US runs the full California app from the national feed (714 awards).
  - Other regions run "acknowledged funders" mode from `funding_works.json`.
  - Small-scope Overviews list the funders.
  - R2: 393 PUTs, and the replay made 0.
  - Live-checked: the US, China, Norway, Palau and California.
- AUTHOR-PROFILE-ONE L5 (5debb5720, 25415e888, 12947cc83, 3241783bd): one `/author` profile for every author link, live.
- Global citation series backfill: 433 credits; 43,184 of 43,259 authors now have the series.

## Next task

1. Report the shadow baseline PUT count (above).
2. Republish the GX-3 shards after DataCite finishes.
3. REGION-CAREER batch 7 after 2026-12-11 00:00 UTC (check `/rate-limit` first).
4. Region `--backfill-series` plus the region rebuild, folded into the next full region rebuild.
5. EXPLORE-DEEPDIVE slices 2-5, A11Y-DESIGN-2 slices 3-4, AUTHOR-PROFILE-ONE L2.

## Gotchas

- Python `Path.write_text` on Windows writes CRLF. Pass `newline="\n"`, or use `write_bytes`.
- Run pytest in the gate worktree without `--basetemp` inside the checkout.
- R2-tier pages cannot load local data from `127.0.0.1` (CORS). Use `?regiondata=../data/<slug>/`.
- A tracked R2-tier file over 1 MB fails CI (`check_region_git_budget.py`). Keep it R2-only through `write_r2_gitignore.py`.

## Needs owner input

- H87 (483 award reviews), H39, H28, H42, optional H58; H89 (check back once Google finishes validating).
