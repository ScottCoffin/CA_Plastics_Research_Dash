# FUND-GLOBAL slice 4 verification

Contract: [FUND_GLOBAL_S4_CONTRACT.md](FUND_GLOBAL_S4_CONTRACT.md).

## Measurement gate: national volumes (2026-12-09)

A Haiku fixture-capture run queried the three keyless federal APIs with the contract's national query shapes (no
US-state filter; term lists from the existing clients and `config/queries.yml`). 219 requests, 0 errors, 0
retries, 259 s at the clients' 1.1 s spacing.

| Source | Measured national volume |
|---|---|
| USAspending grants (types 02-05) | FY2026: 191 rows for the recipient unit and 191 for the place-of-performance unit (2 pages each). Page 1 is full (100 rows) from FY2021 on; FY2027 has 0 rows so far. |
| USAspending contracts (types A-D, FY2026, recipient) | 26 rows, 5 awarded by the Department of Defense (1 page). |
| NIH RePORTER (two term groups, no state filter) | FY2025 36, FY2026 67, FY2027 0; FY2013-FY2017 return 0 (to confirm against the California sweep in slice B). |
| NSF Award Search (52 keyword queries) | FY2025 81, FY2026 40, FY2027 0 (summed over queries, before dedupe); no query near the 10,000 ceiling and no service notifications. |

Decision: volumes are far inside every ceiling, so the national sweep fits the weekly cloud job (contract
section 1, schedule gate). A weekly delta (current and prior FY) needs about 4-8 USAspending pages, 4 NIH pages and
104 NSF requests, roughly 3 minutes at the current spacing.

Fixtures: `tests/fixtures/funding_national/` (zero-row and few-row responses for NIH and NSF, a zero-row
USAspending response; no USAspending few-row sample was captured). Person names, person IDs, emails and phone
fields are replaced with `REDACTED` (the lead re-checked and redacted three NSF fields and one NIH ID the first
pass missed).

## Slices A-C: national sweeps (2026-12-09)

Codex Luna x3 (disjoint files) added `--scope national` to `scripts/ingest_usaspending.py`,
`scripts/ingest_nih_reporter.py` and `scripts/ingest_nsf_awards.py`. The default `ca` scope keeps its outputs, CLI
defaults and tests unchanged; national tables go to the ignored `data/interim/funding_national/`. USAspending adds
a Department of Defense contract unit (types A-D) by default in national mode (`--no-contracts` turns it off),
with the contract type kept in state provenance. NIH keeps a CA unit for overlap accounting only. NSF derives all
52 keyword queries from the config and defers (never truncates) on a ceiling, a service notification or
inconsistent totals.

One live incremental run per source (current and prior FY), from the merged worktree:

| Source | Requests | Time | Rows | Plastics-related (rule) | Notes |
|---|---:|---:|---:|---:|---|
| USAspending | 8 | 22 s | 196 | 74 | 191 grants plus 5 DoD contracts, as measured; all 6 units completed |
| NIH RePORTER | 8 | 11 s | 66 | 32 | FY2026 CA parity: 6 CA rows, all 6 in the national set |
| NSF | 104 | 115 s | 29 | 8 | 2 units completed, no deferrals |

Privacy audit of the three national tables: 0 PI names, 0 email-like strings, no NIH or NSF abstracts. The
USAspending table keeps the award description in its `abstract` column (an internal, ignored table); the public
export in slice D omits it, as section 4 of the contract requires. A weekly national run is therefore about
2.5 minutes and 120 requests.
