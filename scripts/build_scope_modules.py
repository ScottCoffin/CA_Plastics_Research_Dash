"""Build scope-module-v1 JSON payloads from confirmed region.yml entries."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.region_pages import build_sections, load_config  # noqa: E402
from atlas.build.scope_modules import (  # noqa: E402
    MODULES,
    build_module_payloads,
    build_us_funding_payload,
    encode,
    validate_payload,
)
from atlas.regions.registry import Region, load_registry  # noqa: E402

MODULE_DIR = "modules"


def eligible_regions(root: Path = ROOT) -> list[Region]:
    """Match build_region_pages eligibility, in registry order."""
    return [
        region
        for region in load_registry(root / "regions" / "_registry.yml").regions
        if region.tier != "root"
        and region.status in {"planned", "active"}
        and region.predicate is not None
        and len(region.predicate.country_codes) == 1
    ]


def _selected_regions(root: Path, requested: list[str] | None) -> list[Region]:
    registered = eligible_regions(root)
    by_slug = {region.slug: region for region in registered}
    selected_slugs = list(dict.fromkeys(requested or [region.slug for region in registered]))
    unknown = [slug for slug in selected_slugs if slug not in by_slug]
    if unknown:
        raise ValueError(f"unknown or ineligible region slug(s): {', '.join(unknown)}")
    return [by_slug[slug] for slug in selected_slugs]


def _regions_with_configs(root: Path, requested: list[str] | None) -> list[Region]:
    selected = _selected_regions(root, requested)
    return [
        region
        for region in selected
        if region.slug != "california" and (root / "regions" / region.slug / "region.yml").is_file()
    ]


def _expected_for_region(
    root: Path, region: Region, generated_at: str
) -> dict[str, dict[str, Any]]:
    config = load_config(root / "regions" / region.slug / "region.yml")
    if config.get("slug") != region.slug or config.get("name") != region.name:
        raise ValueError(f"regions/{region.slug}/region.yml identity differs from registry")
    scope = {
        "slug": region.slug,
        "name": region.name,
        "kind": "country",
        "generated_at": generated_at,
    }
    payloads = build_module_payloads(build_sections(config, region.slug), scope)
    for module, payload in payloads.items():
        problems = validate_payload(payload)
        if problems:
            raise ValueError(f"{region.slug}/{module}: " + "; ".join(problems))
    return payloads


def _read_generated_at(root: Path) -> str:
    path = root / "site" / "data" / "global" / "countries.json"
    if not path.is_file():
        raise FileNotFoundError(f"missing {path.relative_to(root)}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    generated_at = payload.get("generated_at")
    if not isinstance(generated_at, str) or not generated_at:
        raise ValueError(f"{path.relative_to(root)} has no generated_at")
    return generated_at


def _payload_dir(root: Path, slug: str) -> Path:
    return root / "site" / "data" / slug / MODULE_DIR


def _expected_us_funding(root: Path, awards_path: Path) -> dict[str, Any] | None:
    path = awards_path if awards_path.is_absolute() else root / awards_path
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}")
    awards = json.loads(path.read_text(encoding="utf-8"))
    payload = build_us_funding_payload(awards)
    if payload is not None:
        problems = validate_payload(payload)
        if problems:
            raise ValueError("united-states/funding: " + "; ".join(problems))
    return payload


def _check_us_funding(root: Path, expected: dict[str, Any] | None) -> tuple[bool, str | None]:
    path = _payload_dir(root, "united-states") / "funding.json"
    if expected is None:
        return (
            not path.exists(),
            f"stale file: {path.relative_to(root).as_posix()}" if path.exists() else None,
        )
    if not path.is_file():
        return False, f"missing file: {path.relative_to(root).as_posix()}"
    try:
        current_text = path.read_text(encoding="utf-8")
        current = json.loads(current_text)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return False, f"invalid JSON: {path.relative_to(root).as_posix()}: {exc}"
    if problems := validate_payload(current):
        return False, f"invalid {path.relative_to(root).as_posix()}: {'; '.join(problems)}"
    if current_text != encode(expected):
        return False, f"stale content: {path.relative_to(root).as_posix()}"
    return True, None


def _write_us_funding(root: Path, expected: dict[str, Any] | None) -> None:
    path = _payload_dir(root, "united-states") / "funding.json"
    if expected is None:
        if path.is_file():
            path.unlink()
        if path.parent.is_dir() and not any(path.parent.iterdir()):
            path.parent.rmdir()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(encode(expected), encoding="utf-8", newline="\n")
    temporary.replace(path)


def _check_region(
    root: Path, region: Region, expected: dict[str, dict[str, Any]]
) -> tuple[bool, list[str]]:
    directory = _payload_dir(root, region.slug)
    problems: list[str] = []
    expected_names = {f"{module}.json" for module in expected}
    if directory.exists():
        for entry in sorted(directory.iterdir(), key=lambda path: path.name):
            if entry.is_dir() or entry.name not in {f"{module}.json" for module in MODULES}:
                problems.append(f"unexpected file: {entry.relative_to(root).as_posix()}")
            elif entry.name not in expected_names:
                problems.append(f"stale file: {entry.relative_to(root).as_posix()}")
    for module, payload in expected.items():
        path = directory / f"{module}.json"
        if not path.is_file():
            problems.append(f"missing file: {path.relative_to(root).as_posix()}")
            continue
        try:
            current_text = path.read_text(encoding="utf-8")
            current = json.loads(current_text)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            problems.append(f"invalid JSON: {path.relative_to(root).as_posix()}: {exc}")
            continue
        validation = validate_payload(current)
        if validation:
            problems.extend(
                f"invalid {path.relative_to(root).as_posix()}: {problem}" for problem in validation
            )
        if current_text != encode(payload):
            problems.append(f"stale content: {path.relative_to(root).as_posix()}")
    return not problems, problems


def _write_region(root: Path, region: Region, expected: dict[str, dict[str, Any]]) -> int:
    directory = _payload_dir(root, region.slug)
    for module, payload in expected.items():
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{module}.json"
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(encode(payload), encoding="utf-8", newline="\n")
        temporary.replace(path)
    if directory.is_dir():
        for path in directory.iterdir():
            if path.is_file() and path.name in {f"{module}.json" for module in MODULES}:
                if path.name not in {f"{module}.json" for module in expected}:
                    path.unlink()
        if not any(directory.iterdir()):
            directory.rmdir()
    return len(expected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slug", action="append", help="region slug (repeatable)")
    parser.add_argument(
        "--funding-awards",
        type=Path,
        default=Path("site/data/global/funding_awards.json"),
        help="national awards payload (default: site/data/global/funding_awards.json)",
    )
    parser.add_argument("--check", action="store_true", help="check output without writing")
    args = parser.parse_args(argv)
    try:
        generated_at = _read_generated_at(ROOT)
        regions = _regions_with_configs(ROOT, args.slug)
        failures = 0
        payload_count = 0
        for region in regions:
            expected = _expected_for_region(ROOT, region, generated_at)
            payload_count += len(expected)
            if args.check:
                passed, problems = _check_region(ROOT, region, expected)
                if passed:
                    print(f"PASS {region.slug}: {len(expected)} module payloads")
                else:
                    failures += 1
                    for problem in problems:
                        print(f"FAIL {region.slug}: {problem}")
            else:
                written = _write_region(ROOT, region, expected)
                print(f"PASS {region.slug}: {written} module payloads written")
        if args.slug is None or "united-states" in args.slug:
            funding = _expected_us_funding(ROOT, args.funding_awards)
            funding_count = len(funding["items"]) if funding else 0
            if args.check:
                passed, problem = _check_us_funding(ROOT, funding)
                if passed:
                    print(f"PASS united-states: {funding_count} funding items")
                else:
                    failures += 1
                    print(f"FAIL united-states: {problem}")
            else:
                _write_us_funding(ROOT, funding)
                print(f"PASS united-states: {funding_count} funding items written")
            payload_count += bool(funding)
        print(f"modules: {payload_count} payloads across {len(regions)} scopes")
        return 1 if failures else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
