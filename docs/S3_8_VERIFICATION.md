# S3.8 verification: search-engine findability

## What was built

- `src/atlas/build/seo.py`: stdlib builder. Writes one static page per expert in
  `site/data/index.json` (`site/experts/<id>/index.html`), one per California-connected
  institution with works (`site/institutions/<id>/index.html`), and `site/sitemap.xml`
  (index) with `sitemap-pages.xml`, `sitemap-experts.xml` and `sitemap-institutions.xml`.
- `scripts/build_seo_pages.py --site site [--base https://plastiverse.live]`: CLI wrapper.
- `scripts/check_s3_8.py --site site`: validates `robots.txt`, the sitemaps (well-formed,
  absolute https `<loc>` under the base, at most 50,000 URLs per file), at least 20 sampled
  expert pages and every institution page (one `<title>`, meta description, canonical,
  one parseable JSON-LD block of the right `@type`, no email-like strings, no "abstract"
  text). Exits 1 with messages on failure.
- `site/robots.txt` (allow all crawlers; sitemap reference) and `site/llms.txt`.
- `site/index.html` `<head>` only: canonical, Open Graph tags and a JSON-LD `@graph`
  (WebSite and Dataset, licence CC BY 4.0, DOI 10.5281/zenodo.24124016).
- `.github/workflows/build_deploy.yml`: one best-effort step "Build SEO pages" after
  "Build digest feed".
- `.gitignore`: `site/experts/`, `site/institutions/`, `site/sitemap*.xml` (deploy-only).

Pages are generated at deploy time and not committed. Expert pages use only public
fields (names, affiliations, counts, topic labels, DOI and ORCID links). Abstracts and
contact fields are never copied. Every data string is HTML-escaped. JSON-LD escapes
`<`, `>` and `&`. IDs must match `^[A-Za-z0-9_-]+$` or the record is skipped.

## Checks run

| Command | Result |
|---|---|
| `py -3.14 -m pytest -q tests/test_seo_s3_8.py` | 10 passed |
| `py -3.14 scripts/build_seo_pages.py --site site` | exit 0: 2,614 expert pages, 206 institution pages, 2,831 sitemap URLs, 10,042,025 bytes written (pages and sitemaps) |
| `py -3.14 scripts/check_s3_8.py --site site` | exit 0: `ok`, 25 expert pages sampled of 2,614, 206 institution pages checked |
| `py -3.14 scripts/check_s3_2.py` | exit 0 (S3.2 shell acceptance passed) |
| `py -3.14 -m ruff check src scripts tests` | All checks passed |
| `py -3.14 -m ruff format --check` (4 new Python files) | already formatted |
| `py -3.14 scripts/check_doc_links.py` | exit 0 |
| `git diff --check` (edited tracked files) | clean |

The generated `site/experts`, `site/institutions` and `site/sitemap*.xml` were deleted
after the run, as the deploy-only design requires.

## Assumptions

- `/grants.html` and `/feed.xml` are excluded from the sitemap. The brief's list was
  ambiguous on `/grants.html`; the default is excluded.
- Institution pages are written only when `ca_flag` is true and `work_count` is above
  zero (206 of 211 CA-flagged institutions). Top-expert links appear only for IDs present
  in the expert index, so no link points to a missing page.
- The `<lastmod>` value comes from `build_metadata.json` `generated_at` (2026-11-13).
  It is omitted if that file is missing.
- Stale generated pages are not removed by the builder. CI builds from a fresh checkout,
  so this is harmless there.

## Owner actions

1. AI crawler decision (S3.8-AI): answered 2026-11-13, allow. Since 2026-11-14 `robots.txt` names
   the AI crawlers (GPTBot, ClaudeBot, Google-Extended, CCBot, PerplexityBot and others) with
   `Allow: /`, and `check_s3_8.py` fails on any `Disallow` or a missing AI crawler. Sitemap page
   URLs and llms.txt moved to the root routes when the Framework app became the root (H16).
2. Google Search Console: done 2026-11-13 (owner reports the property verified and
   `https://plastiverse.live/sitemap.xml` submitted). Still to confirm: the sitemap
   status reads Success. Bing Webmaster Tools: open (H20b, optional).
3. Run the Rich Results test on one expert page (for example `/experts/A5000014168/`)
   to check the Person JSON-LD. Open (H20b).
4. Done 2026-11-13 (agent check): `https://plastiverse.live/robots.txt`,
   `sitemap.xml`, `sitemap-pages.xml`, `sitemap-experts.xml` and
   `sitemap-institutions.xml` all return 200.

## SEO-INDEX: Search Console "Duplicate without user-selected canonical" and "Soft 404" (2026-12-10)

The owner reported both Search Console statuses. A live probe of `https://plastiverse.live` found:

- No canonical on the top-level pages `/explore`, `/about`, `/methods`, `/glossary` and `/groups`.
  GitHub Pages also serves each one as `/<page>.html`, so Google saw two copies with no
  declared canonical. `/funding` already had one. `/california/expert` (the interactive
  profile, which needs an id) had neither a canonical nor noindex.
- `sitemap-pages.xml` (2,167 URLs) listed `/<scope>/search` and `/<scope>/glossary`, both
  already `noindex`, and `/<scope>/institution`, an id-driven detail shell that renders empty
  without an id.
- 5 countries with 0 works (for example `/south-sudan/`) served about 10 indexable pages
  each, reading "No works" or "No authors". 40 more countries with 0 authors served "No
  authors" on `/authors` and `/network`.

Fix (Codex Luna, atlas95; lead review and one fix to the deploy check's root URL mapping):

- `framework/scripts/postbuild.mjs`:
  - Every top-level page without noindex gets a self canonical.
  - A country with `works == 0` gets `noindex` on every view.
  - A country with `authors == 0` gets `noindex` on `authors` and `network`.
  - A missing count is never treated as empty.
- `[scope]/institution.md` and `site/california/expert.html` (copied to every region by
  `build_region_profiles.py`) are `noindex`.
- `src/atlas/build/seo.py`:
  - The page sitemap drops `institution`, `search` and `glossary`.
  - It drops every view of a 0-work country, and `authors`/`network` of a 0-author country.
  - It adds `/glossary` and `/groups`.
- `.github/workflows/build_deploy.yml` fails the deploy if any sitemap URL's built HTML is
  `noindex` or missing.
- Checked in the built output: canonicals on the top-level pages; `noindex` on
  `/south-sudan/*`, `/seychelles/authors` and `/seychelles/network`, `/cyprus/institution`
  and every `expert.html`. Full gate 4,834 passed.

Owner follow-up: after the deploy, in Search Console use "Validate fix" on both reports.
Pages Google already chose to drop will show as "Excluded by noindex", which is expected.
