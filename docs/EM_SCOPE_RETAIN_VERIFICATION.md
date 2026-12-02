# EM-SCOPE-RETAIN verification (2026-12-02)

R2 retention for region scopes: `scripts/publish_region_r2.py --retire-older-than 30d` removes old
objects under `regions/<slug>/views/` that no manifest names any more, once they have been orphans
for the full retention period. Code: `src/atlas/publish/region_retire.py`, ListObjectsV2 and DELETE
in `src/atlas/publish/r2.py`. Built by Codex Luna (three rounds), reviewed by Codex Sol (three rounds),
lead fixes.

## Rule

- Candidates: keys listed under `views/` that are absent from both the local manifest just built and
  the live R2 manifest. Nothing outside `views/`, `manifest.json` or the ledger is ever deletable.
- Orphan clocks live in a public ledger `regions/<slug>/retire_ledger.json` (`retire-ledger-v2`:
  per key `since` and the `last_modified` observed when first recorded, full precision, UTC).
  A rewritten object (LastModified changed), an entry older than `RETENTION_EPOCH` (2026-12-02) or
  older than its own LastModified, or a future entry restarts that key's clock; duplicate JSON keys
  fail closed.
- Delete only when `now - since >= N days` and `now - LastModified >= N days` (N >= 7; 30 in use).
- Pointers (`views/evidence_core.json`, `views/<name>_summary.json`): when an orphaned pointer is
  due, the run first writes the ledger with every dependency's clock restarted, then deletes the
  pointers, and deletes no other key in that region. Dependencies then wait a full period after the
  pointer is gone (pointer caches last at most 1 hour).
- Before the first DELETE of a region the live manifest is fetched again; any change stops that
  region. A plan older than 24 hours at apply time is refused.
- Listing is strict (root tag, one `IsTruncated` and `KeyCount` per page, `KeyCount` equals the
  page's contents, no repeated tokens or keys, at most 1,000 pages); any doubt stops the region.
- Budget: LIST pages, DELETEs and ledger PUTs are charged per attempt to the shared Class A counter
  (`data/interim/r2_writes.json`) inside the same file lock as the publish; `--max-deletes`
  (default 2,000) is checked across all regions before any mutation. The private-store uploader
  (`scripts/global_store_r2.py upload`) now also charges every attempt inside that lock.
- `--remote` is a dry run (LIST charged, no PUT/DELETE); `--apply` publishes first, then retires.

## Operating rule

One writer only: retirement runs from the PC or from the cloud refresh job (under a GitHub
Actions concurrency group, GLOBAL-CLOUD-REFRESH slice 4), never both. The manifest recheck narrows
but does not close a race with a second publisher on another host.

## Accepted residuals (Sol round 3)

- A dry run can understate an apply whose publish newly orphans keys; the apply still preflights
  every retirement write before its first DELETE and stops cleanly.
- The aggregate delete cap is checked after that run's publish PUTs (publishing is harmless).

## Evidence

- Tests: `tests/test_region_retire.py` (37), plus `test_publish_r2.py`, `test_publish_region_r2.py`,
  `test_global_store_r2.py`: 65 passed.
- Live dry run 2026-12-02 (`--all --remote --retire-older-than 30d`): 195 regions listed, every live
  `views/` key present in its listing, 0 orphans, 0 deletes (only one views build has been published
  so far). The first `--apply` therefore writes no ledger and deletes nothing; deletes can start at
  the earliest 30 days after a later publish orphans keys.
