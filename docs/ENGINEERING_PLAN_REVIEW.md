# Review of the external engineering improvement plan

Reviewed 2026-12-13. The plan ("Plastiverse Live / CA Plastics Atlas: Engineering Improvement Plan") came from an outside agent that saw
partial file excerpts and ran nothing. Every premise was checked against the code, the Git history and the live site. This page records the
verdicts; `.agent/TODO.md` (section "RV") holds the tasks that survived. The plan's own rules (stop points, gates) do not replace `spec.md` Part B.

## Premises

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| P1 | Repository of 358 MB, slope unknown | True; slope now measured | 68, 126, 194, 277 and 360 MB on 11-15, 11-22, 11-29, 12-06 and 12-13: about 80 MB a week |
| P2, P3 | Generated data is tracked and force-added | True | 246 MB in 11,565 tracked files. The largest cause, `works_raw.parquet` (84 MB of history), left Git on 2026-12-13. A daily ingest still adds 3 to 14 MB, mostly `site/data/california/authors` and `institution_works` |
| P4, P5 | GitHub size guidance; LFS does not work with Pages | True | Guidance is below 1 GB per repository; at about 60 MB a week that is reached in about 11 weeks |
| P6 | A failed Framework build still deploys | **False in practice** | The repository variable `ATLAS_AGGREGATE_ROUTES` is `1` since 2026-12-08, so the step blocks. Only the fallback default is unsafe |
| P7, P9 | Deploy does not pin Node; README uses another Python | True | `build_deploy.yml` sets up neither Node nor Python |
| P8 | Actions pinned by tag | True, low risk | All actions in use are GitHub's own (`actions/*`) |
| P10 | First load is 4.8 MB of JSON | **Outdated** | The classic page is not served. Measured on a throttled phone: largest paint 0.7 to 1.7 s on 13 live pages. Two real outliers: `/world/evidence` transfers 4.1 MB, and `/world/topics` has a layout shift of 0.16. Follow-up the same day on a slow connection: the jump was on every region page (late scope bar), and on `/funding`, `/updates` and `/ambassadors` (up to 0.95). Those are fixed and now measure below 0.08. `/california/monitoring` (0.17) and `/california/policy` (0.16) still shift on a wide, slow screen |
| P11 | Fetches bypass the cache | **False** | `cache: "no-cache"` revalidates with the ETag; unchanged files return 304 |
| P12 | Lighthouse has no limits and uses the old path | True | `a11y.yml`. The axe audit is separate and does block |
| P13 | Licence statements conflict | Partly | Only one is wrong, but it is live: the JSON-LD of `/california/` says CC BY 4.0 instead of CC BY-NC 4.0. `pyproject.toml` is correct |
| P14 | Narrow tests and lint | Partly | More than 5,000 Python tests plus Node runtime tests exist; there is no coverage or type check |
| P15 | Pages limits | True, with room | Artifact 67 MB of 1 GB; build 4 to 5 of 10 minutes, deploy 0.5 minutes |
| P16 | Unescaped values and unsafe links | Partly | Text is escaped. Links from grant, open-call, monitoring and institution data accept any scheme, including `javascript:`. No such value exists in today's data |
| P17 | Drawer has no dialog role or focus trap | Partly | Role, Escape and focus return exist; focus can leave the open author drawer with Tab |

## Task verdicts

| Plan task | Verdict | Reason or narrowed scope |
|---|---|---|
| RV-0.x baseline | Done by this review | Numbers above |
| RV-1.1 blocking build | Narrowed | Make it the fixed behaviour; remove the variable and the fallback path |
| RV-1.2 smoke test after deploy | Adopted | Nothing checks the site after a deploy |
| RV-1.3 pin runtimes | Narrowed | Node and Python in the deploy; no version matrix, because the gate already runs 3.11 and 3.14 |
| RV-1.4 supply chain | Narrowed | Dependabot covers pip and Actions; add npm. Pinning by commit is rejected: only GitHub's own actions are used |
| RV-1.5 failure reason on the status page | Rejected after a trial | No job knows its failure category, so nothing would be shown. The issues already carry the failed gate |
| RV-1.6 licence source | Narrowed | Correct the wrong statement and test that first-party statements agree. No owner gate: the licence is decided |
| RV-2.1 to 2.4 data out of Git | Owner decision | The concern is real. First a design with sizes, then the owner decides |
| RV-2.5 rewrite history | Not now | Destructive, and useless until daily growth stops |
| RV-3.1 retire the classic page | Rejected | It is already not served. The redirects the plan wants to keep do not exist, by owner decision (PLAT-1) |
| RV-3.2 Lighthouse at the real root | Adopted | With limits taken from measured values |
| RV-3.3 smaller first load | Narrowed | Only the two outliers in P10 |
| RV-3.4 cache by build ID | Rejected | Built on P11, which is false |
| RV-3.5 accessibility | Narrowed | Focus trap in the author drawer. Tables and text alternatives exist |
| RV-3.6 safe links | Adopted | One shared link check and hostile fixtures. A ban on `innerHTML` is rejected |
| RV-3.7 link previews | Adopted, first | No page except the classic SEO pages has `og:` tags, and none has a picture. Institution pages have had real paths since S3.8 |
| RV-4.1 data contracts | Narrowed | Add a marker and a validator to public payload families that have none |
| RV-4.2 shared workflow steps | Narrowed, low | One composite action for the repeated install block. The three refresh workflows do different jobs and stay |
| RV-4.3 static analysis | Narrowed, low | Security rules of ruff (`S`, `B`) on `src/atlas/publish`, `util` and `scripts` that write to R2; rename `make build`. No repository-wide type check |
| RV-4.4 browser tests in CI | Adopted | Five journeys on the assembled site |
| RV-4.5 package restructuring | Rejected | No failure behind it, and a high risk of breaking imports |
| RV-5 other hosting | Rejected for now | Pages has room (P15), and hosting must stay free |
