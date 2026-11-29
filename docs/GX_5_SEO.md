# GX-5 global author SEO

The local build selects up to 20,000 authors with three or more works. It sorts by
works matching the global plastics query, total OpenAlex career citations
(`cited_by_count`), most recent year in the query corpus, then compact author ID
in lexicographic order. Counts and years sort descending, with missing citations
and years treated as zero. The build reads `curation/suppressions.csv` before
ranking so the next eligible author can fill a vacated spot. Deploy checks the
current list again to honor author and work suppressions added since publishing.

The ranked index is `gx3/seo/manifest.json`. Up to 20 JSON bundles under
`gx3/seo/authors/` carry only the fields used for SEO, including at most three
works per author. They reuse the GX-3 publisher's manifest and object-key format
under a separate prefix. A deploy needs one manifest GET and one GET per bundle
containing eligible authors, up to 21 total with 20,000 profiles. Fetching the
original hash shards for that many IDs would touch about 4,065 of 4,096 shards
assuming uniform hashing. The bundles also omit browser-only details, so deploy
does not need the local partition or the full 312 MB GX-3 export.

`/authors/<id>/` has a self-canonical URL, Person JSON-LD and the shared
`pv-profile.css`. It links to the interactive `/author#author=<id>` route, which
keeps its `noindex` directive. The global pages use their own directory and
`sitemap-authors-<n>.xml` files with up to 10,000 URLs each. The root sitemap
index lists these alongside the California and site sitemaps. Deploy runs after
Framework assembly so the interactive links have a destination. If any needed
R2 object is missing, unreachable or fails its manifest checksum, the builder
logs a warning and deploys without GX-5 pages or sitemap entries. California
pages and child sitemaps are preserved.

## Measured offline

A synthetic build with 20,000 eleven-character IDs, two affiliations, five
topics and three works with DOI links per author wrote 58,780,220 bytes of HTML
and child sitemaps, plus a 296-byte sitemap index. It consumed 22,743,371 bytes
of uncompressed JSON in 21 object reads. The GX-5 files added about 59 MB
(5.9% of the 1 GB Pages budget). For context, the checkout's tracked `site/`
files total 137,791,674 bytes before Framework assembly and deploy-only pages.
The CLI reports the actual page count, bytes and object reads for each build.

## Publish before the first deploy

Run from the repository root with the existing GX-3 shards and their matching
`author_records.parquet` in `data/processed/global/`. Refresh the GX-3 build
first if those inputs are from different snapshots. Use the same commands to
update the SEO snapshot.

```powershell
py -3.14 scripts/build_global_author_shards.py --seo-only
py -3.14 scripts/publish_r2.py --apply --shards data/processed/global/author_seo_shards --prefix gx3/seo/
```

To measure the real output offline before publishing, render to an ignored
preview directory.

```powershell
py -3.14 scripts/build_global_seo_pages.py --site scratch/gx5-preview --local-shards data/processed/global/author_seo_shards
```
