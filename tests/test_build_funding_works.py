"""scripts/build_funding_works.py backfills funding_works.json from existing region exports."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from atlas.ingest.global_partition import WORK_FUNDERS_FILE, WORK_FUNDERS_SCHEMA

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_funding_works.py"


def _load():
    spec = importlib.util.spec_from_file_location("build_funding_works", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    global_dir = tmp_path / "global"
    global_dir.mkdir()
    rows = [
        {"work_id": "W1", "funder_id": "F1", "funder_name": "Fund One", "award_ids": ["A-1"]},
        {"work_id": "W1", "funder_id": "F2", "funder_name": "Fund Two", "award_ids": []},
        {"work_id": "W2", "funder_id": "F1", "funder_name": "Fund One", "award_ids": []},
        {"work_id": "W9", "funder_id": "F3", "funder_name": "Elsewhere", "award_ids": []},
    ]
    pq.write_table(
        pa.Table.from_pylist(rows, schema=WORK_FUNDERS_SCHEMA), global_dir / WORK_FUNDERS_FILE
    )
    site = tmp_path / "site_data"
    for slug, works in (("norway", ["W1", "W2", "W3"]), ("california", ["W1"])):
        folder = site / slug
        folder.mkdir(parents=True)
        index = {"works": [{"work_id": w, "year": 2020 + i} for i, w in enumerate(works)]}
        (folder / "index.json").write_text(json.dumps(index), encoding="utf-8")
    return global_dir, site


def test_writes_region_payload_and_skips_california(tmp_path: Path) -> None:
    global_dir, site = _fixture(tmp_path)
    module = _load()
    assert module.main(["--global-data", str(global_dir), "--site-data", str(site)]) == 0
    payload = json.loads((site / "norway" / "funding_works.json").read_text(encoding="utf-8"))
    assert payload["schema_version"] == "funding-works-v1"
    assert payload["funders"][0] == ["F1", "Fund One"]  # most-mentioned funder first
    assert [w[0] for w in payload["works"]] == ["W1", "W2"]  # W3 has no funder; W9 is not here
    assert not (site / "california" / "funding_works.json").exists()


def test_rerun_keeps_files_when_only_the_timestamp_would_change(tmp_path: Path, capsys) -> None:
    global_dir, site = _fixture(tmp_path)
    module = _load()
    module.main(["--global-data", str(global_dir), "--site-data", str(site)])
    before = (site / "norway" / "funding_works.json").read_bytes()
    capsys.readouterr()
    module.main(["--global-data", str(global_dir), "--site-data", str(site)])
    assert "wrote 0 file(s)" in capsys.readouterr().out
    assert (site / "norway" / "funding_works.json").read_bytes() == before
