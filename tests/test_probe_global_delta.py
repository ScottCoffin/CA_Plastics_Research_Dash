from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from scripts import probe_global_delta as probe


class FakeBudget:
    max_cost_usd = Decimal("2")
    max_credits = Decimal("20000")
    cost_per_credit_usd = Decimal("0.0001")
    reserve_cost_usd = Decimal(0)
    reserve_credits = Decimal(0)

    def reserve_error(self, *, cost_usd: Decimal, credits: Decimal) -> str | None:
        if credits > self.max_credits or cost_usd > self.max_cost_usd:
            return "guard limit exceeded"
        return None

    def actual_error(self, *, cost_usd: Decimal, credits: Decimal) -> str | None:
        return self.reserve_error(cost_usd=cost_usd, credits=credits)


def _args(tmp_path: Path, *, dry_run: bool = False, cap: int = 200):
    return probe.build_parser().parse_args(
        [
            *(["--dry-run"] if dry_run else []),
            "--max-credits",
            str(cap),
            "--ids-from",
            str(tmp_path / "ids.txt"),
            "--usage-log",
            str(tmp_path / "usage.jsonl"),
            "--output",
            str(tmp_path / "report.json"),
        ]
    )


def _id_file(tmp_path: Path, ids: list[str] | None = None) -> Path:
    path = tmp_path / "ids.txt"
    path.write_text("\n".join(ids or [f"W{i}" for i in range(1, 101)]), encoding="utf-8")
    return path


def test_dry_run_plans_request_windows_and_costs_without_network(tmp_path, monkeypatch, capsys):
    _id_file(tmp_path)
    monkeypatch.setattr(
        probe,
        "datetime",
        type("Clock", (), {"now": staticmethod(lambda _: datetime(2026, 12, 1, tzinfo=UTC))}),
    )
    result = probe.run_probe(_args(tmp_path, dry_run=True))
    assert result["schema"] == "global-delta-probe.v1"
    plan = result["planned_requests"]
    assert [row["name"] for row in plan] == [
        "recent_first_page",
        "recent_second_page",
        "old_month",
        "id_batch",
        "singleton",
    ]
    filt = parse_qs(urlsplit(plan[0]["url"]).query)["filter"][0]
    assert "from_publication_date:2026-11-01" in filt
    assert "to_publication_date:2026-11-30" in filt
    assert "from_updated_date" not in filt and "from_created_date" not in filt
    output = capsys.readouterr().out
    assert "estimate_credits" in output


def test_sublimit_stops_after_recent_page(tmp_path, monkeypatch):
    _id_file(tmp_path)
    monkeypatch.setattr(probe, "load_openalex_key", lambda: None)
    monkeypatch.setattr(probe, "_daily_budget", lambda _: FakeBudget())
    monkeypatch.setattr(probe, "_remaining_guard_credits", lambda *_: Decimal(10000))
    monkeypatch.setattr(
        probe,
        "_provider_capacity",
        lambda *_: Decimal(10000),
    )
    monkeypatch.setattr(
        probe,
        "_rate_limit_request",
        lambda logger: {
            "credits_used": 0,
            "daily_used_usd": 0,
            "credits_remaining": 10000,
            "daily_remaining_usd": 1,
        },
    )
    calls: list[str] = []

    def fake_request(url, *, logger, attempts=4):
        calls.append(url)
        logger.record_openalex_response(
            method="GET",
            url=url,
            status_code=200,
            headers={"X-RateLimit-Credits-Used": "10"},
            body={"meta": {"cost_usd": "0.001"}},
        )
        return {
            "meta": {"count": 500, "next_cursor": "next"},
            "results": [{"id": "https://openalex.org/W1"}],
        }

    monkeypatch.setattr(probe, "_request_json", fake_request)
    monkeypatch.setattr(probe, "recent_window", lambda _: ("2026-01-01", "2026-01-30"))
    result = probe.run_probe(_args(tmp_path, cap=10))
    assert len(calls) == 1
    assert result["credits_charged"] == 10
    assert [item["name"] for item in result["probes"]] == ["recent_first_page"]


def test_refuses_when_provider_headroom_is_short(tmp_path, monkeypatch):
    _id_file(tmp_path)
    monkeypatch.setattr(probe, "load_openalex_key", lambda: None)
    monkeypatch.setattr(probe, "_daily_budget", lambda _: FakeBudget())
    monkeypatch.setattr(probe, "_remaining_guard_credits", lambda *_: Decimal(5000))
    monkeypatch.setattr(probe, "_provider_capacity", lambda *_: Decimal(2199))
    monkeypatch.setattr(
        probe, "_rate_limit_request", lambda logger: {"credits_used": 0, "daily_used_usd": 0}
    )
    with pytest.raises(probe.ProbeError, match="below 2200"):
        probe.run_probe(_args(tmp_path))


