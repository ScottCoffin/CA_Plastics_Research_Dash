# Generated data and Git: decision for RV-2.1

## Result, 2026-12-14: measured again, and the plan changed

Owner answers (H96): weekly citation counts **yes**; private archives after a small trial **yes**. Work on both showed that the
growth figures in the brief below are too high. They came from commits that Git had not packed well yet (the same daily commit measured
13.9 MB as fetched and 6.8 MB after a full repack). `scripts/git_growth_report.py` now measures new blobs per path group and week; run it on a
repacked copy (`git clone --bare --no-local . X.git && git -C X.git repack -adf --window=15 --depth=50`, then `--repo X.git`).

| Packed growth, MB | Week 48 | Week 49 | Week 50 |
| --- | ---: | ---: | ---: |
| Country folders | 14.7 | 29.1 | 13.8 |
| `data/interim` (raw store; left Git on 12-13) | 11.5 | 8.2 | 9.0 |
| `data/processed` | 8.3 | 6.8 | 4.3 |
| Global files | 8.9 | 0.2 | 7.1 |
| California, all folders | 2.5 | 3.2 | 7.3 |
| Code and docs | 6.5 | 0.6 | 3.3 |
| **All** | **52.4** | **48.2** | **44.6** |

- The whole history is 261 MB when packed well; GitHub reports 369 MB. Growth was about 48 MB a week, not 80. The raw store and the laptop
  region releases, which made up much of it, have ended. An ordinary daily commit adds about 2 to 3 MB and the first cloud release added 13 MB, so the
  **estimate** from here on is 25 to 35 MB a week, and GitHub's 1 GB advice is about 18 to 25 weeks away (April to June 2027).
- **Step 2 is built, in a simpler form than the candidate rule below.** The daily job fetches the citation record of everyone once a week and, on other days,
  only of new authors and authors with a new paper (`fetch_author_metrics.py --metrics-max-age-days 7`). All pages read that one record, so the author
  page, the lists and the institution pages always show the same number; a filter on written files would have let them disagree. Affiliations come
  from the same record and follow the same rhythm. 1,298 of the 1,532 author files in the commit of 12-14 changed only in career citations and would
  not have been written. The saving is about 2 to 3 MB a week, not 27; fewer changed files also make the daily commit readable.
- **Step 3, the trial, passed.** `scripts/derived_archive.py` packed the 2,723 author files into one 5.3 MB archive with the same bytes on Python 3.11 and 3.14,
  uploaded it in 7 s and restored it byte for byte in 1.3 s. A wrong size or a missing object stops with an error and leaves the old folder alone.
  The trial object was deleted afterwards.
- **Step 4, the move, waits.** The California folders are only 3 to 7 MB a week of the growth, and the move would make every build, test run and
  Dependabot pull request depend on private storage. Measure four ordinary weeks first (next reading 2027-01-11). Move files only if growth stays above
  40 MB a week, and start with the largest group at that time, probably the country folders, not California.

The brief below is kept as written on 2026-12-13.

**Decision brief, 2026-12-13.** This is a design, not an approved migration. Sizes below are decimal MB/GB unless marked otherwise. Git is 360 MB today; deleting tracked files in a future commit will **not** erase their old versions. The raw OpenAlex paper store has already moved to private R2: `scripts/raw_store.py` keeps a small, checked pointer in Git and verifies the downloaded object's hash and size. No history rewrite is proposed here.

## What changed in a normal daily ingest

I compared JSON values in the consecutive author-changing ingest snapshots `4fc04247a` (12 Dec) and `275aca349` (13 Dec), field by field, for every changed `site/data/california/authors/*.json`. There were 2,350 changed paths: 2,342 modified, 6 added, 2 removed. Shares below use the 2,342 modified files; categories with overlapping fields are explicitly noted.

| Finding | Files | Share of modified | Meaning |
| --- | ---: | ---: | --- |
| Only citations and derived citation metrics changed | 1,830 | 78.1% | `plastic_citations` changed in 1,801 files, yearly plastic citations in 1,795, `cited_by_count` in 1,578; rising scores/percentiles and sometimes h-index or m-quotient followed. These are real count updates, not new papers. |
| Another field changed (often alongside citations) | 512 | 21.9% | 297 changed `plastic_works_count`, 241 changed a work's `last_updated`; these sets overlap. Only 2 showed a title or work-membership change by this comparison; 26 showed affiliation data changes. Other work metadata changed in tens of files. |
| Timestamp alone beyond any citation fields | 146 | 6.2% | A source update date changed without other substantive fields. The 241 timestamp cases include these 146. |
| Work order changed with the same IDs | 1 | 0.04% | Ordering noise is negligible here. No broad rounding or serialization-only wave was found. |

The 297 `plastic_works_count` changes need a semantic audit before they can be called noise or skipped: the field changes what readers see even when the author's local work list did not gain a paper. This comparison cannot prove the underlying OpenAlex record is correct. It does show that new papers are not the main cause of the 2,348 author files cited in the daily commit. The slight count difference is the chosen pair's 2,350 paths versus the earlier 2,348-file measurement.

