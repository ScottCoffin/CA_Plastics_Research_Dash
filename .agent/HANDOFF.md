# Handoff — 2026-11-28 — GP-SCALE-4d (H66 Worker deploy)

## Done

- H66 approved by the owner; the lead deployed Worker 1f02591c-ec6c-4973-be88-2b7a0a8dbf06 after typecheck and 246/246 vitest. A live `/auth/start` probe with a bad region returned `invalid_region` listing all 13 regions (no mail sent).
- GP-SCALE-4d: `worker/deployed_regions.json` lists the 13 regions; `site/data/global/ambassador_regions.json` rebuilt (Palau and South Sudan have 0 eligible institutions but are open). The ambassador tests follow `deployed_regions.json` and pick a closed country at run time instead of Palau.

## State of the repo

- Verified: `build_region_routes.py --check`, `build_ambassador_regions.py --check`, Framework build and assembly, GP-1 passed (California unchanged), region links 132 pages / 8,652 links / 0 problems, ambassadors page in Chromium at 1440/390 px (all 12 countries + California shaded, names in the DOM, no page errors, no overflow), full gate.

## Next task (suggested)

- GP-SCALE-5 (one ambassador eligibility file), then GP-SCALE-6 (fill null region profile fields). GP-SCALE-3 still needs GX-3 and owner H65 step 2.

## Gotchas the next agent must know

- Codex `workspace-write` runs as `CodexSandboxOffline`: give the full interpreter path, not `py`.
- Two local-only pytest failures (`test_ambassador_data`, `test_bq24_denominators` `--check`) come from ignored local data; they pass in a clean worktree and CI.
- Python `write_text` writes CRLF on this checkout; write bytes.
- After each new country batch: Worker deploy (owner), then repeat GP-SCALE-4d.

## Needs owner input

- H65 step 2 when GP-SCALE-3 starts. Existing: H39, H28, optional H58; H64 deferred.