def test_forbidden_date_filters_are_rejected():
    for name in ("from_updated_date", "from_created_date"):
        with pytest.raises(probe.ProbeError, match="forbidden"):
            probe._assert_no_forbidden_filters(
                f"https://api.openalex.org/works?filter={name}%3A2026-01-01"
            )


def test_batch_records_merged_ids_and_updated_date(tmp_path, monkeypatch):
    ids = [f"W{i}" for i in range(1, 101)]
    _id_file(tmp_path, ids)
    monkeypatch.setattr(probe, "load_openalex_key", lambda: None)
    monkeypatch.setattr(probe, "_daily_budget", lambda _: FakeBudget())
    monkeypatch.setattr(probe, "_remaining_guard_credits", lambda *_: Decimal(10000))
    monkeypatch.setattr(probe, "_provider_capacity", lambda *_: Decimal(10000))
    monkeypatch.setattr(
        probe,
        "_rate_limit_request",
        lambda logger: {
            "credits_used": 0,
            "daily_used_usd": 0,
            "credits_remaining": 10000,
            "daily_remaining_usd": 1,
        },
    )

    def fake_request(url, *, logger, attempts=4):
        if "from_publication_date" in url and "2026-11-" in url:
            body = {"meta": {"count": 1, "next_cursor": None}, "results": []}
            credits = "10"
        elif "ids.openalex" in url:
            rows = [
                {"id": f"https://openalex.org/{work_id}", "updated_date": "2026-11-01"}
                for work_id in ids[:-1]
            ]
            rows.append({"id": "https://openalex.org/W200", "updated_date": None})
            body = {"results": rows}
            credits = "1"
        else:
            body = {"id": "https://openalex.org/W200", "updated_date": "2026-01-01"}
            credits = "1"
        logger.record_openalex_response(
            method="GET",
            url=url,
            status_code=200,
            headers={"X-RateLimit-Credits-Used": credits},
            body={"meta": {"cost_usd": "0.0001"}},
        )
        return body

    monkeypatch.setattr(probe, "_request_json", fake_request)
    result = probe.run_probe(_args(tmp_path, cap=200))
    batch = next(row for row in result["probes"] if row["name"] == "id_batch")
    assert batch["returned_count"] == 100
    assert batch["missing_ids"] == ["W100"]
    assert batch["merged_or_redirected_ids"] == ["W200"]
    assert batch["updated_date_present_count"] == 99
    singleton = result["probes"][-1]
    assert singleton["returned_id"] == "W200"
    assert singleton["updated_date_present"] is True


def test_report_schema_and_urls_never_contain_key(tmp_path, monkeypatch):
    _id_file(tmp_path, ["W1"])
    monkeypatch.setenv("OPENALEX_API_KEY", "secret-test-key")
    monkeypatch.setattr(probe, "load_openalex_key", lambda: None)
    monkeypatch.setattr(probe, "_daily_budget", lambda _: FakeBudget())
    monkeypatch.setattr(probe, "_remaining_guard_credits", lambda *_: Decimal(10000))
    monkeypatch.setattr(probe, "_provider_capacity", lambda *_: Decimal(10000))
    monkeypatch.setattr(
        probe,
        "_rate_limit_request",
        lambda logger: {
            "credits_used": 0,
            "daily_used_usd": 0,
            "credits_remaining": 10000,
            "daily_remaining_usd": 1,
        },
    )

    def fake_request(url, *, logger, attempts=4):
        body = (
            {"meta": {"count": 0, "next_cursor": None}, "results": []}
            if "/works?" in url
            else {"id": "https://openalex.org/W1", "updated_date": "2026-01-01"}
        )
        logger.record_openalex_response(
            method="GET",
            url=url,
            status_code=200,
            headers={"X-RateLimit-Credits-Used": "1"},
            body={"meta": {"cost_usd": "0.0001"}},
        )
        return body

    monkeypatch.setattr(probe, "_request_json", fake_request)
    result = probe.run_probe(_args(tmp_path))
    written = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert written["schema"] == "global-delta-probe.v1"
    assert result["schema"] == written["schema"]
    assert all("secret-test-key" not in json.dumps(item) for item in written["probes"])
    usage = (tmp_path / "usage.jsonl").read_text(encoding="utf-8")
    assert "secret-test-key" not in usage
