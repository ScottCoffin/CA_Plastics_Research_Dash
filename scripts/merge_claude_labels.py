"""Merge the owner-checked draft gold labels into the owner's gold sheet (H39, CA gold).

Run: ``py -3.14 scripts/merge_claude_labels.py`` for the global block, or with ``--block ca``
for the California pool (``--check`` validates without writing).

The draft labels (``annotations_global_CL.csv``) and the agent's redrafts of the works where the
owner's answer differed (``annotations_global_redraft_CL.csv``) are combined: the owner's answer
wins (ADR-H39-AI-DRAFT-2026-12-15). Every row is validated with the importer's own row rules.
The merge refuses while any flagged work is still unchecked. Rows are written with the gold
sheet's annotator and guide version; the AI-draft provenance is recorded in the ADR and on the
Methods page.

California (ADR-CA-GOLD-AI-DRAFT-2026-12-16): drafts live in ``annotations_CL.csv`` and are
written into the existing ``annotations_SC.csv`` row by row (``guide_v2``, BQ-G0), so the
owner's own rows and the leak-check rows keep their bytes. A draft for a work the owner has
already labelled is refused unless it carries the same labels.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas import gold_label_review as gl  # noqa: E402
from atlas import label_check as lc  # noqa: E402
from atlas.nlp.annotation import _normalize_row  # noqa: E402

BASE = ROOT / "curation" / "annotations"
INCIDENTAL = ("incidental", "none")
# The label fields a CA merge writes; title, year and split metadata stay as the sheet has them.
CA_WRITE_FIELDS = (
    "annotator",
    "guide_version",
    "plastic_related",
    "plastic_tier",
    "ca_sampled",
    "study_type",
    "domain_tags",
    "analytic_lens",
    "lens_evidence",
    "plastics_centrality",
    "origin",
    "evidence_snippet",
    "evidence_source",
    "decision_status",
)


def _refuse_incidental(row: dict[str, str]) -> None:
    # Taxonomy addendum section 3: incidental or none centrality means not plastic-related.
    if row["plastic_related"] == "true" and row.get("plastics_centrality") in INCIDENTAL:
        raise ValueError(
            f"{row['work_id']}: plastic-related with centrality {row['plastics_centrality']}"
        )


def build(
    labels_path: Path, redraft_path: Path, checks_path: Path, draws_path: Path
) -> list[dict[str, str]]:
    labels = lc.read_rows(labels_path)
    rows = lc.merge_gold(
        labels, lc.load_checks(checks_path), lc.read_rows(redraft_path), gl.GLOBAL_FIELDS
    )
    split_index = gl.global_split_index(lc.read_rows(draws_path))
    for row in rows:
        row["annotator"] = gl.ANNOTATOR
        _normalize_row(dict(row), split_index, gl.GLOBAL_GUIDE_VERSION)
        _refuse_incidental(row)
    return rows


def build_ca(
    labels_path: Path, redraft_path: Path, checks_path: Path, splits_path: Path, sheet: Path
) -> dict[str, dict[str, str]]:
    """work_id -> label values for the CA sheet. Raises ValueError on any problem."""
    rows = lc.merge_gold(
        lc.read_rows(labels_path),
        lc.load_checks(checks_path),
        lc.read_rows(redraft_path),
        CA_WRITE_FIELDS + ("work_id", "split", "sample_role"),
    )
    split_index = gl.split_index(gl.load_splits(splits_path))
    current = {row["work_id"]: row for row in gl.read_rows(sheet)}
    out = {}
    for row in rows:
        work_id = row["work_id"]
        if split_index.get(work_id, {}).get("sample_role") != "pool":
            raise ValueError(f"{work_id}: not a California pool work")
        row["annotator"] = gl.ANNOTATOR
        _refuse_incidental(row)
        values = {field: row[field] for field in CA_WRITE_FIELDS}
        _normalize_row({**current[work_id], **values}, split_index, gl.GUIDE_VERSION)
        if not gl.is_unlabelled(current[work_id]):
            same = all(current[work_id].get(f, "") == v for f, v in values.items())
            if not same:
                raise ValueError(f"{work_id}: the owner already labelled this work")
            continue
        out[work_id] = values
    return out


def render(rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, gl.GLOBAL_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--block", choices=("global", "ca"), default="global")
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--redrafts", type=Path)
    parser.add_argument("--checks", type=Path)
    parser.add_argument(
        "--draws", type=Path, default=ROOT / "curation" / "gold_global_draws_v1.csv"
    )
    parser.add_argument("--splits", type=Path, default=ROOT / "curation" / "splits_v2.csv")
    parser.add_argument("--sheet", type=Path)
    parser.add_argument("--check", action="store_true", help="validate only; write nothing")
    args = parser.parse_args(argv)
    ca = args.block == "ca"
    prefix = "annotations" if ca else "annotations_global"
    args.labels = args.labels or BASE / f"{prefix}_CL.csv"
    args.redrafts = args.redrafts or BASE / f"{prefix}_redraft_CL.csv"
    args.checks = args.checks or BASE / (
        "claude_label_check_ca_SC.csv" if ca else "claude_label_check_SC.csv"
    )
    args.sheet = args.sheet or BASE / (gl.SHEET_NAME if ca else gl.GLOBAL_SHEET_NAME)
    if ca:
        try:
            updates = build_ca(args.labels, args.redrafts, args.checks, args.splits, args.sheet)
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
        if not args.check:
            for work_id, values in updates.items():
                gl.update_row(args.sheet, work_id, values)
        related = sum(values["plastic_related"] == "true" for values in updates.values())
        print(
            f"{len(updates)} new CA gold rows ({related} plastic-related)"
            + (" [check only]" if args.check else "")
        )
        return 0
    try:
        rows = build(args.labels, args.redrafts, args.checks, args.draws)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    if not args.check:
        gl._write_atomic(args.sheet, render(rows))
    related = sum(row["plastic_related"] == "true" for row in rows)
    print(
        f"{len(rows)} gold rows ({related} plastic-related)"
        + (" [check only]" if args.check else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
