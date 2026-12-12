"""Add one planned registry entry per country missing from ``regions/_registry.yml`` (GP-SCALE-2).

Country sources: ``site/data/global/explore.json`` (``countries``: iso, name),
``site/data/global/countries.json`` (``countries``: iso, works_total), and
``site/data/global/global_counts.json`` (``total_by_country``: ISO code to works). Countries are
matched on ISO code. A country is already covered when a registry entry's predicate lists its
code in ``country_codes`` and carries no subdivision filter (so California, which lists ``US``
with subdivision rules, does not cover the United States).

New entries are appended as text, after every existing line, so existing entries, comments and
order are untouched. Each entry: tier B when countries.json has 50 or more works (else C),
status ``planned``, ``parent: null``, ``site_data_dir: site/data/<slug>``.

Usage (repo root)::

    py -3.14 scripts/add_registry_countries.py --dry-run
    py -3.14 scripts/add_registry_countries.py --limit 20
    py -3.14 scripts/add_registry_countries.py --limit 50 --skip germany --skip india
    py -3.14 scripts/add_registry_countries.py --check   # exit 1 while entries are missing

Exit codes: 0 ok; 1 ``--check`` found missing entries; 2 refused (duplicate or colliding slug,
or the edited registry would not validate). Nothing is written on refusal.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml

from atlas.regions.registry import SLUG_RE, Region, load_registry, parse_registry

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY = ROOT / "regions" / "_registry.yml"
DEFAULT_EXPLORE = ROOT / "site" / "data" / "global" / "explore.json"
DEFAULT_COUNTRIES = ROOT / "site" / "data" / "global" / "countries.json"
DEFAULT_COUNTS = ROOT / "site" / "data" / "global" / "global_counts.json"
DEFAULT_FRAMEWORK_SRC = ROOT / "framework" / "src"

TIER_B_MIN_WORKS = 50
# Top-level framework pages and routes that a country slug must not take.
RESERVED_ROUTES = frozenset(
    {"explore", "groups", "author", "authors", "ambassadors", "quality", "search"}
)
# Pseudo-countries and aggregates that are not countries (ISO-shaped but not real).
PSEUDO_CODES = frozenset({"XX", "ZZ", "QO", "EU", "UN"})
# Names missing from both JSON sources (the name equals the code there).
# Full public names where the map data is missing a name or abbreviates it.
NAME_OVERRIDES = {
    "FO": "Faroe Islands",
    "PF": "French Polynesia",
    "TC": "Turks and Caicos Islands",
    "VI": "U.S. Virgin Islands",
    "WS": "Samoa",
    "YT": "Mayotte",
    "CK": "Cook Islands",
    "SB": "Solomon Islands",
    "TO": "Tonga",
    "TV": "Tuvalu",
}
# Predicate keys that narrow a region below a whole country.
SUBDIVISION_KEYS = (
    "openalex_institution_filter",
    "institution_registry",
    "ror_subdivision_codes",
    "institution_region_names",
    "raw_affiliation_terms",
    "ca_basis_values",
)


class RefusedError(Exception):
    """The run would create a duplicate or colliding slug, or an invalid registry."""


@dataclass(frozen=True)
class Country:
    iso: str
    name: str
    works: int


@dataclass(frozen=True)
class NewEntry:
    slug: str
    name: str
    tier: str
    iso: str


def fold_ascii(text: str) -> str:
    """Strip accents (Côte -> Cote); characters with no ASCII form are dropped."""
    decomposed = unicodedata.normalize("NFKD", text)
    return decomposed.encode("ascii", "ignore").decode("ascii")


def slugify(name: str) -> str:
    """ASCII-fold, lowercase, and join runs of non-alphanumerics with single hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", fold_ascii(name).lower()).strip("-")


def tier_for(works: int) -> str:
    return "B" if works >= TIER_B_MIN_WORKS else "C"


def _read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_countries(explore_path: Path, countries_path: Path, counts_path: Path) -> list[Country]:
    """Union the three country sources by ISO code, skipping pseudo-countries and zero counts."""
    names: dict[str, str] = {}
    for entry in _read_json(explore_path)["countries"]:
        names.setdefault(entry.get("iso") or "", (entry.get("name") or "").strip())
    works: dict[str, int] = {}
    for entry in _read_json(countries_path)["countries"]:
        iso = entry.get("iso") or ""
        works[iso] = int(entry.get("works_total") or 0)
        names.setdefault(iso, (entry.get("name") or "").strip())
    for iso, value in _read_json(counts_path)["total_by_country"].items():
        count = int(value or 0)
        if count <= 0:
            continue
        works.setdefault(iso, count)
        names.setdefault(iso, "")

    countries: list[Country] = []
    for iso in sorted(names):
        if not re.fullmatch(r"[A-Z]{2}", iso) or iso in PSEUDO_CODES:
            continue
        name = NAME_OVERRIDES.get(iso) or ("" if names[iso] == iso else names[iso])
        if not name:
            raise RefusedError(f"country {iso} has no name in the source files")
        countries.append(Country(iso=iso, name=name, works=works.get(iso, 0)))
    return countries


def covered_codes(regions: tuple[Region, ...]) -> set[str]:
    """ISO codes that a whole-country registry entry already covers."""
    codes: set[str] = set()
    for region in regions:
        predicate = region.predicate
        if predicate is None or any(getattr(predicate, key) for key in SUBDIVISION_KEYS):
            continue
        codes.update(predicate.country_codes)
    return codes


