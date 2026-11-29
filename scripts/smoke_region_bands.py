"""Chromium DOM smoke over region pages picked by size band (GP-SCALE-4).

Bands over templated atlas regions by works count: the largest, the lower median, the smallest
with works, and one zero-work region when there is one. Ties break by slug. ``--region``
(repeatable) overrides the pick. Each pick is loaded at every view and width from a local server
over an assembled site (scripts/assemble_site.py), like GitHub Pages. A load is a problem when the
status is not 200, a page or console error occurs, the page scrolls sideways, or
``.rg-state-error`` shows.

Usage:
    py -3.14 scripts/smoke_region_bands.py --list
    py -3.14 scripts/smoke_region_bands.py --assembled site --out scratch/bands.json
    py -3.14 scripts/smoke_region_bands.py --assembled site --region thailand --widths 390
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _playwright_local_r2 import install_local_r2_routes  # noqa: E402
from serve_framework_preview import PREFIX, serve_in_background  # noqa: E402

from atlas.regions.atlas import atlas_regions  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
VIEWS = [""] + "authors institutions network topics evidence search about glossary".split()
PAGE_STATE = """() => ({
  overflow: document.documentElement.scrollWidth - innerWidth,
  failed: !!document.querySelector('.rg-state-error'),
  notes: [...document.querySelectorAll('[data-region-note]')]
    .map((n) => n.textContent.trim()).filter(Boolean),
})"""


def pick_bands(works: dict[str, int]) -> list[str]:
    """Band slugs (largest, median, smallest with works, zero-work) from a slug -> count map.

    The median is the lower median of the count-sorted slugs. Duplicates collapse, keeping the
    first band's position. An empty map gives an empty pick.
    """
    by_size = sorted(works, key=lambda slug: (works[slug], slug))
    if not by_size:
        return []
    largest = min(works, key=lambda slug: (-works[slug], slug))
    median = by_size[(len(by_size) - 1) // 2]
    smallest = next((slug for slug in by_size if works[slug] > 0), None)
    zero = next((slug for slug in by_size if works[slug] == 0), None)
    picks = [largest, median, smallest, zero]
    return list(dict.fromkeys(slug for slug in picks if slug is not None))


def work_counts(root: Path = ROOT) -> dict[str, int]:
    """Works per templated atlas region (registry order).

    Reads site/data/<slug>/index.json when it is present; R2-tier regions may keep only their
    committed region.json in Git (GP-SCALE-3), so fall back to its stats.works_total.
    """
    counts: dict[str, int] = {}
    for region in atlas_regions(root):
        if region.templated:
            folder = root / "site" / "data" / region.slug
            index = folder / "index.json"
            if index.is_file():
                counts[region.slug] = len(json.loads(index.read_text(encoding="utf-8"))["works"])
            else:
                summary = json.loads((folder / "region.json").read_text(encoding="utf-8"))
                counts[region.slug] = int(summary.get("stats", {}).get("works_total") or 0)
    return counts


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def load_page(ctx, url: str, width: int, slug: str, view: str) -> dict:
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(str(exc)[:160]))

    def on_console(msg) -> None:
        if msg.type == "error":
            errors.append("console: " + msg.text[:160])

    page.on("console", on_console)
    response = page.goto(url, wait_until="networkidle")
    page.wait_for_timeout(800)
    state = page.evaluate(PAGE_STATE)
    page.close()
    return {
        "w": width,
        "slug": slug,
        "view": view or "index",
        "status": response.status if response else None,
        "errors": errors,
        **state,
    }


def run_smoke(
    base: str, slugs: list[str], widths: list[int], assembled: Path, live_r2: bool = False
) -> list[dict]:
    from playwright.sync_api import sync_playwright  # lazy: --list needs no browser

    rows: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in widths:
            ctx = browser.new_context(viewport={"width": width, "height": 900})
            if not live_r2:
                shards = ROOT / "data" / "processed" / "global" / "author_shards"
                install_local_r2_routes(ctx, assembled, shards if shards.is_dir() else None)
            for slug in slugs:
                for view in VIEWS:
                    url = f"{base}{slug}/{view}"
                    rows.append(load_page(ctx, url, width, slug, view))
            ctx.close()
        browser.close()
    return rows


def problems(row: dict) -> list[str]:
    found = []
    if row["status"] != 200:
        found.append(f"status {row['status']}")
    if row["errors"]:
        found.append("errors " + " | ".join(row["errors"][:2]))
    if row["overflow"] > 0:
        found.append(f"overflow {row['overflow']}px")
    if row["failed"]:
        found.append("region load error")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--assembled", help="folder built by scripts/assemble_site.py")
    parser.add_argument("--region", action="append", help="smoke this slug, not the band pick")
    parser.add_argument("--port", type=int, help="server port (default: a free port)")
    parser.add_argument("--widths", default="1440,390", help="comma-separated viewport widths")
    parser.add_argument("--out", help="write every row as JSON to this path")
    parser.add_argument("--list", action="store_true", help="print the picked slugs and exit")
    parser.add_argument("--live-r2", action="store_true", help="fetch R2 data from the live host")
    args = parser.parse_args(argv)

    counts = work_counts()
    slugs = args.region or pick_bands(counts)
    unknown = [slug for slug in slugs if slug not in counts]
    if unknown:
        parser.error("not templated atlas regions: " + ", ".join(unknown))
    if args.list:
        for slug in slugs:
            print(f"{slug}\t{counts[slug]}")
        return 0
    if not args.assembled:
        parser.error("--assembled is required for the browser run")

    widths = [int(width) for width in args.widths.split(",")]
    port = args.port or free_port()
    server = serve_in_background(port, assembled=str(Path(args.assembled).resolve()))
    try:
        rows = run_smoke(
            f"http://127.0.0.1:{port}{PREFIX}/",
            slugs,
            widths,
            Path(args.assembled).resolve(),
            live_r2=args.live_r2,
        )
    finally:
        server.shutdown()
    if args.out:
        Path(args.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")

    bad = [(row, found) for row in rows if (found := problems(row))]
    print(f"{len(rows)} page loads, {len(bad)} with problems")
    for row, found in bad[:30]:
        print(f"{row['w']}px {row['slug']} {row['view']}: " + "; ".join(found))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
