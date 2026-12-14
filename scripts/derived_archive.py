"""Pack, save, restore, and verify deterministic archives of derived file families."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import zlib
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
FAMILIES: dict[str, str] = {
    "california-authors": "site/data/california/authors",
}
MEMBER_NAME_RE = re.compile(r"[A-Za-z0-9_.-]+\.json\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
POINTER_KEYS = frozenset(
    {"schema_version", "family", "key", "sha256", "bytes", "files", "tree_sha256"}
)
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
CHUNK_BYTES = 64 * 1024


def _ensure_scripts_on_path() -> None:
    scripts = str(SCRIPTS_DIR)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    src = str(ROOT / "src")
    if src not in sys.path:
        sys.path.insert(0, src)


def _client_from_env(root: Path = ROOT) -> Any:
    _ensure_scripts_on_path()
    from global_store_r2 import _client

    from atlas.publish.r2 import PublishError

    try:
        return _client(root / ".env")
    except PublishError as exc:
        raise ValueError(str(exc)) from exc


def _upload(client: Any, key: str, body: bytes) -> None:
    _ensure_scripts_on_path()
    import raw_store

    from atlas.publish.r2 import PublishError

    try:
        raw_store._upload(client, key, body)
    except PublishError as exc:
        raise ValueError(str(exc)) from exc


def _family_dir(family: str, root: Path = ROOT) -> Path:
    rel = FAMILIES.get(family)
    if rel is None:
        raise ValueError(f"unknown derived family: {family}")
    return root / rel


def _pointer_path(family: str, root: Path = ROOT) -> Path:
    if family not in FAMILIES:
        raise ValueError(f"unknown derived family: {family}")
    return root / "data" / "interim" / "derived" / f"{family}.pointer.json"


def _pointer(family: str, path: Path) -> dict[str, Any]:
    if family not in FAMILIES:
        raise ValueError(f"unknown derived family: {family}")
    if not path.is_file():
        raise ValueError(f"missing derived pointer: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    key_re = re.compile(rf"derived/{re.escape(family)}/([0-9a-f]{{64}})\.tar\.gz\Z")
    if (
        not isinstance(value, dict)
        or set(value) != POINTER_KEYS
        or type(value["schema_version"]) is not int
        or value["schema_version"] != 1
        or value["family"] != family
        or not isinstance(value["key"], str)
        or not (match := key_re.fullmatch(value["key"]))
        or value["sha256"] != match.group(1)
        or type(value["bytes"]) is not int
        or value["bytes"] <= 0
        or type(value["files"]) is not int
        or value["files"] < 0
        or not isinstance(value["tree_sha256"], str)
        or not SHA256_RE.fullmatch(value["tree_sha256"])
    ):
        raise ValueError(f"invalid derived pointer: {path}")
    return value


def _write_pointer(value: dict[str, Any], path: Path) -> None:
    body = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".derived-pointer-", delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            file.write(body)
            file.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _tree_sha256(entries: Iterable[tuple[str, str]]) -> str:
    lines = sorted(f"{digest}  {name}\n" for name, digest in entries)
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def _scan_dir(folder: Path) -> tuple[int, str, list[tuple[str, Path, str, int]]]:
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"missing derived family folder: {folder}")
    entries: list[tuple[str, Path, str, int]] = []
    for entry in sorted(folder.iterdir(), key=lambda item: item.name):
        if entry.is_symlink() or not entry.is_file():
            raise ValueError(f"unexpected non-regular entry in {folder}: {entry.name}")
        if not MEMBER_NAME_RE.fullmatch(entry.name):
            raise ValueError(f"unexpected file name in {folder}: {entry.name}")
        file_sha, size = _sha256_file(entry)
        entries.append((entry.name, entry, file_sha, size))
    tree_sha256 = _tree_sha256((name, file_sha) for name, _, file_sha, _ in entries)
    return len(entries), tree_sha256, entries


def _matches(folder: Path, pointer: dict[str, Any]) -> bool:
    if folder.is_symlink() or not folder.is_dir():
        return False
    try:
        file_count, tree_sha256, _ = _scan_dir(folder)
        return file_count == pointer["files"] and tree_sha256 == pointer["tree_sha256"]
    except (OSError, ValueError):
        return False


def _pack_dir(source_dir: Path, out: Path) -> tuple[int, str, int, str, float]:
    started = time.monotonic()
    file_count, tree_sha256, entries = _scan_dir(source_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=out.parent, prefix=f".{out.name}-", delete=False
    ) as raw_file:
        temporary = Path(raw_file.name)
    try:
        with (
            temporary.open("wb") as raw_file,
            gzip.GzipFile(filename="", mode="wb", fileobj=raw_file, mtime=0) as gz,
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tf,
        ):
            for name, path, _, size in entries:
                info = tarfile.TarInfo(name)
                info.type = tarfile.REGTYPE
                info.size = size
                info.mtime = 0
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                info.mode = 0o644
                with path.open("rb") as stream:
                    tf.addfile(info, stream)
        archive_sha256, archive_bytes = _sha256_file(temporary)
        temporary.replace(out)
    finally:
        temporary.unlink(missing_ok=True)
    elapsed = time.monotonic() - started
    return archive_bytes, archive_sha256, file_count, tree_sha256, elapsed


def _safe_unpack(
    body: bytes,
    staging: Path,
    *,
    expected_files: int,
    expected_tree_sha256: str,
) -> None:
    seen: set[str] = set()
    digests: list[tuple[str, str]] = []
    total_unpacked = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tf:
            for member in tf:
                name = member.name
                if (
                    member.issym()
                    or member.islnk()
                    or member.isdir()
                    or member.ischr()
                    or member.isblk()
                    or member.isfifo()
                    or member.isdev()
                    or not member.isreg()
                    or member.linkname
                ):
                    raise ValueError(f"rejected non-regular archive member: {name!r}")
                if (
                    "/" in name
                    or "\\" in name
                    or name in {"", ".", ".."}
                    or not MEMBER_NAME_RE.fullmatch(name)
                ):
                    raise ValueError(f"rejected archive member name: {name!r}")
                if name in seen:
                    raise ValueError(f"duplicate archive member: {name}")
                seen.add(name)
                if len(seen) > expected_files:
                    raise ValueError("archive contains more files than pointer")
                if member.size < 0:
                    raise ValueError(f"negative archive member size: {name}")
                if total_unpacked + member.size > MAX_UNPACKED_BYTES:
                    raise ValueError(f"archive exceeds {MAX_UNPACKED_BYTES} byte limit")
                stream = tf.extractfile(member)
                if stream is None:
                    raise ValueError(f"cannot read archive member: {name}")
                digest = hashlib.sha256()
                written = 0
                dest_file = staging / name
                with stream, dest_file.open("wb") as out:
                    while True:
                        chunk = stream.read(CHUNK_BYTES)
                        if not chunk:
                            break
                        total_unpacked += len(chunk)
                        if total_unpacked > MAX_UNPACKED_BYTES:
                            raise ValueError(f"archive exceeds {MAX_UNPACKED_BYTES} byte limit")
                        written += len(chunk)
                        digest.update(chunk)
                        out.write(chunk)
                if written != member.size:
                    raise ValueError(f"truncated archive member: {name}")
                digests.append((name, digest.hexdigest()))
    except (tarfile.TarError, EOFError, OSError, zlib.error) as exc:
        raise ValueError(f"invalid derived archive: {exc}") from exc

    if len(seen) != expected_files:
        raise ValueError(f"archive file count {len(seen)} differs from pointer {expected_files}")
    if _tree_sha256(digests) != expected_tree_sha256:
        raise ValueError("unpacked tree_sha256 differs from pointer")


def pack(family: str, out: Path, *, root: Path = ROOT) -> dict[str, Any]:
    """Build a deterministic tar.gz archive for a family and print JSON metrics."""
    source_dir = _family_dir(family, root)
    archive_bytes, archive_sha256, file_count, tree_sha256, elapsed = _pack_dir(source_dir, out)
    summary = {
        "bytes": archive_bytes,
        "files": file_count,
        "sha256": archive_sha256,
        "tree_sha256": tree_sha256,
        "seconds": round(elapsed, 3),
    }
    print(json.dumps(summary))
    return summary


def save(
    family: str,
    *,
    dry_run: bool = False,
    allow_shrink: bool = False,
    root: Path = ROOT,
    client: Any = None,
) -> dict[str, Any]:
    """Pack, upload if needed, and update the family's pointer JSON."""
    source_dir = _family_dir(family, root)
    pointer_path = _pointer_path(family, root)
    current = _pointer(family, pointer_path) if pointer_path.exists() else None
    file_count, _, _ = _scan_dir(source_dir)
    if current is not None and file_count * 100 < current["files"] * 98 and not allow_shrink:
        raise ValueError(f"{family} file count fell below 98% of pointer; use --allow-shrink")

    with tempfile.TemporaryDirectory(prefix=f".{family}-pack-") as tmp_dir:
        archive_path = Path(tmp_dir) / "archive.tar.gz"
        archive_bytes, archive_sha256, file_count, tree_sha256, _ = _pack_dir(
            source_dir, archive_path
        )
        proposed = {
            "schema_version": 1,
            "family": family,
            "key": f"derived/{family}/{archive_sha256}.tar.gz",
            "sha256": archive_sha256,
            "bytes": archive_bytes,
            "files": file_count,
            "tree_sha256": tree_sha256,
        }
        if dry_run:
            print(
                json.dumps(
                    {
                        "changed": proposed != current,
                        "key": proposed["key"],
                        "files": proposed["files"],
                        "bytes": proposed["bytes"],
                    }
                )
            )
            return proposed
        active_client = client if client is not None else _client_from_env(root)
        if (
            current is not None
            and (file_count, tree_sha256) == (current["files"], current["tree_sha256"])
            and active_client.get(current["key"]) is not None
        ):
            # Another zlib version compresses the same files to other bytes; that is no change.
            print(f"derived archive unchanged: {family}, key {current['key']}")
            return current
        body = archive_path.read_bytes()
        if len(body) != proposed["bytes"] or hashlib.sha256(body).hexdigest() != proposed["sha256"]:
            raise ValueError("derived archive changed while preparing upload")
        _upload(active_client, proposed["key"], body)
        if proposed != current:
            _write_pointer(proposed, pointer_path)
    print(f"derived archive saved: {family}, {proposed['files']} files, key {proposed['key']}")
    return proposed


