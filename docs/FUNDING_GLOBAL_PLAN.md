# Funding beyond California: federal (and later international) calls and awards

Status: plan only (owner 2026-12-02: "This site has MOVED OUT of just California! We are global now.
Getting federal funding and awards data should be part of our plan."). Lower priority than the scope
and landing work. TODO task: **FUND-GLOBAL**.

## Why

The funding tracker (S8.x, `src/atlas/ingest/grants/`) is California-only and mostly award-level:
USAspending restricted to CA recipients or CA place of performance and to grant award types
(`AWARD_TYPE_CODES = 02-05`, no contracts), NIH RePORTER, NSF, CA Sea Grant, state funders, FAAST,
and one open-calls feed (California Grants Portal, `open_calls.py`). No scheduled workflow
refreshes grants at all. Two owner examples are missed today:

- SERDP (DoD) FY2025 Core Statement of Need "Fate, Transport, and Treatment of Microplastics
  Impacted with PFAS in the Environment":
  https://serdp-estcp.mil/workwithus/callforproposal?id=eee68307-8d50-48cd-aede-826dd2dae1b5
- EPA Research Funding Opportunities page, which lists "National Priorities: Characterization of
  Micro- and Nanoplastics in Drinking Water" ($9.5M, three grants) as an upcoming opportunity:
  https://www.epa.gov/research-grants/research-funding-opportunities

## Findings (checked 2026-12-02)

| Source | What it gives | Access | Finding |
|---|---|---|---|
| Grants.gov `POST https://api.grants.gov/v1/api/search2` | All posted/forecasted US federal assistance calls (EPA, NIH, NSF, NOAA, DoD assistance...) | Free, no key; body `{"keyword": "...", "oppStatuses": "forecasted|posted", "rows": N}` | `microplastic` -> 4 open calls (CDC-RFA-EH-27-0074, NIH RFA-ES-27-003 microplastics coordination center, PAR-28-014, DTRA HDTRA1-25-S-0001) but NOT the EPA drinking-water call; `plastic pollution` -> 37 hits, mostly noise. Keyword matching is loose: post-filter with the plastics classifier on the synopsis (`fetchOpportunity` for details). |
| EPA Research Funding Opportunities page | EPA calls, including *anticipated* ones before they have a NOFO number on Grants.gov | Public HTML; robots.txt allows | The micro/nanoplastics drinking-water call is listed with no NOFO number yet, so only this page catches it early. Watch weekly; diff sections; classify. |
| SERDP-ESTCP solicitations (serdp-estcp.mil "Work With Us") | Yearly Statements of Need (SERDP Core, SEED; ESTCP topics), released around November | Public HTML; robots `Crawl-delay: 10`; sitemaps `/sitemap/contentsitemapindex.xml` | Not on Grants.gov (SERDP Core uses DoD channels/SAM.gov). Read the sitemap, fetch solicitation pages at most one per 10 s, classify title + objective. |
| SERDP-ESTCP project directory | Funded projects (performer, PI, years, abstract) | Same site and crawl delay | DoD awards are contracts, which the grants-only USAspending sweep skips; the directory is the authoritative award list. |
| USAspending | EPA (and all federal) assistance awards | Existing client | Widen beyond CA: national sweep by agency/ALN (EPA STAR/research ALNs) and the plastics term set; optionally contracts (`A-D`) for DoD programme lines. |
| SAM.gov opportunities API | DoD BAAs and contract solicitations | Needs a free API key (owner step) | Only if SERDP/ESTCP pages prove insufficient. |

## Plan (slices)

1. **Federal open calls feed** (`src/atlas/ingest/grants/federal_calls.py`): Grants.gov search2 over a
   tight term list (microplastic, nanoplastic, plastic pollution, marine debris, plastic waste,
   tire wear, PFAS + plastic...), then the existing plastics classifier on title + synopsis; EPA page
   watcher; SERDP-ESTCP solicitation reader. Output `site/data/global/funding_calls.json` (open and
   forecast calls with agency, number, close date, amount, link, source, first_seen).
2. **Must-catch list** `config/funding_canaries.yml`: the two owner examples plus each new
   microplastics call that is found. The weekly job fails and opens an issue when a canary that is
   still open is missing from the output; saved HTML/JSON fixtures of each source page make a site
   redesign a failing test, not a silent gap.
3. **Weekly cloud job** `.github/workflows/funding_weekly.yml` (no owner PC; ADR-GLOBAL-CLOUD-REFRESH)
   with a watchdog entry like `alerts-feed`; respects robots and crawl delays; commits only checked
   JSON.
4. **Federal awards**: USAspending national sweep (EPA and other agencies; contracts behind a flag),
   SERDP-ESTCP project directory, NIH/NSF without the CA filter; dedupe with the existing
   `grant_key` rules; link performers to institutions (ROR) so awards land on the right country and
   region scopes.
5. **Scopes**: funding becomes an EM-SCOPE-4 module. Federal calls and awards show on the United
   States scope and a global Funding page; California keeps its CA-filtered view; other countries
   gain funders as sources are added (EU CORDIS, UKRI, NSERC, ARC... later slices).

## Open questions for the owner (defaults in bold)

- Where federal data shows: **United States scope + a global Funding page; California keeps its view**.
- Include DoD contracts (SERDP/ESTCP awards) as "awards": **yes, labelled as contracts**.
- SAM.gov API key: **not needed unless SERDP pages are insufficient**.
