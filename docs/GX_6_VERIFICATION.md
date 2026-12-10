# GX-6 verification: free author enrichment on the global profiles

GX-6 adds free enrichment to the GX-3 global author profiles (43,259 authors with three or more
plastics works). Four sources feed it; each one is cached under the ignored
`data/interim/global_enrichment/` folder and merged into the profile shards by
`scripts/build_global_author_shards.py --enrichment`.

| Source | Command | Requests (this round) | Authors enriched |
|---|---|---|---|
| ORCID public profiles (bio, links) | `fetch_global_author_enrichment.py --source orcid` | 830 on 2026-12-10 (the rest cached on 2026-11-29) | 35,596 of 35,612 with an ORCID |
| OpenAlex funder acknowledgements | `--source funders` (local raw pages only) | 0 | 32,524 |
| Wikidata and Wikimedia Commons photos | `--source wikidata` | 321 (200 ORCIDs per SPARQL query) | 273 usable photos |
| DataCite datasets | `--source datacite` | running (one request per second, about 29,000 left on 2026-12-10) | 1,661 so far |

## Photo rules

- A photo is shown only when its licence is open, the Wikidata name matches the author, and a
  thumbnail exists (`wikidata_photos.is_usable`; owner answer GX-PHOTOS, 2026-11-18).
- All 273 are HTTPS Wikimedia files: CC BY-SA 4.0 (176), CC BY-SA 3.0 (22), CC BY 4.0 (16),
  CC0 (15), CC BY 3.0 (14), CC BY 2.0 (10), CC BY-SA 2.0 (9), public domain (6), others.
- The credit names the photographer (Commons `Artist`) first, then the Commons `Credit` field, then
  "Wikimedia Commons contributor", the same order as `scripts/build_author_photos.py`. The first
  publish used `Credit` first, and 143 captions read only "Own work"; this was fixed and republished
  the same day (272 of 273 now name a person; one falls back).

## Publish (2026-12-10)

- `publish_r2.py --apply --prefix gx3/`: 4,097 PUTs (all 4,096 profile shards plus the manifest),
  290,186,531 bytes; then the credit fix, 254 PUTs (253 shards). A replay planned 0 PUTs both times.
- Live check, `https://plastiverse.live/author?author=A5003293083` at 1440 and 390 px: photo loads with
  licence and link, datasets and funders listed, no horizontal overflow, 0 console errors.
- The R2 custom domain caches shards for up to an hour (`max-age=3600`), so a browser can see the
  previous shard for up to an hour after a publish; a plain fetch right after the publish already
  returned the new credit.

## Still to do

- Let the DataCite fetch finish, rebuild the shards and publish again (only changed shards upload).