def restore(
    family: str,
    *,
    dest: Path | None = None,
    force: bool = False,
    root: Path = ROOT,
    client: Any = None,
) -> dict[str, Any]:
    """Verify pointer, download archive if needed, safely unpack, and atomically swap folders."""
    pointer = _pointer(family, _pointer_path(family, root))
    raw_target = dest if dest is not None else _family_dir(family, root)
    target = Path(os.path.abspath(raw_target))
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise ValueError(f"destination is not a directory: {target}")
    if target.is_dir():
        if _matches(target, pointer):
            print(f"derived archive {family} already matches pointer")
            return pointer
        if any(target.iterdir()) and not force:
            raise ValueError(
                f"destination differs from pointer and is non-empty: {target}; "
                "use --force to replace"
            )

    active_client = client if client is not None else _client_from_env(root)
    body = active_client.get(pointer["key"])
    if body is None:
        raise ValueError(f"derived archive object missing: {pointer['key']}")
    if len(body) != pointer["bytes"] or hashlib.sha256(body).hexdigest() != pointer["sha256"]:
        raise ValueError(f"derived archive object digest or size differs: {pointer['key']}")

    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(dir=target.parent, prefix=f".{target.name}-restore-"))
    staging.chmod(0o755)  # mkdtemp makes it private; this folder becomes the real one
    backup = target.parent / f".{target.name}-old-{uuid4().hex}"
    try:
        _safe_unpack(
            body,
            staging,
            expected_files=pointer["files"],
            expected_tree_sha256=pointer["tree_sha256"],
        )
        if target.exists():
            target.rename(backup)
            try:
                staging.rename(target)
            except BaseException:
                if backup.exists() and not target.exists():
                    backup.rename(target)
                raise
            shutil.rmtree(backup)
        else:
            staging.rename(target)
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
    print(f"derived archive restored: {family}, {pointer['files']} files to {target}")
    return pointer


