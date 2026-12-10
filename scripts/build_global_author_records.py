"""Build compact records for global authors with at least ``--min-works`` works."""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas.ingest.author_metrics import read_cache  # noqa: E402

DEFAULT_PARTITION = ROOT / "data/processed/global"
DEFAULT_OUTPUT = DEFAULT_PARTITION / "author_records.parquet"
SCHEMA = pa.schema(
    [
        ("author_id", pa.string()),
        ("name", pa.string()),
        ("works_count", pa.int64()),
        ("citations_sum", pa.int64()),
        ("first_year", pa.int32()),
        ("last_year", pa.int32()),
        ("top_topics", pa.list_(pa.string())),
        ("countries", pa.list_(pa.string())),
        ("last_institution_ids", pa.list_(pa.string())),
        ("h_index", pa.int64()),
        ("cited_by_count", pa.int64()),
        ("metrics_fetched_at", pa.string()),
        (
            "counts_by_year",
            pa.list_(pa.struct([("year", pa.int32()), ("cited_by_count", pa.int64())])),
        ),
    ]
)


def _path(path: Path) -> str:
    return path.resolve().as_posix().replace("'", "''")


def build_records(partition: Path, metrics_path: Path, min_works: int = 3) -> list[dict[str, Any]]:
    """Aggregate corpus facts once per author/work and attach cached career metrics."""
    import duckdb

    auth = _path(partition / "authorships.parquet")
    works = _path(partition / "works.parquet")
    regions = _path(partition / "work_regions.parquet")
    con = duckdb.connect()
    try:
        base = f"""
            CREATE TEMP VIEW pairs AS
            SELECT DISTINCT author_id, work_id FROM read_parquet('{auth}')
            WHERE author_id IS NOT NULL
        """
        con.execute(base)
        author_work_rows = con.execute(
            f"""
            SELECT p.author_id, p.work_id,
                   w.cited_by_count, w.publication_year, w.primary_topic_name
            FROM pairs p LEFT JOIN read_parquet('{works}') w USING (work_id)
            ORDER BY p.author_id, p.work_id
            """
        ).fetchall()
        # Count a name once for each author's corpus work, even when the work has
        # multiple institution rows in the partition.
        names = con.execute(
            f"""
            SELECT DISTINCT author_id, work_id, author_name
            FROM read_parquet('{auth}') WHERE author_id IS NOT NULL AND author_name IS NOT NULL
            ORDER BY author_id, work_id, author_name
            """
        ).fetchall()
        institution_rows = con.execute(
            f"""
            SELECT DISTINCT p.author_id, p.work_id, a.institution_id, w.publication_year
            FROM pairs p JOIN read_parquet('{auth}') a USING (author_id, work_id)
            LEFT JOIN read_parquet('{works}') w USING (work_id)
            WHERE a.institution_id IS NOT NULL
            ORDER BY p.author_id, p.work_id, a.institution_id
            """
        ).fetchall()
        country_rows = con.execute(
            f"""
            SELECT DISTINCT p.author_id, r.region_code
            FROM pairs p JOIN read_parquet('{regions}') r USING (work_id)
            WHERE r.region_kind = 'country'
            ORDER BY p.author_id, r.region_code
            """
        ).fetchall()
    finally:
        con.close()

    counts: Counter[str] = Counter()
    cites: Counter[str] = Counter()
    years: dict[str, list[int]] = defaultdict(list)
    topics: dict[str, Counter[str]] = defaultdict(Counter)
    for author, _work, cited, year, topic in author_work_rows:
        counts[author] += 1
        cites[author] += int(cited or 0)
        if year is not None:
            years[author].append(int(year))
        if topic:
            topics[author][topic] += 1
    selected = {author for author, count in counts.items() if count >= min_works}
    name_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for author, _work, name in names:
        if author in selected and name:
            name_counts[author][name] += 1
    countries: dict[str, set[str]] = defaultdict(set)
    for author, code in country_rows:
        if author in selected and code:
            countries[author].add(code)
    latest_year: dict[str, int] = {}
    last_institutions: dict[str, set[str]] = defaultdict(set)
    for author, _work, inst_id, year in institution_rows:
        if author not in selected or year is None:
            continue
        year = int(year)
        if year > latest_year.get(author, -1):
            latest_year[author] = year
            last_institutions[author] = {inst_id}
        elif year == latest_year.get(author):
            last_institutions[author].add(inst_id)

    metrics = read_cache(metrics_path)
    records = []
    for author in sorted(selected):
        metric = metrics.get(author, {})
        author_years = years.get(author, [])
        ranked_topics = sorted(topics[author].items(), key=lambda item: (-item[1], item[0]))[:5]
        records.append(
            {
                "author_id": author,
                "name": min(name_counts[author], key=lambda n: (-name_counts[author][n], n))
                if name_counts[author]
                else None,
                "works_count": counts[author],
                "citations_sum": cites[author],
                "first_year": min(author_years) if author_years else None,
                "last_year": max(author_years) if author_years else None,
                "top_topics": [topic for topic, _count in ranked_topics],
                "countries": sorted(countries[author]),
                "last_institution_ids": sorted(last_institutions[author]),
                "h_index": metric.get("h_index"),
                "cited_by_count": metric.get("cited_by_count"),
                "metrics_fetched_at": metric.get("fetched_at"),
                "counts_by_year": metric.get("counts_by_year", []),
            }
        )
    return records


def check_records(path: Path, min_works: int = 3) -> list[str]:
    """Return schema and record invariant failures for the output parquet."""
    problems: list[str] = []
    try:
        table = pq.read_table(path)
    except (OSError, pa.ArrowException) as exc:
        return [f"cannot read {path}: {exc}"]
    if table.schema != SCHEMA:
        problems.append("schema differs from author-records-v1")
    rows = table.to_pylist()
    ids = [row.get("author_id") for row in rows]
    if len(ids) != len(set(ids)):
        problems.append("duplicate author_id values")
    if any(row.get("works_count") is None or row["works_count"] < min_works for row in rows):
        problems.append(f"works_count is below min_works={min_works}")
    if any(
        row.get("first_year") is not None
        and row.get("last_year") is not None
        and row["first_year"] > row["last_year"]
        for row in rows
    ):
        problems.append("first_year is after last_year")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", type=Path, default=DEFAULT_PARTITION)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--metrics", type=Path, default=ROOT / "data/interim/global_author_metrics.json"
    )
    parser.add_argument("--min-works", type=int, default=3)
    parser.add_argument("--check", action="store_true", help="validate an existing output file")
    args = parser.parse_args(argv)
    if args.min_works < 1:
        parser.error("--min-works must be positive")
    if args.check:
        problems = check_records(args.output, args.min_works)
        if problems:
            print("FAIL: " + "; ".join(problems))
            return 1
        print(f"PASS: {args.output} schema and invariants")
        print(
            f"summary: {pq.read_metadata(args.output).num_rows:,} authors; "
            f"min works {args.min_works}"
        )
        return 0
    rows = build_records(args.partition, args.metrics, args.min_works)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), temporary, compression="zstd")
    temporary.replace(args.output)
    print(f"wrote {args.output}: {len(rows):,} authors with {args.min_works}+ works")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
