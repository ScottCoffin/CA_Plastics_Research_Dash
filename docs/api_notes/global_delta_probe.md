# OpenAlex global delta probe (GLOBAL-CLOUD-REFRESH slice 1, 2026-12-02)

One live run of `scripts/probe_global_delta.py` (owner-approved 200-credit cap) tested the assumptions in
section 3 of [the cloud refresh design](../GLOBAL_CLOUD_REFRESH_DESIGN.md). Raw results: `global_delta_probe.json`.
Query `plastic-v3.1`, primary free key; the provider `/rate-limit` counter moved by exactly the credits logged (31).

| Probe | Request | Result | Credits | Seconds |
| --- | --- | --- | ---: | ---: |
| Recent window, page 1 | active query + `from/to_publication_date` 2026-11-02..2026-12-01, cursor | 100 of `meta.count` 1,843 | 10 | 1.4 |
| Recent window, page 2 | next cursor | 100 | 10 | 1.8 |
| Old month | same query, 2016-12 | 100 | 10 | 1.2 |
| ID batch | `filter=ids.openalex:W1\|...` (56 IDs from the newest raw page) | 56/56 returned, none merged or missing | 1 | 1.1 |
| Singleton | `/works/W7147276562` | found | 0 | 0.3 |

Findings
- A 30-day publication-date window holds about 1,843 query hits, i.e. about 19 cursor pages or about 190 credits.
  Search pages cost 10 credits each whatever the date filter.
- ID-filter lists cost the `list` price (1 credit per call of up to 100 IDs), not the search price. Refreshing
  the whole ~136k-work store by ID costs about 1,360 credits; the design's 2,000-4,000 IDs/week cost 20-40.
  Slice 2 can therefore rotate through every known work every few weeks within the 2,000-credit weekly cap.
- Singleton `/works/<id>` lookups are free (cost table `singleton: 0`), so suspect-ID and merge checks cost nothing
  but rate limit (30 requests/s overall; 2/s for searches with more than 5 boolean operators).
- Every returned record carried `updated_date`, which can be compared locally (the paid `from_updated_date` filter
  is never used).
