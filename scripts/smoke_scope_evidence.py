"""Browser smoke for a scope's Evidence page (EM-SCOPE-1): first data, table, and every lazy path.

Loads <base>/<slug>/evidence in headless Chromium and reports the first-load data requests and
bytes, table rows, DOM size and author links, then checks paging, the Title sort, a title query from
the URL hash and a search applied on blur. Exits 1 on a page error, an empty table, or (for region
scopes) a heavy file (works_detail.json, works_index.json, index.json) on first load.

Usage:
    py -3.14 scripts/smoke_scope_evidence.py --site <assembled dir> --slug thailand
    py -3.14 scripts/smoke_scope_evidence.py --base https://plastiverse.live --slug china
    py -3.14 scripts/smoke_scope_evidence.py --site <d> --slug world --query ?regiondata=/agg/world/
Local folders are served on 127.0.0.1 with .html page URLs; live bases use clean URLs.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import sys
import threading
from pathlib import Path

HEAVY = ("works_detail.json", "works_index.json", "/index.json")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def serve(folder: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    handler = functools.partial(QuietHandler, directory=str(folder))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def data_path(url: str) -> str:
    return url.split("?", 1)[0].split("/data/", 1)[-1].split("/regions/", 1)[-1]


def run(base: str, slug: str, suffix: str) -> int:
    from playwright.sync_api import sync_playwright

    problems: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors: list[str] = []
        loaded: list[tuple[str, int]] = []
        page.on("pageerror", lambda error: errors.append(str(error)[:200]))

        def on_response(response) -> None:
            if ".json" in response.url or ".bin" in response.url:
                try:
                    size = len(response.body())
                except Exception:  # noqa: BLE001 - a redirect or aborted body has no size
                    size = 0
                loaded.append((data_path(response.url), size))

        page.on("response", on_response)
        page_urls: list[str] = []
        page.on("request", lambda request: page_urls.append(request.url.split("?", 1)[0]))
        url = f"{base}/{slug}/evidence{suffix}"
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector("#ev-table tbody tr td", timeout=60000)
        page.wait_for_function(
            "() => ![...document.querySelectorAll('#ev-table tbody tr')]"
            ".some((row) => row.textContent.includes('Loading…'))",
            timeout=60000,
        )
        first = list(loaded)
        rows = page.locator("#ev-table tbody tr").count()
        print(f"{slug}: {page.locator('#evidence-status').inner_text()}")
        nodes = page.evaluate("document.querySelectorAll('*').length")
        print(f"table rows {rows}, DOM nodes {nodes}")
        print(f"author links {page.locator('#ev-table tbody a[href*=author]').count()}")
        print(f"first-load data {sum(size for _, size in first):,} bytes:")
        for path, size in first:
            print(f"  {size:>10,}  {path}")
        heavy = [path for path, _ in first if path.endswith(HEAVY) and "/views/" not in path]
        if slug != "california" and heavy:
            problems.append(f"heavy files on first load: {heavy}")
        if rows == 0:
            problems.append("empty table")
        journal_rows = page.locator(".ev-journal-list .ev-option").count()
        print(f"journal rows built {journal_rows}")
        core_url = next((r for r in page_urls if r.endswith("views/evidence_core.json")), None)
        rare = None
        if core_url:
            rare = page.evaluate(
                "async (url) => (await (await fetch(url)).json()).lists.journal.at(-1)", core_url
            )
        if rare:
            page.fill(".ev-journal-search", rare)
            page.wait_for_timeout(800)
            option = page.locator(".ev-journal-list .ev-option", has_text=rare).first
            if not option.count() or not option.is_visible():
                problems.append(f"journal search did not show {rare!r}")
            else:
                option.locator("input").check()
                page.wait_for_timeout(1500)
                count = page.locator("#evidence-count").inner_text()[:60]
                print(f"rare journal {rare[:40]!r}: {count}")
                option.locator("input").uncheck()
            page.fill(".ev-journal-search", "")
            page.wait_for_timeout(800)
        else:
            print("journal check skipped: the scope lists no journals")
        nxt = page.locator('#ev-table [data-role="next"]')
        if nxt.count() and nxt.is_enabled():
            nxt.click()
            page.wait_for_timeout(1500)
            print("next page:", page.locator("#ev-table tbody tr").first.inner_text()[:60])
        page.locator('#ev-table button.ev-sort[data-sort="title"]').first.click()
        page.wait_for_timeout(4000)
        print("title sort:", page.locator("#ev-table tbody tr").first.inner_text()[:60])
        page.goto(f"{url}#q=microplastic", wait_until="networkidle")
        page.wait_for_selector("#ev-table tbody tr td", timeout=60000)
        page.wait_for_timeout(2500)
        print("hash query:", page.locator("#evidence-count").inner_text()[:70])
        page.fill("#evidence-search", "polymer")
        page.locator("#evidence-year-from").focus()
        page.wait_for_timeout(2000)
        print("blur search:", page.locator("#evidence-count").inner_text()[:70])
        if errors:
            problems.append(f"page errors: {errors}")
        browser.close()
    for problem in problems:
        print("FAIL", problem)
    return int(bool(problems))


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--site", type=Path, help="assembled deploy folder")
    where.add_argument("--base", help="live base URL, e.g. https://plastiverse.live")
    parser.add_argument("--slug", required=True)
    parser.add_argument(
        "--query",
        default="",
        help="query string for the page URL, e.g. ?regiondata=/agg/world/ for local R2-tier data",
    )
    args = parser.parse_args(argv)
    if args.query and not args.query.startswith("?"):
        parser.error("--query must start with ?")
    if args.base:
        return run(args.base.rstrip("/"), args.slug, args.query)
    server, base = serve(args.site.resolve())
    try:
        return run(base, args.slug, ".html" + args.query)
    finally:
        server.shutdown()


if __name__ == "__main__":
    sys.exit(main())
