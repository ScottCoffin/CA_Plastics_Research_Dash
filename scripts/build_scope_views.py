"""Build aggregate Evidence, Authors and Institutions views from global Parquet files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.scope_aggregate_views import (  # noqa: E402
    SCOPES,
    build_scope_views,
    merge_shared_details,
    write_scope_views,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--global-data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--countries", type=Path, default=ROOT / "site/data/global/countries.json")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--scope", action="append", choices=SCOPES)
    selection.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)

    scopes = list(SCOPES) if args.all else list(dict.fromkeys(args.scope or []))
    payloads = []
    countries_path = args.countries if args.countries.is_file() else None
    tag_cache: dict[tuple[str, bool], tuple[list[str], list[str]]] = {}
    for scope in scopes:
        payload = build_scope_views(
            args.global_data, scope, countries_path=countries_path, tag_cache=tag_cache
        )
        payloads.append(payload)
        prefix = Path(scope)
        write_scope_views(
            args.out,
            {
                prefix / key: value
                for key, value in payload.items()
                if not key.as_posix().startswith("shared/works/")
            },
        )
        file_count = sum(not key.as_posix().startswith("shared/works/") for key in payload)
        print(f"{scope}: wrote {file_count} files")
    merged = merge_shared_details(payloads, existing_root=args.out)
    write_scope_views(args.out, merged)
    shard_map = {path.name[:2]: path.as_posix() for path in sorted(merged)}
    map_body = (
        json.dumps(
            {"schema": "shared-works-map-v1", "shards": shard_map},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )
    for scope in scopes:
        write_scope_views(args.out, {Path(scope) / "views/shared_works.json": map_body})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
