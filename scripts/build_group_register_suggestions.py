#!/usr/bin/env python3
"""Build register_suggestions.json (cg-register-suggestions-v1): official register suggestions.

GRP-ENRICH slices 3 and 4 (ADR-GRP-ENRICH-2026-11-26). Facts here are suggestions only: an
ambassador confirms each one with evidence, and nothing is tagged automatically. Registers:
  - IRS Exempt Organizations Business Master File for US roster groups (US government data, no
    licence statement on the IRS page);
  - Charity Commission for England and Wales for GB groups (main registered charities only;
    OGL v3.0);
  - ACNC Register for AU groups (CC BY 3.0 AU).
The licence and source line for each register is written to the top-level "attributions" object.

Usage:
  py -3.14 scripts/build_group_register_suggestions.py             # download (cached) and write
  py -3.14 scripts/build_group_register_suggestions.py --offline   # use only the raw cache
  py -3.14 scripts/build_group_register_suggestions.py --check     # validate; rebuild if cached

Downloads go to data/raw/irs_eo_bmf/<date>/, data/raw/ccew/<date>/ and data/raw/acnc/<date>/
(ignored, never committed), one request a second, only to www.irs.gov, the CCEW blob host and
data.gov.au. A snapshot is complete once COMPLETE.txt is written. The top-level "retrieved_at" is
the oldest of the three snapshot dates.

Matching: roster records of one country only (US, GB or AU). The primary NAME column (IRS NAME,
CCEW charity_name, ACNC Charity_Legal_Name) is compared with the roster name after
atlas.groups.admission.merge_key (with "&" read as "and"). Alternate names are not used. A roster
group that matches several registered organisations is dropped, and so is an organisation that
matches several groups. CCEW rows that are removed or linked charities are never matched.

NTEE hints are conservative (see NTEE_MAJOR_SECTOR, NTEE_ACTIVITY and higher_ed_code). Every value
is checked against config/groups_taxonomy.yml. CCEW and ACNC entries carry no sector or activity
hints.
Exit codes: 0 ok, 1 invalid or differs from the rebuild, 2 network error or cache miss.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atlas.groups import admission  # noqa: E402
from atlas.groups.build import to_bytes  # noqa: E402
from atlas.groups.schema import load_taxonomy  # noqa: E402

GROUPS_DIR = ROOT / "site" / "data" / "global" / "groups"
ROSTER_PATH = GROUPS_DIR / "roster.json"
OUTPUT_PATH = GROUPS_DIR / "register_suggestions.json"
RAW_DIR = ROOT / "data" / "raw" / "irs_eo_bmf"
CCEW_RAW_DIR = ROOT / "data" / "raw" / "ccew"
ACNC_RAW_DIR = ROOT / "data" / "raw" / "acnc"

SCHEMA = "cg-register-suggestions-v1"
SOURCE = "IRS Exempt Organizations Business Master File (US government data)"
REGISTER = "irs_eo_bmf"
COUNTRY = "US"
CCEW_REGISTER = "ccew"
CCEW_COUNTRY = "GB"
CCEW_URL = (
    "https://ccewuksprdoneregsadata1.blob.core.windows.net/data/json/publicextract.charity.zip"
)
CCEW_FILE = "publicextract.charity.zip"
CCEW_MEMBER = "publicextract.charity.json"
ACNC_REGISTER = "acnc"
ACNC_COUNTRY = "AU"
ACNC_URL = (
    "https://data.gov.au/data/dataset/b050b242-4487-4306-abf5-07ca073e5594/resource/"
    "8fb32972-24e9-4c95-885e-7140be51be8a/download/datadotgov_main.csv"
)
ACNC_FILE = "datadotgov_main.csv"
ATTRIBUTIONS = {
    "ccew": (
        "Contains public sector information licensed under the Open Government Licence v3.0. "
        "Source: Charity Commission for England and Wales, Register of Charities."
    ),
    "acnc": (
        "Source: Australian Charities and Not-for-profits Commission (ACNC) Register, licensed "
        "under Creative Commons Attribution 3.0 Australia "
        "(https://creativecommons.org/licenses/by/3.0/au/)."
    ),
    "irs_eo_bmf": "Source: IRS Exempt Organizations Business Master File (US government data).",
}
INDEX_URL = "https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf"
FILE_URL = "https://www.irs.gov/pub/irs-soi/"
USER_AGENT = "PlastiverseLive/1.0 (https://plastiverse.live)"
PAUSE = 1.0  # seconds between requests
TIMEOUT = 120
COMPLETE_MARKER = "COMPLETE.txt"
MIN_STATE_FILES = 50
STATE_FILE_RE = re.compile(r"/pub/irs-soi/(eo_[a-z]{2}\.csv)")
EIN_RE = re.compile(r"^\d{9}$")
NTEE_RE = re.compile(r"^[A-Z][0-9A-Z]{2,3}$")
RULING_RE = re.compile(r"^(\d{4})\d{2}$")
STATE_RE = re.compile(r"^[A-Z]{2}$")
CHARITY_NUMBER_RE = re.compile(r"^\d{6,8}$")
ORGANISATION_NUMBER_RE = re.compile(r"^\d+$")
CCEW_DATE_RE = re.compile(r"^(\d{4})-\d{2}-\d{2}")
ABN_RE = re.compile(r"^\d{11}$")
NAME_RE = re.compile(r"^\S")  # a non-blank registered name
ACNC_DATE_RE = re.compile(r"^\d{1,2}/\d{1,2}/(\d{4})$")
JSON_SPACE = " \r\n\t"
MIN_YEAR = 1800

# NTEE major letter -> sector hint. Only C (environment) and T (philanthropy) are mapped broadly.
NTEE_MAJOR_SECTOR = {"C": "ngo_civil_society", "T": "foundation"}
# Higher education (B40-B49 and B50) -> academia_research. Other B codes get no sector hint.
HIGHER_ED_RE = re.compile(r"^B(4\d|50)")
# Three-character NTEE code -> activity hints. Codes not listed get no activity hint (C30, C32,
# C34 and C36 are natural resources, water and land: no hint).
NTEE_ACTIVITY = {
    "C01": ("advocacy_campaigning",),  # alliances and advocacy
    "C05": ("research_monitoring",),  # research
    "C27": ("waste_management_recycling",),  # recycling
    "C60": ("education_awareness",),  # environmental education
}

_TAXONOMY = load_taxonomy()
SECTORS = frozenset(_TAXONOMY["sector"])
ACTIVITIES = frozenset(_TAXONOMY["primary_activities"])


class RegisterError(Exception):
    """Network failure, unexpected response or an incomplete cache."""


class CacheMiss(RegisterError):
    """Offline run needs a snapshot that is not in the cache."""


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read()
    except Exception as exc:  # network, HTTP or timeout: one error type for the caller
        raise RegisterError(f"request to {url} failed: {exc}") from exc


def _store(snapshot: Path, name: str, data: bytes) -> None:
    """Write one downloaded file into snapshot, then mark the snapshot complete."""
    snapshot.mkdir(parents=True, exist_ok=True)
    tmp = snapshot / (name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, snapshot / name)
    (snapshot / COMPLETE_MARKER).write_text(name + "\n", encoding="utf-8")


def discover_state_files(index_page: bytes) -> list[str]:
    """The eo_<state>.csv file names linked from the IRS EO BMF page (regions eo1-4 excluded)."""
    names = sorted(set(STATE_FILE_RE.findall(index_page.decode("utf-8", errors="replace"))))
    if len(names) < MIN_STATE_FILES:
        raise RegisterError(f"found {len(names)} state files on the IRS page; expected 50 or more")
    return names


def download_snapshot(
    snapshot: Path,
    names: Sequence[str],
    fetch: Callable[[str], bytes] = _get,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Fetch missing files into snapshot, one request per PAUSE seconds, then mark it complete."""
    snapshot.mkdir(parents=True, exist_ok=True)
    for name in names:
        dest = snapshot / name
        if dest.exists():
            continue
        sleep(PAUSE)
        data = fetch(FILE_URL + name)
        if not data.startswith(b"EIN,"):
            raise RegisterError(f"{name} does not look like an EO BMF file; not stored")
        tmp = snapshot / (name + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, dest)
    (snapshot / COMPLETE_MARKER).write_text("\n".join(names) + "\n", encoding="utf-8")


