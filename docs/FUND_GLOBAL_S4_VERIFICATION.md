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

## Slice D export and the privacy correction (2026-12-09)

- Gemini reviewed the committed sweeps and found that national rows were only partly scrubbed of email addresses
  (NIH: no scrub outside PI names and abstracts; USAspending: scrub ran only when an abstract existed) and that a
  partial USAspending national run recorded `ok`. A Codex Luna correction added one shared recursive email
  redactor for national rows in all three sources and records the real run status; California output unchanged.
- Slice D (Codex Luna): `build_grants_export.py --scope national` writes `funding-awards-v1` (default output
  `site/data/global/funding_awards.json`); the California export stays byte-identical (test). From the live
  national tables: 291 inputs, 277 after dedupe, 242 plastics-related rows exported (USAspending 180 awards and 5
  DoD contracts, NIH 40, NSF 17); 236 assigned to the United States on recipient evidence, 6 unassigned; 250,706
  bytes raw, 33,321 gzip. The owner's SERDP microplastics and PFAS canary (ER25-C1-4916) is present.
- Not published yet. Relevance uses the California export's rule, which treats USAspending's award description
  as the title; 92 of the 185 USAspending rows show no plastics term in the visible text, including 15 state
  water revolving-fund capitalization grants. Before slice 5 shows awards: judge USAspending descriptions with the
  abstract rules in the national export and send the remaining uncertain rows through the grant relevance review
  app (`scripts/review_grant_relevance_app.py`).

## Slice E: weekly national awards and review hold

The weekly workflow now runs the national award sweep in its own job, alongside the existing federal calls job.
It incrementally refreshes USAspending, NIH RePORTER and NSF Award Search with request caps of 8, 8 and 104,
respectively. Those caps match the measured current and prior fiscal year workload. A source status of `partial`
or `deferred` fails the national job before it commits anything. The existing calls job can still complete and
commit its calls feed independently.

The job adds newly found description-only awards to `curation/grant_relevance.csv`, builds and validates a
temporary copy of the national awards JSON, and commits only that checked JSON and the review CSV. When new
review rows are added, it comments on or opens one `Funding: national awards to review` issue with the pending
count and the review app command. A failed national run opens or comments on the separate
`Funding feed: national awards sweep failed` issue. The watchdog remains unchanged because it already dispatches
this workflow when the funding feed is stale.

National awards whose strong plastic term appears only in the long description are held out of the public export
while `owner_review` is pending or empty. The export reports their number as `held_for_review`. A plastic-related
owner decision releases a row; a not-plastic-related owner decision keeps it out. Title-basis awards continue to
publish under the existing rule, and California export bytes are unchanged.

## Slice 4F: preserve older awards and dispatch backfill

National exports can carry forward prior published rows older than the selected FY window, subject to pending
review and owner relevance decisions. The CLI accepts a funding-awards-v1 carry-forward file and defaults the
window to the previous federal FY. The national workflow keeps scheduled runs incremental and offers an explicit
15-FY backfill with higher request caps; its export carries prior rows and uses FY2013 as the backfill cutoff.

## Live runs (2026-12-09)

| Run | Mode | Wall time | Requests (USAspending / NIH / NSF) | Rows written | Exported | Held | Queue added |
|---|---|---|---|---|---|---|---|
| 48416067090 | incremental | 3 min | within 60 / 40 / 300 caps | 196 / 66 / 29 | 130 | 112 | 0 |
| 48418382150 | backfill (FY2013-FY2027) | 19 min | 71 / 60 / 780 | 936 / 216 / 408 | 721 | 367 | 370 |

Both runs finished every planned unit (`status: ok`). The backfill payload is 693,698 raw bytes (87,876 gzip); it carries 0 email-like strings, 0 PI names and 0 abstracts (lead scan of the committed file). The backfill run opened issue #24 ("Funding: national awards to review") with 483 pending rows. The issue text now names the same refresh window as the run (`--backfill` after a backfill), because the review app reads the local tables.
