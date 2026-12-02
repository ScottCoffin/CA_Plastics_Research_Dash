"""Stage and build a local Framework preview of parameterised scope routes."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
FRAMEWORK = REPO / "framework"
DEFAULT_SCOPES = ("china", "kenya", "grenada", "africa", "world")
COUNTRY_SCOPES = {"china", "kenya", "grenada"}


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )


def _scope_count(folder: Path, registry_entry: dict[str, Any]) -> int | None:
    try:
        region = _read_json(folder / "region.json")
    except ValueError:
        region = {}
    stats = region.get("stats") if isinstance(region.get("stats"), dict) else {}
    for value in (stats.get("works_total"), registry_entry.get("works")):
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return value
    return None


def _allow_out(out: Path) -> bool:
    """Tests stage under pytest's temp root, which may live outside the repo."""
    import tempfile

    temp = Path(tempfile.gettempdir()).resolve()
    return temp in out.parents and "pytest" in str(out).lower()


def stage_preview(data_root: Path, overviews: Path, out: Path, scopes: tuple[str, ...]) -> Path:
    """Create an isolated Framework source tree and its local data payloads."""
    data_root = data_root.resolve()
    overviews = overviews.resolve()
    out = out.resolve()
    scratch = (REPO / "scratch").resolve()
    if out == scratch or scratch not in out.parents and not _allow_out(out):
        raise ValueError(f"--out must be a child of {scratch}; got {out}")
    if not scopes or len(set(scopes)) != len(scopes):
        raise ValueError("--scopes must contain unique scope names")
    unknown = set(scopes) - set(DEFAULT_SCOPES)
    if unknown:
        raise ValueError(f"Unsupported preview scope(s): {', '.join(sorted(unknown))}")

    src = out / "src"
    dist = out / "dist"
    deploy = out / "deploy"
    for target in (src, dist, deploy):
        if target.exists():
            shutil.rmtree(target)
    src.mkdir(parents=True)
    shutil.copytree(FRAMEWORK / "src" / "components", src / "components")
    design = FRAMEWORK / "src" / "design"
    if design.is_dir():
        shutil.copytree(design, src / "design")
    _stage_registry_module(src / "components" / "region_registry.js", scopes)
    style = FRAMEWORK / "src" / "style.css"
    if style.is_file():
        shutil.copy2(style, src / "style.css")
    framework_cache = FRAMEWORK / "src" / ".observablehq" / "cache"
    if framework_cache.is_dir():
        shutil.copytree(framework_cache, src / ".observablehq" / "cache")
    assets = FRAMEWORK / "src" / "assets"
    if assets.is_dir():
        shutil.copytree(assets, src / "assets")
    shutil.copytree(FRAMEWORK / "preview" / "src" / "[scope]", src / "[scope]")

    global_data = src / "data" / "global"
    registry_path = data_root / "global" / "regions.json"
    registry = _read_json(registry_path)
    entries = registry.get("regions")
    if not isinstance(entries, list):
        raise ValueError(f"{registry_path} has no regions list")
    by_slug = {entry.get("slug"): entry for entry in entries if isinstance(entry, dict)}
    for scope in scopes:
        if scope in COUNTRY_SCOPES:
            source = data_root / scope
            if not source.is_dir():
                raise ValueError(f"Missing data folder for {scope}: {source}")
            target = src / "data" / scope
            shutil.copytree(source, target)
            entry = by_slug.get(scope)
            if not entry:
                raise ValueError(f"{scope} is absent from {registry_path}")
            entry.update(
                {
                    "kind": "country",
                    "parent": entry.get("parent")
                    or str(entry.get("continent", "Other")).lower().replace(" ", "-"),
                    "hostingTier": "pages",
                    "views": ["index", "evidence"],
                }
            )
            entry["works"] = _scope_count(target, entry)
        else:
            source = overviews / scope / "region.json"
            if not source.is_file():
                raise ValueError(f"Missing overview data for {scope}: {source}")
            target = src / "data" / scope
            target.mkdir(parents=True)
            aggregate_region = _read_json(source)
            aggregate_region["kind"] = "world" if scope == "world" else "continent"
            aggregate_region["parent"] = None if scope == "world" else "world"
            _write_json(target / "region.json", aggregate_region)
            works = _scope_count(target, {})
            if works is None:
                raise ValueError(f"No non-negative works_total in {source}")
            name = "World" if scope == "world" else "Africa"
            entries[:] = [
                entry
                for entry in entries
                if not isinstance(entry, dict) or entry.get("slug") != scope
            ]
            aggregate = {
                "slug": scope,
                "name": name,
                "iso": None,
                "kind": "world" if scope == "world" else "continent",
                "parent": None if scope == "world" else "world",
                "continent": "Other" if scope == "world" else name,
                "works": works,
                "authors": None,
                "institutions": None,
                "hostingTier": "pages",
                "views": ["index"],
            }
            entries.append(aggregate)
    global_data.mkdir(parents=True, exist_ok=True)
    _write_json(global_data / "regions.json", registry)

    return out


