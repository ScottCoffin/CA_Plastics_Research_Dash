# Region hosting tiers

California stays on Pages. The 12 committed country pilots stay on Pages while their full export
is at most 25,000,000 bytes and each file is at most 25,000,000 bytes. Every other exported country
uses R2. The route generator writes the hosting tier to the frontend registry. When a pilot crosses
the limit it also records its measured sizes in `src/atlas/regions/hosting_sizes.json`, so deploy
checkouts can keep using R2 after the pilot's bulky files leave Git. A later full export can move
the pilot back to Pages if it fits. Keep `region.json` in Git so route generation works when
`index.json` is over the Git file limit.

Pages serves the HTML and retained small files. For an R2 region, the runtime loads its data at
`https://data.plastiverse.live/regions/<slug>/`, including search, author and institution profiles,
abstracts, and the Evidence bundle. `?regiondata=./r2-sample/` uses a directory relative to the
current page for previewing an R2 region. A root-relative path also works. The override accepts
same-origin relative paths and applies only to R2 regions.

The publisher validates the full local export, compares content hashes, and uploads the region's
manifest after all changed files. It keeps existing object URLs, so an interrupted upload can
briefly expose a mix of versions. Rerun with the same export to finish, or use `--full-rewrite` if
the export changed after an interrupted upload. Rewrites and retries consume the same budget.
Removed objects are excluded from the next manifest and remain in R2 until separate cleanup.
The data host caches files for an hour and `index.json` and manifests for five minutes. During an
outage the page and source note still render. Views that need unavailable files show a plain
“Data could not load” state, and visitors can reload to try again.

## Budget at about 200 countries

| R2 Standard | Planning estimate | Monthly free allowance |
| --- | --- | --- |
| Storage | 1.2–1.8 GB from the measured pilot sizes, or about 2.2 GB using the earlier estimate. Add up to 4 GB for GX-3. | 10 GB-month |
| Class A, full publish | About 165,000 PUTs, including region manifests. The corpus has about 147,000 country-work memberships, the larger pilots have roughly 0.8–1.1 files per work, and small countries have about 16 base files each. | 1,000,000 Class A operations |
| Class A, daily refresh | A 2% file change rate is about 3,300 object PUTs plus up to 200 manifests per day, or 105,000 PUTs over 30 days. A full publish and those daily refreshes total about 270,000 PUTs before GX-3 and retries. | Shared with the full publish |
| Class B reads | At 200,000 visits/month, 20 data requests/visit and a 25% cache miss rate, about 1 million R2 reads plus up to 6,000 manifest GETs for a daily publish. Add GX-3 reads and cold-cache traffic. | 10,000,000 Class B operations |

The figures are estimates. Use the offline full plan and the remote incremental plan to count PUTs
from actual exports. A rebuild that changes timestamps can increase the daily write count. Both
publishers share `data/interim/r2_writes.json` and a UTC-month ceiling of 800,000 attempted PUTs.
Run both on the same publishing checkout and keep that counter across runs. Cloudflare's cache
and the owner's $1 billing alert cover risks outside the local counter. Use the same public bucket
and CORS configuration as GX-3, and confirm the cache rule also covers `/regions/*`.

## Lead commands

From the repo root in PowerShell, with the repo Python dependencies installed and the GX-3 R2
credentials available to the publisher.

```powershell
$py = 'C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe'
$env:PYTHONPATH = "$PWD\src"
& $py scripts/publish_region_r2.py --region fiji --trial --max-writes 100
& $py scripts/publish_region_r2.py --region fiji --trial --apply --max-writes 100
```

Fiji's published page continues to use Pages. The following probe returns the CORS and cache headers.

```powershell
foreach ($key in 'manifest.json', 'index.json', 'bundle/facets.bin') {
    curl.exe --fail --silent --show-error --user-agent 'Plastiverse-Atlas-Tier-Check/1.0' `
      --header 'Origin: https://plastiverse.live' --dump-header - --output NUL `
      "https://data.plastiverse.live/regions/fiji/$key"
}
```

For the rollout, first register all intended countries with `site_data_dir` and make the locally
ignored global partition and raw inputs available. The batch takes one `--region` per country.

```powershell
$slugs = & $py -c "from atlas.regions import regions; print(*(r.slug for r in regions() if r.slug != 'california' and r.status != 'retired' and r.site_data_dir), sep=chr(10))"
$batch = foreach ($slug in $slugs) { '--region'; $slug }
& $py scripts/build_region_batch.py @batch --report scratch/region_sizes.json
if ($LASTEXITCODE -ne 0) { throw 'Region batch failed' }
& $py scripts/build_region_routes.py
if ($LASTEXITCODE -ne 0) { throw 'Region route generation failed' }
& $py scripts/build_region_profiles.py
if ($LASTEXITCODE -ne 0) { throw 'Region profile generation failed' }
& $py scripts/publish_region_r2.py --all
```

Rerunning route generation after the batch includes the final search index bytes in the tier
decision. Compare with the live manifests and publish before deploying the corresponding pages.

```powershell
& $py scripts/publish_region_r2.py --all --remote
& $py scripts/publish_region_r2.py --all --apply
```

Keep full R2 exports on the publishing machine. Stage the generated pages, registry and assets,
and small regional metadata for the Pages checkout. For R2 regions keep `authors/`,
`institution_works/`, `work_text/` and files larger than 1,000,000 bytes out of Git. Run
`& $py scripts/check_region_git_budget.py` after staging. It reads Git index blob sizes, reports
the tracked site against the 1 GB Pages budget, and rejects tracked bulk R2 data. Deploy Pages from
that clean checkout. Use the full local publishing checkout for later refreshes.

## San Marino registration on 2026-12-07

The daily Explore refresh added San Marino to its country list. The regional exporter found zero
works for San Marino in the pinned global partition, so its regional pages report that coverage.
The Explore country-link check and all three serving-payload budgets passed. The separate BFFP
roster publish now includes `groups/scopes.json` alongside the other derived group files. The
rebuilt group files passed `scripts/build_groups.py --check`.

The clean snapshot passed 4,534 Python tests, 411 Worker tests, and the Framework build. R2
published 29 objects totaling 15,754 bytes, and a comparison against the new manifest planned
zero additional writes.

## Cook Islands, Solomon Islands, Tonga and Tuvalu on 2026-12-12

The supplementary country count (INGEST-DERIVED) found two works each for these four countries, which had no region
page and were therefore left out of Explore with a warning. `scripts/add_registry_countries.py` now also reads
`global_counts.json`, so its `--check` reports any country in that state. All four are registered. The pinned global
partition has no works for them yet, so their pages say that none were found in the current search and invite a local
collaborator. The cloud refresh builds registered countries only, so registration had to come first; the pages gain
their works once a refreshed partition includes them.