def fetch_snapshot(snapshot: Path, fetch: Callable[[str], bytes] = _get) -> Path:
    """Return the complete IRS snapshot directory, downloading it first if needed."""
    if (snapshot / COMPLETE_MARKER).exists():
        return snapshot
    names = discover_state_files(fetch(INDEX_URL))
    download_snapshot(snapshot, names, fetch=fetch)
    return snapshot


def fetch_ccew(
    snapshot: Path,
    fetch: Callable[[str], bytes] = _get,
    sleep: Callable[[float], None] = time.sleep,
) -> Path:
    """Return the complete CCEW snapshot (one zip of the public extract), downloading if needed."""
    if (snapshot / COMPLETE_MARKER).exists():
        return snapshot
    sleep(PAUSE)
    data = fetch(CCEW_URL)
    if not data.startswith(b"PK"):
        raise RegisterError("CCEW download is not a zip file; not stored")
    try:
        members = zipfile.ZipFile(io.BytesIO(data)).namelist()
    except zipfile.BadZipFile as exc:
        raise RegisterError(f"CCEW download is not a readable zip: {exc}") from exc
    if CCEW_MEMBER not in members:
        raise RegisterError(f"CCEW zip has no {CCEW_MEMBER}; not stored")
    _store(snapshot, CCEW_FILE, data)
    return snapshot


