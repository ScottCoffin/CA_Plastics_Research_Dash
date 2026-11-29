"""Measure authors and works-per-author in a local global partition (GX-1).

Reads the PLAT-4 partition files ``authorships.parquet`` and ``work_regions.parquet``
(offline, no network) and prints the numbers used in
``docs/GLOBAL_EXPERTS_ASSESSMENT.md`` section "Scale". The full result is also
written as JSON (default ``scratch/gx1_measure.json``).

Rules used:
- An author is a distinct non-null ``author_id`` in ``authorships``.
- Works per author = distinct ``work_id`` for that author (a work counts once).
- Country of an author = each country in ``work_regions`` with ``region_kind =
  'country'`` for one of the author's works (the same rule as the region export,
  ``atlas.build.region_export``). An author with works in two countries counts in both.
- GX-3 bytes = (sum of works over authors with 3+ works) times the KB-per-work
  range from docs/GLOBAL_PARITY.md section 3c (decimal KB, 1 KB = 1000 bytes).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import duckdb

DEFAULT_PARTITION = Path("data/processed/global")
DEFAULT_OUT = Path("scratch/gx1_measure.json")
TOP_N_SEO = 20_000
THRESHOLD = 3
KB_PER_WORK_LOW = 7
KB_PER_WORK_HIGH = 11
TOP_COUNTRIES = 15
BUCKETS = [
    ("1", 1, 1),
    ("2", 2, 2),
    ("3-4", 3, 4),
    ("5-9", 5, 9),
    ("10-19", 10, 19),
    ("20-49", 20, 49),
    ("50+", 50, 10**9),
]


def _scalar(con: duckdb.DuckDBPyConnection, sql: str) -> Any:
    return con.execute(sql).fetchone()[0]


def measure(partition: Path) -> dict[str, Any]:
    """Return the GX-1 measurements for the partition folder."""
    authorships = (partition / "authorships.parquet").as_posix()
    work_regions = (partition / "work_regions.parquet").as_posix()
    con = duckdb.connect()
    con.execute(
        f"""
        CREATE TEMP TABLE pairs AS
        SELECT DISTINCT author_id, work_id FROM read_parquet('{authorships}')
        WHERE author_id IS NOT NULL
        """
    )
    con.execute(
        """
        CREATE TEMP TABLE aw AS
        SELECT author_id, COUNT(*) AS n FROM pairs GROUP BY author_id
        """
    )
    con.execute(
        f"""
        CREATE TEMP TABLE countries AS
        SELECT region_code AS country, work_id FROM read_parquet('{work_regions}')
        WHERE region_kind = 'country'
        """
    )
    con.execute(
        """
        CREATE TEMP TABLE country_authors AS
        SELECT DISTINCT p.author_id, c.country
        FROM pairs p JOIN countries c USING (work_id)
        """
    )

    total_rows = _scalar(con, f"SELECT COUNT(*) FROM read_parquet('{authorships}')")
    null_rows = _scalar(
        con, f"SELECT COUNT(*) FROM read_parquet('{authorships}') WHERE author_id IS NULL"
    )
    total_authors = _scalar(con, "SELECT COUNT(*) FROM aw")

    buckets = {}
    for label, low, high in BUCKETS:
        buckets[label] = _scalar(con, f"SELECT COUNT(*) FROM aw WHERE n BETWEEN {low} AND {high}")
    quantiles = con.execute(
        """
        SELECT quantile_cont(n, 0.5), quantile_cont(n, 0.9), quantile_cont(n, 0.99), MAX(n)
        FROM aw
        """
    ).fetchone()

    authors_2plus = _scalar(con, "SELECT COUNT(*) FROM aw WHERE n >= 2")
    authors_3plus = _scalar(con, f"SELECT COUNT(*) FROM aw WHERE n >= {THRESHOLD}")
    works_3plus = _scalar(con, f"SELECT COALESCE(SUM(n), 0) FROM aw WHERE n >= {THRESHOLD}")

    top_min, top_size = con.execute(
        f"""
        SELECT MIN(n), COUNT(*) FROM (
            SELECT n FROM aw ORDER BY n DESC, author_id LIMIT {TOP_N_SEO}
        )
        """
    ).fetchone()
    top_ties = _scalar(con, f"SELECT COUNT(*) FROM aw WHERE n = {top_min}") if top_min else 0

    country_rows = con.execute(
        f"""
        SELECT c.country,
               COUNT(DISTINCT c.work_id) AS works,
               (SELECT COUNT(*) FROM country_authors ca
                  JOIN aw ON aw.author_id = ca.author_id
                 WHERE ca.country = c.country AND aw.n >= {THRESHOLD}) AS authors_3plus
        FROM countries c
        GROUP BY c.country
        ORDER BY works DESC, c.country
        LIMIT {TOP_COUNTRIES}
        """
    ).fetchall()
    countries_with_3plus = _scalar(
        con,
        f"""
        SELECT COUNT(DISTINCT ca.country) FROM country_authors ca
        JOIN aw ON aw.author_id = ca.author_id WHERE aw.n >= {THRESHOLD}
        """,
    )
    countries_total = _scalar(con, "SELECT COUNT(DISTINCT country) FROM countries")

    return {
        "partition": partition.as_posix(),
        "authorship_rows": total_rows,
        "null_author_rows": null_rows,
        "null_author_share": round(null_rows / total_rows, 4) if total_rows else 0.0,
        "total_authors": total_authors,
        "buckets_works_per_author": buckets,
        "median_works": quantiles[0],
        "p90_works": quantiles[1],
        "p99_works": quantiles[2],
        "max_works": quantiles[3],
        "authors_2plus": authors_2plus,
        "authors_3plus": authors_3plus,
        "works_rows_3plus": works_3plus,
        "top_seo": {
            "requested": TOP_N_SEO,
            "size": top_size,
            "min_works": top_min,
            "authors_with_min_works": top_ties,
        },
        "top_countries": [
            {"country": c, "works": w, "authors_3plus": a} for c, w, a in country_rows
        ],
        "countries_with_3plus": countries_with_3plus,
        "countries_total": countries_total,
        "gx3_author_file_bytes": {
            "kb_per_work_low": KB_PER_WORK_LOW,
            "kb_per_work_high": KB_PER_WORK_HIGH,
            "low": works_3plus * KB_PER_WORK_LOW * 1000,
            "high": works_3plus * KB_PER_WORK_HIGH * 1000,
        },
    }


def _print_summary(result: dict[str, Any]) -> None:
    print(f"partition: {result['partition']}")
    print(
        f"authorship rows {result['authorship_rows']:,}; null author rows "
        f"{result['null_author_rows']:,} ({result['null_author_share']:.1%})"
    )
    print(f"total distinct authors: {result['total_authors']:,}")
    for label, count in result["buckets_works_per_author"].items():
        print(f"  works {label}: {count:,}")
    print(
        f"median {result['median_works']}, p90 {result['p90_works']}, "
        f"p99 {result['p99_works']}, max {result['max_works']}"
    )
    print(f"authors with 2+ works: {result['authors_2plus']:,}")
    print(f"authors with 3+ works: {result['authors_3plus']:,}")
    top = result["top_seo"]
    print(
        f"top {top['requested']:,} by works: size {top['size']:,}, minimum works "
        f"{top['min_works']} ({top['authors_with_min_works']:,} authors have that count)"
    )
    print("top countries (works; authors with 3+ works):")
    for row in result["top_countries"]:
        print(f"  {row['country']}: {row['works']:,}; {row['authors_3plus']:,}")
    print(
        f"countries with at least one 3+ author: {result['countries_with_3plus']} "
        f"of {result['countries_total']}"
    )
    gx3 = result["gx3_author_file_bytes"]
    print(
        f"GX-3 author-file bytes for 3+ authors ({result['works_rows_3plus']:,} work rows at "
        f"{gx3['kb_per_work_low']}-{gx3['kb_per_work_high']} KB): "
        f"{gx3['low'] / 1e6:,.1f} to {gx3['high'] / 1e6:,.1f} MB"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--partition",
        type=Path,
        default=DEFAULT_PARTITION,
        help="folder with authorships.parquet and work_regions.parquet",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="JSON output path")
    args = parser.parse_args(argv)
    result = measure(args.partition)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    _print_summary(result)
    print(f"wrote {args.out.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
