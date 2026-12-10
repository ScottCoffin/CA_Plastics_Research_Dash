"""Run axe-core against the assembled public site at desktop and mobile widths.

Usage:
    python scripts/check_a11y.py --assembled scratch/a11y_site --record
    python scripts/check_a11y.py --assembled scratch/a11y_site --out scratch/a11y.json

The audit blocks external requests by default, with official R2 data served from local files.
Pass --live-r2 to use the official data host. Serious and critical violations are compared with
config/a11y_baseline.json; minor and moderate findings are reported.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from _playwright_local_r2 import install_local_r2_routes  # noqa: E402
from serve_framework_preview import PREFIX, serve_in_background  # noqa: E402
from smoke_region_bands import pick_bands, work_counts  # noqa: E402

from atlas.regions.atlas import atlas_regions  # noqa: E402

BASELINE = ROOT / "config" / "a11y_baseline.json"
AXE_JS = ROOT / "framework" / "node_modules" / "axe-core" / "axe.min.js"
VIEWPORTS = {
    "desktop": {"width": 1440, "height": 900},
    "tablet": {"width": 1024, "height": 768},
    "mobile": {"width": 390, "height": 844},
}
REGION_VIEWS = (
    "",
    "authors",
    "institutions",
    "network",
    "topics",
    "evidence",
    "search",
    "about",
    "glossary",
)
OPTIONAL_PAGE_SOURCES = {
    "/funding": "funding.md",
    "/updates": "updates.md",
    "/updates/confirm": "updates/confirm.md",
    "/updates/manage": "updates/manage.md",
    "/updates/unsubscribe": "updates/unsubscribe.md",
    "/author": "author.md",
    "/united-states/funding": "[scope]/funding.md",
}


def optional_page_routes(framework_src: Path) -> list[str]:
    """Return optional routes whose static or dynamic Framework page source exists."""
    return [
        route
        for route, source in OPTIONAL_PAGE_SOURCES.items()
        if (framework_src / source).is_file()
    ]


def discover_routes(repo: Path = ROOT) -> list[str]:
    """Return global, GP-1 California, and region size-band routes in stable order."""
    routes = ["/", "/explore", "/groups", "/ambassadors", "/about", "/methods"]
    framework_src = repo / "framework" / "src"
    routes.extend(optional_page_routes(framework_src))
    contract = json.loads(
        (repo / "config" / "gp1_california_contract.json").read_text(encoding="utf-8")
    )
    routes.extend(row["route"] for row in contract["routes"])
    routes.extend(("/california/expert.html",))
    counts = work_counts(repo)
    regions = {row.slug for row in atlas_regions(repo) if row.templated}
    picks = [slug for slug in pick_bands(counts) if slug in regions]
    for slug in picks:
        routes.extend(f"/{slug}/{view}" if view else f"/{slug}/" for view in REGION_VIEWS)
    return list(dict.fromkeys(routes))


def filter_routes(routes: list[str], filters: list[str] | None) -> list[str]:
    """Filter by exact route or prefix; comma-separated filter values are accepted."""
    if not filters:
        return routes
    wanted = [part.strip() for value in filters for part in value.split(",") if part.strip()]
    selected = [
        route
        for route in routes
        if any(route == item or route.startswith(item.rstrip("/") + "/") for item in wanted)
    ]
    unknown = [
        item
        for item in wanted
        if not any(route == item or route.startswith(item.rstrip("/") + "/") for route in routes)
    ]
    if unknown:
        raise ValueError("unknown route filter(s): " + ", ".join(unknown))
    return selected


def compare_violations(current: list[dict], baseline: list[dict]) -> list[dict]:
    """Return new or grown serious/critical violations, keyed by route, viewport, and rule."""
    old = {
        (row["route"], row["viewport"], row["rule_id"]): row
        for row in baseline
        if row.get("impact") in {"serious", "critical"}
    }
    failures = []
    for row in current:
        if row.get("impact") not in {"serious", "critical"}:
            continue
        key = (row["route"], row["viewport"], row["rule_id"])
        prior = old.get(key)
        if prior is None or row["node_count"] > prior["node_count"]:
            failures.append(row)
    return failures


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def audit(assembled: Path, routes: list[str], live_r2: bool = False) -> tuple[list[dict], str]:
    from playwright.sync_api import sync_playwright

    if not AXE_JS.is_file():
        raise FileNotFoundError(f"axe-core not found: {AXE_JS}")
    axe_source = AXE_JS.read_text(encoding="utf-8")
    server = serve_in_background(free_port(), assembled=str(assembled.resolve()))
    base = f"http://127.0.0.1:{server.server_address[1]}{PREFIX}"
    findings: list[dict] = []
    started = time.perf_counter()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                for viewport, dimensions in VIEWPORTS.items():
                    context = browser.new_context(viewport=dimensions)

                    def local_only(route, request) -> None:
                        host = urlparse(request.url).hostname or ""
                        if host in {"127.0.0.1", "localhost"} or (
                            live_r2 and host == "data.plastiverse.live"
                        ):
                            route.continue_()
                        else:
                            route.abort()

                    context.route("**/*", local_only)
                    if not live_r2:
                        shards = ROOT / "data" / "processed" / "global" / "author_shards"
                        install_local_r2_routes(
                            context, assembled, shards if shards.is_dir() else None
                        )
                    for route_path in routes:
                        page = context.new_page()
                        try:
                            response = page.goto(
                                base + route_path, wait_until="networkidle", timeout=60000
                            )
                            if response is None or response.status != 200:
                                status = response.status if response else "no response"
                                raise RuntimeError(f"{route_path} returned {status}")
                            page.wait_for_timeout(500)
                            page.add_script_tag(content=axe_source)
                            # Summarize in the page: the full axe result for a large region
                            # (thousands of nodes) is too big to send back over the protocol.
                            violations = page.evaluate(
                                """async () => (await axe.run(document, {
                                  runOnly: {type: 'tag', values: [
                                    'wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'
                                  ]},
                                  resultTypes: ['violations']
                                })).violations.map((v) => ({
                                  id: v.id, impact: v.impact, nodes: v.nodes.length
                                }))"""
                            )
                            for violation in violations:
                                findings.append(
                                    {
                                        "route": route_path,
                                        "viewport": viewport,
                                        "rule_id": violation["id"],
                                        "impact": violation.get("impact") or "minor",
                                        "node_count": violation["nodes"],
                                    }
                                )
                        finally:
                            page.close()
                    context.close()
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
    return findings, f"{time.perf_counter() - started:.1f}s"


def read_baseline(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != "a11y-baseline-v1":
        raise ValueError(f"unsupported baseline schema in {path}")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assembled", required=True, type=Path, help="assembled deploy folder")
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--record", action="store_true", help="replace baseline with this audit")
    parser.add_argument("--out", type=Path, default=Path("scratch/a11y.json"))
    parser.add_argument(
        "--routes", action="append", help="route or route prefix; repeat or comma-separate"
    )
    parser.add_argument("--live-r2", action="store_true", help="fetch R2 data from the live host")
    args = parser.parse_args(argv)
    if not args.assembled.is_dir():
        parser.error(f"assembled directory does not exist: {args.assembled}")
    try:
        routes = filter_routes(discover_routes(), args.routes)
        findings, runtime = audit(args.assembled, routes, live_r2=args.live_r2)
        baseline = read_baseline(args.baseline) if args.baseline.exists() else {"entries": []}
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))

    output = {
        "schema": "a11y-audit-v1",
        "axe_version": "4.14.0",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "routes": routes,
        "viewports": VIEWPORTS,
        "runtime_seconds": runtime,
        "violations": findings,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    if args.record:
        recorded = {
            "schema": "a11y-baseline-v1",
            "axe_version": output["axe_version"],
            "generated_at": output["generated_at"],
            "entries": findings,
        }
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf-8")
        baseline = recorded

    baseline_counts = Counter(
        row["route"] for row in baseline["entries"] if row.get("impact") in {"serious", "critical"}
    )
    failures = compare_violations(findings, baseline["entries"])
    if failures and not args.record:
        # Confirm once: late transitions can make one pass flag a fill that settles a moment later.
        # Only violations seen in both passes fail the check.
        flagged = sorted({row["route"] for row in failures})
        try:
            recheck, _ = audit(args.assembled, flagged)
        except (OSError, ValueError, RuntimeError) as error:
            parser.error(str(error))
        confirmed = compare_violations(recheck, baseline["entries"])
        keys = {(r["route"], r["viewport"], r["rule_id"]) for r in confirmed}
        dropped = [r for r in failures if (r["route"], r["viewport"], r["rule_id"]) not in keys]
        for row in dropped:
            print(f"not confirmed on re-check: {row['route']} {row['viewport']} {row['rule_id']}")
        failures = [r for r in failures if (r["route"], r["viewport"], r["rule_id"]) in keys]
    print(f"Axe 4.14.0 | {len(routes)} routes x {len(VIEWPORTS)} viewports | {runtime}")
    print("route | viewport | rule | impact | nodes | baseline serious/critical")
    for row in findings:
        line = (
            f"{row['route']} | {row['viewport']} | {row['rule_id']} | {row['impact']} | "
            f"{row['node_count']} | {baseline_counts[row['route']]}"
        )
        print(line)
    if failures:
        print(f"FAIL: {len(failures)} new or grown serious/critical violation(s)")
        for row in failures:
            detail = (
                f"{row['route']} {row['viewport']} {row['rule_id']} "
                f"({row['impact']}): {row['node_count']} nodes"
            )
            print("  " + detail)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
