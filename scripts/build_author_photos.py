"""Build site/data/global/author_photos.json: open Commons photos for known authors.

Usage:
    py -3.14 scripts/build_author_photos.py [--offline] [--check] [--refresh]

Matches OpenAlex author IDs (Wikidata P10283, one bulk query) and then ORCIDs (P496,
VALUES batches of 200) to Wikidata people (P31 Q5) that have exactly one image (P18).
Keeps only Wikimedia Commons files under CC0, public domain, CC BY or CC BY-SA.
Responses are cached for 30 days in ignored ``data/interim/author_photos/``.
``--offline`` replays the cache only; ``--check`` validates the committed file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.ingest import wikidata_photos as wp  # noqa: E402

SITE_DATA = ROOT / "site" / "data"
OUTPUT_PATH = SITE_DATA / "global" / "author_photos.json"
CACHE_DIR = ROOT / "data" / "interim" / "author_photos"
CACHE_TTL_S = 30 * 86400
AUTHOR_RECORDS = ROOT / "data" / "processed" / "global" / "author_records.parquet"
SCHEMA = "author-photos-v1"
_OA_RE = re.compile(r"^A\d+$")
_COMMONS_HOST = "https://upload.wikimedia.org/"

BULK_QUERY = (
    "SELECT ?oa ?item ?itemLabel ?image WHERE { "
    "?item wdt:P10283 ?oa ; wdt:P31 wd:Q5 ; wdt:P18 ?image . "
    # One label per person (language fallback list); all-language labels would multiply rows.
    'SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul,es,fr,de,pt,it,nl". } }'
)


def orcid_query(orcids: list[str]) -> str:
    values = " ".join(f'"{o}"' for o in orcids)
    return (
        "SELECT ?orcid ?item ?itemLabel ?image WHERE { "
        f"VALUES ?orcid {{{values}}} ?item wdt:P496 ?orcid ; wdt:P31 wd:Q5 . "
        "OPTIONAL { ?item wdt:P18 ?image } "
        'SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul,es,fr,de,pt,it,nl". } }'
    )


def known_authors(
    site_data: Path = SITE_DATA,
) -> tuple[set[str], dict[str, str], dict[str, set[str]]]:
    """Return author IDs, ORCIDs, and known display names."""
    ids: set[str] = set()
    orcids: dict[str, str] = {}
    names: dict[str, set[str]] = {}
    for path in site_data.glob("*/authors/A*.json"):
        author_id = path.stem
        if not _OA_RE.match(author_id):
            continue
        ids.add(author_id)
        try:
            author = json.loads(path.read_bytes()).get("author", {})
            orcid = author.get("orcid")
            name = author.get("name")
        except (OSError, ValueError):
            continue
        if isinstance(name, str) and name.strip():
            names.setdefault(author_id, set()).add(name.strip())
        bare = wp.normalize_orcid(orcid)
        if bare:
            orcids[author_id] = bare
    parquet = AUTHOR_RECORDS
    if parquet.exists():
        import pyarrow.parquet as pq

        available = set(pq.read_schema(parquet).names)
        columns = ["author_id", *(["name"] if "name" in available else [])]
        table = pq.read_table(parquet, columns=columns)
        author_names = (
            table.column("name").to_pylist() if "name" in available else [None] * table.num_rows
        )
        for author_id, name in zip(table.column("author_id").to_pylist(), author_names):
            if author_id:
                ids.add(author_id)
                if isinstance(name, str) and name.strip():
                    names.setdefault(author_id, set()).add(name.strip())
    return ids, orcids, names


def cached(kind: str, key: str, send: Any, *, offline: bool, refresh: bool) -> dict[str, Any]:
    path = CACHE_DIR / f"{kind}_{hashlib.sha256(key.encode()).hexdigest()[:16]}.json"
    if path.exists():
        fresh = time.time() - path.stat().st_mtime < CACHE_TTL_S
        if offline or (fresh and not refresh):
            return json.loads(path.read_text(encoding="utf-8"))
    if offline:
        raise FileNotFoundError(f"offline: no cached {kind} response")
    payload = send()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


def parse_matches(payload: dict[str, Any], key: str) -> dict[str, dict[str, dict[str, set[str]]]]:
    """Group bindings by lookup key and item, retaining images and name variants."""
    out: dict[str, dict[str, dict[str, set[str]]]] = {}
    for b in payload.get("results", {}).get("bindings", []):
        value = b.get(key, {}).get("value")
        if key == "orcid":
            value = wp.normalize_orcid(value)
        item = b.get("item", {}).get("value", "").rsplit("/", 1)[-1]
        if not value or not item:
            continue
        entry = out.setdefault(value, {}).setdefault(item, {"images": set(), "names": set()})
        name = wp.image_file_from_url(b.get("image", {}).get("value"))
        if name:
            entry["images"].add(name)
        for field in ("itemLabel",):
            label = b.get(field, {}).get("value")
            if label:
                entry["names"].add(label)
    return out


def pick_image(items: dict[str, dict[str, set[str]]]) -> str | None:
    """One person item with exactly one image, else None (ambiguous or no image)."""
    if len(items) != 1:
        return None
    images = next(iter(items.values()))["images"]
    return next(iter(images)) if len(images) == 1 else None


def thumb_standard(url: str | None) -> str | None:
    """Rewrite a Commons thumbnail URL to a 250 px upload.wikimedia.org one (no query)."""
    m = re.match(
        r"^https://(?:thumb|upload)\.wikimedia\.org/(wikipedia/commons/thumb/.+?)/\d+px-([^/?]+)(?:\?.*)?$",
        url or "",
    )
    if m:
        return f"{_COMMONS_HOST}{m.group(1)}/250px-{m.group(2)}"
    # Originals narrower than 240 px come back unscaled; the original is already small.
    plain = re.match(
        r"^(https://upload\.wikimedia\.org/wikipedia/commons/[0-9a-f]/[0-9a-f]{2}/[^/?]+)\?.*unscaled",
        url or "",
    )
    return plain.group(1) if plain else None


def make_entry(meta: dict[str, Any]) -> tuple[dict[str, str] | None, str]:
    """Build a file entry from Commons metadata, or (None, skip reason)."""
    cls = wp.classify_license(meta.get("license_short"), meta.get("license_url"))
    if cls not in wp.USABLE_LICENSES:
        return None, "licence_not_open"
    thumb, source = thumb_standard(meta.get("thumb_url")), meta.get("description_url")
    credit = wp.photo_credit(meta.get("artist"), meta.get("credit"))
    if not wp.is_usable(cls, True, thumb, source, credit):
        return None, "no_thumbnail"
    return {
        "thumb_url": thumb,
        "source_url": source,
        "credit": credit or "Wikimedia Commons contributor",
        "license": meta.get("license_short") or cls,
        "license_url": meta.get("license_url") or "",
    }, "kept"


def build(*, offline: bool, refresh: bool) -> tuple[dict[str, Any], dict[str, int]]:
    ids, orcids, display_names = known_authors()
    stats = {
        "ids_known": len(ids),
        "orcids_queried": 0,
        "matched_by_openalex_id": 0,
        "matched_by_orcid": 0,
    }
    chosen: dict[str, str] = {}
    skips: dict[str, int] = {}

    def skip(reason: str) -> None:
        skips[reason] = skips.get(reason, 0) + 1

    bulk_payload = cached(
        "bulk", BULK_QUERY, lambda: wp.sparql_request(BULK_QUERY), offline=offline, refresh=refresh
    )
    for raw, items in parse_matches(bulk_payload, "oa").items():
        author_id = raw.rsplit("/", 1)[-1]
        if author_id not in ids:
            continue
        name = pick_image(items)
        match = next(iter(items.values())) if len(items) == 1 else None
        if name and match and _names_agree(display_names.get(author_id), match["names"]):
            chosen[author_id] = name
            stats["matched_by_openalex_id"] += 1
        elif name:
            skip("name_mismatch" if display_names.get(author_id) else "name_unknown")
        else:
            skip("ambiguous_or_multiple_images")
    by_orcid: dict[str, list[str]] = {}
    for author_id, orcid in orcids.items():
        if author_id not in chosen:
            by_orcid.setdefault(orcid, []).append(author_id)
    todo = sorted(by_orcid)
    stats["orcids_queried"] = len(todo)
    for batch in wp.batched(todo, wp.SPARQL_BATCH_SIZE):
        query = orcid_query(batch)
        payload = cached(
            "orcid", query, lambda q=query: wp.sparql_request(q), offline=offline, refresh=refresh
        )
        for orcid, items in parse_matches(payload, "orcid").items():
            name = pick_image(items)
            if not name:
                if len(items) > 1 or any(len(v) > 1 for v in items.values()):
                    skip("ambiguous_or_multiple_images")
                continue
            match = next(iter(items.values()))
            for author_id in by_orcid.get(orcid, []):
                if not _names_agree(display_names.get(author_id), match["names"]):
                    skip("name_mismatch" if display_names.get(author_id) else "name_unknown")
                    continue
                chosen[author_id] = name
                stats["matched_by_orcid"] += 1
    commons: dict[str, dict[str, Any]] = {}
    for batch in wp.batched(sorted(set(chosen.values())), wp.COMMONS_BATCH_SIZE):
        key = "|".join(batch)
        payload = cached(
            "commons", key, lambda b=batch: wp.commons_request(b), offline=offline, refresh=refresh
        )
        commons.update(wp.parse_commons_response(payload))
    authors: dict[str, dict[str, str]] = {}
    kept_by_license: dict[str, int] = {}
    for author_id, name in sorted(chosen.items()):
        meta = commons.get(wp._title_key(name))
        if not meta:
            skip("file_missing_on_commons")
            continue
        entry, reason = make_entry(meta)
        if entry is None:
            skip(reason)
            continue
        authors[author_id] = entry
        kept_by_license[entry["license"]] = kept_by_license.get(entry["license"], 0) + 1
    stats["authors_with_one_image"] = len(chosen)
    stats["kept"] = len(authors)
    stats.update({f"kept_{k}": v for k, v in sorted(kept_by_license.items())})
    stats.update({f"skipped_{k}": v for k, v in sorted(skips.items())})
    doc = {
        "schema_version": SCHEMA,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": "Wikidata (P10283, P496, P18) and Wikimedia Commons; open licences only",
        "authors": authors,
    }
    return doc, stats


def _names_agree(author_names: set[str] | None, wikidata_names: set[str]) -> bool:
    return bool(author_names) and any(wp.names_agree(name, wikidata_names) for name in author_names)


def check(path: Path = OUTPUT_PATH) -> list[str]:
    """Return problems found in the committed file (empty when valid)."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"unreadable: {exc}"]
    problems: list[str] = []
    if doc.get("schema_version") != SCHEMA:
        problems.append("wrong schema_version")
    for author_id, e in (doc.get("authors") or {}).items():
        if not _OA_RE.match(author_id):
            problems.append(f"bad id {author_id}")
        if not str(e.get("thumb_url", "")).startswith(_COMMONS_HOST):
            problems.append(f"{author_id}: thumb not on upload.wikimedia.org")
        if not str(e.get("source_url", "")).startswith("https://commons.wikimedia.org/"):
            problems.append(f"{author_id}: source not a Commons page")
        if wp.classify_license(e.get("license"), e.get("license_url")) not in wp.USABLE_LICENSES:
            problems.append(f"{author_id}: licence not open ({e.get('license')})")
        if not e.get("credit"):
            problems.append(f"{author_id}: no credit")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", help="replay cached responses only")
    parser.add_argument("--check", action="store_true", help="validate the committed file")
    parser.add_argument("--refresh", action="store_true", help="ignore the 30-day cache")
    args = parser.parse_args(argv)
    if args.check:
        problems = check()
        print("\n".join(problems[:20]) or "author_photos.json ok")
        return 1 if problems else 0
    doc, stats = build(offline=args.offline, refresh=args.refresh)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    print(json.dumps(stats, indent=2))
    print(f"wrote {len(doc['authors'])} photos to {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
