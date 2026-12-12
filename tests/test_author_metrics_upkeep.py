from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from atlas.build.region_export import partition_region_author_ids, region_export_author_ids
from scripts import fetch_region_author_metrics as fetcher
from scripts.author_metrics_upkeep import cache_floor, effective_cap
from scripts.fetch_region_author_metrics import cache_summary, career_order


def test_partition_selection_matches_export_rule(tmp_path):
    rows = [
        {"work_id": wid, "author_id": aid, "institution_country": country, "author_countries": []}
        for wid, aid, country in [
            ("W1", "A1", "NO"),
            ("W2", "A1", "US"),
            ("W1", "A2", "US"),
            ("W2", "A2", "US"),
            ("W1", "A3", "NO"),
        ]
    ]
    pq.write_table(
        pa.Table.from_pylist(
            [
                {"work_id": "W1", "region_kind": "country", "region_code": "NO"},
                {"work_id": "W2", "region_kind": "country", "region_code": "NO"},
            ]
        ),
        tmp_path / "work_regions.parquet",
    )
    pq.write_table(pa.Table.from_pylist(rows), tmp_path / "authorships.parquet")
    by_work = {wid: [row for row in rows if row["work_id"] == wid] for wid in ("W1", "W2")}
    assert (
        partition_region_author_ids(tmp_path, {"norway": {"NO"}})["norway"]
        == (region_export_author_ids(["W1", "W2"], "NO", by_work))
        == {"A1"}
    )


def test_order_cap_summary_and_floor():
    mapping = {"large": {"A1", "A2", "A3"}, "small": {"A2"}}
    assert career_order(mapping, {}, "2026-12-12") == ["A2", "A1", "A3"]
    assert effective_cap("4000", Decimal(10000)) == 4000
    assert effective_cap("6000", Decimal(5500)) == 1500
    assert effective_cap("4000", Decimal(3999)) == 0
    # An unknown allowance must raise the alert; a silent zero would stop the upkeep for good.
    with pytest.raises(ValueError, match="allowance is unknown"):
        effective_cap("4000", None)
    with pytest.raises(ValueError, match="integer"):
        effective_cap("6001", Decimal(10000))
    after = {"A1": {"first_pub_year": 2000}, "A2": {"first_pub_year": 2001}}
    summary = cache_summary(mapping, {}, after, Decimal(2), "deferred", "2026-12-12")
    assert summary["credits_spent"] == 2
    assert summary["rows_added"] == 2
    assert summary["career_years_added"] == 2
    assert summary["pending_per_region"] == {"large": 3, "small": 1}
    assert summary["status"] == "deferred"
    cache_floor({"A1": {"first_pub_year": 2000}}, after)
    with pytest.raises(ValueError, match="shrank"):
        cache_floor(after, {"A1": after["A1"]})
    with pytest.raises(ValueError, match="career year"):
        cache_floor({"A1": {"first_pub_year": 2000}}, {"A1": {}})


def test_zero_cap_writes_deferred_summary_without_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(fetcher, "region_author_map", lambda *_args, **_kwargs: {"norway": {"A1"}})
    summary = tmp_path / "summary.json"
    assert fetcher.main(["--career", "--max-credits", "0", "--summary-json", str(summary)]) == 0
    assert __import__("json").loads(summary.read_text())["status"] == "deferred"
