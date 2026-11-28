"""Tests for regional batch size reporting."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_region_batch", ROOT / "scripts" / "build_region_batch.py"
)
assert SPEC and SPEC.loader
build_region_batch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_region_batch)


def test_measure_region_data_counts_all_files(tmp_path: Path) -> None:
    index_path = tmp_path / "index.json"
    index_path.write_text(json.dumps({"works": [{}, {}, {}]}), encoding="utf-8")
    nested = tmp_path / "authors"
    nested.mkdir()
    (nested / "one.json").write_bytes(b"12345")
    (nested / "two.json").write_bytes(b"123456789")

    result = build_region_batch.measure_region_data(tmp_path, "sample")
    total = index_path.stat().st_size + 14

    assert result == {
        "slug": "sample",
        "works": 3,
        "total_bytes": total,
        "largest_file_bytes": max(index_path.stat().st_size, 9),
        "kb_per_work": total / 3 / 1024,
    }
