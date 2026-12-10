"""Fetch/cache free GX-6 author enrichment; ``--offline`` never opens a socket."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.build.region_export import _iter_works, _ordered_pages, _short_id  # noqa: E402
from atlas.ingest import orcid as oc  # noqa: E402
from atlas.ingest import wikidata_photos as wd  # noqa: E402
from atlas.ingest.contact_scrub import redact_contacts  # noqa: E402

PARTITION = ROOT / "data/processed/global"
RAW = ROOT / "data/raw/openalex_global"
CACHE = ROOT / "data/interim/global_enrichment"
OUT = CACHE / "authors.json"
SOURCES = ("orcid", "wikidata", "datacite", "funders")
USER_AGENT = "CA-Plastics-Research-Atlas/1.0 (+https://plastiverse.live; academic research)"


def parse_datacite(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Project DataCite JSON:API results to the small public dataset block."""
    rows = []
    for item in payload.get("data") or []:
        attr = item.get("attributes") or {}
        titles = attr.get("titles") or []
        title = next(
            (redact_contacts(str(t.get("title") or "")).strip() for t in titles if t.get("title")),
            "",
        )
        if not title:
            continue
        dates = attr.get("publicationYear")
        try:
            year = int(dates) if dates not in (None, "") else None
        except (TypeError, ValueError):
            year = None
        resource = attr.get("types") or {}
        rows.append(
            {
                "doi": redact_contacts(str(attr.get("doi") or item.get("id") or "")).strip(),
                "title": title,
                "year": year,
                "publisher": redact_contacts(str(attr.get("publisher") or "")).strip() or None,
                "resourceType": redact_contacts(
                    str(resource.get("resourceType") or resource.get("resourceTypeGeneral") or "")
                ).strip()
                or None,
            }
        )
    return rows


def extract_funders(records: list[dict[str, Any]]) -> list[str]:
    """Extract unique funder names from OpenAlex grants/funders in raw work pages."""
    found: set[str] = set()
    for record in records:
        for key in ("grants", "funders"):
            values = record.get(key) or []
            if isinstance(values, (str, dict)):
                values = [values]
            for value in values:
                if isinstance(value, str):
                    name = value.strip()
                elif isinstance(value, dict):
                    name = str(
                        value.get("funder_display_name")
                        or value.get("display_name")
                        or value.get("name")
                        or ""
                    ).strip()
                else:
                    name = ""
                clean = redact_contacts(name).strip()
                if clean:
                    found.add(clean)
    return sorted(found, key=str.casefold)


def load_authors(partition: Path) -> tuple[list[dict[str, str]], dict[str, set[str]]]:
    records = pq.read_table(
        partition / "author_records.parquet", columns=["author_id", "name"]
    ).to_pylist()
    eligible = {
        r["author_id"]: {"author_id": r["author_id"], "name": r.get("name") or ""} for r in records
    }
    by_author: dict[str, set[str]] = defaultdict(set)
    for row in pq.read_table(
        partition / "authorships.parquet", columns=["author_id", "author_orcid", "work_id"]
    ).to_pylist():
        aid = row.get("author_id")
        orcid = oc.normalize_orcid(row.get("author_orcid"))
        if aid in eligible and orcid:
            eligible[aid]["orcid"] = orcid
            by_author[aid].add(row["work_id"])
    return [eligible[key] for key in sorted(eligible) if eligible[key].get("orcid")], by_author


def _read(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


RETRY_DELAYS = (2, 8, 30)  # seconds before attempts 2-4 on a dropped connection, 429 or 5xx


def _get_json(url: str, sleep=time.sleep) -> dict[str, Any]:
    """GET JSON; a long run must survive one reset connection or a brief 503 from the API."""
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": USER_AGENT}
    )
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500 or attempt == len(RETRY_DELAYS):
                raise
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if attempt == len(RETRY_DELAYS):
                raise
        sleep(RETRY_DELAYS[attempt])
    raise AssertionError("retry loop exhausted")


def _profile(person: dict[str, Any]) -> dict[str, Any]:
    # The existing ORCID parser drops /person emails and redacts free-text biography emails.
    clean = oc.strip_sensitive(person)
    return {
        "biography": oc.parse_biography(clean),
        "links": [
            {"label": item["name"], "url": item["url"]} for item in oc.parse_researcher_urls(clean)
        ],
        "keywords": oc.parse_keywords(clean),
    }


