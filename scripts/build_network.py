"""Write site/data/california/network.json, the expert collaboration network (S9.4).

Usage: py -3.14 scripts/build_network.py [--cap 400] [--fractional] [--check] [--region <slug>]
--region <slug> writes site/data/<slug>/network.json for a reference region from that region's
export (GP-3); it reads the region's index.json and institutions.json and leaves the California
metadata counts alone.
--check rebuilds in memory and fails when the committed file is stale.
Needs networkx (a declared project dependency).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.export_site import refresh_metadata_counts  # noqa: E402
from atlas.build.network import (  # noqa: E402
    DEFAULT_NODE_CAP,
    REGION_WORKS_METHOD,
    build_aggregate_network,
    build_network,
    network_counts,
    unscreened_region_index,
)
from atlas.regions.scope import region_data_dir  # noqa: E402

REGION_SLUG_PATTERN = re.compile(r"^[a-z][a-z-]*[a-z]$")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", default="", help="reference region slug (default: California)")
    parser.add_argument("--index", default=None)
    parser.add_argument("--institutions", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--cap", type=int, default=DEFAULT_NODE_CAP)
    parser.add_argument("--fractional", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--global-data", type=Path, help="aggregate Parquet input directory")
    parser.add_argument("--views-root", type=Path, help="aggregate scope output root")
    scope_modes = parser.add_mutually_exclusive_group()
    scope_modes.add_argument("--scope", action="append", help="aggregate scope slug (repeatable)")
    scope_modes.add_argument("--all", action="store_true", help="build all seven aggregate scopes")
    args = parser.parse_args(argv)
    if args.global_data is not None or args.views_root is not None or args.scope or args.all:
        if args.global_data is None or args.views_root is None or not (args.scope or args.all):
            parser.error(
                "aggregate mode requires --global-data, --views-root, and --scope or --all"
            )
        return build_aggregate(args)
    if args.region and not REGION_SLUG_PATTERN.match(args.region):
        parser.error(f"--region {args.region!r} is not a region slug")

    data_dir = ROOT / "site" / "data" / args.region if args.region else region_data_dir()
    index_path = Path(args.index) if args.index else data_dir / "index.json"
    institutions_path = (
        Path(args.institutions) if args.institutions else data_dir / "institutions.json"
    )
    out = Path(args.out) if args.out else data_dir / "network.json"

    index = json.loads(index_path.read_text(encoding="utf-8"))
    institutions = []
    if institutions_path.exists():
        payload = json.loads(institutions_path.read_text(encoding="utf-8"))
        institutions = (
            payload.get("institutions", payload) if isinstance(payload, dict) else payload
        )
    if args.region:
        index = unscreened_region_index(index)
    network = build_network(index, institutions, cap=args.cap, fractional=args.fractional)
    if args.region:
        network["method"]["works"] = REGION_WORKS_METHOD
    text = json.dumps(network, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{out} is stale; rerun scripts/build_network.py", file=sys.stderr)
            return 1
        print(f"{out} is current")
        return 0
    out.write_bytes(text.encode("utf-8"))
    # The Overview's network counts live in build_metadata.json, which the export wrote before
    # this script ran; refresh them so they match the file just written (VD-13). Only California
    # has those counts, so a region run leaves its folder's metadata alone.
    if not args.region:
        metadata_path = out.parent / "build_metadata.json"
        if not refresh_metadata_counts(metadata_path, network_counts(network)):
            print(
                f"network counts not refreshed: {metadata_path} is missing or unreadable",
                file=sys.stderr,
            )
    print(
        f"network: {len(network['nodes'])} nodes, {len(network['edges'])} edges, "
        f"{network['communities']} communities, {out.stat().st_size} bytes -> {out}"
    )
    return 0


AGGREGATE_SCOPES = (
    "world",
    "africa",
    "asia",
    "europe",
    "north-america",
    "south-america",
    "oceania",
)


def build_aggregate(args: argparse.Namespace) -> int:
    try:
        import pyarrow.parquet as pq
    except ImportError as error:
        print(f"aggregate network build requires pyarrow: {error}", file=sys.stderr)
        return 1
    scopes = list(AGGREGATE_SCOPES) if args.all else list(dict.fromkeys(args.scope))
    failed = False
    for slug in scopes:
        scope_dir = args.views_root / slug
        views = scope_dir / "views"
        membership_path = scope_dir / "membership.json"
        try:
            membership = json.loads(membership_path.read_text(encoding="utf-8"))
            if membership.get("scope") != slug:
                raise ValueError(f"membership scope mismatch in {membership_path}")
            work_ids = set(membership["workIds"])
            works = pq.read_table(
                args.global_data / "works.parquet",
                columns=["work_id", "publication_year", "primary_topic_name", "cited_by_count"],
            ).to_pylist()
            works = [row for row in works if row["work_id"] in work_ids]
            authorships = pq.read_table(
                args.global_data / "authorships.parquet",
                columns=["work_id", "author_id", "institution_id", "institution_name"],
            ).to_pylist()
            authorships = [row for row in authorships if row["work_id"] in work_ids]
            author_ids = {row["author_id"] for row in authorships if row["author_id"]}
            authors = pq.read_table(args.global_data / "author_records.parquet").to_pylist()
            authors = [row for row in authors if row["author_id"] in author_ids]
            institution_ids = {
                inst_id
                for row in authorships
                for inst_id in (row.get("institution_id"),)
                if inst_id
            }
            institutions = pq.read_table(args.global_data / "institutions.parquet").to_pylist()
            institutions = [
                {
                    "inst_id": row["institution_id"],
                    "name": row["display_name"],
                    "atlas_type": row["type"],
                }
                for row in institutions
                if row["institution_id"] in institution_ids
            ]
            network = build_aggregate_network(membership, works, authorships, authors, institutions)
            body = (
                json.dumps(network, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
                + "\n"
            )
            views.mkdir(parents=True, exist_ok=True)
            out = views / "network.json"
            if args.check:
                if not out.exists() or out.read_text(encoding="utf-8") != body:
                    raise ValueError(f"{out} is stale")
            else:
                out.write_bytes(body.encode("utf-8"))
            print(f"{slug}: {len(network['nodes'])} nodes, {len(network['edges'])} edges -> {out}")
        except (OSError, ValueError, KeyError) as error:
            print(f"{slug}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
