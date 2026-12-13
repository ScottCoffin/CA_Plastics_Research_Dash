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
AGGREGATE_SCOPES = frozenset(
    {"world", "africa", "asia", "europe", "north-america", "south-america", "oceania"}
)
_AGGREGATE_PATH = re.compile(
    r"(?:membership\.json|region\.json|topics_timeseries\.json|topic_bursts\.json|"
    r"views/(?:[a-z0-9_-]+\.json|"
    r"(?:authors|institutions|evidence)_pages/[0-9]+\.json|"
    r"evidence_detail/[0-9]+\.json|"
    r"(?:authors_index|authors_search|institutions_index)/[a-z0-9_-]+\.json|"
    r"evidence_bundle/[a-zA-Z0-9_-]+/(?:facets\.json|titles\.json|"
    r"core/[0-9-]+\.json|facets/[0-9-]+\.json|titles/[0-9-]+\.json)))"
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
    # Module payloads are small but must travel with the R2 scope so registry routes
    # and module pages see the same published funding, policy, and resource data.
    modules = folder / "modules"
    if modules.is_dir():
        for path in sorted(modules.glob("*.json")):
            key = path.relative_to(folder).as_posix()
            if path.is_symlink() or not _valid_key(key):
                raise PublishError(f"Unexpected region export path: {key}")
            if path.is_file() and key not in objects:
                data = path.read_bytes()
                objects[key] = ObjectInfo(sha256(data).hexdigest(), len(data))
    missing = REQUIRED_FILES - objects.keys()
    if missing:
        raise PublishError(f"Incomplete export for {slug}: missing {', '.join(sorted(missing))}.")
    return _manifest(slug, objects)


def build_aggregate_manifest(folder: Path, slug: str) -> RegionManifest:
    """Hash and validate a Slice 4 aggregate tree, rejecting legacy or stray files."""
    if slug not in AGGREGATE_SCOPES:
        raise PublishError(f"Invalid aggregate scope: {slug!r}.")
    paths = sorted(folder.rglob("*"))
    objects: dict[str, ObjectInfo] = {}
    for path in paths:
        key = path.relative_to(folder).as_posix()
        if path.is_symlink() or (path.is_file() and _AGGREGATE_PATH.fullmatch(key) is None):
            raise PublishError(f"Unexpected aggregate export path for {slug}: {key}")
        if path.is_file():
            data = path.read_bytes()
            objects[key] = ObjectInfo(sha256(data).hexdigest(), len(data))
    required = {
        "membership.json",
        "region.json",
        "topics_timeseries.json",
        "topic_bursts.json",
        "views/network.json",
        "views/evidence_manifest.json",
        "views/evidence_core.json",
        "views/shared_works.json",
        "views/evidence_facet_counts.json",
        "views/evidence_detail/1.json",
        "views/authors_summary.json",
        "views/authors_pages/1.json",
        "views/authors_index.json",
        "views/institutions_summary.json",
        "views/institutions_pages/1.json",
        "views/institutions_index.json",
    }
    if missing := required - objects.keys():
        raise PublishError(f"Incomplete aggregate export for {slug}: missing {min(missing)}.")
    try:
        evidence = json.loads((folder / "views/evidence_manifest.json").read_bytes())
        if evidence.get("schema") != "evidence-core-manifest-v1":
            raise ValueError("invalid evidence manifest schema")
        membership = json.loads((folder / "membership.json").read_bytes())
        work_ids = membership.get("workIds")
        if (
            membership.get("schema") != "scope-membership-v1"
            or membership.get("scope") != slug
            or not isinstance(work_ids, list)
            or any(not isinstance(work_id, str) for work_id in work_ids)
            or work_ids != sorted(set(work_ids))
            or not isinstance(membership.get("membershipVersion"), str)
            or HEX_DIGEST.fullmatch(membership["membershipVersion"]) is None
            or membership.get("authorBasis") != "affiliation-rows"
        ):
            raise ValueError("invalid aggregate membership contract")
        expected = {
            "membership.json",
            "region.json",
            "topics_timeseries.json",
            "topic_bursts.json",
            "views/network.json",
            "views/evidence_manifest.json",
            "views/evidence_core.json",
            "views/evidence_facet_counts.json",
            "views/authors_summary.json",
            "views/authors_index.json",
            "views/authors_search.json",
            "views/institutions_summary.json",
            "views/institutions_index.json",
            "views/shared_works.json",
        }
        heatmap_path = folder / "views/evidence_heatmap.json"
        if heatmap_path.is_file():
            heatmap = json.loads(heatmap_path.read_bytes())
            if (
                heatmap.get("schema") != "evidence-heatmap-v1"
                or heatmap.get("generation") != evidence.get("generation")
                or heatmap.get("count") != evidence.get("count")
            ):
                raise ValueError("invalid evidence heatmap summary")
            expected.add("views/evidence_heatmap.json")

        shared_map = json.loads((folder / "views/shared_works.json").read_bytes())
        if shared_map.get("schema") != "shared-works-map-v1" or not isinstance(
            shared_map.get("shards"), dict
        ):
            raise ValueError("invalid shared works map")
        for shard, relative in shared_map["shards"].items():
            if (
                not isinstance(shard, str)
                or not re.fullmatch(r"[0-9a-f]{2}", shard)
                or not isinstance(relative, str)
                or not re.fullmatch(rf"shared/works/{shard}\.[0-9a-f]{{16}}\.json", relative)
                or not (folder.parent / relative).is_file()
            ):
                raise ValueError(f"missing shared shard for {shard}")

        def refs(value: object) -> None:
            if isinstance(value, dict):
                for key, child in value.items():
                    if key == "file" and isinstance(child, str):
                        expected.add("views/" + child.removeprefix("views/"))
                    else:
                        refs(child)
            elif isinstance(value, list):
                for child in value:
                    refs(child)

        refs(evidence)
        core = json.loads((folder / "views/evidence_core.json").read_bytes())
        bundle = core.get("bundleVersion")
        facets_path = folder / "views" / "evidence_bundle" / str(bundle) / "facets.json"
        titles_path = folder / "views" / "evidence_bundle" / str(bundle) / "titles.json"
        expected.update(
            {
                f"views/evidence_bundle/{bundle}/facets.json",
                f"views/evidence_bundle/{bundle}/titles.json",
            }
        )
        facets = json.loads(facets_path.read_bytes())
        titles = json.loads(titles_path.read_bytes())
        refs(facets)
        refs(titles)
        detail_pages = max(1, int(core.get("detailPages", 1)))
        expected.update(f"views/evidence_detail/{page}.json" for page in range(1, detail_pages + 1))

        def pages(summary_name: str, directory: str) -> None:
            summary = json.loads((folder / "views" / summary_name).read_bytes())
            page_count = max(
                1,
                (int(summary["count"]) + int(summary["pageSize"]) - 1) // int(summary["pageSize"]),
            )
            expected.update(f"views/{directory}/{page}.json" for page in range(1, page_count + 1))
            refs(summary)

        pages("authors_summary.json", "authors_pages")
        pages("institutions_summary.json", "institutions_pages")
        authors_index = json.loads((folder / "views/authors_index.json").read_bytes())
        refs(authors_index)
        for partition in authors_index.get("partitions", []):
            if isinstance(partition, dict) and isinstance(partition.get("file"), str):
                expected.add("views/" + partition["file"].removeprefix("views/"))
        refs(json.loads((folder / "views/authors_search.json").read_bytes()))
        institutions_index = json.loads((folder / "views/institutions_index.json").read_bytes())
        refs(institutions_index)
        expected.update(
            f"views/institutions_index/{key}.json"
            for key in institutions_index.get("partitions", [])
            if isinstance(key, str)
        )
        if missing := expected - objects.keys():
            raise ValueError(f"missing partition {min(missing)}")
        if stray := objects.keys() - expected:
            raise ValueError(f"stray file {min(stray)}")
        if not core.get("manifest"):
            raise ValueError("core pointer does not name its manifest")
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise PublishError(f"Invalid aggregate layout for {slug}: {error}.") from error
    return _manifest(slug, objects)


def build_aggregate_shared_manifest(folder: Path) -> RegionManifest:
    """Hash shared stable-ID work detail shards for the regions/_shared prefix."""
    objects: dict[str, ObjectInfo] = {}
    for path in sorted(folder.rglob("*")):
        key = path.relative_to(folder).as_posix()
        if path.is_symlink() or (
            path.is_file() and not re.fullmatch(r"works/[0-9a-f]{2}(?:\.[0-9a-f]{16})?\.json", key)
        ):
            raise PublishError(f"Unexpected aggregate shared path: {key}")
        if path.is_file():
            data = path.read_bytes()
            objects[key] = ObjectInfo(sha256(data).hexdigest(), len(data))
    if not objects:
        raise PublishError("Aggregate shared detail tree is empty.")
    return _manifest("_shared", objects)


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
        empty_baseline = data == {
            "schema": SCHEMA,
            "region": slug,
            "objects": {},
            "baseline": "empty",
        }
        if not objects and not empty_baseline:
            raise ValueError
    except (ValueError, TypeError, AttributeError, KeyError):
        raise PublishError(f"Invalid R2 manifest for {slug}.") from None
    return _manifest(slug, objects)
