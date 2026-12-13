"""Manage backups and rollback for fixed-key region releases."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.publish.r2 import PublishError  # noqa: E402
from atlas.publish.region_release import backup, expire, make_client, restore, verify  # noqa: E402


def main(argv=None, *, client=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("backup")
    p.add_argument("--release-id", required=True)
    p.add_argument("--region", action="append", default=[])
    p.add_argument("--aggregate", action="append", default=[])
    p.add_argument("--aggregate-root", type=Path)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--apply", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("--release-id", required=True)
    v.add_argument("--workers", type=int, default=8)
    r = sub.add_parser("restore")
    r.add_argument("--release-id", required=True)
    r.add_argument("--region", action="append")
    r.add_argument("--apply", action="store_true")
    e = sub.add_parser("expire")
    e.add_argument("--older-than", default="14d")
    e.add_argument("--max-deletes", type=int)
    e.add_argument("--keep", action="append", default=[])
    e.add_argument("--apply", action="store_true")
    for item in (p, r, e):
        item.add_argument("--counter", type=Path)
        item.add_argument("--max-writes", type=int)
        item.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    root = getattr(args, "root", ROOT)
    counter = getattr(args, "counter", None) or root / "data/interim/r2_writes.json"
    try:
        active = client or make_client(root)
        if args.command == "backup":
            backup(
                client=active,
                release_id=args.release_id,
                regions=args.region,
                root=root,
                aggregates=args.aggregate,
                aggregate_root=args.aggregate_root,
                apply=args.apply,
                counter=counter,
                max_writes=args.max_writes,
                workers=args.workers,
            )
        elif args.command == "verify":
            verify(client=active, release_id=args.release_id, workers=args.workers)
            print("Backup verified.")
        elif args.command == "restore":
            restore(
                client=active,
                release_id=args.release_id,
                regions=args.region,
                apply=args.apply,
                counter=counter,
                max_writes=args.max_writes,
                workers=args.workers,
            )
        else:
            expire(
                client=active,
                older_than=args.older_than,
                keep=args.keep,
                max_deletes=args.max_deletes,
                apply=args.apply,
                counter=counter,
                max_writes=args.max_writes,
                workers=args.workers,
            )
    except (PublishError, OSError, ValueError) as exc:
        print(f"Region release stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
