"""Create a compact, topology-consistent boundary payload from committed ``world.json``.

The world-atlas inputs used to create ``world.json`` are local-only. This script therefore uses
that committed file as its deterministic source and can verify the generated artifact with
``--check``. Country rings share one global set of retained vertices: if any ring needs a vertex,
all occurrences retain it, so simplified country boundaries continue to meet.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "site" / "assets" / "world" / "world.json"
OUTPUT = ROOT / "site" / "assets" / "world" / "world_simple.json"
TARGET_BYTES = 350_000
# The source frame is 1000 px wide; at a 1400 px rendered width this tolerance is about 1.4 px.
COUNTRY_TOLERANCE = 0.8
LINE_TOLERANCE = 1.0
NUMBER = r"-?\d+(?:\.\d+)?"
RING = re.compile(rf"M({NUMBER}),({NUMBER})((?:L{NUMBER},{NUMBER})*)(Z?)")
POINT = re.compile(rf"L?({NUMBER}),({NUMBER})")


class WorldSimpleError(ValueError):
    """Invalid source geometry or generated output."""


Point = tuple[float, float]


def _point_key(point: Point) -> tuple[int, int]:
    """Use quantized coordinates as stable keys for shared vertices."""
    return round(point[0] * 2), round(point[1] * 2)


def _format(value: float) -> str:
    value = round(value * 2) / 2
    return str(int(value)) if value.is_integer() else f"{value:.1f}"


def _distance_to_segment(point: Point, start: Point, end: Point) -> float:
    dx, dy = end[0] - start[0], end[1] - start[1]
    if dx == dy == 0:
        return math.hypot(point[0] - start[0], point[1] - start[1])
    t = max(
        0.0,
        min(1.0, ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / (dx * dx + dy * dy)),
    )
    return math.hypot(point[0] - start[0] - t * dx, point[1] - start[1] - t * dy)


def _dp(points: Sequence[Point], tolerance: float) -> set[int]:
    """Douglas-Peucker indices for an open line, implemented iteratively."""
    if len(points) <= 2:
        return set(range(len(points)))
    keep = {0, len(points) - 1}
    pending = [(0, len(points) - 1)]
    while pending:
        start, end = pending.pop()
        farthest, distance = -1, tolerance
        for index in range(start + 1, end):
            current = _distance_to_segment(points[index], points[start], points[end])
            if current > distance:
                farthest, distance = index, current
        if farthest >= 0:
            keep.add(farthest)
            pending.extend(((start, farthest), (farthest, end)))
    return keep


def _ring_keep(points: Sequence[Point], tolerance: float) -> set[int]:
    """Simplify a closed ring by splitting it at its farthest vertex pair."""
    unique_count = len(set(points[:-1]))
    if unique_count <= 8:
        return set(range(len(points)))
    # Splitting at the diameter avoids selecting an arbitrary seam vertex as the only anchor.
    first = max(
        range(len(points) - 1),
        key=lambda i: (points[i][0] - points[0][0]) ** 2 + (points[i][1] - points[0][1]) ** 2,
    )
    second = max(
        range(len(points) - 1),
        key=lambda i: (
            (points[i][0] - points[first][0]) ** 2 + (points[i][1] - points[first][1]) ** 2
        ),
    )
    if first > second:
        first, second = second, first
    chain_a = list(range(first, second + 1))
    chain_b = list(range(second, len(points) - 1)) + list(range(0, first + 1))
    kept = {chain_a[i] for i in _dp([points[i] for i in chain_a], tolerance)}
    kept.update(chain_b[i] for i in _dp([points[i] for i in chain_b], tolerance))
    # Preserve tiny islands/holes even when their entire extent fits inside the tolerance.
    if len({points[i] for i in kept}) < 4:
        return set(range(len(points)))
    return kept


def _parse_path(path: str) -> list[list[Point]]:
    rings: list[list[Point]] = []
    consumed = 0
    for match in RING.finditer(path):
        if match.start() != consumed:
            raise WorldSimpleError("unsupported path command in world.json")
        coords = [(float(match.group(1)), float(match.group(2)))]
        coords.extend((float(x), float(y)) for x, y in POINT.findall(match.group(3)))
        # SVG's Z closes the geometry implicitly; the source omits a repeated first coordinate.
        if len(coords) < 2:
            raise WorldSimpleError("invalid closed ring in world.json")
        if match.group(4) == "Z" and coords[0] != coords[-1]:
            coords.append(coords[0])
        elif match.group(4) != "Z":
            raise WorldSimpleError("expected closed polygon ring in world.json")
        rings.append(coords)
        consumed = match.end()
    if consumed != len(path) or not rings:
        raise WorldSimpleError("could not parse complete SVG path in world.json")
    return rings


def _encode_ring(points: Sequence[Point]) -> str:
    return (
        "M"
        + _format(points[0][0])
        + ","
        + _format(points[0][1])
        + "".join("L" + _format(x) + "," + _format(y) for x, y in points[1:])
        + "Z"
    )


def simplify_country_paths(countries: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Quantize and simplify country paths using a shared global vertex-retention set."""
    parsed: list[tuple[dict[str, Any], list[list[Point]]]] = []
    globally_kept: set[tuple[int, int]] = set()
    for country in countries:
        rings = _parse_path(str(country["d"]))
        quantized = [[(round(x * 2) / 2, round(y * 2) / 2) for x, y in ring] for ring in rings]
        for ring in quantized:
            globally_kept.update(
                _point_key(ring[index]) for index in _ring_keep(ring, COUNTRY_TOLERANCE)
            )
        parsed.append((dict(country), quantized))

    result: list[dict[str, Any]] = []
    for country, rings in parsed:
        simplified: list[str] = []
        for ring in rings:
            kept = [point for point in ring[:-1] if _point_key(point) in globally_kept]
            # Country outlines and small islands remain present even at a tiny scale.
            if len(set(kept)) < 3:
                kept = ring[:-1]
            simplified.append(_encode_ring([*kept, kept[0]]))
        country["d"] = "".join(simplified)
        result.append(country)
    return result


