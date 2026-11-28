"""GP-SCALE-4 slice A: band pick for the region DOM smoke (no browser is launched here)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "smoke_region_bands.py"


def _load():
    if "smoke_region_bands" in sys.modules:
        return sys.modules["smoke_region_bands"]
    spec = importlib.util.spec_from_file_location("smoke_region_bands", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["smoke_region_bands"] = module
    spec.loader.exec_module(module)
    return module


smoke = _load()


def test_pick_bands_orders_largest_median_smallest_zero():
    works = {"a": 0, "b": 4, "c": 9, "d": 1, "e": 2}
    # sorted by (count, slug): a0 d1 e2 b4 c9 -> median is e (lower median of 5 is index 2)
    assert smoke.pick_bands(works) == ["c", "e", "d", "a"]


def test_pick_bands_ties_break_by_slug():
    works = {"b": 5, "a": 5, "c": 1}
    # largest: a (5, slug first); by size c1 a5 b5 -> median a; smallest with works: c
    assert smoke.pick_bands(works) == ["a", "c"]


def test_pick_bands_lower_median_on_even_count():
    works = {"w": 1, "x": 2, "y": 3, "z": 4}
    # sorted asc w1 x2 y3 z4 -> lower median index 1 is x; largest z; smallest w
    assert smoke.pick_bands(works) == ["z", "x", "w"]


def test_pick_bands_no_zero_work_region():
    works = {"a": 1, "b": 2, "c": 3}
    assert smoke.pick_bands(works) == ["c", "b", "a"]


def test_pick_bands_single_region_collapses_to_one():
    assert smoke.pick_bands({"solo": 7}) == ["solo"]
    assert smoke.pick_bands({"solo": 0}) == ["solo"]


def test_pick_bands_duplicates_collapse_keeping_order():
    # largest, median and smallest-with-works are all "a" here (a tie at 3)
    assert smoke.pick_bands({"a": 3, "b": 3}) == ["a"]
    # the median and the zero-work pick are the same region "a", so it appears once
    assert smoke.pick_bands({"a": 0, "b": 3}) == ["b", "a"]


def test_pick_bands_empty_map():
    assert smoke.pick_bands({}) == []


def test_list_prints_picked_slugs_against_real_repo(capsys):
    assert smoke.main(["--list"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    picked = [line.split("\t")[0] for line in lines]
    assert picked, "expected at least one picked region"
    assert len(picked) == len(set(picked))
    assert len(picked) <= 4
    templated = set(smoke.work_counts())
    assert set(picked) <= templated
    for line in lines:
        assert line.split("\t")[1].isdigit()
