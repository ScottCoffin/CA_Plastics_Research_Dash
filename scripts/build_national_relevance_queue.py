"""Append description-only national grant cases to the owner review CSV."""

from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path

import pyarrow.parquet as pq

from atlas.build.curation import load_grant_owner_reviewed, load_grant_relevance
from atlas.grant_relevance_review import HEADER
from atlas.ingest.grants.normalize import grant_plastic_decision
from atlas.query import load_query_config

NATIONAL_SOURCES = ("usaspending", "nih_reporter", "nsf_awards")
DEFAULT_NATIONAL_DIR = Path("data/interim/funding_national")
DEFAULT_CSV = Path("curation/grant_relevance.csv")
DEFAULT_QUERIES = Path("config/queries.yml")
QUEUE_REASON = "national: strong term in description only"


def national_pending_rows(
    national_dir: Path,
    relevance_path: Path,
    queries_path: Path,
) -> list[dict[str, str]]:
    """Return sorted pending rows whose current export basis is abstract-only."""
    query_config = load_query_config(queries_path)
    overrides = load_grant_relevance(relevance_path)
    owner_reviewed = load_grant_owner_reviewed(relevance_path)
    existing: set[str] = set()
    with relevance_path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != HEADER:
            raise ValueError(f"{relevance_path}: header must be {','.join(HEADER)}")
        existing = {str(row["grant_key"]) for row in reader}

    candidates: dict[str, dict[str, str]] = {}
    for source in NATIONAL_SOURCES:
        path = national_dir / f"{source}.parquet"
        if not path.exists():
            raise FileNotFoundError(path)
        for row in pq.read_table(path, columns=["grant_key", "title", "abstract"]).to_pylist():
            key = str(row["grant_key"])
            if key in existing or key in candidates:
                continue
            _value, basis = grant_plastic_decision(
                row.get("title"),
                row.get("abstract"),
                query_config,
                overrides=overrides,
                grant_key=key,
                owner_reviewed=owner_reviewed,
            )
            if basis == "abstract_strong_term":
                candidates[key] = {
                    "grant_key": key,
                    "plastic_related": "true",
                    "assist_plastic_related": "",
                    "confidence": "low",
                    "reason": QUEUE_REASON,
                    "reviewer": "",
                    "reviewed_at": "",
                    "owner_review": "pending",
                }
    return [candidates[key] for key in sorted(candidates)]


def _append_rows(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        return
    original = path.read_bytes()
    terminator = "\r\n" if b"\r\n" in original else "\n"
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=HEADER, lineterminator=terminator)
    writer.writerows(rows)
    addition = buffer.getvalue().encode("utf-8")
    if original and not original.endswith((b"\n", b"\r")):
        addition = terminator.encode("ascii") + addition
    with path.open("ab") as stream:
        stream.write(addition)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--national-dir", type=Path, default=DEFAULT_NATIONAL_DIR)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--check", action="store_true", help="report missing rows without writing")
    args = parser.parse_args(argv)
    rows = national_pending_rows(args.national_dir, args.csv, args.queries)
    print(json.dumps({"missing": len(rows), "grant_keys": [row["grant_key"] for row in rows]}))
    if args.check:
        return 1 if rows else 0
    _append_rows(args.csv, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
