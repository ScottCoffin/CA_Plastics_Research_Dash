# Handoff — 2026-11-28 — GP-10b

## Done

- Norway and Belgium now have About and Glossary pages (`framework/src/<region>/about.md`, `glossary.md`). The glossary has 28 region terms led by "unscreened query hit" and leaves out California-only terms (CA-led, CA-sampled, m-quotient, rising percentile, monitoring tiers). The About page covers how works are found, topic tags, what is not shown yet, data sources, citation (Zenodo title "CA Plastics Research Atlas") and corrections.
- Region menus and footers list About and Glossary (`REGION_SHELLS` in `framework/observablehq.config.js`). The region index header, the author term help and the region profile footer (`scripts/build_region_profiles.py`) point to the region pages instead of California's. The author term help no longer explains the hidden California-only filters.
- The region search index adds both pages and the region glossary terms. Term links use the region prefix; California's index is unchanged (`--check` current).
- New `scripts/check_region_links.py --site <assembled>` (with tests) checks static same-site links and anchors on region pages. Before the fix it found the profile footer's broken `../about#how-to-cite`; now 22 pages, 1,374 links, 0 problems.

## State of the repo

- Build: `cd framework && npm run build && cd ..`, then `py -3.14 scripts/assemble_site.py --site site --dist framework/dist --out scratch/gp10b_site`.
- GP-1 passed (17 routes). Region link check passed. Chromium (1440 and 390 px): the four new pages and Norway authors have no page errors and no overflow, and the menus list About and Glossary. AT-5, Ruff, doc links, all scaffolds, the public-text check on built region pages and the full pytest suite passed; the strict clean-worktree gate ran before the push.
- California's compiled pages were not byte-compared this slice. The only shared change is the Norway/Belgium route arrays in the config, and GP-1 passed.

## Next task (suggested)

- The GP slices still open (GP-6 policy, GP-7 funding, GP-9 monitoring) need region sources from local collaborators or the owner. Agent-only follow-ups: carry author IDs in the region `works_detail` so table links match by ID (GP-8b follow-up); per-region feed or SEO pages (rest of GP-10). Re-read TODO and owner priorities before choosing.

## Gotchas the next agent must know

- `check_public_text.py` flags the `import {mountExperts}` code line when it is pointed at region Markdown sources; run it on built HTML, as CI does.
- Python `write_text` on this Windows checkout writes CRLF; write bytes or strip `` before staging.

## Needs owner input

- No new items. The existing items in [HUMAN_TASKS.md](HUMAN_TASKS.md) still stand (H39, H28, optional H58; H64 deferred).

## Files that are large or unsafe to read whole

- `site/data/`: use the specific region payload or builder `--check`.
