"""Inventory, pack, upload, restore, and verify the private global input seed."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.publish.r2 import PublishError  # noqa: E402

DEFAULT_INVENTORY = ROOT / "config" / "global_store_inventory.yml"
MAX_ARCHIVE_BYTES = 4 * 1024**3
SCHEMA = "global-store.v1"
GLOBAL_ENV_KEYS = (
    "GLOBAL_R2_ACCOUNT_ID",
    "GLOBAL_R2_ACCESS_KEY_ID",
    "GLOBAL_R2_SECRET_ACCESS_KEY",
    "GLOBAL_R2_BUCKET",
)


def load_inventory(path: Path = DEFAULT_INVENTORY) -> list[dict[str, Any]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != "global-store-inventory.v1":
        raise ValueError("Invalid global store inventory schema.")
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise ValueError("Inventory entries must be a list.")
    seen: set[str] = set()
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or set(entry) != {"path", "kind", "required", "archive", "why"}
            or entry["kind"] not in {"raw", "state", "cache", "metrics", "model"}
            or type(entry["required"]) is not bool
            or not isinstance(entry["archive"], str)
            or not isinstance(entry["why"], str)
        ):
            raise ValueError("Invalid global store inventory entry.")
        name = _safe_member(entry["path"])
        if name in seen or name == ".env" or name.startswith("data/private/"):
            raise ValueError("Inventory paths must be unique and must exclude private secrets.")
        seen.add(name)
    return entries


def _safe_member(value: str) -> str:
    if not isinstance(value, str) or "\\" in value:
        raise ValueError("Unsafe inventory member path.")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or ":" in value
        or not value
        or any(part in {"", ".", ".."} for part in value.split("/"))
    ):
        raise ValueError("Unsafe inventory member path.")
    return path.as_posix()


def _files_for(root: Path, entry: dict[str, Any]) -> list[Path]:
    target = root.joinpath(*_safe_member(entry["path"]).split("/"))
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted((p for p in target.rglob("*") if p.is_file()), key=lambda p: p.as_posix())
    return []


def inventory(root: Path, entries: list[dict[str, Any]], check: bool = False) -> tuple[int, int]:
    missing = 0
    total_bytes = 0
    for entry in entries:
        files = _files_for(root, entry)
        size = sum(path.stat().st_size for path in files)
        total_bytes += size
        absent = not files
        missing += int(absent and entry["required"])
        status = "MISSING" if absent else "present"
        print(f"{entry['path']}: {status}, {len(files)} files, {size} bytes")
    print(f"total: {total_bytes} bytes; required paths missing: {missing}")
    return (1 if check and missing else 0), total_bytes


def _member_digests(root: Path, entries: list[dict[str, Any]]) -> list[tuple[str, Path, str, int]]:
    members = []
    for entry in entries:
        for path in _files_for(root, entry):
            rel = path.relative_to(root).as_posix()
            digest = hashlib.sha256()
            size = 0
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
                    size += len(block)
            members.append((rel, path, digest.hexdigest(), size))
    return sorted(members, key=lambda item: item[0])


def _git_commit(root: Path) -> str | None:
    try:
        return subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def pack(
    root: Path,
    out: Path,
    entries: list[dict[str, Any]],
    *,
    max_archive_bytes: int = MAX_ARCHIVE_BYTES,
    created_at: str | None = None,
) -> dict[str, Any]:
    if max_archive_bytes < 1024:
        raise ValueError("Archive limit must be at least 1024 bytes.")
    missing = [
        entry["path"] for entry in entries if entry["required"] and not _files_for(root, entry)
    ]
    if missing:
        raise ValueError(f"Required inventory paths are missing: {', '.join(missing)}")
    out.mkdir(parents=True, exist_ok=True)
    members = _member_digests(root, entries)
    grouped: dict[str, list[tuple[str, Path, str, int]]] = {}
    for member in members:
        entry = next(
            e
            for e in entries
            if member[0] == e["path"] or member[0].startswith(e["path"].rstrip("/") + "/")
        )
        grouped.setdefault(entry["archive"], []).append(member)
    archives: dict[str, dict[str, Any]] = {}
    member_info: dict[str, dict[str, Any]] = {}
    for group, group_members in sorted(grouped.items()):
        chunks: list[list[tuple[str, Path, str, int]]] = []
        current: list[tuple[str, Path, str, int]] = []
        current_size = 1024
        for member in group_members:
            if member[3] + 1024 > max_archive_bytes:
                raise ValueError(f"Member exceeds archive size limit: {member[0]}")
            if current and current_size + member[3] + 1024 > max_archive_bytes:
                chunks.append(current)
                current, current_size = [], 1024
            current.append(member)
            current_size += member[3] + 1024
        if current:
            chunks.append(current)
        for number, chunk in enumerate(chunks, 1):
            filename = f"{group}-{number:03d}.tar.gz"
            archive_path = out / filename
            with (
                archive_path.open("wb") as raw,
                gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz,
            ):
                with tarfile.open(fileobj=gz, mode="w", format=tarfile.GNU_FORMAT) as tf:
                    for name, source, digest, size in chunk:
                        info = tarfile.TarInfo(name)
                        info.size = size
                        info.mtime = 0
                        info.uid = info.gid = 0
                        info.uname = info.gname = ""
                        info.mode = 0o644
                        with source.open("rb") as stream:
                            tf.addfile(info, stream)
                        member_info[name] = {"sha256": digest, "bytes": size}
            data = archive_path.read_bytes()
            if len(data) > max_archive_bytes:
                raise ValueError(f"Archive exceeds size limit: {filename}")
            archives[filename] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    index = {
        "schema": SCHEMA,
        "created_at": created_at or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "git_commit": _git_commit(root),
        "archives": archives,
        "members": member_info,
    }
    (out / "index.json").write_text(
        json.dumps(index, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    return index


def _normalize_prefix(value: str) -> str:
    clean = value.strip("/")
    if clean == "latest":
        return "latest"
    if not clean or any(part in {"", ".", ".."} for part in clean.split("/")):
        raise ValueError("Invalid global store prefix.")
    return clean


def _client(dotenv: Path):
    from atlas.publish.r2 import R2Client, load_credentials

    aliases = {GLOBAL_ENV_KEYS[0]: "R2_ACCOUNT_ID"}
    creds = load_credentials(dotenv, env_keys=GLOBAL_ENV_KEYS, env_aliases=aliases)
    return R2Client(creds, "")


def upload(
    source: Path,
    prefix: str,
    client: Any,
    *,
    apply: bool = False,
    counter_path: Path | None = None,
) -> tuple[int, int, int]:
    index = json.loads((source / "index.json").read_text(encoding="utf-8"))
    date_prefix = prefix or f"seed/{datetime.now(UTC).date().isoformat()}"
    if date_prefix == "latest" or date_prefix.startswith("latest/"):
        raise ValueError("Upload prefix must be a concrete seed path.")
    date_prefix = _normalize_prefix(date_prefix)
    objects = [
        (f"{date_prefix}/archives/{name}", source / name) for name in sorted(index["archives"])
    ]
    objects.extend([(f"{date_prefix}/index.json", source / "index.json"), ("seed/LATEST", None)])
    planned: list[tuple[str, bytes]] = []
    for key, file in objects:
        body = (date_prefix + "\n").encode() if file is None else file.read_bytes()
        remote = client.head(key) if apply else None
        digest = hashlib.sha256(body).hexdigest()
        if (
            not apply
            or remote is None
            or remote.get("content-length") != str(len(body))
            or remote.get("x-amz-meta-sha256") != digest
        ):
            planned.append((key, body))
    size = sum(len(body) for _, body in planned)
    print(f"upload plan: {len(planned)} PUTs, {size} bytes, prefix {date_prefix}")
    if not apply:
        return len(planned), size, 0
    from atlas.publish.r2 import DEFAULT_CEILING, WriteBudget, _publish_lock

    counter = counter_path or ROOT / "data/interim/r2_writes.json"
    written = 0
    with _publish_lock(counter):
        budget = WriteBudget(counter, DEFAULT_CEILING, None)
        budget.preflight(len(planned))
        for key, body in planned:
            client.put(
                key,
                body,
                budget.reserve_attempt,
                metadata={"sha256": hashlib.sha256(body).hexdigest()},
            )
            written += 1
    return len(planned), size, written


def _index(client: Any, prefix: str) -> tuple[str, dict[str, Any]]:
    prefix = _normalize_prefix(prefix)
    if prefix == "latest":
        pointer = client.get("seed/LATEST")
        if pointer is None:
            raise ValueError("Global store latest pointer is missing.")
        prefix = _normalize_prefix(pointer.decode("utf-8").strip())
    raw = client.get(f"{prefix}/index.json")
    if raw is None:
        raise ValueError("Global store index is missing.")
    index = json.loads(raw)
    if (
        index.get("schema") != SCHEMA
        or not isinstance(index.get("archives"), dict)
        or not isinstance(index.get("members"), dict)
    ):
        raise ValueError("Invalid global store index.")
    return prefix, index


def _allowed(name: str, entries: list[dict[str, Any]]) -> bool:
    return any(
        name == entry["path"] or name.startswith(entry["path"].rstrip("/") + "/")
        for entry in entries
    )


def restore(
    dest: Path, prefix: str, client: Any, entries: list[dict[str, Any]]
) -> tuple[int, float]:
    started = time.monotonic()
    prefix, index = _index(client, prefix)
    received = 0
    seen_members: set[str] = set()
    for name, info in sorted(index["archives"].items()):
        if Path(name).name != name or not name.endswith(".tar.gz"):
            raise ValueError("Unsafe archive name in global store index.")
        body = client.get(f"{prefix}/archives/{name}")
        if (
            body is None
            or len(body) != info.get("bytes")
            or hashlib.sha256(body).hexdigest() != info.get("sha256")
        ):
            raise ValueError(f"Archive checksum mismatch: {name}")
        received += len(body)
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tf:
            for member in tf:
                member_name = _safe_member(member.name)
                if (
                    not member.isfile()
                    or member.issym()
                    or member.islnk()
                    or not _allowed(member_name, entries)
                ):
                    raise ValueError(f"Rejected archive member: {member.name}")
                if member_name in seen_members:
                    raise ValueError(f"Duplicate archive member: {member_name}")
                seen_members.add(member_name)
                expected = index["members"].get(member_name)
                if not isinstance(expected, dict):
                    raise ValueError(f"Unexpected archive member: {member_name}")
                stream = tf.extractfile(member)
                if stream is None:
                    raise ValueError(f"Cannot read archive member: {member_name}")
                data = stream.read()
                if len(data) != expected.get("bytes") or hashlib.sha256(
                    data
                ).hexdigest() != expected.get("sha256"):
                    raise ValueError(f"Member checksum mismatch: {member_name}")
                target = dest.joinpath(*member_name.split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
    if seen_members != set(index["members"]):
        raise ValueError("Archive members do not match the global store index.")
    store_dir = dest / ".global_store"
    store_dir.mkdir(parents=True, exist_ok=True)
    (store_dir / "index.json").write_text(
        json.dumps(index, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    verify(dest, index, entries)
    elapsed = time.monotonic() - started
    print(
        f"restored {len(index['members'])} members, downloaded {received} bytes in {elapsed:.2f}s"
    )
    return received, elapsed


def verify(dest: Path, index: dict[str, Any], entries: list[dict[str, Any]]) -> int:
    if index.get("schema") != SCHEMA or not isinstance(index.get("members"), dict):
        raise ValueError("Invalid global store index.")
    count = 0
    for name, info in sorted(index["members"].items()):
        safe = _safe_member(name)
        if not _allowed(safe, entries):
            raise ValueError(f"Index member is outside inventory: {safe}")
        path = dest.joinpath(*safe.split("/"))
        if not path.is_file():
            raise ValueError(f"Restored member is missing: {safe}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if path.stat().st_size != info.get("bytes") or digest != info.get("sha256"):
            raise ValueError(f"Restored member checksum mismatch: {safe}")
        count += 1
    for entry in entries:
        if entry["required"] and not any(
            name == entry["path"] or name.startswith(entry["path"].rstrip("/") + "/")
            for name in index["members"]
        ):
            raise ValueError(f"Required inventory path is absent from the index: {entry['path']}")
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory-file", type=Path, default=DEFAULT_INVENTORY)
    sub = parser.add_subparsers(dest="command", required=True)
    inv = sub.add_parser("inventory")
    inv.add_argument("--check", action="store_true")
    inv.add_argument("--root", type=Path, default=ROOT)
    packer = sub.add_parser("pack")
    packer.add_argument("--out", type=Path, required=True)
    packer.add_argument("--root", type=Path, default=ROOT)
    uploader = sub.add_parser("upload")
    uploader.add_argument("--from", dest="source", type=Path, required=True)
    uploader.add_argument("--prefix", default="")
    uploader.add_argument("--apply", action="store_true")
    restorer = sub.add_parser("restore")
    restorer.add_argument("--dest", type=Path, required=True)
    restorer.add_argument("--prefix", default="latest")
    verifier = sub.add_parser("verify")
    verifier.add_argument("--dest", type=Path, required=True)
    verifier.add_argument("--index", type=Path)
    args = parser.parse_args(argv)
    try:
        entries = load_inventory(args.inventory_file)
        if args.command == "inventory":
            code, _ = inventory(args.root, entries, args.check)
            return code
        if args.command == "pack":
            pack(args.root, args.out, entries)
            print(f"packed seed into {args.out}")
            return 0
        if args.command == "verify":
            index_path = args.index or args.dest / ".global_store" / "index.json"
            count = verify(args.dest, json.loads(index_path.read_text(encoding="utf-8")), entries)
            print(f"verified {count} members")
            return 0
        if args.command == "upload":
            client = _client(ROOT / ".env") if args.apply else None
            upload(args.source, args.prefix, client, apply=args.apply)
        else:
            client = _client(ROOT / ".env")
            restore(args.dest, args.prefix, client, entries)
        return 0
    except (OSError, ValueError, KeyError, tarfile.TarError, PublishError) as exc:
        print(f"global store: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
