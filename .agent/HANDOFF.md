# Handoff — 2026-11-28 — GP-SCALE-5, GP-SCALE-6 slice 1, AMB-MAIL-STYLE build

## Done

- GP-SCALE-4d: Worker 1f02591c deployed (H66, owner approved), 13 regions offered (pushed, CI green).
- GP-SCALE-5: one `site/data/global/ambassador_eligibility.json` (built by `build_ambassador_regions.py`, run last by `build_region_batch.py`); sign-up, invite and ambassadors pages read it once (Chromium: 1 request, 0 per-region).
- GP-SCALE-6 slice 1: region exports carry journal, OA link and is_oa from raw pages (authors/ 19.7 to 21.3 MB). Abstract options measured: 17.6 MB in author files vs 5.7 MB as per-region `work_text/abstracts.json`.
- AMB-MAIL-STYLE built (Codex Luna) and reviewed: branded HTML for welcome, reminder, sign-in and sign-up mails; text unchanged; 248/248 Worker tests. Not deployed: owner task H67.

## State of the repo

- Verified: routes --check, 12-region batch --check (only the known domain-cache SKIPs), Framework build, assembly, GP-1 passed, region links 132 pages / 8,652 links / 0 problems, Chromium at 1440/390 px (ambassadors page, Thailand drawer), full gate (only the 2 known local-only failures).
- In the working tree, not committed: GP-SCALE-6 slice 2 front end by Codex Luna (`experts.js`, `experts_model.js`, `region_abstracts.js`, `tests/framework_region_abstracts_runtime.mjs`); the Python half (brief `scratch/gp6_py_brief.md`) goes to Haiku next.

## Next task (suggested)

- GP-SCALE-6 slice 2 (Python writes `work_text/abstracts.json`, integrate the Luna drawer loader), then slice 3 (region drawer wording and blank stats, `ca_led`/`plastic_related` semantics).
- GP-SCALE-3 still needs GX-3 and owner H65 step 2.

## Gotchas the next agent must know

- Codex Luna cannot run `npm`/`npx` through PowerShell (execution policy) and must not run pytest: the lead builds and runs Python tests.
- Two local-only pytest failures (`test_ambassador_data`, `test_bq24_denominators` `--check`) come from ignored local data.
- Python `write_text` writes CRLF on this checkout; many JS files are CRLF: match the file's line endings when patching.
- The batch CLI takes repeated `--region` flags.

## Needs owner input

- H67 Worker deploy for styled mails (new). H65 step 2 when GP-SCALE-3 starts. Existing: H39, H28, optional H58; H64 deferred.
