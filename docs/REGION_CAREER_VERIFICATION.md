# REGION-CAREER verification

Career start years for non-California regions come from
`scripts/fetch_region_author_metrics.py --career` (one OpenAlex `group_by=publication_year`
request per author, 1 credit each, 180-day refresh) into the ignored cache
`data/interim/region_author_metrics.json`, then `scripts/build_region_batch.py` rebuilds the
regions. Pages-tier regions commit `site/data/<slug>/`; R2-tier regions publish with
`scripts/publish_region_r2.py --region <slug> --apply`.

## Norway (2026-12-02)

Published with OWNER-FIXES. 389 of 1,458 profiles were early-career matches at the time.

## Kenya and Costa Rica (fetched 2026-12-07, released 2026-12-08)

- Fetch: 107 credits for 121 profiles. Every profile has a known first year: Kenya has 99 known years
  and 44 early-career matches, Costa Rica has 22 and 13.
- Author membership is unchanged against the live exports (99 and 22 IDs). No timestamp-only
  churn was staged. 103 tracked files changed: Kenya `authors/` (95), `views/` (6) and
  `index.json`, plus Costa Rica `index.json`.
- Gate: lint, format, compileall and `git diff --check` passed in main. The isolated worktree
  (HEAD 4e05a9f4a plus the identical patch) passed links, the four add-on scaffolds and all 4,546
  tests. The two tests that failed there failed only because of the chosen `--basetemp`, and
  both passed on rerun (see LESSONS, 2026-12-08). The earlier "stall at 80%" was the slow tail.
  The full suite took 10.5 minutes, with the slowest tests at 104 s (ambassador Worker suite),
  79 s (fixture rebuild) and 44 s (privacy scan).
- R2: the Costa Rica plan was 29 PUTs and 213,936 bytes, matching the December 7 receipt. Apply
  made 29 PUTs, and the replay plan shows 0.
- Live browser check after Pages run 47978629187 (`#early=1` on `/<slug>/authors` at 1440 and 390 px,
  `scratch/dec08_career_browser.py`): Kenya shows "44 of 99 authors" (before the release:
  "1 of 99") and Costa Rica shows "13 of 22". There was no "not loaded" panel, no request or page
  errors and no horizontal overflow at either width.

## Batch 1 fetch (2026-12-08)

- Free `/rate-limit` before the fetch showed 10,000 credits remaining. The run was capped at 4,600
  credits so that the daily CI ingest keeps its share.
- 114 regions were chosen smallest-first so that each one finishes completely. The fetch spent
  4,475 credits. Distinct due profiles fell from 73,483 to 69,010, and 162 of 208 regions are now
  complete. Bulgaria keeps 2 due IDs, which most likely have no first year in OpenAlex; those
  stay due by rule.

## Batch 1 release (2026-12-08)

- Rebuild: `build_region_batch.py` in five parts of 25 regions, each exit 0 (about 4.1 h in total).
  456 timestamp-only files (`topics_timeseries`, `topic_bursts`, `ambassador_cases`,
  `ambassador_institutions`) were reverted, and every one had only a `generated_at` change.
- Author membership is unchanged in all 114 regions (4,622 profiles). 4,620 have a known first
  publication year and 1,814 match the early-career filter.
- Pages tier: Iceland, Fiji, Laos and Bhutan (`index.json`, `authors/` and `views/` files).
  R2 tier: the other 110 regions, where a remote plan of 5,335 PUTs was applied as
  5,335 PUTs and the replay plan shows 0. Their tracked `index.json` files are in the commit.
- Gate: links and `git diff --check` passed, and the isolated worktree (HEAD 50d792541 plus the
  identical patch) passed 4,582 tests.
- Live, after Pages run for 288d68b39 (`scratch/dec08_career_browser.py`, `#early=1` at 1440 and
  390 px): Iceland 9 of 36 and Fiji 11 of 23 (Pages), Albania 5 of 15, Serbia 58 of 188, Chile 74 of 240
  and New Zealand 52 of 212 (R2). Every count matches the released `index.json`, with no "not loaded"
  panel, no request or page errors and no horizontal overflow.

## Batch 2 (2026-12-08)

- Fetch: 1,887 credits for Bulgaria, the Philippines, Romania, Ireland, Argentina, Finland and Egypt
  (the free `/rate-limit` showed 5,461 credits left).
- Bulgaria's last 2 due IDs have no first year in OpenAlex, so its export did not change. The
  other six regions rebuilt with no change in author membership: 1,960 profiles, all with a
  first year, 744 of them early-career. 28 timestamp-only files were reverted.
