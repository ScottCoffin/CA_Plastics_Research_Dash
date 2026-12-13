"""Verify that the current Pages build is live and serves its key routes."""

from __future__ import annotations

import hashlib
import json
import os
import random
import sys
import time
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

BASE = "https://plastiverse.live"
COMMIT = os.environ.get("EXPECTED_COMMIT", "")
RUN_ID = os.environ.get("EXPECTED_RUN_ID", "")
TIMEOUT_SECONDS = 8 * 60


@dataclass
class Result:
    path: str
    status: int
    content_type: str
    detail: str


def open_url(url: str, opener=urlopen):
    request = Request(url, headers={"User-Agent": "Plastiverse-Deploy-Check/1.0"})
    try:
        return opener(request, timeout=15)
    except HTTPError as error:
        return error


def fetch(path: str, opener=urlopen) -> tuple[int, str, bytes]:
    separator = "&" if "?" in path else "?"
    url = urljoin(BASE, path) + f"{separator}deploy_check={quote(COMMIT or 'local')}"
    response = open_url(url, opener)
    return (
        response.status,
        response.headers.get("Content-Type", "").split(";", 1)[0],
        response.read(),
    )


def sitemap_paths(opener=urlopen) -> list[str]:
    _, _, body = fetch("/sitemap.xml", opener)
    root = ElementTree.fromstring(body)
    if root.tag.endswith("sitemapindex"):
        sitemap_urls = [node.text for node in root.findall(".//{*}loc") if node.text]
        url_nodes = []
        for sitemap_url in sitemap_urls:
            sitemap_path = urlsplit(sitemap_url).path
            _, _, child = fetch(sitemap_path, opener)
            url_nodes.extend(ElementTree.fromstring(child).findall(".//{*}loc"))
    else:
        url_nodes = root.findall(".//{*}loc")
    urls = sorted(
        urlsplit(node.text or "").path
        for node in url_nodes
        if node.text and urlsplit(node.text).netloc == "plastiverse.live"
    )
    authors = [path for path in urls if path.startswith("/authors/") and path.endswith("/")]
    digest = hashlib.sha256(COMMIT.encode()).digest()
    if not authors:
        raise RuntimeError("sitemap has no author page")
    author = authors[int.from_bytes(digest[:4], "big") % len(authors)]
    rng = random.Random(COMMIT)
    picks = sorted(rng.sample(urls, min(5, len(urls))))
    return [author, *picks]


def check_once(opener=urlopen) -> list[Result]:
    paths = [
        ("/", "text/html"),
        ("/explore", "text/html"),
        ("/world/", "text/html"),
        ("/world/authors", "text/html"),
        ("/california/", "text/html"),
        ("/california/authors", "text/html"),
        ("/france/", "text/html"),
        ("/funding", "text/html"),
        ("/updates", "text/html"),
        ("/sitemap.xml", "application/xml"),
        ("/robots.txt", "text/plain"),
        ("/feed.xml", "application/xml"),
        ("/status.html", "text/html"),
        ("/data/global/regions.json", "application/json"),
        ("/assets/region-data/region_registry.js", "text/javascript"),
        ("/build.json", "application/json"),
    ]
    dynamic = sitemap_paths(opener)
    paths.extend((path, "text/html") for path in dynamic)
    results = []
    failures = []
    for path, expected_type in paths:
        status, content_type, body = fetch(path, opener)
        acceptable_types = {expected_type}
        if expected_type == "application/xml":
            acceptable_types.update({"text/xml", "application/rss+xml"})
        if expected_type == "text/javascript":
            acceptable_types.add("application/javascript")
        ok = status == 200 and bool(body.strip()) and content_type in acceptable_types
        if expected_type == "text/html":
            ok = ok and b"<title" in body.lower()
        if path == "/build.json" and ok:
            marker = json.loads(body)
            # A newer deploy may already have replaced this one; its own check covers it.
            served = str(marker.get("run_id", ""))
            newer = served.isdecimal() and RUN_ID.isdecimal() and int(served) > int(RUN_ID)
            ok = newer or (marker.get("commit") == COMMIT and served == RUN_ID)
        if not ok:
            failures.append(f"{path}: status={status}, type={content_type}, bytes={len(body)}")
        results.append(Result(path, status, content_type, "ok" if ok else "FAIL"))
    missing = "/__deploy-check-missing-" + (COMMIT[:12] or "local") + "/"
    status, content_type, body = fetch(missing, opener)
    own_page = b"Plastiverse Live" in body
    ok = status == 404 and bool(body.strip()) and content_type == "text/html" and own_page
    results.append(Result(missing, status, content_type, "ok" if ok else "FAIL"))
    if not ok:
        failures.append(
            f"{missing}: expected branded HTML 404, got status={status}, type={content_type}"
        )
    if failures:
        raise RuntimeError("\n".join(failures))
    return results


def write_summary(results: list[Result], error: str) -> None:
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary:
        return
    with open(summary, "a", encoding="utf-8") as stream:
        stream.write(
            "## Live deployment check\n\n| Path | Status | Content type | Result |\n"
            "|---|---:|---|---|\n"
        )
        for row in results:
            stream.write(f"| `{row.path}` | {row.status} | {row.content_type} | {row.detail} |\n")
        if not results:
            stream.write(f"| Live route set | — | — | FAIL: {error.replace('|', '/')} |\n")
        if error:
            stream.write(f"\nFailure: `{error.replace('`', '')}`\n")


def main() -> int:
    if not COMMIT or not RUN_ID:
        print("EXPECTED_COMMIT and EXPECTED_RUN_ID are required", file=sys.stderr)
        return 2
    deadline = time.monotonic() + TIMEOUT_SECONDS
    last_error = ""
    while time.monotonic() < deadline:
        try:
            results = check_once()
            write_summary(results, "")
            print(
                f"Live deployment matches commit {COMMIT} (run {RUN_ID}); "
                f"{len(results)} URLs passed"
            )
            return 0
        except Exception as error:  # retries cover Pages' documented stale cache window
            last_error = str(error)
            print(f"Deployment not ready: {last_error}", file=sys.stderr)
            time.sleep(min(30, max(1, deadline - time.monotonic())))
    write_summary([], last_error)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
