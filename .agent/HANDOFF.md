# Handoff — 2026-11-28 — GP-SCALE-6 slice 2, GRP-ENRICH slice 4, Codex sandbox

## Done

- GP-SCALE-6 slice 2: region `work_text/abstracts.json` (3,337 abstracts, 5.8 MB over 12 regions; Haiku) and lazy drawer loading via `components/region_abstracts.js` (Luna); California never fetches it.
- GP-SCALE-5 follow-up (Luna review finding): the "Can I join?" checker says the lists could not load when the eligibility file fails, instead of "not eligible".
- GRP-ENRICH done: slice 4 adds Charity Commission (GB 15/104) and ACNC (AU 5/40) suggestions with verified licences and attributions (Haiku + Luna).
- Codex sandbox: recipe in CLAUDE.md and memory `route-workers-by-runtime` (`npm.cmd`, `& python.exe`). `CodexSandboxUsers` got list-folder (RD) on `C:/Users/scoff` only (not inherited). The Framework build inside Codex still failed with esbuild "Cannot read directory ../..", so (RD) is also being granted to Codex's capability SID `S-1-15-3-65536-599108337-...`; re-probe with `scratch/codex_probe/probe3.md`.

## State of the repo

- Verified: routes --check, batch --check, Framework build, assembly, GP-1 passed, region links 132 pages / 8,664 links / 0 problems, Chromium 1440/390 (Thailand 9/9 abstracts with 1 request, California 0 requests, blocked-eligibility message), CCEW and ABN links live, full gate (2 known local-only failures).

## Next task (suggested)

- GP-SCALE-6 slice 3 (region drawer wording and blank stats; `ca_led`/`plastic_related` semantics). AMB-MAIL-STYLE waits for H67. GP-SCALE-3 needs GX-3 and H65 step 2.

## Gotchas the next agent must know

- Luna diffs: always review caching scope, duplication and failure paths before committing.
- `build_group_register_suggestions.py --check` needs all three register caches or none locally.
- Two local-only pytest failures (`test_ambassador_data`, `test_bq24_denominators` `--check`).

## Needs owner input

- H67 Worker deploy (styled mails). H65 step 2 at GP-SCALE-3. Existing: H39, H28, optional H58; H64 deferred.
