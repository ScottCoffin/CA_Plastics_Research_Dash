"""Manifests for the existing region export layout, including Evidence bundle binaries."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from atlas.publish.r2 import HEX_DIGEST, MANIFEST_KEY, ObjectInfo, PublishError

SCHEMA = "atlas-region-manifest-v1"
KEY = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
REQUIRED_FILES = frozenset(
    {
        "index.json",
        "works_detail.json",
        "institutions.json",
        "region.json",
        "network.json",
        "search_index.json",
        "topics_timeseries.json",
        "topic_bursts.json",
        "work_text/abstracts.json",
        "ambassador_institutions.json",
        "bundle/manifest.json",
        "bundle/facets.bin",
        "bundle/facets.json",
        "bundle/works_index.json",
        "bundle/parquet/works.parquet",
    }
)


@dataclass(frozen=True)
class RegionManifest:
    body: bytes
    slug: str
    objects: dict[str, ObjectInfo]

    @property
    def fingerprint(self) -> str:
        return sha256(self.body).hexdigest()


def _valid_key(key: str) -> bool:
    return (
        key != MANIFEST_KEY
        and KEY.fullmatch(key) is not None
        and not {".", ".."}.intersection(key.split("/"))
    )


def _manifest(slug: str, objects: dict[str, ObjectInfo]) -> RegionManifest:
    data = {
        "schema": SCHEMA,
        "region": slug,
        "objects": {
            key: {"sha256": info.sha256, "bytes": info.bytes} for key, info in objects.items()
        },
    }
    body = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
    return RegionManifest(body, slug, objects)


def build_manifest(folder: Path, slug: str) -> RegionManifest:
    """Hash files in place. The publisher's own manifest lives only in R2."""
    objects = {}
    for path in sorted(folder.rglob("*")):
        key = path.relative_to(folder).as_posix()
        if path.is_symlink() or (path.is_file() and not _valid_key(key)):
            raise PublishError(f"Unexpected region export path: {key}")
        if path.is_file():
            with path.open("rb") as stream:
                digest = sha256()
                size = 0
                while chunk := stream.read(1024 * 1024):
                    digest.update(chunk)
                    size += len(chunk)
            objects[key] = ObjectInfo(digest.hexdigest(), size)
    missing = REQUIRED_FILES - objects.keys()
    if missing:
        raise PublishError(f"Incomplete export for {slug}: missing {', '.join(sorted(missing))}.")
    return _manifest(slug, objects)


def parse_manifest(raw: bytes, slug: str) -> RegionManifest:
    try:
        data = json.loads(raw)
        if data["schema"] != SCHEMA or data["region"] != slug:
            raise ValueError
        objects = {}
        for key, info in data["objects"].items():
            checksum, size = info["sha256"], info["bytes"]
            if (
                not _valid_key(key)
                or not HEX_DIGEST.fullmatch(checksum)
                or type(size) is not int
                or size < 0
            ):
                raise ValueError
            objects[key] = ObjectInfo(checksum, size)
        if not objects:
            raise ValueError
    except (ValueError, TypeError, AttributeError, KeyError):
        raise PublishError(f"Invalid R2 manifest for {slug}.") from None
    return _manifest(slug, objects)
