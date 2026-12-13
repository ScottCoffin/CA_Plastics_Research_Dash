"""Apply blocking accessibility, CLS, and transfer limits to a Lighthouse JSON report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def validate(report: dict, route: str, limits: dict) -> list[str]:
    failures = []
    route_limits = limits["routes"].get(route)
    if route_limits is None:
        return [f"no Lighthouse budget configured for {route}"]
    accessibility = report.get("categories", {}).get("accessibility", {}).get("score")
    if accessibility is None or accessibility < limits["min_accessibility_score"]:
        failures.append(
            f"accessibility score {accessibility!r} is below {limits['min_accessibility_score']}"
        )
    cls = report.get("audits", {}).get("cumulative-layout-shift", {}).get("numericValue")
    if cls is None or cls > limits["max_cumulative_layout_shift"]:
        failures.append(
            f"cumulative layout shift {cls!r} exceeds {limits['max_cumulative_layout_shift']}"
        )
    transfer = report.get("audits", {}).get("total-byte-weight", {}).get("numericValue")
    cap = route_limits["max_transfer_bytes"]
    if transfer is None or transfer > cap:
        failures.append(f"transfer {transfer!r} bytes exceeds {cap}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--route", required=True)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    limits = json.loads((ROOT / "config/lighthouse_limits.json").read_text(encoding="utf-8"))
    failures = validate(report, args.route, limits)
    if failures:
        raise SystemExit("; ".join(failures))
    print(f"Lighthouse limits passed for {args.route}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
