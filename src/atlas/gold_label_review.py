"""Pure logic for the owner's gold-label review app (scripts/review_gold_labels_app.py).

No Streamlit here. The row rules are the ones ``atlas.nlp.annotation.import_annotations``
applies (``_normalize_row`` is called directly), so a row this module accepts is a row the
importer accepts. The sheet is read and written line by line so that rows other than the
one being saved keep their exact bytes (including the UTF-8 BOM written by
``export_templates``).
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import os
import re
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from atlas.ingest.abstract_qc import misattached_abstract_ids
from atlas.ingest.normalize import _abstract_from_inverted_index
from atlas.nlp.annotation import (
    _STATUSES,
    ANNOTATION_FIELDS,
    EXPERIMENTAL_DOMAIN_TAGS,
    LEGACY_ANNOTATION_FIELDS,
    _normalize_row,
    export_templates,
)

ANNOTATOR = "SC"
GUIDE_VERSION = "guide_v2"
SHEET_NAME = f"annotations_{ANNOTATOR}.csv"
# Global adaptive block (BQ-G4): same columns as the CA sheet plus the draw round and stratum.
GLOBAL_SHEET_NAME = f"annotations_global_{ANNOTATOR}.csv"
GLOBAL_GUIDE_VERSION = "guide_v3"
GLOBAL_SPLIT = "global"
GLOBAL_SAMPLE_ROLE = "gold_global"
GLOBAL_EXTRA_FIELDS = ("round", "stratum")
GLOBAL_FIELDS = (*ANNOTATION_FIELDS, *GLOBAL_EXTRA_FIELDS)
MAX_SNIPPET_CHARS = 1000
SPLIT_ORDER = ("test", "dev", "train")
# Dev and test are labelled before train: dev sets thresholds, test is frozen (F3).
QUEUE_SPLIT_RANK = {"dev": 0, "test": 1, "train": 2}
# The 150-work evaluation set is the dev and test pool works. Test comes first so the held-out
# works are finished even if labelling stops early (ADR-GOLD-EVAL-SET-2026-11-11).
EVAL_SPLITS = ("dev", "test")
EVAL_SPLIT_RANK = {"test": 0, "dev": 1}
VIEWS = (
    "Evaluation set: unlabelled",
    "Evaluation set: all",
    "Unlabelled (dev+test first)",
    "Unlabelled (all)",
    "All",
    "Needs adjudication",
)
# Form fields the owner edits. Save and next writes these plus decision_status only.
FORM_FIELDS = (
    "plastic_related",
    "plastic_tier",
    "plastics_centrality",
    "ca_sampled",
    "study_type",
    "domain_tags",
    "analytic_lens",
    "lens_evidence",
    "origin",
    "evidence_snippet",
    "evidence_source",
)

# Display order for the radio buttons. The sets are the importer's own (annotation.py);
# tests check that these tuples cover exactly the same values.
TIER_OPTIONS = ("core", "chemicals-in-plastics", "lifecycle_and_society")
SAMPLING_OPTIONS = ("yes", "partial", "no", "unclear")
SOURCE_OPTIONS = ("title", "abstract", "full_text_locator")
CENTRALITY_OPTIONS = ("primary", "substantial", "incidental", "none", "not_assessed")
ORIGIN_OPTIONS = ("primary", "secondary", "not_stated")
LENS_OPTIONS = (
    "waste_colonialism",
    "environmental_justice_and_racism",
    "indigenous_and_community_governance",
    "community_and_participatory_methods",
    "labour_and_informal_economy",
    "circularity_critique_and_greenwashing",
    "political_economy_centre_periphery",
    "responsibility_shifting",
)

TIER_HELP = {
    "core": "Plastics, debris or particles are the primary subject (guide_v1 section 2).",
    "chemicals-in-plastics": (
        "Additives or chemicals in, from or associated with plastics, when chemical identity "
        "or exposure is central (guide_v1 section 2)."
    ),
    "lifecycle_and_society": (
        "Plastics as a material, product, waste stream or policy object rather than a pollutant; "
        "set plastics_centrality too (guide_v3 section 2; owner approved 2026-11-25, H40 D4)."
    ),
}
# Labeller-facing wording: guide_v3 sections 5 and 6 (docs/LABELING_GUIDE_TAXONOMY_2026-11.md).
CENTRALITY_HELP = {
    "primary": (
        "Plastics, polymers, plastic products or a named plastic stream are the main object."
    ),
    "substantial": (
        "Plastics are a named, analysed object with plastics-specific evidence, and appear in the "
        "title, abstract or keywords."
    ),
    "incidental": (
        "Plastics appear as one example in a list of waste types, or in a passing sentence."
    ),
    "none": "No meaningful plastics content.",
    "not_assessed": (
        "Default. Not assessed (set this only when the tier is lifecycle_and_society)."
    ),
}
ORIGIN_HELP = {
    "primary": "Plastic made as small particles on purpose (for example microbeads, pellets).",
    "secondary": "Plastic broken down from larger items. Set only when the work states it.",
    "not_stated": "The work does not say where the particles come from.",
}
LENS_HELP = {
    "waste_colonialism": "waste or pollution as domination of one group's homeland by another.",
    "environmental_justice_and_racism": (
        "environmental justice or racism, including fenceline, sacrifice-zone and "
        "spatial-injustice framings and slow violence."
    ),
    "indigenous_and_community_governance": (
        "Indigenous participation or governance, including anticolonial or decolonial approaches."
    ),
    "community_and_participatory_methods": "community science or participatory research methods.",
    "labour_and_informal_economy": (
        "waste pickers, informal recycling, labour in plastic supply chains."
    ),
    "circularity_critique_and_greenwashing": (
        "critique of circular-economy or biodegradability claims, greenwashing."
    ),
    "political_economy_centre_periphery": (
        "waste flows, trade, dumping rights and import bans as power relations, "
        "including corporate imperialism."
    ),
    "responsibility_shifting": (
        "critique of individual-responsibility framing, scalar mismatch or extended producer "
        "responsibility design."
    ),
}
LENS_RULE = (
    "Only when the work itself uses the frame, with the shortest exact excerpt in lens_evidence. "
    "Never inferred from the topic."
)
SAMPLING_HELP = {
    "yes": "Explicit field collection or deployed monitoring in California land or state waters.",
    "partial": "Footprint straddles the CA boundary or includes offshore beyond 3 nm (G-4).",
    "no": "Mention, review, modelling, lab-only work, or sampling outside California.",
    "unclear": "Sampling is indicated but the site or sampling role cannot be determined.",
}

# study_type values for the dropdown. Source: docs/LABELING_GUIDE_A2_ADDENDUM.md section 1.1
# (guide_v2, the version this sheet uses); the same 14 values are listed under
# study_type.values in config/taxonomy.yml. guide_v1 (docs/LABELING_GUIDE.md) defines none.
# unclear_other is left out on purpose: the guide says it is always routed to needs_review,
# so the owner uses "Needs adjudication" for those works instead.
STUDY_TYPES: dict[str, str] = {
    "field_occurrence": (
        "Field sampling measuring levels or characteristics (environmental, biological, food, "
        "drinking water, dust, indoor air); monitoring, surveys, citizen science. A new method "
        "validated on field samples is method_development."
    ),
    "source_emission": (
        "Release from a product, material or activity. Post-release transport is pathway_load."
    ),
    "pathway_load": (
        "Concentration, flux or loading through stormwater, wastewater, agricultural runoff or "
        "air. Evaluating a control is mitigation_eval."
    ),
    "fate_transport": (
        "Degradation, weathering, sorption, settling, advection, burial. Lab or field."
    ),
    "exposure_lab_toxicity": (
        "Controlled lab exposure of organisms, tissues or cells. Cross-checked against ToMEx "
        "aquatic DOIs (EM-15)."
    ),
    "mesocosm_semifield": "Microcosm, mesocosm, enclosure.",
    "human_exposure_health": (
        "Human subjects or samples: biomonitoring, tissue detection, epidemiology. Intake "
        "estimates from literature values are modelling_risk."
    ),
    "method_development": (
        "Sampling, extraction, identification, quantification, QA/QC, interlaboratory studies."
    ),
    "modelling_risk": (
        "Transport, exposure or load models; risk assessment; threshold derivation. "
        "Meta-analysis is review_synthesis."
    ),
    "mitigation_eval": (
        "Empirical evaluation of controls: treatment, BMPs, LID, filters, alternatives, policy "
        "effectiveness."
    ),
    "policy_social": (
        "Policy analysis, economics, behaviour, equity, tribal engagement, education."
    ),
    "review_synthesis": (
        "Narrative, systematic or scoping review; meta-analysis; evidence map; bibliometric. "
        "An OpenAlex type of 'review' is only a prior."
    ),
    "data_resource": "Dataset, database, software or tool.",
    "perspective_guidance": (
        "Commentary, editorial, guidance, strategy or report with no primary data."
    ),
}


def normalize_label(text: str) -> str:
    """A typed design label in the sheet's snake_case style: 'Field survey ' -> 'field_survey'."""
    words = re.findall(r"[a-z0-9]+", str(text or "").lower())
    return "_".join(words)


