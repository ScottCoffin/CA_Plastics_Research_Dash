# National federal award fixtures (FUND-GLOBAL S4)

Captured 2026-12-09 from the live keyless APIs with no state filter. Offline replay only.

- `usaspending_zero_rows.json`: USAspending `spending_by_award` page 1, grants, recipient unit, FY2013, zero rows.
- `nih_reporter_zero_rows.json`: NIH RePORTER `projects/search` (limit 1), term group, zero rows.
- `nih_reporter_few_rows.json`: NIH RePORTER `projects/search` (limit 1), one row.
- `nsf_awards_zero_rows.json`: NSF `awards.json` (rpp=1), zero awards.
- `nsf_awards_few_rows.json`: NSF `awards.json` (rpp=1), one award.

Each file holds `request` (the body or query sent) and `response` (the payload), plus `fiscal_year` and `row_count`.
No USAspending one-to-five-row page was captured; a 1-5-row USAspending example is still needed.

Person names (PI, program officer, and similar name fields) were replaced with "REDACTED".
Email and phone fields were removed, and email-like strings were stripped.
Everything else is kept as returned.
