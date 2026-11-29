"""Plan or apply an incremental Atlas region publish to Cloudflare R2."""

from __future__ import annotations

import argparse
import sys
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.region_export import validate_structure  # noqa: E402
from atlas.publish.r2 import (  # noqa: E402
    DEFAULT_CEILING,
    MANIFEST_KEY,
    PublishError,
    PublishPlan,
    PublishTarget,
    R2Client,
    load_credentials,
    publish_many,
)
from atlas.publish.region_r2 import build_manifest, parse_manifest  # noqa: E402
from atlas.regions.atlas import REGISTRY_RELPATH, atlas_regions  # noqa: E402
from atlas.regions.hosting import PILOTS  # noqa: E402
from atlas.regions.registry import load_registry  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--region", action="append", help="region slug (repeatable)")
    selection.add_argument("--all", action="store_true", help="all exported regions on R2")
    parser.add_argument(
        "--trial", action="store_true", help="publish one Pages pilot to test its R2 prefix"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="compare with R2 and upload changes")
    mode.add_argument("--remote", action="store_true", help="dry run using current R2 manifests")
    mode.add_argument(
        "--previous-manifests", type=Path, help="dry run using <dir>/<slug>/manifest.json"
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--counter", type=Path, help="default: data/interim/r2_writes.json")
    parser.add_argument("--ceiling", type=int, default=DEFAULT_CEILING)
    parser.add_argument("--max-writes", type=int, help="aggregate PUT attempt cap for this run")
    parser.add_argument("--full-rewrite", action="store_true", help="republish all current objects")
    args = parser.parse_args(argv)
    if args.trial and (not args.region or len(args.region) != 1 or args.region[0] not in PILOTS):
        parser.error("--trial requires one committed country pilot via --region.")
    if not 0 <= args.ceiling <= DEFAULT_CEILING or (
        args.max_writes is not None and args.max_writes < 0
    ):
        parser.error(
            f"The monthly ceiling must be between 0 and {DEFAULT_CEILING:,}. "
            "Limits are nonnegative."
        )

    try:
        root = args.root.resolve()
        counter = args.counter if args.counter is not None else root / "data/interim/r2_writes.json"
        exported = {region.slug: region for region in atlas_regions(root)}
        slugs = (
            [slug for slug, region in exported.items() if region.hosting_tier == "r2"]
            if args.all
            else list(dict.fromkeys(args.region))
        )
        if not slugs:
            print("No exported R2 regions to publish.")
            return 0
        registry = load_registry(root / REGISTRY_RELPATH)
        credentials = load_credentials(root / ".env") if args.apply or args.remote else None
        targets = []
        names = {}
        for slug in slugs:
            region = exported.get(slug)
            if region is None:
                raise PublishError(
                    f"No export for registry region {slug!r}. Run the region batch first."
                )
            if region.hosting_tier != "r2" and not args.trial:
                raise PublishError(f"{slug} is hosted on Pages.")
            data_dir = registry.get(slug).site_data_dir
            assert data_dir is not None
            folder = root / data_dir
            manifest = build_manifest(folder, slug)
            if problems := validate_structure(folder):
                raise PublishError(f"Invalid export for {slug}: {problems[0]}")
            previous = (
                args.previous_manifests / slug / MANIFEST_KEY if args.previous_manifests else None
            )
            if previous is not None and not previous.is_file():
                raise PublishError(f"Missing previous manifest for {slug}: {previous}")
            client = R2Client(credentials, f"regions/{slug}/") if credentials else None
            targets.append(
                PublishTarget(
                    folder, manifest, partial(parse_manifest, slug=slug), client, previous
                )
            )
            names[folder] = slug

        def report(target: PublishTarget, plan: PublishPlan) -> None:
            print(f"{names[target.folder]}: {plan.write_count:,} PUTs, {plan.bytes:,} bytes")

        if not args.apply and not (args.remote or args.previous_manifests):
            print("Offline dry run: counting all files and manifests as new.")
        plans = publish_many(
            targets,
            counter,
            apply=args.apply,
            full_rewrite=args.full_rewrite,
            ceiling=args.ceiling,
            max_writes=args.max_writes,
            report=report,
        )
    except (PublishError, ValueError) as exc:
        print(f"Publish stopped: {exc}", file=sys.stderr)
        return 1
    except OSError:
        print("Publish stopped: could not read or update publish data.", file=sys.stderr)
        return 1
    action = "Published" if args.apply else "Dry run"
    print(
        f"{action}: {sum(plan.write_count for plan in plans):,} PUTs across {len(plans)} regions."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