def reserved_slugs(framework_src: Path) -> frozenset[str]:
    """Route names plus every top-level page or folder under framework/src."""
    names = set(RESERVED_ROUTES)
    if framework_src.is_dir():
        for child in framework_src.iterdir():
            names.add(child.stem if child.is_file() else child.name)
    return frozenset(names)


def plan_entries(
    countries: list[Country], regions: tuple[Region, ...], reserved: frozenset[str]
) -> list[NewEntry]:
    """Every missing country as a new entry, in alphabetical order of name.

    Raises RefusedError for a slug that is duplicated, already registered, or reserved.
    """
    covered = covered_codes(regions)
    taken = {region.slug for region in regions} | set(reserved)
    planned: list[NewEntry] = []
    seen: dict[str, str] = {}
    for country in sorted(countries, key=lambda c: fold_ascii(c.name).casefold()):
        if country.iso in covered:
            continue
        slug = slugify(country.name)
        if not SLUG_RE.match(slug):
            raise RefusedError(f"{country.iso} {country.name!r} folds to no valid slug")
        if slug in seen:
            raise RefusedError(f"slug {slug!r} duplicated by {seen[slug]} and {country.iso}")
        if slug in taken:
            raise RefusedError(f"slug {slug!r} for {country.iso} collides with an existing route")
        seen[slug] = country.iso
        planned.append(
            NewEntry(slug=slug, name=country.name, tier=tier_for(country.works), iso=country.iso)
        )
    return planned


def _yaml_scalar(text: str) -> str:
    """Render a string as a YAML scalar (plain when safe, quoted otherwise)."""
    rendered = yaml.safe_dump(text, allow_unicode=True, width=float("inf"))
    if rendered.endswith("\n...\n"):
        rendered = rendered[: -len("\n...\n")]
    return rendered.rstrip("\n")


def render_block(entries: list[NewEntry], newline: str) -> str:
    """Text to append: a header comment, then one blank-line-separated block per entry."""
    lines = [
        "  # GP-SCALE-2 rollout: planned entries generated by scripts/add_registry_countries.py."
    ]
    for entry in entries:
        lines += [
            "",
            f"  - slug: {entry.slug}",
            f"    name: {_yaml_scalar(entry.name)}",
            f"    tier: {entry.tier}",
            "    parent: null",
            "    status: planned",
            f"    site_data_dir: site/data/{entry.slug}",
            "    predicate:",
            f'      country_codes: ["{entry.iso}"]',
        ]
    return newline.join(lines) + newline


def append_entries(text: str, entries: list[NewEntry]) -> str:
    """Return ``text`` with ``entries`` appended; the original text is an exact prefix."""
    if not entries:
        return text
    newline = "\r\n" if "\r\n" in text else "\n"
    prefix = text if text.endswith("\n") else text + newline
    return prefix + render_block(entries, newline)


def _select(
    entries: list[NewEntry], limit: int | None, skip: frozenset[str] = frozenset()
) -> list[NewEntry]:
    kept = [entry for entry in entries if entry.slug not in skip]
    return kept if limit is None else kept[:limit]


def run(args: argparse.Namespace) -> int:
    registry_path = Path(args.registry)
    regions = load_registry(registry_path).regions
    countries = load_countries(Path(args.explore), Path(args.countries), Path(args.counts))
    missing = plan_entries(countries, regions, reserved_slugs(Path(args.framework_src)))

    if args.check:
        if missing:
            print(f"{len(missing)} countries missing from the registry (run without --check).")
            return 1
        print(f"registry covers all {len(countries)} countries.")
        return 0

    skip = frozenset(args.skip or ())
    unknown = sorted(skip - {entry.slug for entry in missing})
    if unknown:
        print(f"--skip names no missing country: {', '.join(unknown)}", file=sys.stderr)
        return 2
    chosen = _select(missing, args.limit, skip)
    if args.dry_run:
        print(f"would add {len(chosen)} of {len(missing)} missing countries:")
        for entry in chosen:
            print(f"  {entry.slug}  tier {entry.tier}  {entry.iso}  {entry.name}")
        return 0

    if not chosen:
        print("nothing to add.")
        return 0
    original = registry_path.read_bytes().decode("utf-8")
    updated = append_entries(original, chosen)
    # Refuse before writing if the edited registry would not validate.
    parse_registry(yaml.safe_load(updated))
    with registry_path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(updated)
    print(f"added {len(chosen)} entries ({len(missing) - len(chosen)} still missing).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    parser.add_argument("--explore", default=str(DEFAULT_EXPLORE))
    parser.add_argument("--countries", default=str(DEFAULT_COUNTRIES))
    parser.add_argument("--counts", default=str(DEFAULT_COUNTS))
    parser.add_argument("--framework-src", default=str(DEFAULT_FRAMEWORK_SRC))
    parser.add_argument(
        "--limit", type=int, default=None, help="add only the first N new countries"
    )
    parser.add_argument(
        "--skip",
        action="append",
        metavar="SLUG",
        help="hold this missing country back (repeatable; e.g. the largest countries)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print what would be added")
    mode.add_argument("--check", action="store_true", help="exit 1 if entries are missing")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    if args.limit is not None and args.limit < 0:
        print("--limit must be 0 or more", file=sys.stderr)
        return 2
    try:
        return run(args)
    except RefusedError as error:
        print(f"refused: {error}. Nothing was written.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
