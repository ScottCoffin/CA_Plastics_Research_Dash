# Handoff — 2026-11-28 — GP-SCALE-2 slice 1

## Done

- GP-SCALE-1 (commit 9a417189): region pages rendered from `framework/region_templates/`.
- GP-SCALE-2 slice 1: ten pilot countries in the registry and committed (Thailand 1,556 works, Kenya 266, Iceland 76, Fiji 34 = median, Laos 19, Bhutan 11, Seychelles 6, Barbados 5, Palau 1, South Sudan 0). One command builds a region: `py -3.14 scripts/build_region_batch.py --region <slug>... [--report <file>] [--check]`. A country needs no `regions/<slug>/region.yml` (`atlas.build.region_pages.default_config`: six empty sections inviting a collaborator); a zero-work country gets a zero page. `components/region_notes.js` puts small-number, no-author and no-works notes on every region page. Sizes: docs/GLOBAL_PARITY.md section 3c (about 11 KB fixed plus 8-13 KB per work; Pages-tier countries about 410-570 MB in total, so the rest waits for R2).
- GP-SCALE-4 partial: region link check covers all 12 templated regions; ambassadors page lists only regions the Worker accepts (QUESTIONS GP-SCALE-AMB).
- Owner H65 step 1 (Cloudflare $1 billing alert) done; step 2 (R2 write token) waits for GP-SCALE-3.

## State of the repo

- Verified: batch `--check` for all ten pilot countries; `build_region_routes.py --check` (121 outputs); Framework build and assembly; GP-1 passed (California unchanged); region links 132 pages, 8,640 links, 0 problems; Chromium smoke over all 12 templated regions x 8 views at 1440 and 390 px: 192 loads, 0 page errors, 0 overflow, notes correct; lint, format, doc links, A1-A4 scaffolds, compile, AT-5, public text, `git diff --check`.
- Scratch smoke script (not committed): `scratch/gps2/smoke.py <slug,slug>` against `scripts/serve_framework_preview.py --port 8913 --assembled <dir>`.

## Next task (suggested)

- GP-SCALE-4 remainder: commit a size-band DOM smoke script (largest, median, smallest, zero-work picked from the registry), make the region "Regions" menu searchable or link to /explore at 200 regions, and have the ambassador lists and Worker `REGIONS` read the registry (Worker deploy is an owner step).
- GP-SCALE-2 slice 2: shrink `authors/` (the largest share of every region) before the full rollout; then GP-SCALE-3 (R2) needs H65 step 2.

## Gotchas the next agent must know

- Batch order matters: the search index reads the generated region pages, so routes run before it (fixed in the batch).
- Codex `workspace-write` workers cannot launch `py.exe` here; the lead runs Python checks. They leave ACL-locked `.pytest-tmp-*` folders (in `.git/info/exclude`).
- New `site/<slug>/expert.html` profile copies inherit California's profile page; the design hook flags contrast and padding there (pre-existing in the California design, left standing).
- Two local-only pytest failures (`test_ambassador_data` and `test_bq24_denominators` `--check`) come from ignored local data; they pass in a clean worktree and in CI.
- Python `write_text` writes CRLF on this checkout; write bytes.

## Needs owner input

- H65 step 2 (R2 write token) when GP-SCALE-3 starts. Existing: H39, H28, optional H58; H64 deferred.

## Files that are large or unsafe to read whole

- `site/data/`: use a region's builder `--check` or `build_region_batch.py --check`.
