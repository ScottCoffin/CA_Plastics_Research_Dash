"""Offline link check for the regional pages of an assembled site (GP-10b).

Scans the top-level ``<site>/<region>/*.html`` pages and checks every ``href`` on ``<a>``/``<link>``
and every ``src`` on ``<script>``/``<img>``. External schemes (http, https, mailto, tel, data,
javascript, ...), protocol-relative ``//`` URLs and empty values are ignored. Relative and
root-relative URLs are resolved against the page URL and mapped to a file in the site: a trailing
``/`` means ``index.html``; otherwise the file is tried as-is, then with ``.html`` appended. A
``#fragment`` on an ``.html`` target must match an ``id`` in that target page.

Usage:
    py -3.14 scripts/check_region_links.py --site <assembled site dir>
    py -3.14 scripts/check_region_links.py --site <dir> --region norway --region belgium

Prints one line per problem (``<page> -> <href>: missing file|missing anchor``) and a summary.
Exit status: 0 when there are no problems, 1 when there are, 2 for bad arguments.
"""

from __future__ import annotations

import argparse
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from atlas.regions.atlas import templated_slugs  # noqa: E402

DEFAULT_REGIONS = templated_slugs()
GLOBAL_REFERENCE_PAGES = ("about.html", "methods.html")
LINK_ATTRIBUTES = {"a": "href", "link": "href", "script": "src", "img": "src"}


class _PageScan(HTMLParser):
    """Collects the link-bearing attribute values and every ``id`` of one page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.refs: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.add(str(values["id"]))
        attribute = LINK_ATTRIBUTES.get(tag)
        value = values.get(attribute) if attribute else None
        if value and value.strip():
            self.refs.append(value.strip())


def _scan(path: Path) -> _PageScan:
    scanner = _PageScan()
    scanner.feed(path.read_text(encoding="utf-8", errors="replace"))
    scanner.close()
    return scanner


def _resolve(page_url: str, href: str) -> tuple[str, str] | None:
    """``(url path, fragment)`` for a site-internal reference, or None when it is not checked."""
    if href.startswith("//") or urlsplit(href).scheme:
        return None
    parts = urlsplit(urljoin(page_url, href))
    return parts.path, unquote(parts.fragment)


def _target_file(site: Path, url_path: str) -> Path | None:
    """The file a site URL path serves, or None when nothing in the site serves it."""
    decoded = unquote(url_path)
    relative = decoded.lstrip("/")
    if not relative or decoded.endswith("/"):
        candidates = [site / relative / "index.html"]
    else:
        candidates = [site / relative, site / (relative + ".html")]
    site_root = site.resolve()
    for candidate in candidates:
        if candidate.is_file() and candidate.resolve().is_relative_to(site_root):
            return candidate
    return None


def scan_site(site: Path, regions: list[str], *, global_reference: bool = False) -> dict[str, Any]:
    """Check regional pages and, by default in the CLI, the global reference pages."""
    problems: list[str] = []
    pages: list[Path] = []
    links = 0
    ids_by_file: dict[Path, set[str]] = {}

    def ids_of(path: Path) -> set[str]:
        if path not in ids_by_file:
            ids_by_file[path] = _scan(path).ids
        return ids_by_file[path]

    for region in regions:
        folder = site / region
        if not folder.is_dir():
            problems.append(f"{region}/: missing region folder")
            continue
        pages.extend(sorted(folder.glob("*.html")))
    if global_reference:
        for filename in GLOBAL_REFERENCE_PAGES:
            if (site / filename).is_file():
                pages.append(site / filename)
            else:
                problems.append(f"{filename}: missing global reference page")

    for page in pages:
        label = page.relative_to(site).as_posix()
        scan = _scan(page)
        ids_by_file.setdefault(page, scan.ids)
        for href in scan.refs:
            resolved = _resolve(f"/{label}", href)
            if resolved is None:
                continue
            links += 1
            url_path, fragment = resolved
            target = _target_file(site, url_path)
            if target is None:
                problems.append(f"{label} -> {href}: missing file")
            elif fragment and target.suffix == ".html" and fragment not in ids_of(target):
                problems.append(f"{label} -> {href}: missing anchor")
    return {"pages": len(pages), "links": links, "problems": problems}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--site", required=True, type=Path, help="assembled site folder")
    parser.add_argument(
        "--region",
        action="append",
        dest="regions",
        help="region folder to scan (repeatable; default: all templated regions and About/Methods)",
    )
    args = parser.parse_args(argv)
    if not args.site.is_dir():
        parser.error(f"not a directory: {args.site}")
    regions = args.regions or list(DEFAULT_REGIONS)
    result = scan_site(args.site, regions, global_reference=args.regions is None)
    for line in result["problems"]:
        print(line)
    print(
        f"region links: {result['pages']} pages, {result['links']} links checked, "
        f"{len(result['problems'])} problems"
    )
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