def study_type_options(rows: Sequence[Mapping[str, str]]) -> list[str]:
    """The guide's design labels, then any new labels already saved in the sheet (sorted)."""
    custom = {row.get("study_type", "").strip() for row in rows} - set(STUDY_TYPES) - {""}
    return [*STUDY_TYPES, *sorted(custom)]


def tag_label(tag: str) -> str:
    """The domain tag ID, marked when it is an experimental topic (BQ-S5 D10)."""
    return f"{tag} (experimental)" if tag in EXPERIMENTAL_DOMAIN_TAGS else tag


def lens_error(lenses: Sequence[str], evidence: str) -> str | None:
    """The message for a lens chosen without its quoted excerpt, or None when it is fine."""
    if lenses and not evidence.strip():
        return "A lens needs a quoted excerpt in lens_evidence. Paste it or clear the lens."
    return None


# --- corpus and sample -----------------------------------------------------------------


def normalize_work_id(text: str) -> str:
    """'1234' and ' w1234 ' both mean 'W1234'."""
    value = text.strip().upper()
    return f"W{value}" if value.isdigit() else value


def load_splits(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"work_id", "sample_role", "split"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"{path}: needs work_id, sample_role and split columns")
        return [dict(row) for row in reader]


LEAK_CANDIDATES = Path("data/interim/leak_candidates.parquet")
RAW_WORKS = Path("data/interim/works_raw.parquet")


