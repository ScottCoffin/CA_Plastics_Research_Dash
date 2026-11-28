# Handoff — 2026-11-28 — GP-SCALE-4 and GP-SCALE-2 slice 2

## Done

- GP-SCALE-4: committed size-band smoke `scripts/smoke_region_bands.py --assembled <dir> [--list] [--region s] [--out f]` (picks largest, lower-median, smallest and zero-work templated regions from the registry; today Thailand, Laos, Palau, South Sudan). Region "Regions" menu becomes a find box + no-match row + /explore link above 20 regions (`MENU_SEARCH_AT` in `build_region_routes.py`, `components/region_menu.js`); today's 13-region menu is byte-identical. Worker `REGIONS` and allowlists come from generated `worker/src/regions.generated.ts`; the case export now uses 2 D1 queries for any region count. Sign-up and invite names come from `region_registry.js`; offered regions come from `ambassador_regions.json`, which lists `worker/deployed_regions.json` (3 regions until the owner deploys).
- GP-SCALE-2 slice 2: region author-file works keep only the keys a page reads and omit nulls (`AUTHOR_FILE_WORK_KEYS` in `src/atlas/build/region_export.py`): authors/ 28.7 to 19.7 MB over 12 regions (docs/GLOBAL_PARITY.md 3c). Drawers checked in Chromium.
- Owner H65 step 1 done earlier; step 2 waits for GP-SCALE-3.

## State of the repo

- Verified: `build_region_routes.py --check` (122 outputs), `build_ambassador_regions.py --check`; Framework build and assembly; GP-1 passed (California unchanged); region links 132 pages, 8,652 links, 0 problems; band smoke 72 loads at 1440/390 px, 0 problems; menu filter checked in Chromium on a 28-region harness (accents, Escape, Enter, no overflow at 390 px); ambassadors page loads with no page errors (only the expected CORS error from the live API on localhost); Worker typecheck + vitest 246/246; lint, format, doc links, A1-A4 scaffolds, compile, AT-5, public text, `git diff --check`; full pytest 4,144 passed, 2 known local-only failures (below).
- Not deployed: the Worker (owner step H66).

## Next task (suggested)

- GP-SCALE-4d after the owner answers H66 (deploy), then GP-SCALE-5 (one combined eligibility file instead of one fetch per region).
- GP-SCALE-6 (fill always-null region profile fields: abstract, journal, OA link, plastic_related) or GP-SCALE-5; then plan the R2 rollout with GP-SCALE-3 (needs H65 step 2).

## Gotchas the next agent must know

- Codex `workspace-write` runs as sandbox user `CodexSandboxOffline`: the `py` launcher fails there, but the full interpreter path runs pytest, and `npx vitest run <file>` works (probed 2026-11-28). The full Worker suite failed once inside Codex with "Access is denied"; the lead ran it (246 passed). Put the interpreter path in Codex briefs.
- Two local-only pytest failures (`test_ambassador_data` and `test_bq24_denominators` `--check`) come from ignored local data; they pass in a clean worktree and in CI.
- Python `write_text` writes CRLF on this checkout; write bytes.
- `build_region_batch.py` rewrites `generated_at` in four files per region (topic files in CRLF); revert timestamp-only churn before committing.

## Needs owner input

- H66 Worker deploy (new). H65 step 2 when GP-SCALE-3 starts. Existing: H39, H28, optional H58; H64 deferred.

## Files that are large or unsafe to read whole

- `site/data/`: use a region's builder `--check` or `build_region_batch.py --check`.
