# Handoff — 2026-12-02 (late night) — owner fixes live (topics, breadcrumbs, glossary, region career metrics); GLOBAL-WORDING live; EM-SCOPE-RETAIN + EM-SCOPE-2 live

## Done this session (pushed; hosted CI and deploy green)

- H79 fixed by the owner (+ step e, account ID secret). Seed uploaded to the private bucket (`seed/2026-12-02`, 8 objects, 511 MB, 48 s), restored and verified (42,764 members, ~2 min). First hosted dry run died in seconds (`check` passed twice to `subprocess.run`, fixed 55313e399); rerun 46883611521: all build phases pass in 5 h 23 m (regions 5.0 h of a 330-minute cap), peak RSS 1.58 GB, parity 1,510 files differ (counts only), publish_plan failed (no public `R2_*` secrets). `docs/GLOBAL_CLOUD_REFRESH_S1_VERIFICATION.md`; slice 2 design `docs/GLOBAL_CLOUD_REFRESH_S2_PLAN.md` (Codex Sol).
- EM-SCOPE-RETAIN (d58c68b44): `publish_region_r2.py --retire-older-than 30d`, ledger-tracked orphans, pointer-first, manifest recheck, 24 h plan-age guard, locked Class A budget; Codex Luna x3 + Sol review x3. First live run: 195 regions, 0 orphans, 0 deletes. `docs/EM_SCOPE_RETAIN_VERIFICATION.md`. Single-writer rule.
- EM-SCOPE-2 (b4719c335, c0730f9c7): Evidence views sub-tabs (Works and evidence | Topic trends), Topics out of the menus but built and in the sitemap; region `first_seen` from the earliest raw page, blank before 2026-11-26 (the backfill), region.json `added_by_day` ({} today). R2: 390 PUTs. Live on California, Kenya, Norway, China at 1440/390.
- EM-SCOPE-3 phase 3 slices 1-2 (46531da9f + fixes 34f29f754, 7d56ed77b, 739e16878): plan `docs/EM_SCOPE_3_PHASE3_PLAN.md`; `build_scope_overviews.py` (World + 6 continents from partition rows, 13 s); local `[scope]` preview (`framework/preview/`, `build_scope_preview.py`, `check_scope_preview.py`) on China, Kenya, Grenada, Africa, World. Production: kind-aware overview copy and the works-per-year chart label fix (live China now shows 5,807, not ",807").

- Owner H80 (ADR-GLOBAL-SITE-2026-12-02): keep the live country design (e.g. /brazil/); "We are global now." GLOBAL-WORDING (e6ddb3233, a49474ff0): landing map countries link to region pages (222, live click verified to /brazil/); no "live / in preparation / California first" text on the landing page, Regions menus, Explore or region pages. FUND-GLOBAL plan `docs/FUNDING_GLOBAL_PLAN.md` (lower priority).
- Owner fixes batch (Codex Luna x4 parallel + lead): Evidence Topic facet top 3 + Show more; scope breadcrumbs link to /explore and /explore#scope=cont:<name> (were /<region>/explore 404s); Topics share-by-year heatmap, Jaccard/Lift/Phi notes, full-width pair table; global Glossary shell; `fetch_region_author_metrics.py --career` (cache v2) + region m_quotient/early_career + m-quotient sort on every region. Norway fetched (1,458 credits) and rebuilt: 389 of 1,458 early career. Other regions: REGION-CAREER.

## State of the repo

- Gate on 739e16878: 4,514 passed, Worker 411, build OK, links/scaffolds/ruff/public text OK; hosted CI green.
- `UPDATES_OPEN` false; `ALERTS_OPEN = "pilot"`.
- Preview output and overviews live in ignored `scratch/scope-preview/` and `scratch/scope_overviews/` (rebuild: `build_scope_overviews.py --scope all --out scratch/scope_overviews`, then `build_scope_preview.py --data-root site/data --overviews scratch/scope_overviews --out scratch/scope-preview --scopes china,kenya,grenada,africa,world`).

## Next tasks (suggested order)

1. REGION-CAREER (other regions' career years), then EM-SCOPE-3 slice 3 country route parity reproducing the live design. Owner-triggered: "test send OK" -> Worker CPU per tick into `docs/ALERTS_GLOBAL_S1_VERIFICATION.md`; "open updates" -> flags, deploy, live check, Buttondown note.
2. GLOBAL-CLOUD-REFRESH slice 2 shadow delta (3 Codex Luna workers per the S2 plan, Sol review), hosted runs: identical replay, weekly delta, cold recovery.
3. EM-SCOPE-3 slice 4 (aggregate view payloads: World Evidence/Authors need shards) can start before H80 since it adds no routes.

## Gotchas

- Codex fix-round briefs must restate the forbidden list (a worker edited `.agent/*` and tried to commit); carry back owned paths only.
- Run the full gate before pushing worker work: focused tests missed 6+ failures this session. Hosted ruff rejects non-UTF-8 files that local ruff accepts.
- R2-tier regions (China) only smoke against the live site; local servers have no clean URLs (`./topics` 404s locally; use `serve_framework_preview.py`).
- Codex worktrees: atlas9 (retention), atlas10 (overviews), atlas11 (preview) are carried back; reset before reuse. atlas5/6 hold superseded drafts.

## Needs owner input

- H78 step 3c remainder (Monday digest check after Mon 7 Dec 14:00 UTC, then "test send OK"). Existing: H39, H28, H42; optional H58; H64 deferred.
