"""Merge the owner-checked draft global gold labels into the owner's gold sheet (H39).

Run: ``py -3.14 scripts/merge_claude_labels.py`` (``--check`` validates without writing).

The draft labels (``annotations_global_CL.csv``) and the agent's redrafts of the works where the
owner's answer differed (``annotations_global_redraft_CL.csv``) are combined: the owner's answer
wins (ADR-H39-AI-DRAFT-2026-12-15). Every row is validated with the importer's own row rules.
The merge refuses while any flagged work is still unchecked. Rows are written with the gold
sheet's annotator and guide version; the AI-draft provenance is recorded in the ADR and on the
Methods page.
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
        # Taxonomy addendum section 3: incidental or none centrality means not plastic-related.
        if row["plastic_related"] == "true" and row["plastics_centrality"] in INCIDENTAL:
            raise ValueError(
                f"{row['work_id']}: plastic-related with centrality {row['plastics_centrality']}"
            )
    return rows


def render(rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, gl.GLOBAL_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--labels", type=Path, default=BASE / "annotations_global_CL.csv")
    parser.add_argument("--redrafts", type=Path, default=BASE / "annotations_global_redraft_CL.csv")
    parser.add_argument("--checks", type=Path, default=BASE / "claude_label_check_SC.csv")
    parser.add_argument(
        "--draws", type=Path, default=ROOT / "curation" / "gold_global_draws_v1.csv"
    )
    parser.add_argument("--sheet", type=Path, default=BASE / gl.GLOBAL_SHEET_NAME)
    parser.add_argument("--check", action="store_true", help="validate only; write nothing")
    args = parser.parse_args(argv)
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