def _stage_registry_module(path: Path, scopes: tuple[str, ...]) -> None:
    """Make the copied runtime registry serve the preview scopes from staged Pages data."""
    source = path.read_text(encoding="utf-8")
    for scope in scopes:
        pattern = re.compile(
            rf'(Object\.freeze\(\{{slug: "{re.escape(scope)}",[^\n]*hostingTier: ")[^"]+("\}}\),)'
        )
        source, replacements = pattern.subn(r"\1pages\2", source, count=1)
        if scope in COUNTRY_SCOPES and replacements != 1:
            raise ValueError(f"Could not set staged hosting tier for {scope} in {path}")
    # Aggregate scopes are not production regions: only the staged copy lists them, so the
    # production REGION_SLUGS (atlas.js) stays equal to the registry.
    names = {"africa": "Africa", "world": "World"}
    extra = "".join(
        f'  Object.freeze({{slug: "{scope}", name: "{names[scope]}", templated: true, '
        'hostingTier: "pages"}),\n'
        for scope in scopes
        if scope in names and f'slug: "{scope}"' not in source
    )
    marker = "export const ATLAS_REGIONS = Object.freeze(["
    start = source.find(marker)
    end = source.find("\n]);", start)
    if extra and (start < 0 or end < 0):
        raise ValueError(f"Could not add aggregate scopes to {path}")
    source = source[: end + 1] + extra + source[end + 1 :] if extra else source
    path.write_text(source, encoding="utf-8")


def _add_noindex(deploy: Path) -> int:
    count = 0
    for page in deploy.rglob("*.html"):
        content = page.read_text(encoding="utf-8")
        if 'name="robots"' in content.lower():
            continue
        head = content.lower().find("<head")
        if head < 0:
            raise ValueError(f"Built page has no <head>: {page}")
        close = content.find(">", head)
        content = (
            content[: close + 1] + '\n<meta name="robots" content="noindex">' + content[close + 1 :]
        )
        page.write_text(content, encoding="utf-8")
        count += 1
    return count


def build_preview(data_root: Path, overviews: Path, out: Path, scopes: tuple[str, ...]) -> Path:
    out = stage_preview(data_root, overviews, out, scopes)
    env = os.environ.copy()
    env["ATLAS_SCOPE_PREVIEW_OUT"] = str(out)
    env["ATLAS_SCOPE_PREVIEW_SCOPES"] = ",".join(scopes)
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    if not npx:
        raise RuntimeError(
            "npx.cmd was not found; framework/node_modules may need local installation"
        )
    subprocess.run(
        [npx, "observable", "build", "--config", "preview/observablehq.preview.config.js"],
        cwd=FRAMEWORK,
        env=env,
        check=True,
    )
    dist = out / "dist"
    node = shutil.which("node")
    if not node:
        raise RuntimeError("node was not found; Framework postbuild cannot run")
    # postbuild preserves the production California redirect stub even for an isolated route set.
    # Its parent is absent from this preview build, so create the scratch-only destination.
    (dist / "california").mkdir(parents=True, exist_ok=True)
    env["ATLAS_FW_OUT"] = os.path.relpath(dist, FRAMEWORK)
    subprocess.run([node, "scripts/postbuild.mjs"], cwd=FRAMEWORK, env=env, check=True)
    for scope in ("africa", "world"):
        page = dist / scope / "index.html"
        if scope in scopes and page.is_file():
            content = page.read_text(encoding="utf-8")
            if "region_shell.css" not in content:
                content = content.replace(
                    "</head>", '<link rel="stylesheet" href="../assets/region_shell.css">\n</head>'
                )
                page.write_text(content, encoding="utf-8")
    deploy = out / "deploy"
    shutil.copytree(dist, deploy)
    shutil.copytree(out / "src" / "data", deploy / "data")
    site_assets = REPO / "site" / "assets"
    if site_assets.is_dir():
        shutil.copytree(site_assets, deploy / "assets", dirs_exist_ok=True)
    pages = _add_noindex(deploy)
    print(f"Built {len(scopes)} scope(s) into {deploy}; noindex added to {pages} page(s).")
    print(f"Ran framework/scripts/postbuild.mjs against {dist} via ATLAS_FW_OUT.")
    return deploy


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", required=True, type=Path, help="site/data directory")
    parser.add_argument(
        "--overviews", required=True, type=Path, help="directory containing world/ and africa/"
    )
    parser.add_argument("--out", type=Path, default=REPO / "scratch" / "scope-preview")
    parser.add_argument(
        "--scopes",
        default=",".join(DEFAULT_SCOPES),
        help="comma-separated subset of preview scopes",
    )
    args = parser.parse_args(argv)
    scopes = tuple(scope.strip().lower() for scope in args.scopes.split(",") if scope.strip())
    try:
        build_preview(args.data_root, args.overviews, args.out, scopes)
    except (OSError, ValueError, subprocess.CalledProcessError, RuntimeError) as exc:
        print(f"scope preview build failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