def run_source(
    source: str,
    authors: list[dict[str, str]],
    work_ids: dict[str, set[str]],
    *,
    max_requests: int,
    offline: bool,
    refresh_days: int,
    raw_dir: Path,
) -> int:
    source_dir = CACHE / source
    source_rows = _read(source_dir / "rows.json")
    requests = 0
    if source == "orcid":
        client = None if offline else oc.OrcidClient(max_requests=max_requests)
        for author in authors:
            orcid = author["orcid"]
            path = oc.cache_path(source_dir, orcid, "person")
            if client is not None:
                try:
                    oc.fetch_endpoint(client, source_dir, orcid, "person", refresh_days)
                except oc.BudgetExhausted:
                    print("request cap reached; cached progress saved, rerun to continue")
                    break
            person = oc.read_cache(path)
            if person and "_status" not in person:
                source_rows[author["author_id"]] = {"profile": _profile(person)}
        requests = client.requests if client else 0
    elif source == "datacite":
        for author in authors:
            aid, orcid = author["author_id"], author["orcid"]
            cache_path = source_dir / f"{orcid}.json"
            query = f'creators.nameIdentifiers.nameIdentifier:"https://orcid.org/{orcid}"'
            url = "https://api.datacite.org/dois?" + urllib.parse.urlencode(
                {"query": query, "page[size]": 25}
            )
            fresh = (
                cache_path.exists()
                and time.time() - cache_path.stat().st_mtime < refresh_days * 86400
            )
            if not fresh and not offline:
                if requests >= max_requests:
                    print("request cap reached; cached progress saved, rerun to continue")
                    break
                time.sleep(1.0)
                payload = _get_json(url)
                _write(cache_path, payload)
                requests += 1
            else:
                payload = _read(cache_path) if cache_path.exists() else None
            if payload is not None:
                rows = parse_datacite(payload)
                if rows:
                    source_rows[aid] = {**source_rows.get(aid, {}), "datasets": rows}
                else:
                    source_rows.setdefault(aid, {}).pop("datasets", None)
    elif source == "wikidata":
        from unittest.mock import patch

        counter = {"n": 0}

        class StopAtCap(Exception):
            pass

        def guarded(original):
            def call(*args, **kwargs):
                if counter["n"] >= max_requests:
                    raise StopAtCap
                counter["n"] += 1
                return original(*args, **kwargs)

            return call

        with (
            patch.object(wd, "sparql_request", guarded(wd.sparql_request)),
            patch.object(wd, "commons_request", guarded(wd.commons_request)),
        ):
            orcid_authors = [author for author in authors if author.get("orcid")]
            for start in range(0, len(orcid_authors), wd.SPARQL_BATCH_SIZE):
                chunk = orcid_authors[start : start + wd.SPARQL_BATCH_SIZE]
                try:
                    rows = wd.build_expert_rows(chunk, source_dir, offline=offline)
                except StopAtCap:
                    print("request cap reached; cached progress saved, rerun to continue")
                    break
                except FileNotFoundError:
                    continue
                rows_by_author = {row["author_id"]: row for row in rows}
                for author in chunk:
                    aid = author["author_id"]
                    row = rows_by_author.get(aid)
                    if row and row.get("usable"):
                        # Credit the photographer first, as build_author_photos.py does; the
                        # Commons "Credit" field is often just "Own work".
                        credit = wd.photo_credit(row["artist"], row["credit"])
                        source_rows[aid] = {
                            **source_rows.get(aid, {}),
                            "photo": {
                                "url": row["thumb_url"],
                                "licence": row["license_short"],
                                "credit": credit,
                                "source": row["description_url"],
                            },
                        }
                    else:
                        source_rows.setdefault(aid, {}).pop("photo", None)
        requests = counter["n"]
    else:  # funders are local-only
        wanted = {wid for ids in work_ids.values() for wid in ids}
        by_work: dict[str, dict[str, Any]] = {}
        headers, _, _ = _ordered_pages(raw_dir)  # same order as region_export.read_raw_fields
        for _, path in headers:
            for record in _iter_works(path):
                wid = _short_id(record.get("id"))
                if wid in wanted:
                    by_work[wid] = record
        for author in authors:
            funders = extract_funders(
                [
                    by_work[wid]
                    for wid in sorted(work_ids.get(author["author_id"], set()))
                    if wid in by_work
                ]
            )
            if funders:
                source_rows[author["author_id"]] = {
                    **source_rows.get(author["author_id"], {}),
                    "funders": funders,
                }
            else:
                source_rows.setdefault(author["author_id"], {}).pop("funders", None)
    _write(source_dir / "rows.json", source_rows)
    # Recompose the incremental source rows into the shard-builder contract.
    merged: dict[str, dict[str, Any]] = {}
    for name in SOURCES:
        for aid, row in _read(CACHE / name / "rows.json").items():
            merged.setdefault(aid, {}).update(row)
    _write(OUT, {"authors": merged})
    return requests


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", type=Path, default=PARTITION)
    parser.add_argument("--raw-dir", type=Path, default=RAW)
    parser.add_argument("--source", choices=SOURCES, required=True)
    parser.add_argument("--max-requests", type=int, default=500)
    parser.add_argument("--refresh-days", type=int, default=30)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    if args.max_requests < 0 or args.refresh_days < 0:
        parser.error("--max-requests and --refresh-days must be nonnegative")
    authors, works = load_authors(args.partition)
    count = run_source(
        args.source,
        authors,
        works,
        max_requests=args.max_requests,
        offline=args.offline,
        refresh_days=args.refresh_days,
        raw_dir=args.raw_dir,
    )
    eligible_count = sum(bool(author.get("orcid")) for author in authors)
    print(f"{args.source}: {count} requests; {eligible_count:,} ORCID authors; enrichment -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