WORK_FIELDS = ("work_id", "title", "abstract", "year", "doi", "journal", "authors")


def _raw_record(openalex_id: str, raw_json: str | None) -> dict[str, Any]:
    work = json.loads(raw_json or "{}")
    source = ((work.get("primary_location") or {}).get("source") or {}).get("display_name")
    return {
        "work_id": str(openalex_id).rsplit("/", 1)[-1],
        "title": work.get("title") or work.get("display_name") or "",
        "abstract": _abstract_from_inverted_index(work.get("abstract_inverted_index")),
        "year": work.get("publication_year"),
        "doi": work.get("doi") or "",
        "journal": source or "",
        "authors": [
            str((a.get("author") or {}).get("display_name") or "")
            for a in work.get("authorships") or []
            if (a.get("author") or {}).get("display_name")
        ],
    }


def _authors_by_work(path: Path, wanted: set[str] | None) -> dict[str, list[str]]:
    """work_id -> author names in authorship order (the file keeps OpenAlex order)."""
    out: dict[str, list[str]] = {}
    if not Path(path).exists():
        return out
    for row in pq.read_table(path, columns=["work_id", "author_name"]).to_pylist():
        work_id = str(row["work_id"])
        if (wanted is None or work_id in wanted) and row["author_name"]:
            out.setdefault(work_id, []).append(str(row["author_name"]))
    return out