def simplify_line_path(path: str) -> str:
    """Quantize and simplify line-only paths; each subpath is independent."""
    subpaths: list[tuple[list[Point], bool]] = []
    consumed = 0
    for match in RING.finditer(path):
        if match.start() != consumed:
            raise WorldSimpleError("unsupported line command in world.json")
        points = [(float(match.group(1)), float(match.group(2)))]
        points.extend((float(x), float(y)) for x, y in POINT.findall(match.group(3)))
        if match.group(4) == "Z" and points[0] != points[-1]:
            points.append(points[0])
        subpaths.append((points, match.group(4) == "Z"))
        consumed = match.end()
    if consumed != len(path) or not subpaths:
        raise WorldSimpleError("could not parse complete line path in world.json")
    output: list[str] = []
    for points, closed in subpaths:
        points = [(round(x * 2) / 2, round(y * 2) / 2) for x, y in points]
        if closed:
            keep = _ring_keep(points, LINE_TOLERANCE)
            output.append(_encode_ring([points[index] for index in sorted(keep)]))
        else:
            keep = _dp(points, LINE_TOLERANCE)
            chosen = [points[index] for index in sorted(keep)]
            output.append(
                "M"
                + _format(chosen[0][0])
                + ","
                + _format(chosen[0][1])
                + "".join("L" + _format(x) + "," + _format(y) for x, y in chosen[1:])
            )
    return "".join(output)


def simplify_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return the compact map payload while retaining its rendering contract."""
    simple = dict(payload)
    simple["countries"] = simplify_country_paths(payload["countries"])
    for key in ("sphere", "ca", "disputed", "pacific_groups"):
        simple[key] = simplify_line_path(str(payload[key]))
    return simple


def canonical_json(payload: Mapping[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true", help="fail if output is absent or stale")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.source.read_text(encoding="utf-8"))
        result = canonical_json(simplify_payload(payload))
        if len(result) > TARGET_BYTES:
            raise WorldSimpleError(
                f"simplified file is {len(result)} bytes; budget is {TARGET_BYTES}"
            )
        if args.check:
            if not args.output.is_file() or args.output.read_bytes() != result:
                raise WorldSimpleError(
                    f"{args.output} is missing or stale; run scripts/build_world_simple.py"
                )
            print(f"checked {args.output.name}: {len(result)} bytes")
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(result)
            print(f"wrote {args.output.name}: {len(result)} bytes")
    except (OSError, json.JSONDecodeError, KeyError, TypeError, WorldSimpleError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
