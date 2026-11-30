# Handoff — 2026-11-29 (evening) — Evidence-map scopes, global network, stage 2 live

## Done this session (all pushed; hosted CI green unless noted)

- GP-SCALE-2 stage 2 live: 45 more countries (Botswana..Georgia, incl. China, Brazil, Canada); 78 region pages; data on R2 (stage 2: 36,634 objects) plus paged `views/` for every R2 region (2,037 objects). R2 writes this month: see `data/interim/r2_writes.json` (about 77k of the 800k ceiling). Ambassadors open for all 78 regions (Worker 4851cf94 deployed under H68/H70).
- ADR-EVIDENCE-MAP-SCOPES-2026-11-29 (H72): the product is a living evidence map with scopes. Built: EM-SCOPE-1 phase 1 data diet (China Authors 31 MB -> 1 MB), EM-SCOPE-2 flagged new rows (#new=1), EM-SCOPE-3 phase 1 scope shell on every region page and California (H75 approved with conditions), SITE-GLOBAL-LENS global /about, /methods, /glossary and evidence-map wording (H74), SITE-HARMONIZE closed (H71).
- NET-SCALE (a)-(d): global author graph opens on a continent-laid-out community map; bridge authors ranked by shared works abroad; Focus view coloured by community; re-draw, drag, full screen and silo search; zIndex fix; community-aware global layout (`docs/NETWORK_BUILD.md` 16b).
- Cloudflare edge cache on the data host (H73, Edge TTL respects origin).
- Fixes: R2 publisher retries dropped connections; GX-6 fetch retries; check_a11y summarises in-page; regions.json keeps committed counts in clean checkouts; tests create the gitignored `framework/src/components/shared/` copies (tests/conftest.py; hosted CI had failed on 654371502 for this).

## State of the repo

- Main is clean (`git status` empty). R2-tier bulky region data (about 51,000 files) is local only and ignored by the committed, generated `site/data/.gitignore` (`scripts/write_r2_gitignore.py`, rerun by the region batch). Stale Codex worktree copies were removed; `scratch/cg10_gate/.pytest_cache` is a locked empty leftover (harmless).
- Codex is out of credits until Dec 1 2026 17:00; Claude workers: Haiku by default, Sonnet only for demanding work (memory `route-workers-by-runtime`). Max 3 concurrent subagents.
- Worktrees `C:\codexws\atlas*` hold no unmerged work after this session unless noted below.
- GX-6 enrichment: funders and ORCID complete (34,577 cached); DataCite partial (6,609 cached), resumable: `py -3.14 scripts/fetch_global_author_enrichment.py --source datacite --max-requests 36000`, then `--source wikidata`, then rebuild shards (`build_global_author_shards.py --raw-dir data/raw/openalex_global --enrichment data/interim/global_enrichment/authors.json`) and `publish_r2.py --apply --prefix gx3/`.

## Next tasks (suggested order)

0. EXPLORE-REGION-LINKS (owner found it 2026-11-29; first, size S): Explore's country tabs still show the old three-country preview notice instead of linking to the 78 live region pages.
1. EM-SCOPE-3 phase 2 is merged (clickable topic/type/matrix tags and journal filter in every evidence table, region author rows without California-only text, Years-covered tile). The Kenya Authors 404 seen once did not reproduce in Playwright at 1440/390 (logged as not reproduced). Next: parameterised routes and continent/world scopes.
2. GP-SCALE-2 stages 3-4 (about 130 countries; hold the five largest until checked: United States, India, Japan, Germany, United Kingdom) — per stage: `add_registry_countries.py --limit N`, `build_region_batch.py`, `build_scope_payloads.py`, `publish_region_r2.py --apply`, stage non-bulky files (budget limit 1,000,000 bytes), gates, Worker deploy (H70 standing approval), `deployed_regions.json`.
3. EM-SCOPE-1 next: Evidence detail on demand + CI payload budget step. NET-SCALE polish: label overlap in dense clumps, phone label clipping.
4. GX-6 finish (above). EM-WORDING leftovers (region templates, PRODUCT.md/DESIGN.md).

## Gotchas

- Push races the daily ingest bot: fetch and merge `origin/main` (bot touches data only) before pushing.
- Clean-worktree gate (`scratch/gate.sh`) now runs tests before the build, as CI does.
- Region batch stages: unstage any file over 1,000,000 bytes for R2-tier regions (`check_region_git_budget.py`).
- Two local-only pytest failures (`test_ambassador_data` network check, `test_bq24_denominators --check`).

## Needs owner input

- H69 (revised Get updates design, prototype ready). Existing: H39, H28, H42, optional H58; H64 deferred.
