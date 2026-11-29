# Handoff — 2026-11-28 — Codex-first run: auth fix, region metrics, UX-17, alerts design, harmonize plan

## Done

- H67 live: Worker 83954fa0 with styled mails after a Codex Sol review (Outlook preheader fix).
- AMB-AUTH-PREFETCH built by Codex Sol, reviewed by the lead (scanner-safe GET preview + POST claim; deep-link return through ORCID sign-in). Not deployed: owner H68.
- GP-SCALE-6 slice 3b: region author metrics (OpenAlex batch, 39 credits) and corpus counts in 12 regions; region drawer tiles relabelled.
- UX-17: CI axe audit with committed baseline (`config/a11y_baseline.json`, 26 serious contrast entries on region pages) and `a11y.yml`.
- UXD-4..9 answered by the owner: UXD-5/6/8 already met, UXD-7 table dates YYYY-MM-DD done, UXD-4 goes with SITE-HARMONIZE.
- GX-1 measured; PLAT-3, PLAT-4, MAIL-1 closed.
- ALERTS-GLOBAL design (Sol doc + Luna prototype) waits for owner review H69.
- SITE-HARMONIZE (owner: one design across the site, California unfrozen): plan `docs/SITE_HARMONIZE_PLAN.md` (35 slices); slice 1 (fonts) running with Codex Luna in `C:\codexws\atlas2`.

## State of the repo

- Codex runs everything from worktrees outside the profile: `C:\codexws\atlas` (stale; reset blocked by a permission rule, safe to remove after review) and `C:\codexws\atlas2` (branch codex-ws2, in use). Recipe in CLAUDE.md "Worker routing".
- Verified this round: routes --check, batch, build, assembly, GP-1 passed, region links 132/8,664/0, Chromium Thailand drawer stats at 1440/390, Worker 268/268, node ambassador suites, full gate.

## Next task (suggested)

- SITE-HARMONIZE slices in plan order (2, 7, 8, 9 shared; then pages in parallel); slice 35 needs owner sign-off of California visuals.
- GX-2 (global author records, generalise `fetch_region_author_metrics.py`), then GX-3 / GP-SCALE-3 (needs H65 step 2).

## Gotchas the next agent must know

- Review every Codex diff (caching scope, duplication, failure paths); carry with `git diff --binary | git apply`, gate in the main repo.
- `build_region_batch.py` rewrites `generated_at`: revert timestamp-only files (one `git show` per file; slow on 4k files).
- Two local-only pytest failures (`test_ambassador_data`, `test_bq24_denominators` `--check`).

## Needs owner input

- H68 (deploy auth fix), H69 (alerts design review), H65 step 2 at GP-SCALE-3, slice 35 visual sign-off later. Existing: H39, H28, H42, optional H58; H64 deferred.