**Candidate rule:** during six daily builds, write an author file only if a noncitation field changed; on the seventh, write citation changes too. Include all citation-derived fields (yearly series, ranking, h-index and m-quotient) in the weekly refresh so the file stays internally consistent. Against this day, the rule avoids 1,830/2,342 modified blobs (78.1%) on six days. At the measured 5.7 MB compressed author contribution per day, the **estimate** is 5.7 × 0.781 × 6 = **26.7 MB less Git growth per week**; actual compressed delta may differ because files have unequal sizes. A reader could see citation totals, yearly bars, rankings and h-index up to six days behind; new works and noncitation corrections would still appear daily. A timestamp-only suppression might save more, but must preserve audit provenance elsewhere. Never suppress a real work/count change solely to reduce Git size.

## What is tracked now

Current logical bytes come from `git ls-tree -r -l HEAD`; they are **snapshot sizes**, not the bytes added to the compressed Git history. Weekly growth is an estimate from the measured 80 MB/week repository slope, the 13.9 MB daily commit, and the 15.5 MB weekly release. Paths may share a source and should not be summed as independent growth predictions.

| Class | Tracked now | Observed contribution / estimated week | Readers and clean-clone rebuild |
| --- | ---: | --- | --- |
| California `authors/` | 20.0 MB, 2,723 files | 5.7 MB on 13 Dec; ~40 MB/week if repeated | Author pages and CI data checks. Rebuildable from restored raw store **plus** current author metric/enrichment caches and curation; a checkout alone lacks those private inputs. |
| California `institution_works/` | 27.7 MB, 2,274 files | 4.2 MB that day; ~29 MB/week | Institution pages and checks; same private-input caveat. |
| California `work_text/`, `views/`, `bundle/`, other JSON | 15.1 MB | 0.9 + 0.7 + 0.3 MB that day, plus smaller files; ~13 MB/week for those three | Evidence, search, works and Framework/build checks. Generated from normalized/curated data; several outputs need the private raw store and caches. |
| Pages-tier country `site/data/<country>/` | ~49.9 MB total outside California/global | Part of 15.5 MB weekly release; **estimate** ~11 MB/week by changed-file raw-byte ratio | Country pages on Pages. Weekly cloud builder can rebuild with private revision and cache snapshots; a bare clone cannot. R2-tier countries already live outside Git, apart from tiny Pages stubs. |
| `site/data/global/` | 31.1 MB, 489 files | Remainder of weekly release, **estimate** ~4 MB/week; some also change daily | World/continent pages, registry, search, maps, and tests reading committed JSON. Mixed builders and inputs; some need private cloud state, some local committed data. |
| `data/processed/` | 44.8 MB, 22 files (30.9 MB gazetteer, 9.4 MB geo, 2.2 MB normalized, 0.76 MB author metrics) | Normalized ~1.0 MB and author metrics ~0.75 MB on 13 Dec; **estimate** ~12 MB/week if daily | Ingest, derived exporters, audits and CI. Normalized tables rebuild from the private raw store; gazetteer/geo and approved photo/ORCID outputs have separate source or curation dependencies, so do not assume a generic raw restore recreates every file. |
| Raw pointer `data/interim/works_raw.pointer.json` | Tiny | One small pointer per changed ingest | Ingest restore/check. The raw object itself is private R2; clean clone needs credentials to restore it. |

The table's rough component rates exceed 80 MB/week because 13 Dec was a busy day and raw-byte proportions are only a proxy for Git compression. Use the measured **80 MB/week** as the projection baseline until four ordinary post-raw-store weeks are measured. The 13 Dec daily commit alone was 13.9 MB compressed; the weekly country release was 15.5 MB over 1,206 files. The old raw store contributed 84 MB of *history* before its move. `git rev-list --objects` with `git cat-file --batch-check` confirms repeated historical blobs; a current tree size cannot stand in for historical pack growth.

## Choices

All growth figures below are **estimates**, relative to 360 MB today, with 26 weeks per six months and 52 per year. They assume the measured 80 MB/week persists before changes; no history rewrite, repository housekeeping, corpus acceleration or changed release frequency is included. R2 is ~6.2 GB used, 10 GB free-tier total, with the project's 9.5 GB stop; weekly peaks add ~1.5 GB. December writes are ~624,000 against the project's 800,000 stop and the tier's 1,000,000 limit. A storage plan must reserve for these existing workloads first.