def fetch_acnc(
    snapshot: Path,
    fetch: Callable[[str], bytes] = _get,
    sleep: Callable[[float], None] = time.sleep,
) -> Path:
    """Return the complete ACNC snapshot (one CSV of the register), downloading it if needed."""
    if (snapshot / COMPLETE_MARKER).exists():
        return snapshot
    sleep(PAUSE)
    data = fetch(ACNC_URL)
    if not data.lstrip(b"\xef\xbb\xbf").startswith(b"ABN,"):
        raise RegisterError("ACNC download does not look like the register CSV; not stored")
    _store(snapshot, ACNC_FILE, data)
    return snapshot


def _is_date(text: str) -> bool:
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def latest_snapshot(raw_dir: Path = RAW_DIR) -> Path | None:
    """The newest complete snapshot directory (named by date), or None."""
    if not raw_dir.is_dir():
        return None
    complete = [
        p
        for p in raw_dir.iterdir()
        if p.is_dir() and _is_date(p.name) and (p / COMPLETE_MARKER).exists()
    ]
    return max(complete, key=lambda p: p.name, default=None)


def latest_snapshots() -> dict[str, Path | None]:
    """The newest complete snapshot of each register (None when a register has no cache)."""
    return {
        "irs": latest_snapshot(RAW_DIR),
        "ccew": latest_snapshot(CCEW_RAW_DIR),
        "acnc": latest_snapshot(ACNC_RAW_DIR),
    }


def complete_snapshots(found: Mapping[str, Path | None]) -> dict[str, Path]:
    """All three snapshots, or CacheMiss naming the registers that have none."""
    missing = sorted(name for name, path in found.items() if path is None)
    if missing:
        raise CacheMiss(f"no complete snapshot for {', '.join(missing)}; run without --offline")
    return {name: path for name, path in found.items() if path is not None}


def iter_rows(snapshot: Path) -> Iterator[dict[str, str]]:
    for path in sorted(snapshot.glob("eo_*.csv")):
        with path.open(encoding="utf-8", errors="replace", newline="") as fh:
            yield from csv.DictReader(fh)


def iter_json_array(fh: TextIO, chunk: int = 1 << 20) -> Iterator[Any]:
    """Yield the items of a large top-level JSON array, reading the text in chunks."""
    decoder = json.JSONDecoder()
    buf = ""
    pos = 0
    eof = False

    def more() -> None:
        nonlocal buf, pos, eof
        data = fh.read(chunk)
        buf = buf[pos:] + data
        pos = 0
        eof = not data

    def skip(chars: str) -> None:
        nonlocal pos
        while True:
            while pos < len(buf) and buf[pos] in chars:
                pos += 1
            if pos < len(buf) or eof:
                return
            more()

    more()
    skip(JSON_SPACE)
    if pos >= len(buf) or buf[pos] != "[":
        raise RegisterError("CCEW JSON is not an array")
    pos += 1
    while True:
        skip(JSON_SPACE + ",")
        if pos >= len(buf):
            raise RegisterError("CCEW JSON ends early")
        if buf[pos] == "]":
            return
        while True:
            try:
                item, end = decoder.raw_decode(buf, pos)
                break
            except json.JSONDecodeError as exc:
                if eof:
                    raise RegisterError(f"CCEW JSON is not valid: {exc}") from exc
                more()  # the item may continue in the next chunk
        yield item
        pos = end


