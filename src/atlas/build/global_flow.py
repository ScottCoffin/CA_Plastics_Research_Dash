"""Whole-corpus screening flow for the About page (``global-flow-v1``).

Every count is computed from the local global store, with the same rules the partition uses:
the raw pages in ``data/raw/openalex_global/pages`` (every record on every page), the delta
tombstones next to them, and the partitioned ``works.parquet`` and ``authorships.parquet``.
Nothing here touches the network.
"""

from __future__ import annotations

import gzip
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from atlas.ingest.global_delta import active_work, load_tombstones, tombstone_path_for
from atlas.ingest.global_partition import raw_page_paths, work_row

SCHEMA = "global-flow-v1"
DEFAULT_RAW_DIR = Path("data/raw/openalex_global")
DEFAULT_PARTITION_DIR = Path("data/processed/global")


@dataclass
class RawTally:
    """Record counts across every raw page, with the work IDs that survive the partition rules."""

    pages: int = 0
    records: int = 0
    removed: int = 0
    kept: int = 0
    work_ids: set[str] = field(default_factory=set)
    query_version: str = ""
    as_of: date | None = None


def _fetched_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    return datetime.fromisoformat(value).astimezone(UTC).date()


def tally_raw_pages(raw_dir: str | Path = DEFAULT_RAW_DIR) -> RawTally:
    """Count records on every page, applying the partition's tombstone and ID rules.

    A record is removed when tombstones delete it or it has no OpenAlex work ID (the partition
    skips it). Of the rest, a repeated work ID is a duplicate, and the latest page wins.
    """
    raw = Path(raw_dir)
    paths = raw_page_paths(raw)
    tombstones = load_tombstones(tombstone_path_for(raw))
    tally = RawTally()
    identities: set[tuple[str, str]] = set()
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            header = json.loads(handle.readline())
            if not isinstance(header, dict) or header.get("record_type") != "page_header":
                raise ValueError(f"{path}: first line is not a page_header record")
            identities.add((str(header.get("query_version")), str(header.get("query_hash"))))
            fetched = _fetched_date(header.get("fetched_utc"))
            if fetched is not None and (tally.as_of is None or fetched > tally.as_of):
                tally.as_of = fetched
            tally.query_version = str(header.get("query_version") or "")
            for line in handle:
                if not line.strip():
                    continue
                tally.records += 1
                work = json.loads(line)
                work = active_work(work, tombstones)
                if work is None:
                    tally.removed += 1
                    continue
                row = work_row(work, header)
                if row is None:
                    tally.removed += 1
                    continue
                tally.kept += 1
                tally.work_ids.add(row["work_id"])
        tally.pages += 1
    if len(identities) > 1:
        raise ValueError(f"raw pages mix query identities: {sorted(identities)}")
    return tally


def _partition_work_ids(works_path: Path) -> int:
    """Works in the World scope: every ``works.parquet`` row with a work ID."""
    ids = pq.read_table(works_path, columns=["work_id"]).column("work_id")
    present = pc.and_(pc.is_valid(ids), pc.not_equal(pc.fill_null(ids, ""), ""))
    return int(pc.sum(present).as_py() or 0)


def _works_with_known_country(authorships_path: Path) -> int:
    """Distinct works with at least one authorship that has an author country."""
    table: pa.Table = pq.read_table(authorships_path, columns=["work_id", "author_countries"])
    lengths = pc.fill_null(pc.list_value_length(table.column("author_countries")), 0)
    known = table.filter(pc.greater(lengths, 0)).column("work_id")
    return len(pc.unique(known))


def _step(
    step_id: str,
    label: str,
    value: int,
    note: str | None,
    out_label: str | None,
    out_value: int | None,
) -> dict[str, Any]:
    out = None
    if out_label is not None and out_value is not None:
        out = {"label": out_label, "value": out_value}
    return {"id": step_id, "label": label, "note": note, "value": value, "out": out}


def build_flow(
    raw_dir: str | Path = DEFAULT_RAW_DIR,
    partition_dir: str | Path = DEFAULT_PARTITION_DIR,
    *,
    world_total: int | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """The ``global-flow-v1`` payload. Raises ValueError when the raw store and partition disagree.

    ``world_total`` is the published World ``works_total``; when given, the World step must match.
    """
    tally = tally_raw_pages(raw_dir)
    if tally.pages == 0 or tally.as_of is None:
        raise ValueError(f"no raw pages under {Path(raw_dir) / 'pages'}")
    partition = Path(partition_dir)
    unique = len(tally.work_ids)
    world = _partition_work_ids(partition / "works.parquet")
    if world != unique:
        raise ValueError(
            f"partition has {world} works but the raw pages hold {unique} unique work IDs; "
            "rebuild the partition with scripts/partition_global.py"
        )
    if world_total is not None and world != world_total:
        raise ValueError(f"World works {world} differ from published works_total {world_total}")
    known = _works_with_known_country(partition / "authorships.parquet")
    duplicates = tally.kept - unique
    stamp = generated_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    steps = [
        _step(
            "retrieved",
            "Records retrieved",
            tally.records,
            "OpenAlex search, every publication year",
            "Removed: deleted at OpenAlex or no OpenAlex ID",
            tally.removed,
        ),
        _step(
            "identified",
            "Records still listed by OpenAlex",
            tally.kept,
            None,
            "Duplicate records merged",
            duplicates,
        ),
        _step(
            "unique",
            "Unique works on the World evidence map",
            unique,
            "Every one appears on the World pages",
            "No author country recorded (World pages only)",
            unique - known,
        ),
        _step(
            "known_country",
            "Also placed on country and continent pages",
            known,
            None,
            None,
            None,
        ),
    ]
    return {
        "schema": SCHEMA,
        "generated_at": stamp,
        "as_of": tally.as_of.isoformat(),
        "query_version": tally.query_version,
        "steps": steps,
        "method": (
            f"Counted at each build from {tally.pages:,} saved pages of OpenAlex search results. "
            "Records retrieved is every record the plastics search returned, for every publication "
            "year. A record is dropped when OpenAlex has since deleted it. Duplicates are the same "
            "work returned more than once; one copy is kept. Every unique work appears on the "
            "World pages. A work also appears on a country or continent page when at least one "
            "author has a recorded country. The search never returns errata, front matter, peer "
            "reviews or retraction notices. The global corpus has no relevance screen yet."
        ),
    }


def comparable(payload: Mapping[str, Any]) -> dict[str, Any]:
    """The payload without ``generated_at``, the only field a rebuild is allowed to change."""
    return {key: value for key, value in payload.items() if key != "generated_at"}


def encode(payload: Mapping[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
