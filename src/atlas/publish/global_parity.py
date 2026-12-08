"""Normalised tree comparison for global refresh build parity."""

from __future__ import annotations

import difflib
import gzip
import hashlib
import json
import re
from pathlib import Path
from typing import Any

MAX_DIFF_BYTES = 1024 * 1024
MAX_FILE_LINES = 200

# Paths are relative to the compared roots. Stamps are deliberately narrow.
STAMP_NAMES = {
    "countries.json",
    "overview.json",
    "index.json",
    "institutions.json",
    "inst_tiers.json",
    "bundle/manifest.json",
    "network.json",
    "search_index.json",
    "topics_timeseries.json",
    "topic_bursts.json",
    "ambassador_institutions.json",
    "ambassador_cases.json",
    "graphs_manifest.json",
    "downloads_manifest.json",
}


def _json_bytes(data: bytes) -> bytes | None:
    try:
        value = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        return None
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()


def _normalise(path: str, data: bytes) -> bytes:
    value = _json_bytes(data)
    if value is not None:
        normalized_path = path.replace("\\", "/")
        eligible = Path(normalized_path).name in STAMP_NAMES or normalized_path.endswith(
            "bundle/manifest.json"
        )
        if eligible:
            obj = json.loads(value)
            if isinstance(obj, dict):
                obj.pop("generated_at", None)
                if normalized_path.endswith("topics_timeseries.json"):
                    obj.pop("as_of", None)
                value = (
                    json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                    + "\n"
                ).encode()
        return value
    if path.lower().endswith((".gexf.gz", ".graphml.gz")):
        try:
            return gzip.compress(_normalise(path[:-3], gzip.decompress(data)), mtime=0)
        except (OSError, EOFError):
            return data
    if path.lower().endswith(".gexf"):
        return re.sub(rb'lastmodifieddate="[^"]*"', b'lastmodifieddate="0000-00-00"', data, count=1)
    if path.lower().endswith(".graphml"):
        key = re.search(
            rb'<key\b(?=[^>]*\battr\.name="generated_at")(?=[^>]*\bid="([^"]+)")[^>]*>',
            data,
        )
        if key:
            key_id = re.escape(key.group(1))
            data = re.sub(
                rb'(<data\s+key="' + key_id + rb'">).*?(</data>)',
                rb"\g<1>0000-00-00T00:00:00Z\g<2>",
                data,
                count=1,
                flags=re.DOTALL,
            )
    return data


def _graph_manifest(path: str) -> bool:
    name = Path(path).name.lower()
    return "manifest" in name and ("download" in path.lower() or "graph" in path.lower())


