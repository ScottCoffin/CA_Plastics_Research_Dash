"""GX-1 measurement script on a tiny synthetic partition under ``tmp_path``.

The real ignored partition is never read here.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pyarrow as pa
import pyarrow.parquet as pq
import pytest


def _load_script() -> ModuleType:
    script = Path(__file__).resolve().parents[1] / "scripts" / "measure_global_authors.py"
    spec = importlib.util.spec_from_file_location("measure_global_authors", script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _write_partition(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    # A: 3 works (w2 twice, must count once). B: 2 works. C: 1 work. D: 3 works.
    # Null author rows (w1, w5) must be ignored.
    authorships = pa.table(
        {
            "work_id": ["w1", "w1", "w1", "w2", "w2", "w2", "w3", "w3", "w4", "w4", "w5", "w5"],
            "author_id": ["A", "B", None, "A", "A", "C", "A", "D", "D", "B", "D", None],
        }
    )
    work_regions = pa.table(
        {
            "work_id": ["w1", "w2", "w3", "w3", "w4", "w5", "w1"],
            "region_kind": [
                "country",
                "country",
                "country",
                "country",
                "country",
                "country",
                "registry_region",
            ],
            "region_code": ["US", "CN", "US", "CN", "US", "FR", "XX"],
            "basis": ["institution_country"] * 6 + ["registry_institution"],
        }
    )
    pq.write_table(authorships, folder / "authorships.parquet")
    pq.write_table(work_regions, folder / "work_regions.parquet")
    return folder


def test_measures_distinct_authors_and_distribution(tmp_path: Path) -> None:
    module = _load_script()
    result = module.measure(_write_partition(tmp_path / "part"))

    assert result["authorship_rows"] == 12
    assert result["null_author_rows"] == 2
    assert result["total_authors"] == 4
    assert result["buckets_works_per_author"] == {
        "1": 1,
        "2": 1,
        "3-4": 2,
        "5-9": 0,
        "10-19": 0,
        "20-49": 0,
        "50+": 0,
    }
    assert result["median_works"] == 2.5
    assert result["p90_works"] == 3
    assert result["p99_works"] == 3
    assert result["max_works"] == 3
    assert result["authors_2plus"] == 3
    assert result["authors_3plus"] == 2
    assert result["works_rows_3plus"] == 6


def test_top_set_and_threshold_minimum(tmp_path: Path) -> None:
    module = _load_script()
    result = module.measure(_write_partition(tmp_path / "part"))

    assert result["top_seo"]["requested"] == 20_000
    assert result["top_seo"]["size"] == 4
    assert result["top_seo"]["min_works"] == 1
    assert result["top_seo"]["authors_with_min_works"] == 1


def test_countries_use_country_rows_and_count_multi_country_authors(tmp_path: Path) -> None:
    module = _load_script()
    result = module.measure(_write_partition(tmp_path / "part"))

    assert result["top_countries"] == [
        {"country": "US", "works": 3, "authors_3plus": 2},
        {"country": "CN", "works": 2, "authors_3plus": 2},
        {"country": "FR", "works": 1, "authors_3plus": 1},
    ]
    assert result["countries_with_3plus"] == 3
    assert result["countries_total"] == 3


def test_gx3_bytes_use_work_rows_of_3plus_authors(tmp_path: Path) -> None:
    module = _load_script()
    result = module.measure(_write_partition(tmp_path / "part"))

    gx3 = result["gx3_author_file_bytes"]
    assert gx3["low"] == 6 * 7_000
    assert gx3["high"] == 6 * 11_000


def test_main_writes_json_and_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    module = _load_script()
    partition = _write_partition(tmp_path / "part")
    out = tmp_path / "out" / "gx1_measure.json"

    assert module.main(["--partition", str(partition), "--out", str(out)]) == 0

    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["total_authors"] == 4
    assert "total distinct authors: 4" in capsys.readouterr().out
