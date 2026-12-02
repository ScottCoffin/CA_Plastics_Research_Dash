"""Browser-check local parameterised scope routes at desktop and mobile widths."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

WIDTHS = (1440, 390)
PICKER_SCOPES = ("china", "kenya", "grenada", "africa", "world")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def translate_path(self, path: str) -> str:
        translated = Path(super().translate_path(path))
        if not translated.exists() and not translated.suffix:
            html = translated.with_suffix(".html")
            if html.is_file():
                return str(html)
        return str(translated)


def serve(folder: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = functools.partial(QuietHandler, directory=str(folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def _check(
    deploy: Path,
    base_url: str,
    shots: Path | None,
    scopes: tuple[str, ...],
    registry_entries: dict[str, dict],
) -> int:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for scope in scopes:
            for width in WIDTHS:
                page = browser.new_page(viewport={"width": width, "height": 1000})
                errors: list[str] = []
                outside: list[str] = []
                bad_responses: list[str] = []
                page.on("pageerror", lambda error: errors.append(str(error)[:250]))
                page.on(
                    "console",
                    lambda message: (
                        errors.append(message.text[:250]) if message.type == "error" else None
                    ),
                )
                local_netloc = urlsplit(base_url).netloc
                page.on(
                    "request",
                    lambda request, local_netloc=local_netloc: (
                        outside.append(request.url)
                        if urlsplit(request.url).scheme in {"http", "https"}
                        and urlsplit(request.url).netloc != local_netloc
                        else None
                    ),
                )
                page.on(
                    "response",
                    lambda response: (
                        bad_responses.append(f"{response.status} {response.url}")
                        if response.status >= 400
                        else None
                    ),
                )
                url = f"{base_url}/{scope}/"
                response = page.goto(url, wait_until="networkidle")
                if response is None or response.status != 200:
                    problems.append(f"{scope} {width}px overview did not return HTTP 200")
                try:
                    page.wait_for_selector(".ss-crumbs li", timeout=30000)
                    page.wait_for_selector("#rg-root .rg-hero", timeout=30000)
                    page.wait_for_selector(".pv-region-header", timeout=30000)
                    page.wait_for_selector(".pv-region-footer", timeout=30000)
                except Exception as exc:  # noqa: BLE001 - browser diagnostics are printed below
                    problems.append(f"{scope} {width}px overview did not finish mounting: {exc}")
                if page.locator(".pv-region-header").count() == 0:
                    problems.append(f"{scope} {width}px has no Plastiverse region header")
                footer_text = " ".join(page.locator(".pv-region-footer").all_text_contents())
                if scope != "california" and "California" in footer_text:
                    problems.append(f"{scope} {width}px footer contains California text")

                chart_labels = page.locator(".rg-chart text.rg-axis").evaluate_all(
                    "labels => labels.map(label => {"
                    "const box = label.getBBox();"
                    "const view = label.ownerSVGElement.viewBox.baseVal;"
                    "return {text: label.textContent, x: box.x, y: box.y, "
                    "right: box.x + box.width, "
                    "bottom: box.y + box.height, width: view.width, height: view.height};"
                    "})"
                )
                if page.locator(".rg-chart").count() and not chart_labels:
                    problems.append(f"{scope} {width}px has no works-per-year axis labels")
                clipped = [
                    label
                    for label in chart_labels
                    if label["x"] < 0
                    or label["y"] < 0
                    or label["right"] > label["width"] + 0.1
                    or label["bottom"] > label["height"] + 0.1
                ]
                if clipped:
                    problems.append(
                        f"{scope} {width}px has clipped works-per-year labels: {clipped[:3]}"
                    )
                crumbs = tuple(
                    text.strip() for text in page.locator(".ss-crumbs li").all_text_contents()
                )
                entry = registry_entries[scope]
                expected_crumbs = (
                    ("World",)
                    if scope == "world"
                    else (
                        ("World",)
                        if not entry.get("continent")
                        or entry.get("continent") == "Other"
                        or entry.get("continent") == entry.get("name")
                        else ("World", entry["continent"])
                    )
                    + (entry["name"],)
                )
                if crumbs != expected_crumbs:
                    problems.append(
                        f"{scope} breadcrumbs were {crumbs!r}, expected {expected_crumbs!r}"
                    )

                switch = page.locator("#ss-input")
                for target in PICKER_SCOPES:
                    switch.fill(target)
                    option = page.locator('#ss-list [role="option"]').filter(
                        has_text=target.title()
                    )
                    if option.count() == 0:
                        problems.append(f"{scope} switcher did not list {target}")
                switch.press("Escape")

                if scope == "grenada":
                    body_text = page.locator("#rg-root").inner_text()
                    works_value = page.locator(".rg-stat-grid .rg-stat").first.inner_text()
                    if "small scope: one page" not in body_text.lower() or "3" not in works_value:
                        problems.append(
                            f"Grenada did not show its 3-work small-scope layout at {width}px "
                            f"(eyebrow={body_text[:80]!r}, works={works_value!r})"
                        )
                    if page.locator(".ss-tabs a").count():
                        problems.append("Grenada small-scope layout unexpectedly shows view tabs")

                overflow = page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth + 1"
                )
                if overflow:
                    problems.append(f"{scope} has horizontal overflow at {width}px")
                robots = page.locator('meta[name="robots"]').get_attribute("content")
                if robots != "noindex":
                    problems.append(f"{scope} preview page has no noindex metadata")
                if shots:
                    shots.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(shots / f"{scope}-{width}.png"), full_page=True)

                if errors:
                    problems.append(f"{scope} {width}px page errors: {errors}")
                if outside:
                    problems.append(f"{scope} {width}px requested outside localhost: {outside[:3]}")
                if bad_responses:
                    problems.append(
                        f"{scope} {width}px missing/failed requests: {bad_responses[:5]}"
                    )
                page.close()

            if scope in {"china", "kenya"} and (deploy / scope / "evidence.html").is_file():
                page = browser.new_page(viewport={"width": 1440, "height": 1000})
                errors = []
                outside = []
                bad_responses = []
                page.on("pageerror", lambda error: errors.append(str(error)[:250]))
                page.on(
                    "console",
                    lambda message: (
                        errors.append(message.text[:250]) if message.type == "error" else None
                    ),
                )
                local_netloc = urlsplit(base_url).netloc
                page.on(
                    "request",
                    lambda request, local_netloc=local_netloc: (
                        outside.append(request.url)
                        if urlsplit(request.url).scheme in {"http", "https"}
                        and urlsplit(request.url).netloc != local_netloc
                        else None
                    ),
                )
                page.on(
                    "response",
                    lambda response: (
                        bad_responses.append(f"{response.status} {response.url}")
                        if response.status >= 400
                        else None
                    ),
                )
                response = page.goto(f"{base_url}/{scope}/evidence", wait_until="networkidle")
                if response is None or response.status != 200:
                    problems.append(f"{scope} Evidence did not return HTTP 200")
                try:
                    page.wait_for_selector("#ev-table tbody tr td", timeout=60000)
                except Exception as exc:  # noqa: BLE001 - browser diagnostics are printed below
                    problems.append(f"{scope} Evidence table did not load: {exc}")
                if page.locator("#ev-table tbody tr").count() == 0:
                    problems.append(f"{scope} Evidence table has no rows")
                if errors:
                    problems.append(f"{scope} Evidence page errors: {errors}")
                if outside:
                    problems.append(f"{scope} Evidence requested outside localhost: {outside[:3]}")
                if bad_responses:
                    problems.append(
                        f"{scope} Evidence missing/failed requests: {bad_responses[:5]}"
                    )
                page.close()
        browser.close()
    if problems:
        for problem in problems:
            print(f"FAIL {problem}")
    else:
        print(f"PASS {len(scopes)} scope overview(s) at 1440/390 px; Evidence tables checked.")
    return int(bool(problems))


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--deploy", required=True, type=Path, help="assembled preview deployment directory"
    )
    parser.add_argument("--shots", type=Path, help="directory for 1440/390 overview screenshots")
    args = parser.parse_args(argv)
    deploy = args.deploy.resolve()
    registry = json.loads((deploy / "data" / "global" / "regions.json").read_text(encoding="utf-8"))
    registry_entries = {
        entry["slug"]: entry
        for entry in registry.get("regions", [])
        if isinstance(entry, dict) and isinstance(entry.get("slug"), str)
    }
    scopes = tuple(
        scope
        for scope in PICKER_SCOPES
        if scope in registry_entries
        and (deploy / scope / "index.html").is_file()
        and "views" in registry_entries[scope]
    )
    if not scopes:
        parser.error("deploy contains no staged preview scope pages")
    server, base_url = serve(deploy)
    try:
        result = _check(
            deploy, base_url, args.shots.resolve() if args.shots else None, scopes, registry_entries
        )
    finally:
        server.shutdown()
    return result


if __name__ == "__main__":
    sys.exit(main())
