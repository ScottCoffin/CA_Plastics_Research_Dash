"""Check the core California journeys against an assembled, locally served site."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urljoin

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page

JOURNEYS = ("Search", "Filter", "Author drawer", "Deep link", "Failed data file")


def build_url(base: str, path: str) -> str:
    """Join a site path while preserving any query string or hash in path."""
    return urljoin(base.rstrip("/") + "/", path.lstrip("/"))


def result_table(results: list[dict[str, object]]) -> list[dict[str, object]]:
    """Return journey results in stable report order."""
    by_name = {str(result.get("journey")): result for result in results}
    return [
        by_name.get(name, {"journey": name, "passed": False, "detail": "not run"})
        for name in JOURNEYS
    ]


def passed(results: list[dict[str, object]]) -> bool:
    """Decide whether every required journey passed."""
    return all(bool(row.get("passed")) for row in result_table(results))


def _record(
    results: list[dict[str, object]], name: str, action, context: BrowserContext, shots: Path
) -> None:
    try:
        results.append({"journey": name, "passed": True, "detail": action() or "passed"})
    except Exception as exc:  # Each journey reports independently for useful CI output.
        row: dict[str, object] = {
            "journey": name,
            "passed": False,
            "detail": f"{type(exc).__name__}: {exc}",
        }
        if context.pages:
            filename = f"{name.lower().replace(' ', '-')}.png"
            try:
                context.pages[-1].screenshot(path=str(shots / filename), full_page=True)
                row["screenshot"] = filename
            except Exception:
                pass
        results.append(row)


def _new_page(context: BrowserContext, errors: list[str]) -> Page:
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    return page


def _journeys(context: BrowserContext, base: str, shots: Path) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []

    def search() -> str:
        errors: list[str] = []
        page = _new_page(context, errors)
        page.goto(build_url(base, "/california/search?q=davis"), wait_until="domcontentloaded")
        # Results also link to other sites, which are blocked here; follow one of this site's pages.
        local = "a => a.origin === location.origin"
        links = "[...document.querySelectorAll('[data-atlas-search-results] a[href]')]"
        page.wait_for_function(f"{links}.some({local})", timeout=20000)
        target = page.evaluate(f"{links}.find({local}).href")
        result_page = _new_page(context, errors)
        response = result_page.goto(target, wait_until="domcontentloaded")
        assert response is not None, f"result page did not return a response: {target}"
        assert response.status == 200, f"result page returned {response.status}: {target}"
        assert not errors, "; ".join(errors)
        return f"result page returned 200: {target}"

    def filtered() -> str:
        errors: list[str] = []
        page = _new_page(context, errors)
        page.goto(build_url(base, "/california/authors"), wait_until="domcontentloaded")
        count = page.locator("#expert-count")
        count.wait_for(state="visible", timeout=30000)
        page.wait_for_function(
            "!document.querySelector('#expert-count')?.textContent?.includes('Loading')",
            timeout=30000,
        )
        initial = count.inner_text()
        select = page.locator("#tag-filter")
        page.wait_for_function(
            "document.querySelector('#tag-filter')?.options.length > 1", timeout=30000
        )
        select.select_option(index=1)
        page.wait_for_function(
            "initial => document.querySelector('#expert-count')?.textContent !== initial",
            arg=initial,
            timeout=20000,
        )
        changed = count.inner_text()
        hash_state = page.evaluate("location.hash")
        page.reload(wait_until="domcontentloaded")
        page.wait_for_function(
            "!document.querySelector('#expert-count')?.textContent?.includes('Loading')",
            timeout=30000,
        )
        if hash_state:
            assert page.evaluate("location.hash") == hash_state, (
                "filter URL state did not survive reload"
            )
            assert page.locator("#tag-filter").input_value(), (
                "filter control did not restore after reload"
            )
        page.locator("#clear-all-filters").click()
        page.wait_for_function("document.querySelector('#tag-filter')?.value === ''", timeout=10000)
        page.wait_for_function(
            "changed => document.querySelector('#expert-count')?.textContent !== changed",
            arg=changed,
            timeout=20000,
        )
        assert not errors, "; ".join(errors)
        return f"count changed ({initial} → {changed}) and clearing restored the list"

    def drawer() -> str:
        errors: list[str] = []
        page = _new_page(context, errors)
        page.goto(build_url(base, "/california/authors"), wait_until="domcontentloaded")
        page.locator("#expert-count").wait_for(state="visible", timeout=30000)
        page.wait_for_function(
            "document.querySelectorAll('#expert-rows .expert-link').length > 0", timeout=30000
        )
        opener = page.locator("#expert-rows .expert-link").first
        opener.focus()
        opener.press("Enter")
        dialog = page.get_by_role("dialog")
        dialog.wait_for(state="visible", timeout=15000)
        assert dialog.locator(":focus").count() == 1, "focus did not enter dialog"
        for _ in range(30):
            page.keyboard.press("Tab")
            assert dialog.locator(":focus").count() == 1, "Tab moved focus outside dialog"
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden", timeout=10000)
        assert opener.evaluate("el => el === document.activeElement"), (
            "focus did not return to opener"
        )
        assert not errors, "; ".join(errors)
        return "keyboard opened dialog, trapped 30 Tabs, and returned focus on Escape"

    def deep_link() -> str:
        errors: list[str] = []
        page = _new_page(context, errors)
        page.goto(build_url(base, "/california/authors"), wait_until="domcontentloaded")
        page.wait_for_function(
            "document.querySelector('#expert-rows .expert-link')?.dataset.authorId", timeout=30000
        )
        author_id = page.locator("#expert-rows .expert-link").first.get_attribute("data-author-id")
        direct = _new_page(context, errors)
        direct.goto(
            build_url(base, f"/california/authors#author={author_id}"),
            wait_until="domcontentloaded",
        )
        direct.get_by_role("dialog").wait_for(state="visible", timeout=30000)
        unknown = _new_page(context, errors)
        unknown.goto(
            build_url(base, "/california/authors#author=unknownjourneyid"),
            wait_until="domcontentloaded",
        )
        unknown.locator("#expert-count").wait_for(state="visible", timeout=30000)
        unknown.wait_for_function(
            "!document.querySelector('#expert-count')?.textContent?.includes('Loading')",
            timeout=30000,
        )
        assert unknown.locator("#expert-list").is_visible(), "unknown author left the list unusable"
        assert not errors, "; ".join(errors)
        return f"#author={author_id} opened directly; unknown id left page usable"

    def failed_data() -> str:
        errors: list[str] = []
        page = _new_page(context, errors)
        page.route("**/topics_timeseries.json", lambda route: route.abort())
        page.goto(build_url(base, "/california/topics"), wait_until="domcontentloaded")
        message = page.get_by_text("The topic data could not be loaded.", exact=True)
        message.wait_for(state="visible", timeout=30000)
        assert not page.get_by_text("Loading the topic series.", exact=True).is_visible(), (
            "loading text remained"
        )
        assert not errors, "; ".join(errors)
        return "plain failure text shown after data abort; no uncaught page error"

    for label, action in zip(JOURNEYS, (search, filtered, drawer, deep_link, failed_data)):
        _record(results, label, action, context, shots)
    return result_table(results)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Base URL of the assembled site")
    parser.add_argument("--out", required=True, type=Path, help="JSON report path")
    parser.add_argument(
        "--shots",
        type=Path,
        default=Path("scratch/journey-shots"),
        help="Failure screenshot directory",
    )
    args = parser.parse_args()
    # Imported here so the helper tests run where Playwright is not installed.
    from playwright.sync_api import sync_playwright

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.shots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        context.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith(args.base.rstrip("/") + "/")
                or route.request.url == args.base.rstrip("/")
                else route.abort()
            ),
        )
        results = _journeys(context, args.base, args.shots)
        browser.close()
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    for row in results:
        print(f"{row['journey']}: {'PASS' if row['passed'] else 'FAIL'} — {row['detail']}")
    return 0 if passed(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