- R2: a plan of 2,015 PUTs was applied as 2,015 PUTs, and the replay plan shows 0.
- Live, after Pages run 48030875847 (`#early=1` at 1440 and 390 px): the Philippines shows 186 of 267, Egypt
  182 of 398, Ireland 95 of 315, Romania 81 of 290, Finland 113 of 387 and Argentina 87 of 303. Every count
  matches, with no errors and no horizontal overflow.

## Batch 3 (2026-12-09)

- Fetch: 2,361 credits for Czechia, Vietnam, South Africa, Singapore, Denmark and Hong Kong (the free
  `/rate-limit` showed 10,000 credits left on each key before the run).
- Rebuild: `build_region_batch.py --jobs 3` (the new parallel mode) finished all six regions in 255 s, exit 0.
  24 timestamp-only files were reverted. Author membership is unchanged: 2,541 profiles, all with a first
  year, 906 early-career (Czechia 127 of 417, Vietnam 224 of 404, South Africa 149 of 423, Singapore 133 of
  403, Denmark 140 of 481, Hong Kong 133 of 413).
- R2: a plan of 2,545 PUTs was applied as 2,545 PUTs, and the replay plan shows 0. The five tracked
  `index.json` files are in the commit (Denmark's is R2-only).
- Live, after Pages run 48247135519 for 072a0a95d (`scratch/dec08_career_browser.py`, `#early=1` at 1440 and
  390 px): all six regions show the expected early-career counts, with no "not loaded" panel, no errors and no
  horizontal overflow.

## Batch 4 (2026-12-09)

- Fetch: 2,224 credits for Switzerland, Taiwan, Sweden, Austria and Saudi Arabia (7,639 credits left on the
  primary key before the run; about half the day stays free for CI).
- Rebuild: `build_region_batch.py --jobs 3` in 203 s, exit 0; 20 timestamp-only files reverted. 2,418
  profiles, all with a first year, 798 early-career (Switzerland 151 of 439, Taiwan 149 of 449, Sweden 116 of
  496, Austria 210 of 513, Saudi Arabia 172 of 521). Membership is unchanged in the three regions with tracked
  `index.json` files (Sweden and Saudi Arabia are R2-only).
- R2: a plan of 2,426 PUTs was applied as 2,426 PUTs, and the replay plan shows 0.
- Live, after the Pages run for 2e1246055 (`#early=1` at 1440 and 390 px): all five regions show the expected
  early-career counts, with no errors and no horizontal overflow.

## Batch 5 (2026-12-09)

- Fetch: 2,765 credits for Greece, Belgium, Russia, Nigeria and Bangladesh (the free `/rate-limit` showed 5,415
  credits left at 19:45 UTC, after the day's scheduled ingest; nothing else spends credits before the 00:00 UTC
  reset).
- Rebuild: `build_region_batch.py --jobs 3` in 171 s, exit 0; 20 timestamp-only files reverted. 3,011 profiles,
  all with a first year, 1,244 early-career (Greece 162 of 504, Belgium 217 of 680, Russia 197 of 614, Nigeria
  330 of 606, Bangladesh 338 of 607). Belgium is Pages-tier (676 author files in the commit); Greece's tracked
  `index.json` is in the commit; the other three are R2-only.
- R2: a plan of 2,386 PUTs (Greece, Russia, Nigeria, Bangladesh) was applied as 2,386 PUTs, and the replay plan
  shows 0.
- Live, after Pages run 48402430726 for 0ba6fed46 (`scratch/dec08_career_browser.py`, `#early=1` at 1440 and
  390 px): all five regions show the expected early-career counts, with no "not loaded" panel, no errors and no
  horizontal overflow. CI 48402430948 passed.

## Batch 6 (2026-12-10)

- Fetch: 4,156 credits for Mexico, Pakistan, Thailand, Iran, Türkiye and Poland, starting just after the 00:00 UTC
  reset (10,000 available; 5,844 left for CI). One OpenAlex 504 gateway timeout stopped the first run with 69
  profiles still due; the rerun finished them (69 credits). Pakistan keeps 1 profile with no first year.
- Rebuild: `build_region_batch.py --jobs 3`, exit 0. 4,393 profiles, 4,392 with a first year, 1,443 early-career
  (Mexico 196 of 621, Pakistan 256 of 635, Thailand 294 of 786, Iran 223 of 705, Türkiye 219 of 745, Poland 255
  of 901). Thailand is Pages-tier (its author files are in the commit); the other five are R2-only.
- Timestamp-only files were first found with `git diff -I '"generated_at"'`, which wrongly reverted Thailand's
  one-line `index.json`; the batch verifier caught the mismatch, Thailand was rebuilt, and timestamp-only files
  are now found by comparing parsed JSON without `generated_at` (LESSONS 2026-12-10).
- R2: a plan of 3,726 PUTs (Mexico, Pakistan, Iran, Türkiye, Poland) was applied as 3,726 PUTs, and the replay plan
  shows 0. 189 of 208 regions now have complete career caches.
- Live, after Pages run 48447004724 for 80d60eccf (`scratch/dec08_career_browser.py`, `#early=1` at 1440 and
  390 px): all six regions show the expected early-career counts, with no "not loaded" panel, no errors and no
  horizontal overflow.

## Batch 7 (2026-12-11)

- Fetch: 5,345 credits for the Netherlands, Portugal, Canada, Malaysia and Australia, in one run with no errors
  (exit 0). The cache now holds 25,843 authors.
- `--backfill-series` is a no-op here: no row in `data/interim/region_author_metrics.json` keeps `counts_by_year`
  (0 of 25,843). Region rising scores come from the local partition, so nothing on the site depends on it.
  Follow-up: stop the flag from forcing refetches that are never stored.
- Rebuild: `build_region_batch.py --jobs 3` in 197 s, exit 0. 25 timestamp-only files were reverted (compared
  as parsed JSON without `generated_at`). The only tracked change is each region's `search_index.json`, whose
  author links move to `author#author=<id>&scope=<slug>` (AUTHOR-PROFILE-ONE). All five regions are R2-only.
- Verifier (`scratch/check_region_career_batch.py`), with a first year / profiles and the early-career count:

  | Region | With a first year / profiles | Early-career |
  |---|---|---|
  | Netherlands | 1,003 / 1,003 | 348 |
  | Portugal | 918 / 919 | 218 |
  | Canada | 1,357 / 1,357 | 522 |
  | Malaysia | 1,323 / 1,323 | 426 |
  | Australia | 1,404 / 1,405 | 387 |

  In total, 6,005 of 6,007 profiles have a first year and 1,901 are early-career.
- R2: a plan of 5,568 PUTs was applied as 5,568 PUTs, and the replay plan shows 0.
- Coverage: 196 of 208 regions are complete. Australia, Portugal, Pakistan and Bulgaria still carry 1-2 profiles
  that OpenAlex gives no first year for. Twelve large countries remain: France 1,642 profiles due, Japan 1,787,
  Brazil 1,801, the United Kingdom 1,856, Spain 2,121, South Korea 2,124, Germany 2,195, Indonesia 2,988,
  Italy 3,772, India 4,459, the United States 5,793 and China 20,548.
- Live, R2 data (`scratch/dec08_career_browser.py`, `#early=1` at 1440 and 390 px): all five regions show the
  expected early-career counts, with no "not loaded" panel, no errors and no horizontal overflow.

## Batch 8 and the yearly series (2026-12-12)

- Fetch: yearly citation counts for the cached authors cost 757 credits in two runs; France, Japan and Brazil cost
  5,218 credits. Of the 5,831 authors in this step, 18 have no yearly series in OpenAlex. Together with two daily
  ingests (about 4,000 credits) this used the whole 10,000-credit day by 04:40 UTC. The second ingest still finished
  with status `ok`. Later batches should stay under about 4,000 credits on a day with a manual ingest run.
- Rebuild: all 208 regions with `build_region_batch.py --jobs 2` in 97 minutes, exit 0. Reverted as no real change:
  1,039 files that differed only in `generated_at` and 147 bundle manifests that differed only in gzip size (the
  compressed size depends on the platform's zlib).
- Early-career authors / profiles: France 482 of 1,854, Japan 385 of 1,881, Brazil 749 of 2,117. Citation counts and
  h-index values were also filled in for 133 countries whose files predated the cache.
- R2: 80,470 PUTs across 196 regions (85 minutes), and the replay plan shows 0.
- Live (`scratch/dec08_career_browser.py`, `#early=1` at 1440 and 390 px): the three regions and Kenya show the
  expected early-career counts with no errors. Author profiles opened from France, Brazil and Afghanistan show the
  citations-by-year chart, and their R2 files hold 7 to 10 yearly values.
- Coverage: 199 of 208 regions are complete. Next: United Kingdom, Spain, South Korea, Germany, Indonesia, Italy,
  India, the United States and China.