def _validate_graph_manifest(path: str, raw: bytes, root: Path) -> bytes:
    """Validate referenced original files, then derive checksum fields from normalised bytes."""
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return raw
    entries = data.get("files") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return raw
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("file"), str):
            continue
        child = root / Path(path).parent / entry["file"]
        try:
            payload = child.read_bytes()
        except OSError:
            raise ValueError(f"{path}: missing graph download {entry['file']}") from None
        digest = hashlib.sha256(payload).hexdigest()
        if entry.get("sha256") != digest or entry.get("bytes") != len(payload):
            raise ValueError(f"{path}: original download hash/size mismatch for {entry['file']}")
        logical = payload
        if entry.get("gzip") is True:
            try:
                logical = gzip.decompress(payload)
            except (OSError, EOFError):
                raise ValueError(f"{path}: invalid gzip download {entry['file']}") from None
            if (
                entry.get("uncompressed_bytes") != len(logical)
                or entry.get("uncompressed_sha256") != hashlib.sha256(logical).hexdigest()
            ):
                raise ValueError(
                    f"{path}: original uncompressed hash/size mismatch for {entry['file']}"
                )
        logical_name = entry["file"][:-3] if entry.get("gzip") is True else entry["file"]
        normalized = _normalise((Path(path).parent / logical_name).as_posix(), logical)
        if entry.get("gzip") is True:
            payload = gzip.compress(normalized, compresslevel=9, mtime=0)
            entry["uncompressed_sha256"] = hashlib.sha256(normalized).hexdigest()
            entry["uncompressed_bytes"] = len(normalized)
        else:
            payload = normalized
        entry["sha256"] = hashlib.sha256(payload).hexdigest()
        entry["bytes"] = len(payload)
    data.pop("generated_at", None)
    return (
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()


def compare_trees(before: Path, after: Path, out: Path) -> tuple[dict[str, Any], int]:
    before_files = {p.relative_to(before).as_posix(): p for p in before.rglob("*") if p.is_file()}
    after_files = {p.relative_to(after).as_posix(): p for p in after.rglob("*") if p.is_file()}
    summary: dict[str, Any] = {
        "counts": {"added": 0, "removed": 0, "changed": 0, "stamp_only": 0, "omitted": 0},
        "binary": [],
        "files": [],
        "validation_errors": [],
    }
    diff_parts: list[str] = []
    diff_size = 0
    unexplained = False
    for name in sorted(before_files.keys() | after_files.keys()):
        left_path, right_path = before_files.get(name), after_files.get(name)
        left = left_path.read_bytes() if left_path else None
        right = right_path.read_bytes() if right_path else None
        if left is None or right is None:
            kind = "added" if left is None else "removed"
            summary["counts"][kind] += 1
            unexplained = True
            row = {"path": name, "kind": kind}
            summary["files"].append(row)
            if (
                left is not None
                and _binary(name, left)
                or right is not None
                and _binary(name, right)
            ):
                payload = right if right is not None else left
                summary["binary"].append(
                    _binary_row(
                        name, len(payload or b""), hashlib.sha256(payload or b"").hexdigest()
                    )
                )
            rendered = [
                f"--- {'/dev/null' if left is None else 'a/' + name}\n",
                f"+++ {'/dev/null' if right is None else 'b/' + name}\n",
            ]
            if left is not None and right is None:
                rendered += [
                    f"-{line}\n"
                    for line in left.decode("utf-8", "replace").splitlines()[:MAX_FILE_LINES]
                ]
            elif right is not None:
                rendered += [
                    f"+{line}\n"
                    for line in right.decode("utf-8", "replace").splitlines()[:MAX_FILE_LINES]
                ]
        elif left == right:
            continue
        else:
            normalized_left = _normalise(name, left)
            normalized_right = _normalise(name, right)
            if _graph_manifest(name):
                try:
                    normalized_left = _validate_graph_manifest(name, left, before)
                    normalized_right = _validate_graph_manifest(name, right, after)
                except ValueError as error:
                    summary["validation_errors"].append(str(error))
                    unexplained = True
            if normalized_left == normalized_right:
                kind = "stamp_only"
                summary["counts"][kind] += 1
                row = {"path": name, "kind": kind}
            else:
                kind = "changed"
                summary["counts"][kind] += 1
                unexplained = True
                row = {"path": name, "kind": kind}
            summary["files"].append(row)
            if _binary(name, left) or _binary(name, right):
                summary["binary"].append(
                    _binary_row(name, len(right), hashlib.sha256(right).hexdigest())
                )
                rendered = [f"Binary files a/{name} and b/{name} differ\n"]
            else:
                rendered = list(
                    difflib.unified_diff(
                        normalized_left.decode("utf-8", "replace").splitlines(keepends=True),
                        normalized_right.decode("utf-8", "replace").splitlines(keepends=True),
                        fromfile=f"a/{name}",
                        tofile=f"b/{name}",
                        n=3,
                    )
                )
                if len(rendered) > MAX_FILE_LINES:
                    rendered = rendered[:MAX_FILE_LINES]
                    summary["counts"]["omitted"] += 1
        chunk = "".join(rendered)
        encoded = chunk.encode("utf-8")
        if diff_size + len(encoded) > MAX_DIFF_BYTES:
            summary["counts"]["omitted"] += 1
            continue
        diff_size += len(encoded)
        diff_parts.append(chunk)
    out.mkdir(parents=True, exist_ok=True)
    (out / "diff.txt").write_text("".join(diff_parts), encoding="utf-8")
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary, int(unexplained)


def _binary(name: str, data: bytes) -> bool:
    return b"\0" in data or Path(name).suffix.lower() in {
        ".bin",
        ".gz",
        ".npz",
        ".parquet",
        ".png",
        ".jpg",
        ".webp",
    }


def _binary_row(path: str, size: int, digest: str | None = None) -> dict[str, Any]:
    return {"path": path, "bytes": size, "sha256": digest or ""}
