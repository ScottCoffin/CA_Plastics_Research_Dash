"""Inventory, pack, upload, restore, and verify the private global input seed."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import shutil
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
            or not {"path", "kind", "required", "archive", "why"} <= set(entry)
            or set(entry)
            - {"path", "kind", "required", "archive", "why", "min_bytes", "min_records", "snapshot"}
            or entry["kind"] not in {"raw", "state", "cache", "metrics", "model"}
            or type(entry["required"]) is not bool
            or not isinstance(entry["archive"], str)
            or not isinstance(entry["why"], str)
            or ("snapshot" in entry and entry["snapshot"] != "caches")
        ):
            raise ValueError("Invalid global store inventory entry.")
        for floor in ("min_bytes", "min_records"):
            if floor in entry and (type(entry[floor]) is not int or entry[floor] < 0):
                raise ValueError("Invalid global store inventory floor.")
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


def _check_floors(root: Path, entry: dict[str, Any]) -> None:
    path = _safe_member(entry["path"])
    files = _files_for(root, entry)
    if "min_bytes" in entry:
        if entry["path"].endswith("global_enrichment"):
            target = root / path / "authors.json"
            found = target.stat().st_size if target.is_file() else 0
        else:
            found = sum(file.stat().st_size for file in files)
        if found < entry["min_bytes"]:
            raise ValueError(f"{path}: found {found} bytes; floor {entry['min_bytes']} bytes")
    if "min_records" in entry:
        target = root.joinpath(*path.split("/"))
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
            authors = payload.get("authors", {}) if isinstance(payload, dict) else {}
            found = len(authors) if isinstance(authors, dict) else 0
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            found = 0
        if found < entry["min_records"]:
            raise ValueError(f"{path}: found {found} authors; floor {entry['min_records']} authors")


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
    for entry in entries:
        _check_floors(root, entry)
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


def upload_caches(
    source: Path, client: Any, *, apply: bool = False, counter_path: Path | None = None
) -> tuple[int, int, int]:
    index = json.loads((source / "index.json").read_text())
    if index.get("schema") != SCHEMA:
        raise ValueError("Invalid cache index")
    current = _cache_prefix(client) if client else None
    if current and _index(client, current)[1]["members"] == index["members"]:
        print("unchanged")
        return 0, 0, 0
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    objects = []
    for name, info in sorted(index["archives"].items()):
        body = (source / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != info["sha256"]:
            raise ValueError(f"Local archive checksum mismatch: {name}")
        key = f"caches/archives/{info['sha256']}.tar.gz"
        existing = client.get(key) if client else None
        if existing is not None and hashlib.sha256(existing).hexdigest() != info["sha256"]:
            raise ValueError(f"Existing cache archive checksum mismatch: {key}")
        if existing is None:
            objects.append((key, body))
    # Snapshot indexes refer to the content-addressed archive names.
    snapshot_index = dict(index)
    snapshot_index["archives"] = {
        f"{info['sha256']}.tar.gz": info for info in index["archives"].values()
    }
    snapshot_body = (
        json.dumps(snapshot_index, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    prefix = f"caches/{stamp}-{hashlib.sha256(snapshot_body).hexdigest()[:8]}"
    index_key = f"{prefix}/index.json"
    existing_index = client.get(index_key) if client else None
    if existing_index is not None and existing_index != snapshot_body:
        raise ValueError(f"Immutable cache index already differs: {index_key}")
    if existing_index is None:
        objects.append((index_key, snapshot_body))
    objects.append(("caches/LATEST", (prefix + "\n").encode()))
    size = sum(len(body) for _, body in objects)
    print(f"cache upload plan: {len(objects)} PUTs, {size} bytes, prefix {prefix}")
    if not apply:
        return len(objects), size, 0
    from atlas.publish.r2 import DEFAULT_CEILING, WriteBudget, _publish_lock

    counter = counter_path or ROOT / "data/interim/r2_writes.json"
    with _publish_lock(counter):
        budget = WriteBudget(counter, DEFAULT_CEILING, None)
        budget.preflight(len(objects))
        for key, body in objects:
            digest = hashlib.sha256(body).hexdigest()
            client.put(key, body, budget.reserve_attempt, metadata={"sha256": digest})
            if client.get(key) != body:
                raise ValueError(f"Cache read-after-write mismatch: {key}")
    return len(objects), size, len(objects)


def prune_caches(
    client: Any,
    query_hash: str,
    *,
    keep: int = 10,
    apply: bool = False,
    counter_path: Path | None = None,
) -> list[str]:
    if keep < 3:
        raise ValueError("Cache snapshot retention must be at least 3")
    keys = [key for key, _ in client.list_keys("caches/", lambda: None)]
    indexes = sorted(key.removesuffix("/index.json") for key in keys if key.endswith("/index.json"))
    latest = _cache_prefix(client)
    released = released_record(client, query_hash)
    retained = set(indexes[-keep:]) | {
        prefix for prefix in (latest, released.get("caches") if released else None) if prefix
    }
    archives = set()
    for prefix in retained:
        if prefix in indexes:
            archives.update(
                f"caches/archives/{name}" for name in _index(client, prefix)[1]["archives"]
            )
    deletions = sorted(
        [f"{prefix}/index.json" for prefix in indexes if prefix not in retained]
        + [key for key in keys if key.startswith("caches/archives/") and key not in archives]
    )
    print(json.dumps({"delete": deletions, "count": len(deletions)}))
    if apply and deletions:
        from atlas.publish.r2 import DEFAULT_CEILING, WriteBudget, _publish_lock

        counter = counter_path or ROOT / "data/interim/r2_writes.json"
        with _publish_lock(counter):
            budget = WriteBudget(counter, DEFAULT_CEILING, None)
            budget.preflight(len(deletions))
            for key in deletions:
                client.delete(key, budget.reserve_attempt)
    return deletions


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


def _cache_prefix(client: Any, value: str = "latest") -> str | None:
    if value == "latest":
        value = _get_text(client, "caches/LATEST") or ""
    if not value:
        return None
    value = _normalize_prefix(value)
    if not value.startswith("caches/") or value in {"caches/archives", "caches/LATEST"}:
        raise ValueError("Invalid cache snapshot prefix")
    return value


def _cache_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [entry for entry in entries if entry.get("snapshot") == "caches"]


def _write_merged_index(dest: Path, index: dict[str, Any], entries: list[dict[str, Any]]) -> None:
    path = dest / ".global_store/index.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(index, sort_keys=True, separators=(",", ":")) + "\n")
    verify(dest, index, entries)


def _clear_cache(dest: Path, entry: dict[str, Any]) -> None:
    """Remove a restored cache; move one that holds local work aside instead.

    A laptop can hold author metrics newer than the snapshot. Only files that still match the
    last restore may be deleted.
    """
    target = dest / entry["path"]
    if not target.exists():
        return
    try:
        members = json.loads((dest / ".global_store/index.json").read_text())["members"]
    except (OSError, ValueError, KeyError):
        members = {}
    if all(
        hashlib.sha256(file.read_bytes()).hexdigest()
        == members.get(file.relative_to(dest).as_posix(), {}).get("sha256")
        for file in _files_for(dest, entry)
    ):
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    kept = dest / ".global_store/replaced" / stamp / entry["path"]
    kept.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(target, kept)
    print(f"kept the local {entry['path']} at {kept}")


def restore_with_caches(
    dest: Path,
    seed_prefix: str,
    client: Any,
    entries: list[dict[str, Any]],
    *,
    cache_prefix: str | None = None,
) -> tuple[int, float]:
    caches = _cache_entries(entries)
    chosen = _cache_prefix(client, cache_prefix or "latest")
    seed_name, seed_index = _index(client, seed_prefix)
    overlay_prefix = chosen or ("latest" if caches else None)
    if caches:
        for entry in caches:
            _clear_cache(dest, entry)
    received, elapsed = restore(dest, seed_name, client, entries, exclude=caches, check=False)
    merged = dict(seed_index)
    merged["members"] = {
        name: info for name, info in seed_index["members"].items() if not _allowed(name, caches)
    }
    overlay_name = seed_name
    if overlay_prefix:
        overlay_name, cache_index = _index(client, overlay_prefix)
        if chosen and any(not _allowed(name, caches) for name in cache_index["members"]):
            raise ValueError("Cache snapshot has a member outside cache inventory")
        got, spent = restore(
            dest,
            overlay_name,
            client,
            entries,
            exclude=[e for e in entries if e not in caches],
            check=False,
        )
        received += got
        elapsed += spent
        merged["members"].update(
            {name: info for name, info in cache_index["members"].items() if _allowed(name, caches)}
        )
    _write_merged_index(dest, merged, entries)
    refresh = dest / "data/interim/global_refresh"
    refresh.mkdir(parents=True, exist_ok=True)
    (refresh / "caches.json").write_text(
        json.dumps({"schema": "global-caches.v1", "prefix": overlay_name}) + "\n"
    )
    return received, elapsed


def _allowed(name: str, entries: list[dict[str, Any]]) -> bool:
    return any(
        name == entry["path"] or name.startswith(entry["path"].rstrip("/") + "/")
        for entry in entries
    )


def restore(
    dest: Path,
    prefix: str,
    client: Any,
    entries: list[dict[str, Any]],
    *,
    exclude: list[dict[str, Any]] | None = None,
    check: bool = True,
) -> tuple[int, float]:
    started = time.monotonic()
    prefix, index = _index(client, prefix)
    received = 0
    seen_members: set[str] = set()
    for name, info in sorted(index["archives"].items()):
        if Path(name).name != name or not name.endswith(".tar.gz"):
            raise ValueError("Unsafe archive name in global store index.")
        archive_key = (
            f"caches/archives/{name}"
            if prefix.startswith("caches/")
            else f"{prefix}/archives/{name}"
        )
        body = client.get(archive_key)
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
                if exclude and _allowed(member_name, exclude):
                    continue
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
    if check:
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
        _check_floors(dest, entry)
    return count


def _private_prefix(query_hash: str) -> str:
    if not query_hash or any(part in {"", ".", ".."} for part in query_hash.split("/")):
        raise ValueError("Invalid query hash")
    return f"shadow/{query_hash}"


def _get_text(client: Any, key: str) -> str | None:
    raw = client.get(key)
    return raw.decode("utf-8").strip() if raw is not None else None


def put_immutable(client: Any, key: str, body: bytes, *, counter_path: Path | None = None) -> None:
    digest = hashlib.sha256(body).hexdigest()
    existing = client.get(key)
    if existing is not None:
        if hashlib.sha256(existing).hexdigest() != digest:
            raise ValueError(f"Immutable R2 object already differs: {key}")
        return
    from atlas.publish.r2 import DEFAULT_CEILING, WriteBudget, _publish_lock

    counter = counter_path or ROOT / "data/interim/r2_writes.json"
    with _publish_lock(counter):
        budget = WriteBudget(counter, DEFAULT_CEILING, None)
        budget.preflight(1)
        client.put(key, body, budget.reserve_attempt, metadata={"sha256": digest})
    written = client.get(key)
    if written is None or hashlib.sha256(written).hexdigest() != digest:
        raise ValueError(f"R2 object failed read-after-write verification: {key}")


def upload_batch(
    client: Any, key: str, body: bytes, *, counter_path: Path | None = None
) -> dict[str, Any]:
    put_immutable(client, key, body, counter_path=counter_path)
    return {"key": key, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}


def put_mutable(client: Any, key: str, body: bytes, *, counter_path: Path | None = None) -> None:
    """Write and read-verify a mutable private ledger or pointer object."""
    from atlas.publish.r2 import DEFAULT_CEILING, WriteBudget, _publish_lock

    counter = counter_path or ROOT / "data/interim/r2_writes.json"
    digest = hashlib.sha256(body).hexdigest()
    with _publish_lock(counter):
        budget = WriteBudget(counter, DEFAULT_CEILING, None)
        budget.preflight(1)
        client.put(key, body, budget.reserve_attempt, metadata={"sha256": digest})
    actual = client.get(key)
    if actual is None or hashlib.sha256(actual).hexdigest() != digest:
        raise ValueError(f"Mutable R2 object failed read-after-write verification: {key}")


def revision_index(client: Any, query_hash: str, revision: str = "CURRENT") -> dict[str, Any]:
    prefix = _private_prefix(query_hash)
    revision_id = (
        _get_text(client, f"{prefix}/{revision}")
        if revision in {"CURRENT", "PENDING"}
        else revision
    )
    if not revision_id:
        raise ValueError(f"Revision pointer {revision} is missing")
    raw = client.get(f"{prefix}/revisions/{revision_id}/index.json")
    if raw is None:
        raise ValueError(f"Revision index is missing: {revision_id}")
    index = json.loads(raw)
    if (
        index.get("schema") != "global-revision.v1"
        or index.get("revision_id") != revision_id
        or index.get("query_hash") != query_hash
    ):
        raise ValueError("Invalid global revision index")
    return index


def released_record(client: Any, query_hash: str) -> dict[str, Any] | None:
    raw = client.get(f"{_private_prefix(query_hash)}/RELEASED")
    if raw is None:
        return None
    record = json.loads(raw)
    if record.get("schema") != "global-released.v1":
        raise ValueError("Invalid RELEASED record")
    return record


def _ancestor_ids(client: Any, query_hash: str, revision: str) -> list[str]:
    ids = []
    while revision:
        if revision in ids:
            raise ValueError("Revision lineage cycle")
        ids.append(revision)
        revision = revision_index(client, query_hash, revision).get("parent_revision")
    return ids


def mark_released(
    client: Any,
    query_hash: str,
    revision: str,
    caches: str,
    commit: str,
    run_id: str,
    *,
    apply: bool = False,
    allow_rollback: bool = False,
    counter_path: Path | None = None,
) -> dict[str, Any]:
    revision_index(client, query_hash, revision)
    prefix = _cache_prefix(client, caches)
    if prefix is None:
        raise ValueError("Cache snapshot is missing")
    _index(client, prefix)
    current = revision_index(client, query_hash)["revision_id"]
    prior = released_record(client, query_hash)
    if (
        not allow_rollback
        and revision != current
        and (not prior or prior["revision_id"] not in _ancestor_ids(client, query_hash, revision))
    ):
        raise ValueError("RELEASED target is neither CURRENT nor a descendant of RELEASED")
    record = {
        "schema": "global-released.v1",
        "revision_id": revision,
        "caches": prefix,
        "commit": commit,
        "run_id": str(run_id),
        "released_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    if apply:
        put_mutable(
            client,
            f"{_private_prefix(query_hash)}/RELEASED",
            (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode(),
            counter_path=counter_path,
        )
    return record


def union_changes(
    steps: list[dict[str, Any]], revision_id: str, base: str | None
) -> dict[str, Any]:
    states: dict[str, str] = {}
    removed: dict[str, dict[str, Any]] = {}
    reason = None
    for step in steps:
        if step.get("full_rebuild_required"):
            reason = reason or step.get("reason") or "lineage_full_rebuild"
        for name in ("added", "updated"):
            for work_id in step.get(name, []):
                states[work_id] = (
                    "updated" if states.get(work_id) == "removed" else states.get(work_id, name)
                )
                removed.pop(work_id, None)
        for item in step.get("removed", []):
            work_id = item["id"]
            states[work_id] = "removed"
            removed[work_id] = item
    added = sorted(key for key, state in states.items() if state == "added")
    updated = sorted(key for key, state in states.items() if state == "updated")
    gone = [removed[key] for key in sorted(removed)]
    return {
        "schema": "global-changes.v1",
        "revision_id": revision_id,
        "parent_revision": steps[-1].get("parent_revision") if steps else base,
        "base_revision": base,
        "full_rebuild_required": reason is not None,
        "reason": reason,
        "added": added,
        "updated": updated,
        "removed": gone,
        "counts": {"added": len(added), "updated": len(updated), "removed": len(gone)},
    }


def set_revision_pointers(
    client: Any,
    query_hash: str,
    index: dict[str, Any],
    changes: dict[str, Any],
    *,
    prior_revision: str | None,
    counter_path: Path | None = None,
) -> str:
    """Persist immutable revision metadata, then pending/current with rollback on failure."""
    prefix = _private_prefix(query_hash)
    revision_id = index["revision_id"]
    for batch in index.get("batches", []):
        key = batch.get("key")
        body = client.get(key) if isinstance(key, str) else None
        if (
            body is None
            or len(body) != batch.get("bytes")
            or hashlib.sha256(body).hexdigest() != batch.get("sha256")
        ):
            raise ValueError(f"Delta batch checksum mismatch: {key}")
    for obj, payload in (("index.json", index), ("changes.json", changes)):
        body = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode()
        put_immutable(
            client, f"{prefix}/revisions/{revision_id}/{obj}", body, counter_path=counter_path
        )
        check = client.get(f"{prefix}/revisions/{revision_id}/{obj}")
        if check != body:
            raise ValueError(f"Revision metadata verification failed: {obj}")
    # Reserve the full pointer transition, including worst-case rollback, before
    # making PENDING visible. Each PUT still charges the shared counter.
    from atlas.publish.r2 import DEFAULT_CEILING, WriteBudget, _publish_lock

    counter = counter_path or ROOT / "data/interim/r2_writes.json"
    with _publish_lock(counter):
        WriteBudget(counter, DEFAULT_CEILING, None).preflight(5)
    _put_pointer(client, f"{prefix}/PENDING", revision_id, counter_path)
    if _get_text(client, f"{prefix}/PENDING") != revision_id:
        raise ValueError("PENDING pointer verification failed")
    prior_current = _get_text(client, f"{prefix}/CURRENT")
    prior_active_query = _get_text(client, "shadow/ACTIVE_QUERY")
    try:
        _put_pointer(client, f"{prefix}/CURRENT", revision_id, counter_path)
        verified = revision_index(client, query_hash, "CURRENT")
        if verified != index or verified.get("sealed_through") != index.get("sealed_through"):
            raise ValueError("CURRENT revision verification failed")
        _put_pointer(client, "shadow/ACTIVE_QUERY", query_hash, counter_path)
        if _get_text(client, "shadow/ACTIVE_QUERY") != query_hash:
            raise ValueError("ACTIVE_QUERY pointer verification failed")
    except Exception:
        _put_pointer(
            client, f"{prefix}/CURRENT", prior_current or prior_revision or "", counter_path
        )
        if prior_active_query != query_hash:
            _put_pointer(client, "shadow/ACTIVE_QUERY", prior_active_query or "", counter_path)
        raise
    return revision_id


def _put_pointer(client: Any, key: str, value: str, counter_path: Path | None) -> None:
    body = (value + "\n").encode()
    from atlas.publish.r2 import DEFAULT_CEILING, WriteBudget, _publish_lock

    counter = counter_path or ROOT / "data/interim/r2_writes.json"
    with _publish_lock(counter):
        budget = WriteBudget(counter, DEFAULT_CEILING, None)
        client.put(
            key, body, budget.reserve_attempt, metadata={"sha256": hashlib.sha256(body).hexdigest()}
        )
    if _get_text(client, key) != value:
        raise ValueError(f"Pointer verification failed: {key}")


def _restore_revision(
    dest: Path, query_hash: str, revision: str, client: Any, entries: list[dict[str, Any]]
) -> tuple[int, float]:
    released = released_record(client, query_hash) if revision in {"CURRENT", "RELEASED"} else None
    if revision == "RELEASED" and released is None:
        current_index = revision_index(client, query_hash, "CURRENT")
        index = None
        seed_prefix = current_index.get("seed_prefix", "latest")
    elif revision == "RELEASED":
        index = revision_index(client, query_hash, released["revision_id"])
        seed_prefix = index.get("seed_prefix", "latest")
    elif revision == "PARENT":
        current_index = revision_index(client, query_hash, "CURRENT")
        parent_id = current_index.get("parent_revision")
        index = revision_index(client, query_hash, parent_id) if parent_id else None
        seed_prefix = (
            index.get("seed_prefix", "latest")
            if index
            else current_index.get("seed_prefix", "latest")
        )
    else:
        index = revision_index(client, query_hash, revision)
        seed_prefix = index.get("seed_prefix", "latest")
    prefix = _private_prefix(query_hash)
    pages = dest / "data/raw/openalex_global/pages"
    received = 0
    lineage = [index] if index is not None else []
    while lineage and lineage[-1].get("parent_revision"):
        lineage.append(revision_index(client, query_hash, lineage[-1]["parent_revision"]))
    lineage.reverse()
    desired_pages: dict[str, bytes] = {}
    for revision_item in lineage:
        for batch in revision_item.get("batches", []):
            batch_key = batch.get("key")
            expected_batch_prefix = f"{prefix}/batches/"
            if (
                not isinstance(batch_key, str)
                or not batch_key.startswith(expected_batch_prefix)
                or "/../" in batch_key
                or not batch_key.endswith(".tar.gz")
            ):
                raise ValueError("Unsafe delta batch key in revision index")
            body = client.get(batch_key)
            if (
                body is None
                or len(body) != batch.get("bytes")
                or hashlib.sha256(body).hexdigest() != batch.get("sha256")
            ):
                raise ValueError(f"Delta batch checksum mismatch: {batch_key}")
            received += len(body)
            batch_id = Path(batch_key).name.removesuffix(".tar.gz")
            with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
                members = sorted(archive.getmembers(), key=lambda member: member.name)
                for page_number, member in enumerate(members, 1):
                    if (
                        not member.isfile()
                        or not member.name.endswith(".jsonl.gz")
                        or Path(member.name).name != member.name
                    ):
                        raise ValueError(f"Unsafe delta page member: {member.name}")
                    source = archive.extractfile(member)
                    if source is None:
                        raise ValueError(f"Unreadable delta page: {member.name}")
                    page_bytes = source.read()
                    try:
                        header = json.loads(gzip.decompress(page_bytes).splitlines()[0])
                    except (IndexError, json.JSONDecodeError, UnicodeDecodeError, OSError) as error:
                        raise ValueError(f"Invalid delta page header: {member.name}") from error
                    if (
                        not isinstance(header, dict)
                        or header.get("record_type") != "page_header"
                        or header.get("batch_id") != batch_id
                        or "revision_id" in header
                    ):
                        raise ValueError(f"Delta page header does not match batch: {member.name}")
                    target_name = f"zdelta_{batch_id}_{page_number:05d}.jsonl.gz"
                    if target_name in desired_pages and desired_pages[target_name] != page_bytes:
                        raise ValueError(f"Conflicting delta page in lineage: {target_name}")
                    desired_pages[target_name] = page_bytes
    # Verify every lineage change document before mutating the destination.
    changes_by_revision: dict[str, dict[str, Any]] = {}
    for revision_item in lineage:
        changes_key = f"{prefix}/revisions/{revision_item['revision_id']}/changes.json"
        change_bytes = client.get(changes_key)
        head = client.head(changes_key) if hasattr(client, "head") else None
        if (
            change_bytes is None
            or head is None
            or head.get("content-length") != str(len(change_bytes))
            or head.get("x-amz-meta-sha256") != hashlib.sha256(change_bytes).hexdigest()
        ):
            raise ValueError(f"Revision changes checksum mismatch: {revision_item['revision_id']}")
        try:
            parsed = json.loads(change_bytes)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError(f"Invalid revision changes: {revision_item['revision_id']}") from error
        if (
            not isinstance(parsed, dict)
            or parsed.get("schema") != "global-changes.v1"
            or parsed.get("revision_id") != revision_item["revision_id"]
        ):
            raise ValueError(f"Invalid revision changes: {revision_item['revision_id']}")
        changes_by_revision[revision_item["revision_id"]] = parsed
    changes = changes_by_revision[index["revision_id"]] if index is not None else None
    if revision == "CURRENT" and index is not None:
        base = released["revision_id"] if released else None
        lineage_ids = [item["revision_id"] for item in lineage]
        if base and base not in lineage_ids:
            raise ValueError("RELEASED is not an ancestor of CURRENT")
        start = lineage_ids.index(base) + 1 if base else 0
        changes = union_changes(
            [changes_by_revision[item["revision_id"]] for item in lineage[start:]],
            index["revision_id"],
            base,
        )
    # All remote lineage material is now verified; seed and delta writes may begin.
    cache_prefix = released["caches"] if revision == "RELEASED" and released else None
    seed_received, elapsed = restore_with_caches(
        dest, seed_prefix, client, entries, cache_prefix=cache_prefix
    )
    received += seed_received
    pages.mkdir(parents=True, exist_ok=True)
    for name, page_bytes in desired_pages.items():
        target = pages / name
        if target.exists() and target.read_bytes() != page_bytes:
            raise ValueError(f"Restored delta page differs from immutable batch: {name}")
    for name, page_bytes in desired_pages.items():
        target = pages / name
        if not target.exists():
            target.write_bytes(page_bytes)
    # A restore target is a complete snapshot. Remove stale delta pages from a prior target.
    for existing in pages.glob("zdelta_*.jsonl.gz"):
        if existing.name not in desired_pages:
            existing.unlink()
    if index is None:
        refresh = dest / "data/interim/global_refresh"
        for name in ("revision.json", "changes.json", "tombstones.json"):
            (refresh / name).unlink(missing_ok=True)
        return received, elapsed
    removed: dict[str, Any] = {}
    for revision_item in lineage:
        for item in changes_by_revision[revision_item["revision_id"]].get("removed", []):
            removed[item["id"]] = {"reason": item["reason"], "alias_of": item.get("alias_of")}
    refresh = dest / "data/interim/global_refresh"
    refresh.mkdir(parents=True, exist_ok=True)
    for name, payload in (
        ("revision.json", index),
        ("changes.json", changes),
        (
            "tombstones.json",
            {
                "schema": "global-tombstones.v1",
                "revision_id": index["revision_id"],
                "removed": dict(sorted(removed.items())),
            },
        ),
    ):
        (refresh / name).write_text(
            json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
    return received, elapsed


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
    cache_packer = sub.add_parser("pack-caches")
    cache_packer.add_argument("--out", type=Path, required=True)
    cache_packer.add_argument("--root", type=Path, default=ROOT)
    uploader = sub.add_parser("upload")
    uploader.add_argument("--from", dest="source", type=Path, required=True)
    uploader.add_argument("--prefix", default="")
    uploader.add_argument("--apply", action="store_true")
    cache_uploader = sub.add_parser("upload-caches")
    cache_uploader.add_argument("--from", dest="source", type=Path, required=True)
    cache_uploader.add_argument("--apply", action="store_true")
    cache_pruner = sub.add_parser("prune-caches")
    cache_pruner.add_argument("--keep", type=int, default=10)
    cache_pruner.add_argument("--apply", action="store_true")
    cache_restorer = sub.add_parser("restore-caches")
    cache_restorer.add_argument("--dest", type=Path, required=True)
    cache_restorer.add_argument("--snapshot", default="latest")
    restorer = sub.add_parser("restore")
    restorer.add_argument("--dest", type=Path, required=True)
    restorer.add_argument("--prefix", default="latest")
    restorer.add_argument("--revision", help="restore a private revision ID or CURRENT")
    restorer.add_argument("--or-seed", action="store_true")
    marker = sub.add_parser("mark-released")
    marker.add_argument("--revision", required=True)
    marker.add_argument("--caches", required=True)
    marker.add_argument("--commit", required=True)
    marker.add_argument("--run-id", required=True)
    marker.add_argument("--allow-rollback", action="store_true")
    marker.add_argument("--apply", action="store_true")
    sub.add_parser("status")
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
        if args.command == "pack-caches":
            pack(args.root, args.out, _cache_entries(entries))
            return 0
        if args.command == "verify":
            index_path = args.index or args.dest / ".global_store" / "index.json"
            count = verify(args.dest, json.loads(index_path.read_text(encoding="utf-8")), entries)
            print(f"verified {count} members")
            return 0
        if args.command == "upload":
            client = _client(ROOT / ".env") if args.apply else None
            upload(args.source, args.prefix, client, apply=args.apply)
        elif args.command == "upload-caches":
            client = _client(ROOT / ".env") if args.apply else None
            upload_caches(args.source, client, apply=args.apply)
        else:
            client = _client(ROOT / ".env")
            from atlas.ingest.global_raw import query_hash
            from atlas.query import load_query_config

            qhash = query_hash(load_query_config(ROOT / "config/queries.yml"))
            if args.command == "restore":
                if args.revision:
                    if args.or_seed and client.get(f"{_private_prefix(qhash)}/CURRENT") is None:
                        restore_with_caches(args.dest, "latest", client, entries)
                    else:
                        _restore_revision(args.dest, qhash, args.revision, client, entries)
                else:
                    restore_with_caches(args.dest, args.prefix, client, entries)
            elif args.command == "restore-caches":
                prefix = _cache_prefix(client, args.snapshot)
                if prefix is None:
                    raise ValueError("Cache latest pointer is missing")
                restore(args.dest, prefix, client, _cache_entries(entries))
            elif args.command == "prune-caches":
                prune_caches(client, qhash, keep=args.keep, apply=args.apply)
            elif args.command == "mark-released":
                print(
                    json.dumps(
                        mark_released(
                            client,
                            qhash,
                            args.revision,
                            args.caches,
                            args.commit,
                            args.run_id,
                            apply=args.apply,
                            allow_rollback=args.allow_rollback,
                        )
                    )
                )
            elif args.command == "status":
                current = _get_text(client, f"{_private_prefix(qhash)}/CURRENT")
                released = released_record(client, qhash)
                lineage = _ancestor_ids(client, qhash, current) if current else []
                base = released["revision_id"] if released else None
                if base and base not in lineage:
                    raise ValueError("RELEASED is not an ancestor of CURRENT")
                print(
                    json.dumps(
                        {
                            "current": current,
                            "released": base,
                            "caches": _cache_prefix(client),
                            "pending_lineage": len(lineage[: lineage.index(base)])
                            if base
                            else len(lineage),
                        }
                    )
                )
        return 0
    except (OSError, ValueError, KeyError, tarfile.TarError, PublishError) as exc:
        print(f"global store: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
