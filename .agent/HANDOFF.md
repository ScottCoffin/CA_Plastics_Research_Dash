# Handoff — 2026-11-29 — Codex-first run: harmonize, global authors, R2 tiers, country rollout

## Done (all pushed, CI green unless noted)

- SITE-HARMONIZE slices 1-33 except 34 (retire the compatibility stylesheet) and 35 (GP-1 visual baseline, needs owner sign-off of California before/after visuals). Axe baseline is empty; `check_a11y.py` confirms new violations on a second pass and serves R2-tier data locally.
- GX-1..GX-5 done: global author records (43,259), shards on R2 (`gx3/`), `/author` page, 20,000 static SEO pages built at deploy from R2. GX-6 code done; enrichment fetches running (funders done locally; ORCID 12k+ of 35,612; DataCite queued; Wikidata photos next), then rebuild shards and `publish_r2.py --apply --prefix gx3/`.
- GP-SCALE-3 hosting tiers: pilots on Pages, every other country on R2 (`data.plastiverse.live/regions/<slug>/`); Fiji trial and stage 1 live.
- GP-SCALE-2 rollout: registry generator; stage 1 (20 countries) live; stage 2 (45 countries) batch running; 130 to go. Per stage: `add_registry_countries.py --limit N`, `build_region_batch.py --region ...`, `publish_region_r2.py --region ... --apply`, stage the non-bulky files (skip authors/, institution_works/, work_text/, files > 1 MB), build, GP-1, links, band smoke, axe, clean gate, push.
- AMB-MAIL-STYLE live (H67). AMB-AUTH-PREFETCH built (deploy H68). ALERTS-GLOBAL design waits for H69. UX-17 done. UXD answers applied.

## State of the repo

- Codex worktrees under `C:\codexws\atlas*` (copied node_modules and Observable npm cache; Python via full path with PYTHONPATH). Codex usage can run out (hit once at ~01:40, reset 02:21): fall back to Haiku.
- R2 writes this month: see data/interim/r2_writes.json (11,429 after stage 1; ceiling 800,000).

## Next task (suggested)

- Finish stage 2: verify, publish to R2, stage non-bulky files, gate, push; then stages 3-4 (130 countries); then H70 Worker deploy.
- Finish GX-6 fetches and republish shards. SITE-HARMONIZE 34, then 35 with the owner.

## Gotchas

- Review every Codex diff; reset worktrees only after the base contains prior commits (slice 23 conflict).
- Region batches rewrite generated_at: revert timestamp-only files. Clean checkouts convert unpinned files to CRLF: pin generated copies with .gitattributes.
- Two local-only pytest failures (`test_ambassador_data` network check, `test_bq24_denominators --check`).

## Needs owner input

- H68 (sign-in fix deploy), H69 (Get updates design), H70 (Worker deploy for new countries), SITE-HARMONIZE slice 35 visual sign-off. Existing: H39, H28, H42, optional H58; H64 deferred.
