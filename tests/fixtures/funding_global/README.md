# FUND-GLOBAL funding fixtures

Captured offline-test fixtures (raw responses). Format per line:
file | source URL | HTTP status | UTC capture time | bytes | note

- `grantsgov_search2_microplastic.json` | https://api.grants.gov/v1/api/search2 | 200 | 2026-12-09T17:28:06Z | 7994 | hits=5 hitCount=5
- `grantsgov_search2_nanoplastic.json` | https://api.grants.gov/v1/api/search2 | 200 | 2026-12-09T17:28:08Z | 3228 | hits=1 hitCount=1
- `grantsgov_search2_plastic_pollution.json` | https://api.grants.gov/v1/api/search2 | 200 | 2026-12-09T17:28:09Z | 20440 | hits=25 hitCount=38
- `grantsgov_search2_marine_debris.json` | https://api.grants.gov/v1/api/search2 | 200 | 2026-12-09T17:28:10Z | 21883 | hits=25 hitCount=53
- `grantsgov_search2_plastic_waste.json` | https://api.grants.gov/v1/api/search2 | 200 | 2026-12-09T17:28:12Z | 25207 | hits=25 hitCount=110
- `grantsgov_search2_tire_wear.json` | https://api.grants.gov/v1/api/search2 | 200 | 2026-12-09T17:28:13Z | 10709 | hits=9 hitCount=9
- `grantsgov_fetch_364344.json` | https://api.grants.gov/v1/api/fetchOpportunity | 200 | 2026-12-09T17:28:14Z | 8364 |
- `grantsgov_fetch_363917.json` | https://api.grants.gov/v1/api/fetchOpportunity | 200 | 2026-12-09T17:28:16Z | 7234 |
- `grantsgov_fetch_362996.json` | https://api.grants.gov/v1/api/fetchOpportunity | 200 | 2026-12-09T17:28:17Z | 6555 |
- `grantsgov_fetch_361438.json` | https://api.grants.gov/v1/api/fetchOpportunity | 200 | 2026-12-09T17:28:18Z | 37436 |
- `epa_robots.txt` | https://www.epa.gov/robots.txt | 200 | 2026-12-09T17:28:20Z | 2035 |
- `epa_research_funding_opportunities.html` | https://www.epa.gov/research-grants/research-funding-opportunities | 200 | 2026-12-09T17:28:21Z | 68070 | final_url=https://www.epa.gov/research-grants/research-funding-opportunities
- `serdp_robots.txt` | https://www.serdp-estcp.mil/robots.txt | 200 | 2026-12-09T17:28:22Z | 263 |
- `serdp_sitemap_index.xml` | https://www.serdp-estcp.mil/sitemap/contentsitemapindex.xml | 200 | 2026-12-09T17:28:32Z | 191 |
- `serdp_sitemap_contentsitemap1.xml` | https://serdp-estcp.mil/sitemap/contentSitemap1.xml | 200 | 2026-12-09T17:28:42Z | 596989 (trimmed to 70 of 4,714 URLs, 9,620 bytes: solicitation/funding-like URLs plus the first 30) |

robots (epa.gov, User-agent *): research-grants path blocked = False; Disallow rules: ['/core/', '/profiles/', '/README.txt', '/web.config', '/admin/', '/comment/reply/', '/filter/tips', '/node/add/', '/search/', '/user/register/', '/user/password/', '/user/login/', '/user/logout/', '/index.php/admin/', '/index.php/comment/reply/', '/index.php/filter/tips', '/index.php/node/add/', '/index.php/search/', '/index.php/user/password/', '/index.php/user/register/', '/index.php/user/login/', '/index.php/user/logout/', '/newsreleases/search/', '/faqs/search/', '/perspectives/search/', '/publicnotices/notices-search/', '/speeches/search/', '/themes/'].
SERDP crawl-delay: 10; waited 10 s between requests.
EPA page mentions microplastic: False; nanoplastic: True.

User-Agent: PlastiverseLive-fixtures/1.0 (research site)
- `serdp_solicitation_callforproposal_5822fe58.html` | https://serdp-estcp.mil/workwithus/callforproposal?id=5822fe58-d27c-42cd-abb9-777d14ebc8b2 | 200 | 2026-12-09T17:29:15Z | 78836 | Fallback: first callforproposal URL in child sitemap (no plastic/FY26-27 URL found; page is AFFF concrete/asphalt, not plastics). Captured by scratch/funding_capture/serdp_one.py.

Notes: SERDP requests total 4 of 5 allowed (robots, index, child sitemap, one solicitation), spaced >=10 s. Sitemap index lists host without www (serdp-estcp.mil). No failures. Grants.gov microplastic fetches 4 of 5 ids. Full sitemap child file is 597 KB (under 2 MB cap).
