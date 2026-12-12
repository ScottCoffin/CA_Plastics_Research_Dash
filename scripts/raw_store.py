"""Restore and publish the content-addressed OpenAlex raw paper store."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))

from global_store_r2 import _client, put_immutable

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/interim/works_raw.parquet"
POINTER = ROOT / "data/interim/works_raw.pointer.json"
PREFIX = "interim/works_raw/"
KEY_RE = re.compile(r"interim/works_raw/([0-9a-f]{64})\.parquet\Z")


def _client_from_env():
    # CI supplies GLOBAL_R2_*; a local run uses the same file as global_store_r2.py.
    return _client(ROOT / ".env")


def _pointer(path: Path = POINTER) -> dict:
    if not path.is_file():
        raise ValueError(f"missing raw store pointer: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(value, dict)
        or set(value) != {"schema_version", "key", "sha256", "bytes", "rows"}
        or value["schema_version"] != 1
        or not isinstance(value["key"], str)
        or not (match := KEY_RE.fullmatch(value["key"]))
        or value["sha256"] != match.group(1)
        or type(value["bytes"]) is not int
        or value["bytes"] <= 0
        or type(value["rows"]) is not int
        or value["rows"] < 0
    ):
        raise ValueError(f"invalid raw store pointer: {path}")
    return value


def _measure(path: Path) -> dict:
    if not path.is_file():
        raise ValueError(f"missing raw store file: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    sha = digest.hexdigest()
    return {
        "schema_version": 1,
        "key": f"{PREFIX}{sha}.parquet",
        "sha256": sha,
        "bytes": path.stat().st_size,
        "rows": pq.ParquetFile(path).metadata.num_rows,
    }


def _matches(path: Path, pointer: dict) -> bool:
    if not path.is_file():
        return False
    try:
        return _measure(path) == pointer
    except Exception:
        return False


def _write_pointer(value: dict, path: Path = POINTER) -> None:
    body = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".raw-pointer-", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(body)
            file.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def restore(
    *, force: bool = False, raw: Path = RAW, pointer_path: Path = POINTER, client=None
) -> None:
    pointer = _pointer(pointer_path)
    if _matches(raw, pointer):
        print("raw store already matches pointer")
        return
    client = client or _client_from_env()
    if raw.exists() and not force:
        # An older copy that is already in the store is safe to replace; unsaved work is not.
        local = _measure(raw)
        saved = client.get(local["key"])
        if saved is None or hashlib.sha256(saved).hexdigest() != local["sha256"]:
            raise ValueError(
                f"local raw store differs from pointer and is not saved: {raw}; "
                "run save to keep it, or restore --force to replace it"
            )
    body = client.get(pointer["key"])
    if body is None:
        raise ValueError(f"raw store object missing: {pointer['key']}")
    if len(body) != pointer["bytes"] or hashlib.sha256(body).hexdigest() != pointer["sha256"]:
        raise ValueError(f"raw store object digest or size differs: {pointer['key']}")
    raw.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=raw.parent, prefix=".raw-restore-", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(body)
            file.flush()
            if _measure(temporary) != pointer:
                raise ValueError("restored raw store rows differ from pointer")
            temporary.replace(raw)
        finally:
            temporary.unlink(missing_ok=True)


def _upload(client, key: str, body: bytes) -> None:
    existing = client.get(key)
    if existing is not None:
        if existing != body:
            raise ValueError(f"immutable object differs: {key}")
        return
    from global_release import ledger_close, ledger_reserve

    month = datetime.now(UTC).strftime("%Y-%m")
    reservation = f"raw-store-{uuid4().hex}"
    ledger_reserve(client, month, reservation, 1)
    try:
        put_immutable(client, key, body)
    finally:
        ledger_close(client, month, reservation, 1)


def save(
    *,
    allow_shrink: bool = False,
    dry_run: bool = False,
    raw: Path = RAW,
    pointer_path: Path = POINTER,
    client=None,
) -> None:
    current = _pointer(pointer_path)
    proposed = _measure(raw)
    if proposed["rows"] * 100 < current["rows"] * 98 and not allow_shrink:
        raise ValueError("raw store row count fell below 98% of pointer; use --allow-shrink")
    if dry_run:
        print(json.dumps({"changed": proposed != current, "key": proposed["key"]}))
        return
    client = client or _client_from_env()
    body = raw.read_bytes()
    if len(body) != proposed["bytes"] or hashlib.sha256(body).hexdigest() != proposed["sha256"]:
        raise ValueError("raw store changed while preparing upload")
    # No PUT when the object is already there; a lost active object is written again.
    _upload(client, proposed["key"], body)
    if proposed != current:
        _write_pointer(proposed, pointer_path)
    print(f"raw store saved: {proposed['rows']} rows, key {proposed['key']}")


def check(*, raw: Path = RAW, pointer_path: Path = POINTER) -> None:
    pointer = _pointer(pointer_path)
    if raw.exists() and not _matches(raw, pointer):
        raise ValueError(f"local raw store differs from pointer: {raw}")
    print("raw store pointer valid")


def prune(*, apply: bool = False, pointer_path: Path = POINTER, client=None) -> list[str]:
    pointer = _pointer(pointer_path)
    client = client or _client_from_env()
    entries = client.list_keys(PREFIX, lambda: None)
    keys = {key for key, _ in entries}
    if pointer["key"] not in keys:
        raise ValueError(f"active raw store object absent from listing: {pointer['key']}")
    others = sorted(
        (
            (key, modified)
            for key, modified in entries
            if KEY_RE.fullmatch(key) and key != pointer["key"]
        ),
        key=lambda entry: (entry[1], entry[0]),
        reverse=True,
    )
    doomed = [key for key, _ in others[30:]]
    for key in doomed:
        print(f"{'delete' if apply else 'would delete'} {key}")
        if apply:
            client.delete(key, lambda: None)
    return doomed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("restore").add_argument("--force", action="store_true")
    saving = commands.add_parser("save")
    saving.add_argument("--allow-shrink", action="store_true")
    saving.add_argument("--dry-run", action="store_true")
    commands.add_parser("check")
    commands.add_parser("prune").add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "restore":
            restore(force=args.force)
        elif args.command == "save":
            save(allow_shrink=args.allow_shrink, dry_run=args.dry_run)
        elif args.command == "check":
            check()
        else:
            prune(apply=args.apply)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"raw store: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