def iter_ccew_rows(snapshot: Path) -> Iterator[dict[str, Any]]:
    """Every record of the CCEW public extract (removed and linked charities included)."""
    with zipfile.ZipFile(snapshot / CCEW_FILE) as archive:
        with archive.open(CCEW_MEMBER) as raw:
            with io.TextIOWrapper(raw, encoding="utf-8-sig") as text:
                yield from iter_json_array(text)


def iter_acnc_rows(snapshot: Path) -> Iterator[dict[str, str]]:
    with (snapshot / ACNC_FILE).open(encoding="utf-8-sig", newline="") as fh:
        yield from csv.DictReader(fh)


def name_key(name: str | None) -> str:
    """merge_key of the name, with "&" read as "and" ("Paper & Plastics" = "Paper and Plastics")."""
    return admission.merge_key(html.unescape(name or "").replace("&", " and "))


def ntee_hints(code: str | None) -> tuple[str | None, tuple[str, ...]]:
    """(sector_hint, activity_hints) for an NTEE code. Unknown codes give (None, ())."""
    if not code:
        return None, ()
    sector = NTEE_MAJOR_SECTOR.get(code[:1])
    if code[:1] == "B" and HIGHER_ED_RE.match(code):
        sector = "academia_research"
    return sector, NTEE_ACTIVITY.get(code[:3], ())


