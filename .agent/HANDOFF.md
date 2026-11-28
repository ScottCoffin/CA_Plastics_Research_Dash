# Handoff — 2026-11-28 — GP-SCALE-1

## Done

- GP-10b (commit 99328157, CI and Pages green): Norway and Belgium About and Glossary pages, region links and search pointed to them, `scripts/check_region_links.py`.
- GP-SCALE-1: non-California region pages are rendered from one template set. `framework/region_templates/*.md` (placeholders `{{name}}`, `{{slug}}`, `{{name_url}}`, `{{regions_menu}}`; menu order in `routes.json`) -> `scripts/build_region_routes.py [--check]` -> `framework/src/<slug>/*.md` plus `framework/src/components/region_registry.js`. atlas.js, `observablehq.config.js` and postbuild read that module; Python checks (`build_region_profiles`, `check_region_links`, `check_at5`, `build_groups`) read `atlas.regions.atlas.atlas_regions()`. CI runs `--check`. How to add a region: docs/REGION_PAGES.md "Adding a region".
- Owner direction 2026-11-28 (ADR-GP-SCALE-2026-11-28): every country on the map gets the Atlas with every feature, ultra-small countries included; hosting must stay $0; tiers decide only Pages vs R2. TODO GP-SCALE-2..4 and QUESTIONS GP-SCALE-TIER and GP-SCALE-GIT hold the plan and defaults.

## State of the repo

- Verified: generator `--check`; Framework build; assembled site; region link check (22 pages, 1,388 links, 0 problems); GP-1 passed; 43 of 45 built pages identical to the GP-10b build after hash normalisation (the other two are the intended "research from <name>" topics wording); Chromium at 1440 and 390 px with no page errors or overflow; full gate and clean-worktree gate before push.
- Build and check: `cd framework && npm run build && cd ..`; `py -3.14 scripts/assemble_site.py --site site --dist framework/dist --out scratch/<dir>`; `py -3.14 scripts/check_gp1_contract.py --site scratch/<dir>`; `py -3.14 scripts/check_region_links.py --site scratch/<dir>`.

## Next task (suggested)

- GP-SCALE-2 slice 1: a measured pilot of about 10 more countries (see the TODO line for the mix and the git size limit), with honest small-number and zero-work notes in the templates.

## Gotchas the next agent must know

- Edit templates, never `framework/src/<slug>/*.md` or `region_registry.js`; rerun the generator.
- Data limit: about 15.5 KB of region data per work. Every Pages-tier country together is about 640 MB, more than git should carry, so mass exports wait for R2 (GP-SCALE-3).
- R2 has no hard spending cap; count writes against a ceiling and wait for the owner's billing alert (H65) before any R2 publishing.
- Ambassador region lists (`ambassador_signup.js`, `ambassador_invite.js`) and the Worker's allowed regions are still hard-coded (GP-SCALE-4).
- Two local-only pytest failures (`test_ambassador_data` and `test_bq24_denominators` `--check`) come from ignored local data; they pass in a clean worktree and in CI.
- Python `write_text` writes CRLF on this checkout; write bytes.

## Needs owner input

- H65 (new, needed before GP-SCALE-3): a $1 Cloudflare billing alert, later an R2 write token. Existing: H39, H28, optional H58; H64 deferred.

## Files that are large or unsafe to read whole

- `site/data/`: use the specific region payload or a builder's `--check`.
