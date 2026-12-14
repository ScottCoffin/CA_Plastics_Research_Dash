"""Weekly refresh of California citation counts (RV-2.1, owner H96)."""

from __future__ import annotations

import importlib.util
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 14)


def _module():
    path = ROOT / "scripts/fetch_author_metrics.py"
    spec = importlib.util.spec_from_file_location("fetch_author_metrics", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(day: str, works: int | None = 1) -> dict:
    return {"fetched_at_utc": f"{day}T23:50:00+00:00", "corpus_works_count": works}


def test_only_new_changed_and_old_authors_are_due():
    due = _module().due_for_metrics
    corpus = {f"A{n}": 1 for n in range(1, 10)}
    rows = {author: _row("2026-12-08") for author in corpus}
    assert due(corpus, rows, TODAY, 7) == []  # six days old
    del rows["A1"]  # new author
    rows["A2"] = _row("2026-12-13", works=2)  # a paper left the collection
    rows["A3"] = _row("2026-12-07")  # a week old, whatever the hour
    rows["A4"] = _row("2026-12-13", works=None)  # row from before the column
    assert due(corpus, rows, TODAY, 7) == ["A1", "A2", "A3"]


def test_everyone_is_refreshed_together_when_half_are_due():
    due = _module().due_for_metrics
    corpus = {f"A{n}": 1 for n in range(1, 5)}
    rows = {"A1": _row("2026-12-12"), "A2": _row("2026-12-13")}
    rows |= {"A3": _row("2026-12-07"), "A4": _row("2026-12-07")}
    # The old ones come first: a run that stops early continues with them the next day.
    assert due(corpus, rows, TODAY, 7) == ["A3", "A4", "A1", "A2"]


def test_zero_days_refreshes_everyone_and_an_empty_corpus_is_fine():
    due = _module().due_for_metrics
    assert due({"A1": 1}, {"A1": _row("2026-12-14")}, TODAY, 0) == ["A1"]
    assert due({}, {}, TODAY, 7) == []


def test_run_keeps_fresh_rows_and_fetches_the_author_with_a_new_paper(tmp_path, monkeypatch):
    module = _module()
    stamp = (datetime.now(UTC) - timedelta(days=2)).isoformat(timespec="seconds")
    ids = ["A1", "A2", "A3"]
    authors, output = tmp_path / "authors.parquet", tmp_path / "metrics.parquet"
    pq.write_table(pa.table({"author_id": ids, "ca_works_count": [1, 4, 2]}), authors)
    module._save(
        output,
        {
            author: {
                "author_id": author,
                "cited_by_count": 10,
                "fetched_at_utc": stamp,
                "corpus_works_count": works,
            }
            for author, works in (("A1", 1), ("A2", 3), ("A3", None))
        },
    )
    urls = []

    def request(url, *, logger):
        urls.append(url)
        return {"results": [{"id": "https://openalex.org/A2", "cited_by_count": 12}]}

    monkeypatch.setattr(module, "_request_json", request)
    monkeypatch.setattr(module, "load_openalex_key", lambda: None)
    arguments = ["--authors", str(authors), "--output", str(output)]
    arguments += ["--config", str(ROOT / "config/queries.yml")]
    arguments += ["--usage-log", str(tmp_path / "usage.jsonl"), "--skip-career", "--skip-plastics"]
    assert module.main([*arguments, "--metrics-max-age-days", "7"]) == 0
    rows = {row["author_id"]: row for row in pq.read_table(output).to_pylist()}
    assert len(urls) == 1 and "A2" in urls[0] and "A1" not in urls[0]
    assert {a: rows[a]["cited_by_count"] for a in ids} == {"A1": 10, "A2": 12, "A3": 10}
    assert {a: rows[a]["corpus_works_count"] for a in ids} == {"A1": 1, "A2": 4, "A3": 2}
    before = output.read_bytes()
    assert module.main([*arguments, "--metrics-max-age-days", "7"]) == 0
    assert len(urls) == 1 and output.read_bytes() == before  # a quiet day changes nothing


def test_daily_ingest_refreshes_citations_once_a_week():
    workflow = yaml.safe_load((ROOT / ".github/workflows/ingest_works.yml").read_text())
    steps = {step.get("name"): step for step in workflow["jobs"]["ingest"]["steps"]}
    assert "--metrics-max-age-days 7" in steps["Fetch author metrics"]["run"]