def check(family: str, *, dest: Path | None = None, root: Path = ROOT) -> dict[str, Any]:
    """Validate the family pointer and verify the target folder matches it."""
    pointer = _pointer(family, _pointer_path(family, root))
    target = dest if dest is not None else _family_dir(family, root)
    if target.is_symlink() or not target.is_dir():
        raise ValueError(f"derived folder missing or not a directory: {target}")
    file_count, tree_sha256, _ = _scan_dir(target)
    if file_count != pointer["files"] or tree_sha256 != pointer["tree_sha256"]:
        raise ValueError(f"derived folder differs from pointer: {target}")
    print(f"derived archive {family} valid ({file_count} files)")
    return pointer


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for derived archive management."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    packing = commands.add_parser("pack")
    packing.add_argument("--family", required=True)
    packing.add_argument("--out", required=True, type=Path)

    saving = commands.add_parser("save")
    saving.add_argument("--family", required=True)
    saving.add_argument("--dry-run", action="store_true")
    saving.add_argument("--allow-shrink", action="store_true")

    restoring = commands.add_parser("restore")
    restoring.add_argument("--family", required=True)
    restoring.add_argument("--dest", type=Path, default=None)
    restoring.add_argument("--force", action="store_true")

    checking = commands.add_parser("check")
    checking.add_argument("--family", required=True)
    checking.add_argument("--dest", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.command == "pack":
            pack(args.family, args.out)
        elif args.command == "save":
            save(args.family, dry_run=args.dry_run, allow_shrink=args.allow_shrink)
        elif args.command == "restore":
            restore(args.family, dest=args.dest, force=args.force)
        else:
            check(args.family, dest=args.dest)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        message = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        print(f"derived archive: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