def load_works(
    path: Path,
    work_ids: Iterable[str] | None = None,
    *,
    fallbacks: Sequence[Path] = (LEAK_CANDIDATES, RAW_WORKS),
    authorships: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """work_id -> {work_id, title, abstract, year, doi, journal, authors}.

    The normalized works parquet comes first, with author names from ``authorships.parquet``
    beside it (or ``authorships``). The S4.2 leak-test works come from outside the corpus
    (``leak_candidates.parquet``), and a few pool works were collapsed or suppressed at
    normalization, so missing ids fall back to those files and then to the raw OpenAlex
    table (``raw_json``). Later sources fill only missing DOI, journal and authors for a work
    the normalized table has: its title and abstract stay authoritative, because
    normalization blanks abstracts OpenAlex attached to unrelated works. For works found
    only in a fallback, ``atlas.ingest.abstract_qc`` runs over every fallback record and
    blanks those abstracts here too.
    """
    wanted = None if work_ids is None else set(work_ids)
    out: dict[str, dict[str, Any]] = {}
    primary: set[str] = set()
    fallback_seen: dict[str, dict[str, Any]] = {}

    def take(record: Mapping[str, Any], *, from_fallback: bool = False) -> None:
        work_id = str(record["work_id"])
        if from_fallback:
            fallback_seen.setdefault(work_id, dict(record))
        if wanted is not None and work_id not in wanted:
            return
        current = out.setdefault(work_id, {k: None for k in WORK_FIELDS} | {"work_id": work_id})
        locked = ("title", "abstract", "year") if from_fallback and work_id in primary else ()
        for key in WORK_FIELDS:
            if key not in locked and not current.get(key) and record.get(key):
                current[key] = record[key]

    names = pq.read_schema(path).names
    cols = [c for c in WORK_FIELDS if c in names]
    authors = _authors_by_work(authorships or Path(path).with_name("authorships.parquet"), wanted)
    for record in pq.read_table(path, columns=cols).to_pylist():
        take({**record, "authors": authors.get(str(record["work_id"]))})
    primary.update(out)

    def incomplete() -> bool:
        if wanted is None or not wanted <= out.keys():
            return True
        return any(not out[i].get(k) for i in wanted for k in ("doi", "journal", "authors"))

    for fallback in fallbacks:
        if not incomplete():
            break
        if not Path(fallback).exists():
            continue
        names = pq.read_schema(fallback).names
        if "raw_json" in names:
            for row in pq.read_table(fallback, columns=["openalex_id", "raw_json"]).to_pylist():
                take(_raw_record(row["openalex_id"], row["raw_json"]), from_fallback=True)
        elif {"work_id", "title", "year"} <= set(names):
            cols = [c for c in WORK_FIELDS if c in names]
            for record in pq.read_table(fallback, columns=cols).to_pylist():
                take(record, from_fallback=True)
    for work_id in misattached_abstract_ids(fallback_seen.values()):
        if work_id in out and work_id not in primary:
            out[work_id]["abstract"] = ""
    return out


def paper_link(work: Mapping[str, Any], work_id: str) -> str:
    """The DOI resolver URL when there is a DOI, else the OpenAlex page."""
    doi = str(work.get("doi") or "").strip()
    if doi:
        doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi, flags=re.I)
        return f"https://doi.org/{doi}"
    return f"https://openalex.org/{work_id}"


def author_line(authors: Sequence[str] | None, limit: int = 8) -> str:
    """'A, B, C' or 'A, B, ... (12 authors), Z' when there are many."""
    names = [str(n) for n in authors or [] if str(n).strip()]
    if len(names) <= limit:
        return ", ".join(names)
    return f"{', '.join(names[: limit - 1])}, ... ({len(names)} authors), {names[-1]}"


def split_index(split_rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row["work_id"]): dict(row) for row in split_rows}