def _text(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


def _plausible_year(year: int, today_year: int) -> int | None:
    return year if MIN_YEAR <= year <= today_year else None


def _ruling_year(value: str | None, today_year: int) -> int | None:
    """RULING is YYYYMM; return the year when it is plausible."""
    m = RULING_RE.match((value or "").strip())
    if not m:
        return None
    return _plausible_year(int(m.group(1)), today_year)


def register_entry(ein: str, row: Mapping[str, str], today_year: int) -> dict[str, Any]:
    code = (row.get("NTEE_CD") or "").strip().upper() or None
    sector, activities = ntee_hints(code)
    return {
        "register": REGISTER,
        "ein": ein,
        "registered_name": (row.get("NAME") or "").strip(),
        "city": _text(row.get("CITY")),
        "state": _text(row.get("STATE")),
        "ruling_year": _ruling_year(row.get("RULING"), today_year),
        "ntee_code": code,
        "ntee_major": code[:1] if code else None,
        "sector_hint": sector,
        "activity_hints": list(activities),
    }


def _irs_id(row: Mapping[str, str]) -> str | None:
    ein = (row.get("EIN") or "").strip()
    return ein if EIN_RE.match(ein) else None


def _ccew_id(row: Mapping[str, Any]) -> str | None:
    """Charity number of a main registered charity with an organisation number, else None."""
    if row.get("charity_registration_status") != "Registered":
        return None
    if str(row.get("linked_charity_number")) != "0":  # linked charities are excluded
        return None
    number = str(row.get("registered_charity_number") or "").strip()
    org = str(row.get("organisation_number") or "")
    if CHARITY_NUMBER_RE.match(number) and ORGANISATION_NUMBER_RE.match(org):
        return number
    return None


def ccew_entry(number: str, row: Mapping[str, Any], today_year: int) -> dict[str, Any]:
    """CCEW has no town field in the public extract, so town is always omitted."""
    year_match = CCEW_DATE_RE.match(str(row.get("date_of_registration") or ""))
    entry: dict[str, Any] = {
        "register": CCEW_REGISTER,
        "registered_name": (row.get("charity_name") or "").strip(),
        "charity_number": number,
        "organisation_number": str(row["organisation_number"]),
    }
    year = _plausible_year(int(year_match.group(1)), today_year) if year_match else None
    if year is not None:
        entry["registered_year"] = year
    return entry


def _acnc_id(row: Mapping[str, str]) -> str | None:
    abn = (row.get("ABN") or "").strip()
    return abn if ABN_RE.match(abn) else None


def acnc_entry(abn: str, row: Mapping[str, str], today_year: int) -> dict[str, Any]:
    year_match = ACNC_DATE_RE.match((row.get("Registration_Date") or "").strip())
    entry: dict[str, Any] = {
        "register": ACNC_REGISTER,
        "registered_name": (row.get("Charity_Legal_Name") or "").strip(),
        "abn": abn,
    }
    year = _plausible_year(int(year_match.group(1)), today_year) if year_match else None
    if year is not None:
        entry["registered_year"] = year
    for field, column in (("town", "Town_City"), ("state", "State")):
        value = _text(row.get(column))
        if value is not None:
            entry[field] = value
    return entry


def _resolve(
    records: Sequence[Mapping[str, Any]],
    rows: Iterable[Mapping[str, Any]],
    country: str,
    name_of: Callable[[Mapping[str, Any]], str | None],
    id_of: Callable[[Mapping[str, Any]], str | None],
    stats: Counter,
) -> dict[str, tuple[str, Mapping[str, Any]]]:
    """Map each roster group of country to its one register row (id, row); ambiguous ones drop."""
    keys: dict[str, str] = {}
    for rec in records:
        if rec.get("country") != country:
            continue
        key = name_key(rec.get("name"))
        if key:
            keys[rec["group_id"]] = key
    wanted = set(keys.values())
    ids_by_key: dict[str, dict[str, Mapping[str, Any]]] = defaultdict(dict)
    for row in rows:
        ident = id_of(row)
        if not ident:
            continue
        key = name_key(name_of(row))
        if key in wanted:
            ids_by_key[key].setdefault(ident, row)

    hit: dict[str, tuple[str, Mapping[str, Any]]] = {}
    for gid, key in sorted(keys.items()):
        found = ids_by_key.get(key, {})
        if len(found) == 1:
            hit[gid] = next(iter(found.items()))
        elif len(found) > 1:
            stats["ambiguous_group"] += 1

    owners: dict[str, list[str]] = defaultdict(list)
    for gid, (ident, _) in hit.items():
        owners[ident].append(gid)
    for gids in owners.values():
        if len(gids) > 1:
            stats["ambiguous_id"] += len(gids)
            for gid in gids:
                del hit[gid]
    return hit


def match_groups(
    records: Sequence[Mapping[str, Any]], rows: Iterable[Mapping[str, str]], today_year: int
) -> tuple[dict[str, dict[str, Any]], Counter]:
    """Return ({group_id: entry}, counts) for US roster records with one unambiguous EIN."""
    stats: Counter = Counter()
    hit = _resolve(records, rows, COUNTRY, lambda r: r.get("NAME"), _irs_id, stats)
    groups: dict[str, dict[str, Any]] = {}
    for gid in sorted(hit):
        ein, row = hit[gid]
        entry = register_entry(ein, row, today_year)
        groups[gid] = entry
        stats["matched"] += 1
        stats[f"ntee_major_{entry['ntee_major'] or '-'}"] += 1
    return groups, stats


def match_ccew(
    records: Sequence[Mapping[str, Any]], rows: Iterable[Mapping[str, Any]], today_year: int
) -> tuple[dict[str, dict[str, Any]], Counter]:
    stats: Counter = Counter()
    hit = _resolve(records, rows, CCEW_COUNTRY, lambda r: r.get("charity_name"), _ccew_id, stats)
    groups = {
        gid: ccew_entry(number, row, today_year) for gid, (number, row) in sorted(hit.items())
    }
    stats["matched"] = len(groups)
    return groups, stats


def match_acnc(
    records: Sequence[Mapping[str, Any]], rows: Iterable[Mapping[str, Any]], today_year: int
) -> tuple[dict[str, dict[str, Any]], Counter]:
    stats: Counter = Counter()
    hit = _resolve(
        records, rows, ACNC_COUNTRY, lambda r: r.get("Charity_Legal_Name"), _acnc_id, stats
    )
    groups = {gid: acnc_entry(abn, row, today_year) for gid, (abn, row) in sorted(hit.items())}
    stats["matched"] = len(groups)
    return groups, stats


def _check_text(where: str, item: Mapping[str, Any], fields: Iterable[str]) -> list[str]:
    return [
        f"{where}: {field} must be a non-empty string"
        for field in fields
        if field in item and (not isinstance(item[field], str) or not item[field].strip())
    ]


def _check_entry(
    where: str,
    item: Mapping[str, Any],
    required: Mapping[str, re.Pattern[str]],
    optional: Sequence[str],
    today_year: int,
) -> list[str]:
    """Shared checks for the CCEW and ACNC entries: exact field set, id patterns, name and year."""
    errors = []
    unknown = sorted(set(item) - set(required) - set(optional))
    if unknown:
        errors.append(f"{where}: unknown fields {unknown}")
    for field, pattern in required.items():
        value = item.get(field)
        if not isinstance(value, str) or not pattern.match(value):
            errors.append(f"{where}: {field} must match {pattern.pattern}")
    errors += _check_text(where, item, ["town", "state"])
    year = item.get("registered_year")
    if "registered_year" in item and not (isinstance(year, int) and MIN_YEAR <= year <= today_year):
        errors.append(f"{where}: registered_year out of range")
    return errors


def validate(doc: Mapping[str, Any], group_ids: set[str], today_year: int) -> list[str]:
    """Structure checks shared by the build and --check. Returns error strings (empty if valid)."""
    errors: list[str] = []
    if doc.get("schema") != SCHEMA:
        errors.append(f"schema must be {SCHEMA}")
    if doc.get("source") != SOURCE:
        errors.append(f"source must be {SOURCE}")
    if doc.get("attributions") != ATTRIBUTIONS:
        errors.append("attributions must hold the licence line of each register")
    try:
        dt.date.fromisoformat(str(doc.get("retrieved_at")))
    except ValueError:
        errors.append("retrieved_at must be YYYY-MM-DD")
    groups = doc.get("groups")
    if not isinstance(groups, dict):
        return errors + ["groups must be an object"]
    for gid, item in sorted(groups.items()):
        where = f"groups[{gid}]"
        if gid not in group_ids:
            errors.append(f"{where}: not a roster group_id")
        if not isinstance(item, dict):
            errors.append(f"{where}: must be an object")
            continue
        if item.get("register") == CCEW_REGISTER:
            errors += _check_entry(
                where,
                item,
                {
                    "register": re.compile(f"^{CCEW_REGISTER}$"),
                    "registered_name": NAME_RE,
                    "charity_number": CHARITY_NUMBER_RE,
                    "organisation_number": ORGANISATION_NUMBER_RE,
                },
                ["registered_year"],
                today_year,
            )
        elif item.get("register") == ACNC_REGISTER:
            errors += _check_entry(
                where,
                item,
                {
                    "register": re.compile(f"^{ACNC_REGISTER}$"),
                    "registered_name": NAME_RE,
                    "abn": ABN_RE,
                },
                ["registered_year", "town", "state"],
                today_year,
            )
        elif item.get("register") == REGISTER:
            errors += _validate_irs(where, item, today_year)
        else:
            errors.append(
                f"{where}: register must be {REGISTER}, {CCEW_REGISTER} or {ACNC_REGISTER}"
            )
    return errors


def _validate_irs(where: str, item: Mapping[str, Any], today_year: int) -> list[str]:
    errors: list[str] = []
    if not isinstance(item.get("ein"), str) or not EIN_RE.match(item["ein"]):
        errors.append(f"{where}: ein must be nine digits")
    if not isinstance(item.get("registered_name"), str) or not item["registered_name"]:
        errors.append(f"{where}: registered_name must be a non-empty string")
    for field in ("city", "state"):
        if item.get(field) is not None and not isinstance(item.get(field), str):
            errors.append(f"{where}: {field} must be a string or null")
    state = item.get("state")
    if isinstance(state, str) and not STATE_RE.match(state):
        errors.append(f"{where}: state must be two capital letters")
    year = item.get("ruling_year")
    if year is not None and not (isinstance(year, int) and MIN_YEAR <= year <= today_year):
        errors.append(f"{where}: ruling_year out of range")
    code = item.get("ntee_code")
    if code is not None and not (isinstance(code, str) and NTEE_RE.match(code)):
        errors.append(f"{where}: ntee_code must be an NTEE code or null")
    major = item.get("ntee_major")
    if major != (code[:1] if isinstance(code, str) else None):
        errors.append(f"{where}: ntee_major must be the first letter of ntee_code")
    sector = item.get("sector_hint")
    if sector is not None and sector not in SECTORS:
        errors.append(f"{where}: sector_hint is not in the sector vocabulary")
    hints = item.get("activity_hints")
    if not isinstance(hints, list) or not all(h in ACTIVITIES for h in hints):
        errors.append(f"{where}: activity_hints must list primary_activities values")
    elif len(set(hints)) != len(hints):
        errors.append(f"{where}: activity_hints must not repeat")
    return errors


def render(
    records: Sequence[Mapping[str, Any]],
    rows: Iterable[Mapping[str, str]],
    committed: Mapping[str, Any] | None,
    retrieved: str,
    *,
    ccew_rows: Iterable[Mapping[str, Any]] = (),
    acnc_rows: Iterable[Mapping[str, Any]] = (),
) -> tuple[dict[str, Any], Counter]:
    """Build the document. retrieved_at keeps the committed date when the groups are unchanged."""
    today_year = dt.date.fromisoformat(retrieved).year
    groups, stats = match_groups(records, rows, today_year)
    for prefix, matcher, source in (
        ("ccew", match_ccew, ccew_rows),
        ("acnc", match_acnc, acnc_rows),
    ):
        found, sub = matcher(records, source, today_year)
        groups.update(found)
        stats.update({f"{prefix}_{key}": n for key, n in sub.items()})
    kept = retrieved
    if committed and committed.get("groups") == groups and committed.get("retrieved_at"):
        kept = committed["retrieved_at"]
    doc = {
        "schema": SCHEMA,
        "source": SOURCE,
        "retrieved_at": kept,
        "attributions": dict(ATTRIBUTIONS),
        "groups": groups,
    }
    return doc, stats


def build_doc(
    records: Sequence[Mapping[str, Any]],
    snapshots: Mapping[str, Path],
    committed: Mapping[str, Any] | None,
) -> tuple[dict[str, Any], Counter]:
    """Render from the complete snapshot of each register (irs, ccew, acnc)."""
    retrieved = min(path.name for path in snapshots.values())
    return render(
        records,
        iter_rows(snapshots["irs"]),
        committed,
        retrieved,
        ccew_rows=iter_ccew_rows(snapshots["ccew"]),
        acnc_rows=iter_acnc_rows(snapshots["acnc"]),
    )


def load_roster(path: Path = ROSTER_PATH) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def _read_committed(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _summary(stats: Counter, groups: Mapping[str, Any]) -> str:
    majors = sorted(k.removeprefix("ntee_major_") for k in stats if k.startswith("ntee_major_"))
    dist = " ".join(f"{m}={stats['ntee_major_' + m]}" for m in majors)
    text = (
        f"groups={len(groups)} matched={stats['matched']} "
        f"ambiguous_group={stats['ambiguous_group']} ambiguous_id={stats['ambiguous_id']} "
        f"ntee_major: {dist}"
    )
    for prefix in ("ccew", "acnc"):
        text += (
            f"\n{prefix}: matched={stats[prefix + '_matched']} "
            f"ambiguous_group={stats[prefix + '_ambiguous_group']} "
            f"ambiguous_id={stats[prefix + '_ambiguous_id']}"
        )
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="validate the committed file")
    parser.add_argument("--offline", action="store_true", help="use only the raw cache")
    args = parser.parse_args(argv)

    today = dt.date.today()
    roster = load_roster(ROSTER_PATH)
    group_ids = {r["group_id"] for r in roster}
    committed = _read_committed(OUTPUT_PATH)

    if args.check:
        if committed is None:
            print(f"{OUTPUT_PATH.name} is missing; run scripts/build_group_register_suggestions.py")
            return 1
        errors = validate(committed, group_ids, today.year)
        if errors:
            print("\n".join(errors[:20]))
            return 1
        print(f"{OUTPUT_PATH.name} structure is valid ({len(committed['groups'])} groups)")
        found = latest_snapshots()
        if all(path is None for path in found.values()):
            print("no raw cache; structure checked only")
            return 0
        try:
            doc, _ = build_doc(roster, complete_snapshots(found), committed)
        except RegisterError as exc:
            print(f"cache does not cover this roster: {exc}")
            return 1
        if to_bytes(doc) != OUTPUT_PATH.read_bytes():
            print(f"{OUTPUT_PATH.name} differs from the offline rebuild; run the builder")
            return 1
        print(f"{OUTPUT_PATH.name} matches the offline rebuild from the cache")
        return 0

    try:
        if args.offline:
            snapshots = complete_snapshots(latest_snapshots())
        else:
            day = today.isoformat()
            snapshots = {
                "irs": fetch_snapshot(RAW_DIR / day),
                "ccew": fetch_ccew(CCEW_RAW_DIR / day),
                "acnc": fetch_acnc(ACNC_RAW_DIR / day),
            }
        doc, stats = build_doc(roster, snapshots, committed)
    except RegisterError as exc:
        print(f"stopped: {exc}")
        return 2
    print(_summary(stats, doc["groups"]))
    errors = validate(doc, group_ids, today.year)
    if errors:
        print("\n".join(errors[:20]))
        return 1
    OUTPUT_PATH.write_bytes(to_bytes(doc))
    print(f"wrote {OUTPUT_PATH.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
