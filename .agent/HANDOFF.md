# Handoff — 2026-12-10 — Search Console fix, GX-6 privacy, US funding live, region rising

## In progress

- Region rising R2 publish: `py -3.14 scripts/publish_region_r2.py --all --apply` (log `scratch/rising_r2_apply.log`, buffered until the end). Planned 55,810 PUTs across 196 regions. The December R2 write counter read 252,417 at 07:14 UTC and rises about 11k per hour. When it ends:
  - Check `apply rc=0`.
  - Replay with `publish_region_r2.py --all --remote`. It must plan 0 PUTs; the plan takes about 40 minutes.
  - Browser-check one R2 region's Authors page sorted by Rising, for example `/belgium/authors`.
  - Add the result to the GP-SCALE-6 TODO note.
- GX-6 DataCite fetch: `fetch_global_author_enrichment.py --source datacite --max-requests 40000` (log `scratch/gx6_datacite.log`). It is at about 12,100 of 35,600 authors, at 1 per second, and resumes from its cache if restarted. When it ends:
  - Run `build_global_author_shards.py`.
  - Run the leak scans `scratch/gx6_strict_scan.py` and `scratch/gx6_idem_scan.py`; both must show 0 emails.
  - Run `publish_r2.py --dry-run`, then `--apply`, then a replay that plans 0 PUTs.

## Done this session (2026-12-10)

- S3.8 SEO-INDEX (63dfdb558, live): the owner's Search Console "Duplicate without user-selected canonical" and "Soft 404" reports.
  - Top-level pages get self canonicals.
  - These pages are noindex: id-less shells (`/<scope>/institution`, every `expert.html`), every view of the 5 countries with 0 works, and `authors`/`network` of the 40 countries with 0 authors.
  - `sitemap-pages.xml` dropped from 2,167 to 1,410 URLs.
  - The deploy check fails on a noindex sitemap URL.
  - Evidence: `docs/S3_8_VERIFICATION.md`.
- GX-6 privacy (487b4e4c6):
  - A Codex Sol review found emails in ORCID keywords and link labels, and http links.
  - `atlas.ingest.contact_scrub` scrubs at fetch and at build; links are HTTPS only; the photo gate is stricter (268 photos).
  - Republished 2,131 shards; replay planned 0 PUTs; live shards hold 0 emails.
- FUND-GLOBAL 5b (c47f82033, 5b3e984db, live):
  - `/united-states/funding` shows 714 national awards, loading its module from the Pages data folder (no R2 secret needed).
  - The weekly job rebuilds modules, routes and profiles.
  - Sol post-push review: no data-rights finding.
- NET-SCALE menu dismiss (330f93b26): Escape, an outside click, or focus leaving closes the site menu.
- VD-26 small targets (b25701ef0): 24 px targets on Sankey nodes, sidebar links and policy links. Map markers are unchanged, because larger hit areas stole clicks from neighbouring markers.
- GP-SCALE-6 rollout (49ac98b88): all 208 regions rebuilt with rising scores; only the rising fields changed.

## State of the repo

- Worktree folders `C:\codexws\atlas8*`, `atlas9*` and older ones remain as sandbox leftovers; their git registrations are pruned. `gate92`, `gate97` and `atlas96` are still registered and can be removed.
- The owner's local edits to `AGENTS.md` and `CLAUDE.md` stay out of commits.
- Gemini quota is out until about 2026-12-14; route reviews to Codex Sol.

## Next task

1. Finish the two in-progress jobs above.
2. REGION-CAREER batch 7 after the 2026-12-11 00:00 UTC credit reset. Get the due list with `py -3.14 scratch/dec08_career_due.py scratch/career_due_<date>.json`, and check `/rate-limit` first.
3. After H86: the slice 3 live shadow trial. Plan, then baseline, then replay with 0 PUTs.
4. After H88: deploy the Worker (`env -u CLOUDFLARE_API_TOKEN -u CLOUDFLARE_ACCOUNT_ID npx wrangler deploy` from `worker/`), then run a live smoke.
5. After H87: commit the owner's decisions in `curation/grant_relevance.csv`.
6. After the owner validates the Search Console fix (H-item below), revisit QUESTIONS SEO-THIN-REGIONS if soft 404s remain on regions with 1 to 5 works.

## Gotchas

- Python `Path.write_text` on Windows writes CRLF. Pass `newline="\n"` or strip `\r` afterwards.
- Git Bash rewrites a leading `/path` argument into `C:/Program Files/Git/path`. Pass full URLs.
- `publish_region_r2.py` prints nothing until it ends. Watch the counter in `data/interim/r2_writes.json`.

## Needs owner input

- H86 (R2 Actions secrets), H87 (483 award reviews), H88 (parent-region deploy), H39, H28, H42, optional H58.
- Search Console: click "Validate fix" on both reports.
- Optional: delete the Buttondown list and the `BUTTONDOWN_API_KEY` secret.
