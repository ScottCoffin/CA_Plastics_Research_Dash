"""Take the launch-kit pictures of the live site (``docs/LAUNCH_PLAN.md``).

Run by hand; needs network.

Usage: ``py -3.14 scripts/build_launch_shots.py [--base https://plastiverse.live]``
"""

from __future__ import annotations

import argparse
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "launch"
SHOTS = {
    "landing": "/",
    "explore": "/explore",
    "country": "/kenya/",
    "evidence": "/world/evidence",
}


def main() -> int:
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="https://plastiverse.live")
    base = parser.parse_args().base.rstrip("/")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for name, route in SHOTS.items():
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(base + route, wait_until="networkidle")
            page.wait_for_timeout(2500)
            page.screenshot(path=str(OUT / f"{name}.png"))
            page.close()
            print(f"wrote docs/launch/{name}.png")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
