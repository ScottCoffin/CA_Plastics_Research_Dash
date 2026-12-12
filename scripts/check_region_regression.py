#!/usr/bin/env python3
"""Compare generated region data against a directory or HTTPS baseline."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from atlas.build.region_regression import DEFAULT_LIMITS, compare, summarize_region  # noqa: E402

USER_AGENT = "atlas-regression-check/1.0"


def _read_url(url: str, opener=urllib.request.urlopen):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(2):
        try:
            with opener(request, timeout=20) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt:
                raise
        except Exception:
            if attempt:
                raise
    raise RuntimeError(f"failed to read {url}")


def _read_dir(root: Path, slug: str):
    folder = root / slug
    index_path = folder / "index.json"
    if not index_path.is_file():
        return None
    index = json.loads(index_path.read_text(encoding="utf-8"))
    region_path = folder / "region.json"
    region = json.loads(region_path.read_text(encoding="utf-8")) if region_path.is_file() else None
    files = None
    authors_dir = folder / "authors"
    if authors_dir.is_dir():
        files = [
            json.loads(p.read_text(encoding="utf-8")) for p in sorted(authors_dir.glob("*.json"))
        ] or None
    return summarize_region(index, region, files)


def _read_https(base: str, slug: str, opener=urllib.request.urlopen):
    index = _read_url(f"{base.rstrip('/')}/{slug}/index.json", opener)
    if index is None:
        return None
    region = _read_url(f"{base.rstrip('/')}/{slug}/region.json", opener)
    return summarize_region(index, region, None)


def _registry_slugs(path: Path) -> list[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [
        r["slug"]
        for r in data.get("regions", [])
        if r.get("site_data_dir") and r.get("slug") != "california"
    ]


def save_baseline(destination: Path, *, after: Path = Path("site/data")) -> int:
    """Copy the Pages-tier region metadata into a replaceable baseline directory."""
    from atlas.regions.hosting import hosting_sizes, hosting_tier, measure_payload
    from atlas.regions.registry import load_registry

    destination = destination.resolve()
    interim = (ROOT / "data/interim/global_refresh").resolve()
    if destination.exists():
        # Strictly beneath global_refresh: replacing it must never remove a data directory.
        if interim not in destination.parents:
            raise ValueError(f"refusing to replace a baseline outside {interim}: {destination}")
        if destination.is_dir():
            shutil.rmtree(destination)
        else:
            destination.unlink()
    destination.mkdir(parents=True, exist_ok=True)
    registry = load_registry(ROOT / "regions/_registry.yml")
    sizes = hosting_sizes(ROOT)
    regions = []
    for region in registry.regions:
        if (
            region.site_data_dir is None
            or region.status == "retired"
            or region.slug == "california"
        ):
            continue
        folder = ROOT / region.site_data_dir
        size = sizes.get(region.slug)
        if region.slug not in sizes:
            size = measure_payload(folder)
        if hosting_tier(region.slug, size or (0, 0)) == "pages":
            regions.append(region)
    missing = []
    copied = 0
    for region in regions:
        source = after / region.slug
        index = source / "index.json"
        if not index.is_file():
            missing.append(region.slug)
            continue
        target = destination / region.slug
        target.mkdir(parents=True, exist_ok=True)
        for name in ("index.json", "region.json"):
            member = source / name
            if member.is_file():
                shutil.copy2(member, target / name)
                copied += 1
    print(f"Saved {len(regions) - len(missing)} Pages-tier region(s) ({copied} files).")
    if missing:
        print("Pages-tier region missing index.json: " + ", ".join(missing), file=sys.stderr)
    return 1 if not regions or missing else 0


def main(argv=None, *, opener=urllib.request.urlopen) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", help="baseline directory or HTTPS base URL")
    parser.add_argument("--after", default="site/data", help="candidate site/data directory")
    parser.add_argument("--save-baseline", metavar="DIR", help="save Pages region metadata to DIR")
    parser.add_argument("--require-baseline", action="store_true")
    parser.add_argument("--region", action="append", dest="regions")
    parser.add_argument("--registry", default=str(ROOT / "regions/_registry.yml"))
    parser.add_argument("--allow", action="append", default=[], metavar="SLUG:FIELD")
    parser.add_argument("--report-json")
    args = parser.parse_args(argv)
    try:
        if args.save_baseline:
            return save_baseline(Path(args.save_baseline), after=Path(args.after))
        if not args.before:
            parser.error("--before is required unless --save-baseline is used")
        slugs = args.regions or _registry_slugs(Path(args.registry))
        before_url = args.before.startswith("https://")
        after_root = Path(args.after)
        findings = []
        baseline_summaries = {}
        candidate_summaries = {}
        for slug in slugs:
            old = (
                _read_https(args.before, slug, opener)
                if before_url
                else _read_dir(Path(args.before), slug)
            )
            if old is None and args.require_baseline:
                findings.append(
                    {
                        "slug": slug,
                        "field": "missing_baseline",
                        "before": "missing",
                        "after": "unknown",
                        "limit": "baseline required",
                    }
                )
            new = _read_dir(after_root, slug)
            if new is None:
                findings.append(
                    {
                        "slug": slug,
                        "field": "missing_slug",
                        "before": "present",
                        "after": "missing",
                        "limit": "registered region required",
                    }
                )
                continue
            candidate_summaries[slug] = new
            if old is not None:
                baseline_summaries[slug] = old
                findings.extend(
                    {**finding, "slug": slug} for finding in compare(old, new, DEFAULT_LIMITS)
                )
        new_regions = [slug for slug in candidate_summaries if slug not in baseline_summaries]
        if not args.require_baseline:
            print(
                f"New regions without baseline: {len(new_regions)}"
                + (f" ({', '.join(new_regions)})" if new_regions else "")
            )
        if not args.regions and not baseline_summaries:
            raise ValueError(f"no baseline region found under {args.before}")
        old_total, new_total = (
            sum(s["works"] for s in baseline_summaries.values()),
            sum(
                s["works"] for slug, s in candidate_summaries.items() if slug in baseline_summaries
            ),
        )
        if old_total and (old_total - new_total) / old_total > DEFAULT_LIMITS.corpus_loss_share:
            findings.append(
                {
                    "slug": "*",
                    "field": "corpus_works",
                    "before": old_total,
                    "after": new_total,
                    "limit": f"loss > {DEFAULT_LIMITS.corpus_loss_share:.0%}",
                }
            )
        allows = set(args.allow)
        for finding in findings[:]:
            if f"{finding['slug']}:{finding['field']}" in allows:
                print(f"ALLOWED {finding['slug']}:{finding['field']}")
                findings.remove(finding)
        for finding in findings:
            print("FINDING {slug}:{field} {before} -> {after} (limit: {limit})".format(**finding))
        print(
            f"Checked {len(candidate_summaries)}/{len(slugs)} regions; "
            f"baseline works {old_total}; candidate works {new_total}; {len(findings)} finding(s)."
        )
        if args.report_json:
            report_path = Path(args.report_json)
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                json.dumps(
                    {"findings": findings, "before_works": old_total, "after_works": new_total},
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
        return 1 if findings else 0
    except Exception as exc:
        print(f"Could not check region regression: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
