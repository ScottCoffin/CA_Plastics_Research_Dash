# GLOBAL-CLOUD-REFRESH slice 1 verification (2026-12-02)

Slice 1 moves the global inputs that only lived on the owner PC into the private R2 bucket and
measures a full rebuild on a hosted GitHub runner. Design: [GLOBAL_CLOUD_REFRESH_DESIGN.md](GLOBAL_CLOUD_REFRESH_DESIGN.md),
ADR-GLOBAL-CLOUD-REFRESH-2026-12-02.

## Seed upload and restore (PC, 2026-12-02)

| Step | Result |
|---|---|
| Pack (`global_store_r2.py pack`, 2026-12-01) | 8 objects, 511,325,904 bytes; inputs unchanged since the pack (no inventory file newer than the seed index) |
| Upload (`upload --from scratch/global_seed --apply`) | prefix `seed/2026-12-02`, 8 PUTs, 48 s |
| Restore (`restore --dest scratch/global_restore_s1`) | 42,764 members, 504,463,807 bytes downloaded in 113 s |
| Verify (`verify --dest ...`) | 42,764 members verified (9 s) |

Owner H79 fixed the private key (2026-12-02) and added `GLOBAL_R2_ACCOUNT_ID` (step e; the
original steps left it out). The first hosted attempt (run 46882594773) failed in seconds:
`global_dryrun.py` passed `check` twice to `subprocess.run`; fixed in 55313e399 with a test that
runs a real command through the default runner.

## Hosted dry run (run 46883611521, commit 55313e3, ubuntu-latest, Python 3.11)

| Phase | Exit | Seconds | Peak RSS | Output |
|---|---:|---:|---:|---|
| restore | 0 | 19 | 0.79 GB | 699 MB, 42,769 files |
| partition | 0 | 273 | **1.58 GB** | 40 MB, 4 files |
| countries | 0 | 1 | 0.40 GB | 0.4 MB |
| region_pages | 0 | 37 | 1.03 GB | 267 MB, 13,206 files |
| regions (all ~207, 9 batches) | 0 | **18,100** | 1.30 GB | 1.74 GB, 153,382 files |
| graphs | 0 | 306 | 0.88 GB | 15 MB |
| works_graph | 0 | 142 | 0.80 GB | 37 MB |
| graph_exports | 0 | 8 | 0.31 GB | 15 MB |
| checks (6) | 0 | 502 | 1.11 GB | 67 MB |
| publish_plan | **1** | 0.5 | 0.15 GB | none |
| **Total** | 1 | **19,388 (5 h 23 m)** | 1.58 GB | 4.6 GB written; 93 GB disk still free |

- Minutes: one full rebuild costs about 323 runner minutes, inside the 330-minute job cap with
  little margin and within the free plan only because the repository is public. A weekly job must
  not rebuild every region: slice 2 rebuilds only regions whose works changed.
- Memory and disk are comfortable (1.58 GB peak of 16 GB; 93 GB free after the run).
- `publish_plan` failed because the public-bucket `R2_*` secrets are not in GitHub (only
  `GLOBAL_R2_*`). Manifests are public, so slice 2 plans against
  `https://data.plastiverse.live/regions/<slug>/manifest.json` without secrets.
- `check_region_links.py` was skipped (needs an assembled Framework site).

## Parity with the committed PC release

The rebuilt tree differed from the committed release in **1,510 tracked files** (8-10 per region,
19 global; 4,524 insertions vs 4,544 deletions, so mostly one-line replacements, consistent with
the `generated_at` stamps region builds rewrite). The artifact kept only counts, so the content of
those differences is not yet explained. Slice 2 adds a normalised comparison that ignores run
stamps and saves a capped unified diff, and treats any remaining difference as a defect.

## Not verified

- Parity content (see above). Planned PUTs (publish plan failed). Any OpenAlex delta fetch (slice 2).