def _sheet_works(works_by_id: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Metadata for the sheet: year and title only. Abstracts stay in the parquet."""
    return {
        work_id: {
            "year": record.get("year", ""),
            "title": record.get("title", ""),
            "abstract": "",
        }
        for work_id, record in works_by_id.items()
    }


def ensure_sheet(
    path: Path,
    split_rows: Sequence[Mapping[str, Any]],
    works_by_id: Mapping[str, Mapping[str, Any]],
) -> bool:
    """Create the blank SC sheet at ``path`` if it is missing. Never overwrites.

    Returns True when a sheet was created. Every split row needs metadata in
    ``works_by_id``; ``export_templates`` enforces that and this module does not paper
    over it with blank titles.
    """
    if path.exists():
        return False
    missing = [str(row["work_id"]) for row in split_rows if str(row["work_id"]) not in works_by_id]
    if missing:
        raise ValueError(
            f"{len(missing)} split work(s) have no title/year in the works parquet "
            f"(first: {missing[0]}); the sheet cannot be created until they are present"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        (made,) = export_templates(
            list(split_rows),
            [ANNOTATOR],
            scratch,
            guide_version=GUIDE_VERSION,
            include_test=True,
            works_by_id=_sheet_works(works_by_id),
        )
        os.replace(made, path)
    return True


# --- sheet IO (byte-preserving) --------------------------------------------------------


@dataclass(frozen=True)
class _Parsed:
    bom: str
    records: list[tuple[str, list[str]]]  # (raw text including line ending, fields)
    names: tuple[str, ...]  # the column names of this sheet (CA or global)


def _parse(path: Path) -> _Parsed:
    raw = path.read_bytes().decode("utf-8")
    bom = "﻿" if raw.startswith("﻿") else ""
    text = raw[len(bom) :]
    lines = io.StringIO(text, newline="").readlines()
    reader = csv.reader(lines)
    records: list[tuple[str, list[str]]] = []
    start = 0
    for fields in reader:
        end = reader.line_num
        records.append(("".join(lines[start:end]), fields))
        start = end
    # Sheets written before the BQ-S5 columns carry the legacy header. Its rows are read by
    # that header (the BQ-S5 columns sit mid-row in the current order, so position matters);
    # the missing columns read as blank.
    header = records[0][1] if records else []
    if header == list(GLOBAL_FIELDS):
        names: tuple[str, ...] = GLOBAL_FIELDS
    elif header == list(ANNOTATION_FIELDS):
        names = ANNOTATION_FIELDS
    elif header == list(LEGACY_ANNOTATION_FIELDS):
        names = LEGACY_ANNOTATION_FIELDS
    else:
        raise ValueError(f"annotation header mismatch in {path}")
    return _Parsed(bom, records, names)


def _as_dicts(parsed: _Parsed) -> list[tuple[int, dict[str, str]]]:
    """(record index, row dict) for data records; blank lines are skipped."""
    out = []
    for index, (_, fields) in enumerate(parsed.records[1:], start=1):
        if not fields:
            continue
        out.append((index, _record_dict(parsed.names, fields)))
    return out


def _record_dict(names: Sequence[str], fields: Sequence[str]) -> dict[str, str]:
    """A data record by its sheet's header, with any current column it lacks blank."""
    padded = list(fields) + [""] * (len(names) - len(fields))
    row = dict(zip(names, padded, strict=False))
    if tuple(names) == LEGACY_ANNOTATION_FIELDS:
        row = {field: row.get(field, "") for field in ANNOTATION_FIELDS}
    return row


def read_rows(path: Path) -> list[dict[str, str]]:
    rows = [row for _, row in _as_dicts(_parse(path))]
    seen: set[str] = set()
    for row in rows:
        if row["work_id"] in seen:
            raise ValueError(f"{path}: work_id {row['work_id']} is listed more than once")
        seen.add(row["work_id"])
    return rows


def _write_atomic(path: Path, text: str) -> None:
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(text.encode("utf-8"))
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def _widen_record(text: str, fields: list[str]) -> str:
    """A legacy-header record rewritten in the current column order, new columns blank.

    Blank lines come back unchanged and the line ending is kept. Cells are moved to their
    column, not appended, because the BQ-S5 columns sit mid-row in the current order.
    """
    if not fields:
        return text
    terminator = "\r\n" if text.endswith("\r\n") else "\n"
    row = _record_dict(LEGACY_ANNOTATION_FIELDS, fields)
    buffer = io.StringIO(newline="")
    csv.writer(buffer, lineterminator=terminator).writerow([row[f] for f in ANNOTATION_FIELDS])
    return buffer.getvalue()


def update_row(path: Path, work_id: str, values: Mapping[str, str]) -> None:
    """Rewrite one row's named fields. Other records keep their original bytes."""
    unknown = set(values) - set(ANNOTATION_FIELDS)
    if unknown:
        raise KeyError(f"unknown annotation field(s): {sorted(unknown)}")
    parsed = _parse(path)
    matches = [i for i, row in _as_dicts(parsed) if row["work_id"] == work_id]
    if not matches:
        raise KeyError(work_id)
    if len(matches) > 1:
        raise ValueError(f"{path}: work_id {work_id} is listed more than once")
    index = matches[0]
    raw, fields = parsed.records[index]
    terminator = "\r\n" if raw.endswith("\r\n") else "\n"
    legacy = parsed.names == LEGACY_ANNOTATION_FIELDS
    names = ANNOTATION_FIELDS if legacy else parsed.names
    row = _record_dict(parsed.names, fields)
    row.update({key: str(value) for key, value in values.items()})
    buffer = io.StringIO(newline="")
    csv.writer(buffer, lineterminator=terminator).writerow([row[field] for field in names])
    records = list(parsed.records)
    if legacy:
        # Legacy header: widen it to the current columns and move every data row's cells to
        # their new positions, new columns blank. Cell values and line endings are kept.
        header_end = "\r\n" if records[0][0].endswith("\r\n") else "\n"
        header = io.StringIO(newline="")
        csv.writer(header, lineterminator=header_end).writerow(names)
        records[0] = (header.getvalue(), list(names))
        records = [records[0]] + [
            (_widen_record(text, fields), fields) for text, fields in records[1:]
        ]
    records[index] = (buffer.getvalue(), fields)
    _write_atomic(path, parsed.bom + "".join(text for text, _ in records))


# --- validation and form mapping -------------------------------------------------------


def validate_row(
    row: Mapping[str, str],
    splits: Mapping[str, Mapping[str, Any]],
    guide_version: str = GUIDE_VERSION,
) -> dict[str, Any]:
    """Raise ValueError exactly when ``import_annotations`` would, plus the app's own limits."""
    if len(str(row.get("evidence_snippet") or "")) > MAX_SNIPPET_CHARS:
        raise ValueError(f"evidence snippet is longer than {MAX_SNIPPET_CHARS} characters")
    return _normalize_row(dict(row), dict(splits), guide_version)


# The BQ-S5 facets for a work with no lens, no centrality and no origin (a negative or held work).
NO_FACETS = {
    "analytic_lens": "",
    "lens_evidence": "",
    "plastics_centrality": "not_assessed",
    "origin": "",
}


def values_from_form(
    form: Mapping[str, Any], decision_status: str, *, title: str = ""
) -> dict[str, str]:
    """Map widget values to the sheet fields for one save.

    A negative work gets no tier, domain tags, ca_sampled or study_type: once a work is
    marked not plastic-related nothing else is asked (owner, 2026-11-11). An adjudication
    hold clears every label, because the importer rejects labels on unresolved rows, and
    keeps the evidence note, which the importer requires. The BQ-S5 facets follow the same
    rules: centrality is set only for the lifecycle-and-society tier, and a lens is kept only
    with its quoted excerpt (refused otherwise, never saved without it).
    """
    if decision_status not in _STATUSES:
        raise ValueError(f"invalid decision_status: {decision_status!r}")

    def text(key: str) -> str:
        return str(form.get(key) or "").strip()

    snippet = text("evidence_snippet")
    source = text("evidence_source")
    if snippet and not source:
        source = guess_source(snippet, title)
    if not snippet:
        source = ""
    if decision_status == "adjudication_required":
        return {
            "plastic_related": "",
            "plastic_tier": "",
            "ca_sampled": "",
            "study_type": "",
            "domain_tags": "",
            **NO_FACETS,
            "evidence_snippet": snippet,
            "evidence_source": source,
            "decision_status": decision_status,
        }
    related = text("plastic_related") == "true"
    tier = text("plastic_tier") if related else ""
    tags = sorted({str(tag) for tag in (form.get("domain_tags") or []) if str(tag).strip()})
    lenses = (
        sorted({str(lens) for lens in (form.get("analytic_lens") or []) if str(lens).strip()})
        if related
        else []
    )
    evidence = text("lens_evidence") if lenses else ""
    if message := lens_error(lenses, evidence):
        raise ValueError(message)
    centred = tier == "lifecycle_and_society"
    return {
        "plastic_related": text("plastic_related"),
        "plastic_tier": tier,
        "ca_sampled": text("ca_sampled") if related else "",
        "study_type": normalize_label(text("study_type")) if related else "",
        "domain_tags": "|".join(tags) if related else "",
        "analytic_lens": "|".join(lenses),
        "lens_evidence": evidence,
        "plastics_centrality": (text("plastics_centrality") or "not_assessed")
        if centred
        else "not_assessed",
        "origin": text("origin") if related else "",
        "evidence_snippet": snippet,
        "evidence_source": source,
        "decision_status": decision_status,
    }


def guess_source(snippet: str, title: str) -> str:
    """'title' when the pasted snippet is part of the title, else 'abstract'."""

    def squash(text: str) -> str:
        return " ".join(str(text or "").casefold().split())

    return "title" if squash(snippet) and squash(snippet) in squash(title) else "abstract"


def save_decision(
    path: Path,
    work_id: str,
    form: Mapping[str, Any],
    decision_status: str,
    splits: Mapping[str, Mapping[str, Any]],
    guide_version: str = GUIDE_VERSION,
) -> dict[str, str]:
    """Validate the merged row, then write only that row. Raises ValueError on bad input."""
    current = {row["work_id"]: row for row in read_rows(path)}
    if work_id not in current:
        raise KeyError(work_id)
    values = values_from_form(form, decision_status, title=current[work_id].get("title", ""))
    validate_row({**current[work_id], **values}, splits, guide_version)
    update_row(path, work_id, values)
    return values


# --- queues, progress and navigation ---------------------------------------------------


def is_unlabelled(row: Mapping[str, str]) -> bool:
    return row["decision_status"] not in _STATUSES


def in_eval_set(row: Mapping[str, str]) -> bool:
    """True for the evaluation set: dev and test pool works (not train, not leak-check)."""
    return row["split"] in EVAL_SPLITS and row["sample_role"] == "pool"


def eval_progress(rows: Sequence[Mapping[str, str]]) -> tuple[int, int]:
    """(complete, total) over the evaluation set."""
    members = [row for row in rows if in_eval_set(row)]
    done = sum(1 for row in members if row["decision_status"] == "complete")
    return done, len(members)


def queue(rows: Sequence[Mapping[str, str]], view: str) -> list[dict[str, str]]:
    """Work list for one view. 'Unlabelled' excludes both complete and adjudication holds."""
    by_work = sorted(rows, key=lambda row: row["work_id"])
    by_priority = sorted(
        rows,
        key=lambda row: (QUEUE_SPLIT_RANK.get(row["split"], 9), row["work_id"]),
    )
    if view in ("Evaluation set: unlabelled", "Evaluation set: all"):
        members = sorted(
            (row for row in rows if in_eval_set(row)),
            key=lambda row: (EVAL_SPLIT_RANK[row["split"]], row["work_id"]),
        )
        if view == "Evaluation set: unlabelled":
            members = [row for row in members if is_unlabelled(row)]
        return [dict(r) for r in members]
    if view == "Unlabelled (dev+test first)":
        return [dict(r) for r in by_priority if is_unlabelled(r)]
    if view == "Unlabelled (all)":
        return [dict(r) for r in by_work if is_unlabelled(r)]
    if view == "All":
        return [dict(r) for r in by_priority]
    if view == "Needs adjudication":
        return [dict(r) for r in by_work if r["decision_status"] == "adjudication_required"]
    raise ValueError(f"unknown view: {view!r}")


def progress(rows: Sequence[Mapping[str, str]]) -> dict[str, tuple[int, int]]:
    """split -> (labelled, total); 'labelled' means decision_status is complete."""
    out: dict[str, tuple[int, int]] = {}
    for split in SPLIT_ORDER:
        members = [row for row in rows if row["split"] == split]
        done = sum(1 for row in members if row["decision_status"] == "complete")
        out[split] = (done, len(members))
    return out


PRIOR_SOURCE = "AT-1 audit"
# Owner decisions made with Haiku's answer visible; these must be relabelled blind.
HAIKU_VISIBLE_REVIEWS = ("confirmed", "changed")


def _csv_rows(path: Path) -> list[dict[str, str]]:
    if not Path(path).exists():
        return []
    with Path(path).open(encoding="utf-8", newline="") as stream:
        return [dict(row) for row in csv.DictReader(stream)]


def load_prior_relevance(
    overrides_csv: Path, work_relevance_csv: Path
) -> dict[str, dict[str, str]]:
    """work_id -> {"value": "true"|"false", "date": reviewed_at, "source": text}.

    Earlier relevance decisions from the audit overrides: plastic_related=true, and
    exclude=true with 'not_relevant' in the reason (read as not plastic-related). Works the
    owner already confirmed or changed after seeing Haiku's answer are dropped, so the
    evaluation labels are not anchored on that answer.
    """
    out: dict[str, dict[str, str]] = {}
    for row in _csv_rows(overrides_csv):
        work_id = (row.get("work_id") or "").strip()
        field = (row.get("field") or "").strip()
        value = (row.get("value") or "").strip()
        if field == "plastic_related" and value == "true":
            out[work_id] = {
                "value": "true",
                "date": row.get("reviewed_at", ""),
                "source": PRIOR_SOURCE,
            }
        elif field == "exclude" and value == "true" and "not_relevant" in (row.get("reason") or ""):
            out[work_id] = {
                "value": "false",
                "date": row.get("reviewed_at", ""),
                "source": PRIOR_SOURCE,
            }
    for row in _csv_rows(work_relevance_csv):
        if (row.get("owner_review") or "").strip() in HAIKU_VISIBLE_REVIEWS:
            out.pop((row.get("work_id") or "").strip(), None)
    return out


def find_work(rows: Sequence[Mapping[str, str]], text: str) -> dict[str, str] | None:
    if not text.strip():
        return None
    wanted = normalize_work_id(text)
    for row in rows:
        if row["work_id"] == wanted:
            return dict(row)
    return None


def position_after(before: Sequence[str], after: Sequence[str], work_id: str, pos: int) -> int:
    """Where to point after acting on ``work_id``.

    If the work left the queue, the next work has slid into its slot. If it stayed (an
    adjudication hold in the 'All' view, or a skip), move one step forward. A work that is
    not in the queue (found by search) leaves the position alone.
    """
    if work_id not in before:
        return pos
    index = before.index(work_id)
    return index if work_id not in after else index + 1


# --- global adaptive block (BQ-G4) -------------------------------------------------------
# The global sheet has the CA columns plus ``round`` and ``stratum``. Titles and abstracts are
# never written to it: the app reads them from the local works parquet and OpenAlex pages.
# The frame carries no labels or scores that the labeller sees; the sheet holds none either.

GLOBAL_FIXED_VIEWS = ("Unlabelled (all rounds)", "All", "Needs adjudication")
_GLOBAL_ROUND_VIEW = re.compile(r"^Round (\d+): (unlabelled|all)$")


def global_split_index(draws: Sequence[Mapping[str, str]]) -> dict[str, dict[str, str]]:
    """The split metadata ``_normalize_row`` checks for the global sheet's rows."""
    return {
        str(row["work_id"]): {"split": GLOBAL_SPLIT, "sample_role": GLOBAL_SAMPLE_ROLE}
        for row in draws
    }


def global_round_views(rows: Sequence[Mapping[str, str]]) -> list[str]:
    """View names for the app's selector: fixed views, then one pair per drawn round."""
    rounds = sorted({int(row["round"]) for row in rows if str(row.get("round", "")).isdigit()})
    views = list(GLOBAL_FIXED_VIEWS)
    for number in rounds:
        views += [f"Round {number}: unlabelled", f"Round {number}: all"]
    return views


def global_queue(rows: Sequence[Mapping[str, str]], view: str) -> list[dict[str, str]]:
    """Work list for one global view, ordered by round, stratum and work_id."""
    drawn = [row for row in rows if str(row.get("round", "")).strip()]
    if view == "All":
        members = drawn
    elif view == "Unlabelled (all rounds)":
        members = [row for row in drawn if is_unlabelled(row)]
    elif view == "Needs adjudication":
        members = [row for row in drawn if row["decision_status"] == "adjudication_required"]
    elif match := _GLOBAL_ROUND_VIEW.match(view):
        number = int(match.group(1))
        members = [row for row in drawn if int(row["round"]) == number]
        if match.group(2) == "unlabelled":
            members = [row for row in members if is_unlabelled(row)]
    else:
        raise ValueError(f"unknown view: {view!r}")
    ordered = sorted(members, key=lambda r: (int(r["round"]), r["stratum"], r["work_id"]))
    return [dict(row) for row in ordered]


def global_progress(rows: Sequence[Mapping[str, str]]) -> dict[str, tuple[int, int]]:
    """stratum -> (complete, drawn) for the progress bars. Counts only."""
    out: dict[str, tuple[int, int]] = {}
    for row in rows:
        if not str(row.get("stratum", "")).strip():
            continue
        done, total = out.get(row["stratum"], (0, 0))
        out[row["stratum"]] = (done + (row["decision_status"] == "complete"), total + 1)
    return dict(sorted(out.items()))


def sync_global_sheet(path: Path, draws: Sequence[Mapping[str, str]]) -> int:
    """Create the global sheet, or append rows for drawn works it does not list yet.

    Existing rows are never rewritten. Returns the number of rows added. Draw records need
    ``work_id``, ``round`` and ``stratum``.
    """
    existed = path.exists()
    listed: set[str] = set()
    if existed:
        parsed = _parse(path)
        if parsed.names != GLOBAL_FIELDS:
            raise ValueError(f"{path} is not a global sheet (header mismatch)")
        listed = {row["work_id"] for _, row in _as_dicts(parsed)}
    new = [draw for draw in draws if str(draw["work_id"]) not in listed]
    if not new and existed:
        return 0
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    if not existed:
        writer.writerow(GLOBAL_FIELDS)
    for draw in new:
        values = {
            "work_id": str(draw["work_id"]),
            "split": GLOBAL_SPLIT,
            "sample_role": GLOBAL_SAMPLE_ROLE,
            "annotator": ANNOTATOR,
            "guide_version": GLOBAL_GUIDE_VERSION,
            "round": str(draw["round"]),
            "stratum": str(draw["stratum"]),
        }
        writer.writerow([values.get(field, "") for field in GLOBAL_FIELDS])
    path.parent.mkdir(parents=True, exist_ok=True)
    if existed:
        with path.open("a", encoding="utf-8", newline="") as handle:
            handle.write(buffer.getvalue())
    else:
        _write_atomic(path, buffer.getvalue())
    return len(new)


def load_global_abstracts(pages_dir: Path, wanted: set[str]) -> dict[str, str]:
    """work_id -> abstract from the local gzip OpenAlex pages (JSON lines). Read only; not saved."""
    out: dict[str, str] = {}
    if not wanted or not Path(pages_dir).is_dir():
        return out
    for page in sorted(Path(pages_dir).glob("*.jsonl.gz")):
        with gzip.open(page, "rt", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                work_id = str(record.get("id") or "").rsplit("/", 1)[-1]
                if work_id in wanted and work_id not in out:
                    out[work_id] = _abstract_from_inverted_index(
                        record.get("abstract_inverted_index")
                    )
        if wanted <= out.keys():
            break
    return out
