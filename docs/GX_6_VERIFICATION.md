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
| DataCite datasets | `--source datacite` | one per ORCID author (35,407 cached responses), finished 2026-12-10 23:36 | 7,592 |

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

## Privacy review and fix (2026-12-10)

- A Codex Sol review of the published enrichment found contact data that the ORCID parser did not
  catch: 4 keywords and 7 link labels holding literal email addresses, 1 obfuscated address in a
  biography, and 2,830 `http://` profile links.
- New `src/atlas/ingest/contact_scrub.py` (`redact_contacts`) replaces email addresses (literal,
  `[at]`/`(at)`, and `name at example dot org` forms) and clear phone numbers with
  `[email removed]`. A plain "at" in a sentence ("works at Stanford. She") and years in parentheses
  ("(2015) 2016-2020") are left alone (tests in `tests/test_contact_scrub.py`).
- The scrubber runs on every ORCID, DataCite and funder string at fetch time and again in
  `build_global_author_shards.py`, which also refuses to write a shard with a literal email.
  Links must be HTTPS; the front end builds ORCID links only from a validated iD.
- Photos are re-gated: an exact licence allowlist, a Commons `/wiki/File:` source, a Wikimedia
  thumbnail host, a named credit for BY and BY-SA, and a surname plus given-initial name match.
  273 photos became 268.
- Rebuilt shards, scanned offline: 0 literal or bracket-obfuscated emails; every string is a fixed
  point of the scrubber except one HTML-entity unescape; all profile links, photo URLs and sources
  are HTTPS. Markers: 98 biographies, 4 keywords, 6 link labels.
- Publish: 2,131 PUTs (2,130 shards), 163,198,710 bytes; replay planned 0 PUTs. Eight live shards
  that hold a marker were fetched from `data.plastiverse.live`: 0 email addresses.

## DataCite closure (checked 2026-12-12)

- The fetch finished with exit 0 on 2026-12-10. The shards built on 2026-12-11 already include it: 7,592 of 43,259
  authors list at least one dataset.
- `publish_r2.py --prefix gx3/` plans 0 PUTs, and five sampled live shards hold the same number of datasets as the
  local ones.
- The profile shards contain 0 email addresses and 0 `http:` links.
- Live author A5090512845 shows its Datasets section at 1440 and 390 px with no page errors and no horizontal
  overflow (five entries from six records; the page merges duplicates).