| Option | Git growth/week; size at 6 / 12 months | Additional private R2 storage and writes | Deploy risk and effort |
| --- | --- | --- | --- |
| **A. Reduce churn only** | **~53 MB/week** = 80 − 26.7; **~1.74 / 3.12 GB** | Near zero new storage/writes; existing raw-store object continues. | Low effort: author-diff rule, weekly catch-up, tests and monitoring. Deploy still uses committed data if R2 is down. Does not approach GitHub's advised <1 GB size for long. |
| **B. A + packed derived outputs** | **~15–25 MB/week**, central **~20**; **~0.88 / 1.40 GB** at central rate | **Estimate** one 20–45 MB compressed archive per daily California build plus one per weekly country build; ~8 new objects/week, plus small pointer/ledger operations. Keeping 2–3 versions would add ~0.1–0.2 GB; unbounded retention would add ~0.16–0.36 GB/week. Verify actual compression and quota before cutover. | Medium/high effort: pack California derived files and Pages-tier country outputs, one immutable hash-addressed archive per build, commit a manifest/pointer, restore in deploy and trusted CI, validate paths/hash/count, then assemble. A failed R2 read must fail the build and leave the last live Pages deployment. |
| **C. All generated files leave Git** | **~0–2 MB/week** for pointers/manifests, central **~1**; **~0.39 / 0.41 GB** | More archives for global/processed outputs; **estimate** tens to low hundreds of MB retained under a short policy and ~10–20 new objects/week if grouped. Could be much larger with independent file PUTs or long retention. | Highest effort: every builder/test/page needs a restore contract; mixed provenance, approved curated outputs, and PR access are unresolved. Deployment relies entirely on R2 availability. |

For B, the 15–25 MB range is a **residual estimate**, anchored by ~12 MB/week of processed outputs and ~4 MB/week of global outputs that B leaves in Git, with several MB of other changes. The compressed savings from removing California and Pages-country files have not been measured over an ordinary week; measure them in the pilot and revise the forecast. Current Pages artifact is 67 MB, well below 1 GB, but its build already takes 4–5 of 10 minutes. Add a timed restore gate; an archive with thousands of files may exceed that time budget. R2 storage and PUT forecasts include only this new archive line, not the existing ~1.5 GB weekly release peak. A 9.5 GB projected-use stop and 800,000 attempted-PUT ledger must remain binding; never count on free headroom without a preflight.

**Restores and access.** Follow the `raw_store.py` pattern: immutable archive key by SHA-256, pointer with byte count and file manifest, verify before atomic unpack, reject path traversal and missing files, and upload before committing the pointer. Deploy must restore before any step that reads data and fail closed on missing/corrupt R2 data; the prior deployment remains live. Trusted CI restores before the full suite, and a fresh authorized clone gets a documented restore command plus a hash check. Tests that currently open committed JSON or Parquet continue to read the same paths after restore. Fork PRs and Dependabot have no private R2 secrets: run secret-free fixture/unit checks there; require a trusted, read-only restore and full data/build gate on the base repository before merge. Do not expose secrets to fork code or make the private archive public merely to keep PR checks green. This is a required gate redesign for B/C, not an exemption from existing checks.

## Recommendation and reversible sequence

**Choose A now, then pilot B on one California output family and decide with measured compression, restore time and quota headroom.** A is immediately useful but leaves Git over 1 GB in roughly (1,000 − 360) / 53 ≈ 12 weeks. B could postpone that crossing to roughly (1,000 − 360) / 20 ≈ 32 weeks at its central estimate; it is a bridge, not a permanent size solution. Plan a later C decision using the measured B slope and a complete rebuild inventory. No option should weaken the current release checks or the S4 quota and rollback contract.

1. Record four ordinary weeks of per-path compressed Git growth and exact R2 usage/attempted PUTs; establish a reproducible field-diff report. Rollback: stop the report; no data movement.
2. Implement A with an explicit citation-field list, daily substantive-field check, weekly full citation build, and a missing-week recovery check. Verify live author counts, work lists and one citation refresh. Rollback: revert the write filter and republish full author files on the next daily build.
3. Pilot B on California `authors/` only, without removing its tracked copy. Upload one archive, verify restore into a fresh directory, time trusted CI/deploy assembly, and simulate missing/corrupt R2 data. Rollback: leave the tracked copy in use and delete the unused pointer/archive after retention review.
4. Once the pilot passes, switch California derived families one at a time, then Pages-tier countries. Keep the previous committed files until a matching archive and both restore gates pass. Rollback per family: revert its pointer/ignore change and recommit the last verified files; redeploy the previous Pages commit if needed.
5. Re-measure Git slope for a month. Consider C only if B remains over the size target and every global/processed input has a tested clean-clone rebuild or safe archive path. Rollback: restore the prior committed snapshot family by family, with hashes checked before redeploy.

**Owner yes/no decisions:** (1) Approve up to six days of citation-display lag under A? **Recommended yes.** (2) After a successful pilot and quota preflight, approve private R2 archives for derived California and Pages-tier country files under B? **Recommended yes.** (3) Require full private-data checks on a trusted base-repository run before merging fork/Dependabot PRs? **Recommended yes.**

History rewriting would make sense only after the growth slope is controlled, an offline backup and collaborator reset plan exist, and the remaining old blobs alone make the repository unusable or exceed a firm host limit.
