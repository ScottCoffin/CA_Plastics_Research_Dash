"""AT-5 acceptance: Observable Framework shell guardrails (ADR-AT5-SHELL-2026-11-12).

Static checks (always; no Node needed):
  - @observablehq/framework pinned to exactly 1.13.4 in package.json and package-lock.json;
  - the config drops external stylesheets (globalStylesheets: []), and every nav page has a source;
  - global pages (GLOBAL_PAGES) sit at the top of framework/src/; California pages remain under
    framework/src/california/, while templated country pages resolve through framework/src/[scope]/;
    atlas.js resolves data/ from the site root;
  - data files named in regionDataUrl("..."), globalDataUrl("..."), rootDataUrl("...") and
    loadJson("...") literals exist in the folder their helper names: site/data/california/ (the
    default for regionDataUrl and loadJson), site/data/global/, or site/data/ (rootDataUrl, or
    loadJson with {url: rootDataUrl}); see docs/DATA_LAYOUT.md;
  - the shared helpers copied by scripts/sync_shared.mjs exist in site/assets/.
Build checks (with --dist, after `npm run build`):
  - every page rendered; no external CDN or font hosts; no root-absolute asset paths;
  - per-page first-load payload (HTML + preloaded modules + stylesheets) <= 3 MB gzip (C5 landing).

Usage:
    py -3.14 scripts/check_at5.py                # static only (CI)
    py -3.14 scripts/check_at5.py --dist dist    # after building framework/dist
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.regions.atlas import atlas_regions, region_routes, templated_slugs  # noqa: E402

FW = ROOT / "framework"
SRC = FW / "src"
SITE = ROOT / "site"
PIN = "1.13.4"
LANDING_GZIP_BUDGET = 3 * 1024 * 1024
EXTERNAL_HOSTS = (
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "cdn.jsdelivr.net",
    "unpkg.com",
    "esm.sh",
    "cdnjs.cloudflare.com",
)


# Region folders under framework/src (docs/REGION_PAGES.md).
REGIONS = tuple(region.slug for region in atlas_regions())
# Region pages sharing components/region_page.js (REG-1); not in the nav groups.
REGION_PAGES = tuple(f"{slug}/index" for slug in templated_slugs())
# EM-SCOPE-4 module templates; a scope builds one only when its registry row lists it.
SCOPE_MODULE_ROUTES = ("monitoring", "funding", "policy", "resources")
SCOPE_ROUTES = frozenset(
    {
        "index",
        *(route for _, route in region_routes()),
        "institution",
        "topics",
        *SCOPE_MODULE_ROUTES,
    }
)
# Data helpers in framework/src/components/atlas.js -> folder under site/data/ ("" is site/data/).
# loadJson(path) defaults to the California folder; its {url: helper} option picks another one.
DATA_HELPER_FOLDERS = {"regionDataUrl": "california", "globalDataUrl": "global", "rootDataUrl": ""}
DATA_LITERAL = re.compile(
    r'\b(regionDataUrl|globalDataUrl|rootDataUrl)\(\s*"([^"$`]+)"'
    r'|\bloadJson\(\s*"([^"$`]+)"(?:\s*,\s*\{[^}]*?\burl:\s*(\w+))?'
)
# Global pages at the top level of src/ (the landing page and PLAT-2c).
GLOBAL_PAGES = (
    "index.md",
    "about.md",
    "methods.md",
    "ambassadors.md",
    "ambassador_terms.md",
    "explore.md",
    "dev_graph.md",
    "ambassador_moderation.md",
    "quality.md",
    "glossary.md",
    "groups.md",
    "author.md",
    "funding.md",
    # ALERTS-GLOBAL slice 4a: research updates (sign-up, confirm, manage, unsubscribe).
    "updates.md",
    "updates/confirm.md",
    "updates/manage.md",
    "updates/unsubscribe.md",
)
# Built and indexable pages intentionally absent from top-level navigation.
EXTRA_PAGES = ("california/topics",)


def config_pages() -> list[str]:
    """Nav page paths without the leading "/"; "california/" becomes "california/index"."""
    text = (FW / "observablehq.config.js").read_text(encoding="utf-8")
    pages = re.findall(r'path:\s*"/([^"]+)"', text)
    return [page + "index" if page.endswith("/") else page for page in pages]


def static_problems() -> list[str]:
    problems: list[str] = []
    package = json.loads((FW / "package.json").read_text(encoding="utf-8"))
    if package.get("dependencies", {}).get("@observablehq/framework") != PIN:
        problems.append(f"package.json must pin @observablehq/framework to exactly {PIN}")
    lock = json.loads((FW / "package-lock.json").read_text(encoding="utf-8"))
    locked = lock.get("packages", {}).get("node_modules/@observablehq/framework", {}).get("version")
    if locked != PIN:
        problems.append(f"package-lock.json has @observablehq/framework {locked}, expected {PIN}")

    config = (FW / "observablehq.config.js").read_text(encoding="utf-8")
    if not re.search(r"globalStylesheets:\s*\[\s*\]", config):
        problems.append("observablehq.config.js must set globalStylesheets: [] (no external fonts)")
    pages = config_pages()
    if not pages:
        problems.append("observablehq.config.js lists no pages")
    for page in [*pages, *EXTRA_PAGES, *REGION_PAGES, "index"]:
        if page.count("/") > 1 or ("/" in page and page.split("/")[0] not in REGIONS):
            problems.append(f"page {page!r} must be index or sit in a region folder {REGIONS}")
        parts = page.split("/", 1)
        if len(parts) == 2 and parts[0] in templated_slugs():
            source = SRC / "[scope]" / f"{parts[1]}.md"
        else:
            source = SRC / f"{page}.md"
        if not source.is_file():
            problems.append(f"missing page source framework/src/{page}.md")
    for md in SRC.glob("**/*.md"):
        rel = md.relative_to(SRC)
        in_region = len(rel.parts) == 2 and rel.parts[0] in REGIONS
        in_scope = len(rel.parts) == 2 and rel.parts[0] == "[scope]" and rel.stem in SCOPE_ROUTES
        if rel.as_posix() not in GLOBAL_PAGES and not in_region and not in_scope:
            problems.append(
                f"{md.relative_to(ROOT).as_posix()}: pages are global, California, or registered "
                "src/[scope] routes"
            )

    referenced: set[tuple[str, str]] = set()
    for source in [*SRC.glob("*.md"), *SRC.glob("*/*.md"), *SRC.glob("components/**/*.js")]:
        text = source.read_text(encoding="utf-8")
        for helper, literal, load_path, url_helper in DATA_LITERAL.findall(text):
            if helper:
                referenced.add((DATA_HELPER_FOLDERS[helper], literal))
            else:
                folder = DATA_HELPER_FOLDERS.get(url_helper or "regionDataUrl", "california")
                referenced.add((folder, load_path))
    for folder, name in sorted(referenced):
        if name.endswith("/"):  # a folder such as regionDataUrl("bundle/"), not a file
            continue
        if not (SITE / "data" / folder / name).is_file():
            problems.append(f"data file named in a page is missing: site/data/{folder}/{name}")

    sync = (FW / "scripts" / "sync_shared.mjs").read_text(encoding="utf-8")
    block = re.search(r"SHARED_FILES\s*=\s*\[(.*?)\]", sync, re.S)
    for name in re.findall(r'"([^"]+)"', block.group(1) if block else ""):
        if not (SITE / "assets" / name).is_file():
            problems.append(f"sync_shared.mjs copies site/assets/{name}, which does not exist")
    return problems


def gzip_size(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), compresslevel=9))


def build_report(dist: Path) -> tuple[list[str], dict[str, int]]:
    problems: list[str] = []
    payloads: dict[str, int] = {}
    if not dist.is_dir():
        return [f"build folder {dist} not found; run `npm run build` in framework/"], payloads
    pages = ["index", *config_pages(), *EXTRA_PAGES, *REGION_PAGES, "author", "about", "methods"]
    for page in pages:
        html_path = dist / f"{page}.html"
        if not html_path.is_file():
            problems.append(f"page not rendered: {html_path.name}")
            continue
        html = html_path.read_text(encoding="utf-8")
        for host in EXTERNAL_HOSTS:
            if host in html:
                problems.append(f"{html_path.name} references external host {host}")
        if re.search(r'(?:src|href)="/(?!/)', html):
            problems.append(
                f"{html_path.name} uses a root-absolute asset path (breaks the /app/ subpath)"
            )
        assets = re.findall(
            r'<link rel="(?:modulepreload|stylesheet)" href="((?:\.\./|\./)[^"]+)"', html
        )
        total = gzip_size(html_path)
        for asset in dict.fromkeys(assets):
            asset_path = (html_path.parent / asset.split("?")[0]).resolve()
            if asset_path.is_file():
                total += gzip_size(asset_path)
            else:
                problems.append(f"{html_path.name} preloads missing file {asset}")
        payloads[page] = total
        if total > LANDING_GZIP_BUDGET:
            problems.append(
                f"{html_path.name} first load {total} B gzip exceeds {LANDING_GZIP_BUDGET}"
            )
    for js in (dist / "_import").glob("**/*.js"):
        text = js.read_text(encoding="utf-8", errors="replace")
        for host in EXTERNAL_HOSTS:
            if host in text:
                problems.append(
                    f"{js.relative_to(dist).as_posix()} references external host {host}"
                )
    return problems, payloads


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--dist", help="build folder under framework/ to check (e.g. dist)")
    args = parser.parse_args()
    problems = static_problems()
    payloads: dict[str, int] = {}
    if args.dist:
        build_problems, payloads = build_report(FW / args.dist)
        problems += build_problems
    print(
        json.dumps(
            {"pages": ["index", *config_pages()], "first_load_gzip_bytes": payloads}, indent=2
        )
    )
    for problem in problems:
        print(f"FAIL: {problem}")
    if problems:
        return 1
    print("AT-5 checks passed" + (" (static + build)" if args.dist else " (static)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
