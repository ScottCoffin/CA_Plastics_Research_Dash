"""Plan or apply an incremental GX-3 author-shard publish to Cloudflare R2."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.publish.r2 import (  # noqa: E402
    DEFAULT_CEILING,
    PublishError,
    PublishPlan,
    R2Client,
    load_credentials,
    publish,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", dest="apply", action="store_false", help="plan only (default)")
    mode.add_argument("--apply", action="store_true", help="upload the planned objects")
    parser.set_defaults(apply=False)
    parser.add_argument("--shards", type=Path, default=ROOT / "data/processed/global/author_shards")
    parser.add_argument("--previous-manifest", type=Path, help="local copy of the last R2 manifest")
    parser.add_argument("--counter", type=Path, default=ROOT / "data/interim/r2_writes.json")
    parser.add_argument("--prefix", default="gx3/", help="R2 key prefix (default: gx3/)")
    parser.add_argument("--ceiling", type=int, default=DEFAULT_CEILING)
    parser.add_argument(
        "--max-writes", type=int, help="per-run PUT attempt cap, including manifest"
    )
    parser.add_argument("--full-rewrite", action="store_true", help="rewrite all current shards")
    args = parser.parse_args(argv)
    if args.ceiling < 0 or (args.max_writes is not None and args.max_writes < 0):
        parser.error("Write limits must be nonnegative.")

    def report(plan: PublishPlan) -> None:
        resumed = (
            f"; {plan.already_uploaded:,} objects already uploaded by an interrupted run"
            if plan.already_uploaded
            else ""
        )
        unverified = (
            f"; {plan.unverified_resume:,} interrupted objects resumable (unverified; dry run)"
            if plan.unverified_resume
            else ""
        )
        print(
            f"{'Apply' if args.apply else 'Dry run'}: {plan.write_count:,} PUTs "
            f"({len(plan.shards):,} shards), {plan.bytes:,} bytes{resumed}{unverified}"
        )

    try:
        client = None
        if args.apply or args.previous_manifest is None:
            client = R2Client(load_credentials(ROOT / ".env"), args.prefix)
        plan = publish(
            args.shards,
            args.counter,
            client=client,
            previous_path=args.previous_manifest,
            apply=args.apply,
            full_rewrite=args.full_rewrite,
            ceiling=args.ceiling,
            max_writes=args.max_writes,
            report=report,
        )
    except PublishError as exc:
        print(f"Publish stopped: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError):
        print("Publish stopped: could not read or update publish data.", file=sys.stderr)
        return 1
    if args.apply and plan.write_count:
        print("Published manifest.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
