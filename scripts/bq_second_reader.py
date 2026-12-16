"""BQ-G5: blind second reader on 20% of the global gold set, and the agreement report.

    py -3.14 scripts/bq_second_reader.py run      # Gemini reads the sample (network; agy signed in)
    py -3.14 scripts/bq_second_reader.py report   # writes docs/BQ_G5_SECOND_READER.md (offline)

``run`` reads the complete rows of ``curation/annotations/annotations_global_SC.csv``, takes the
seeded 20% sample (``atlas.second_reader``), and asks Gemini through ``agy`` (``--model``, default
gemini-4-hydrogen-low) in batches with strict parsing and bounded re-runs. Results go to
``curation/second_reader_global_v1.csv`` (answers and derived key only: reasons can quote abstracts
and are not kept). Works already read with status ``ok`` are skipped, so a run can resume.

``report`` compares the second reader with the gold labels (kappa, PABAK, Gwet's AC1 with
bootstrap intervals; extraction errors counted) and adds the owner's blind first answers against
the AI drafts from ``curation/annotations/claude_label_check_SC.csv``.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from atlas import gold_label_review as gl  # noqa: E402
from atlas import label_check as lc  # noqa: E402
from atlas import second_reader as sr  # noqa: E402

BASE = ROOT / "curation" / "annotations"
GOLD = BASE / gl.GLOBAL_SHEET_NAME
DRAFTS = BASE / "annotations_global_CL.csv"
CHECKS = BASE / "claude_label_check_SC.csv"
OUT = ROOT / "curation" / "second_reader_global_v1.csv"
REPORT = ROOT / "docs" / "BQ_G5_SECOND_READER.md"
WORKS = ROOT / "data" / "processed" / "global" / "works.parquet"
PAGES = ROOT / "data" / "raw" / "openalex_global" / "pages"
DEFAULT_MODEL = "gemini-4-hydrogen-low"


def complete_gold(path: Path) -> dict[str, dict[str, str]]:
    return {
        row["work_id"]: row
        for row in lc.read_rows(path)
        if row.get("decision_status") == "complete"
    }


def read_existing(path: Path) -> dict[str, dict[str, str]]:
    return {row["work_id"]: row for row in lc.read_rows(path)}


def write_rows(path: Path, rows: dict[str, dict[str, Any]]) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, sr.OUTPUT_FIELDS, lineterminator="\n")
    writer.writeheader()
    for work_id in sorted(rows):
        row = rows[work_id]
        writer.writerow(
            {
                field: (
                    ("true" if row.get(field) else "false")
                    if field in sr.CRITERIA and row.get(field) is not None
                    else row.get(field, "")
                )
                for field in sr.OUTPUT_FIELDS
            }
        )
    gl._write_atomic(path, buffer.getvalue())


def agy_runner(model: str, agy: str) -> sr.Runner:
    def run(prompt: str, schema: dict[str, Any]) -> Any:
        done = subprocess.run(
            [
                agy,
                "-p",
                prompt,
                "--model",
                model,
                "--effort",
                "low",
                "--output-format",
                "json",
                "--json-schema",
                json.dumps(schema),
            ],
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
        )
        if done.returncode != 0:
            return None
        envelope = json.loads(done.stdout)
        if envelope.get("status") != "SUCCESS":
            return None
        return envelope.get("structured_output")

    return run


def load_texts(ids: set[str]) -> dict[str, dict[str, str]]:
    import pyarrow.parquet as pq

    titles = {
        row["work_id"]: row["title"] or ""
        for row in pq.read_table(WORKS, columns=["work_id", "title"]).to_pylist()
        if row["work_id"] in ids
    }
    abstracts = gl.load_global_abstracts(PAGES, ids)
    return {
        work_id: {
            "work_id": work_id,
            "title": titles.get(work_id, ""),
            "abstract": abstracts.get(work_id, ""),
        }
        for work_id in ids
    }


def cmd_run(args: argparse.Namespace) -> int:
    agy = shutil.which("agy") or "/snap/bin/agy"
    gold = complete_gold(args.gold)
    sample = sr.sample_ids(list(gold))
    existing = read_existing(args.out)
    todo = [w for w in sample if existing.get(w, {}).get("status") != "ok"]
    print(f"sample {len(sample)} of {len(gold)} complete; to read {len(todo)}")
    if not todo:
        return 0
    texts = load_texts(set(todo))
    results = sr.read_all([texts[w] for w in todo], agy_runner(args.model, agy))
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows: dict[str, dict[str, Any]] = {}
    for work_id, row in existing.items():
        rows[work_id] = {
            **row,
            **{name: row[name] == "true" if row.get(name) else None for name in sr.CRITERIA},
        }
    for work_id, result in results.items():
        rows[work_id] = {"work_id": work_id, **result, "model": args.model, "run_at": stamp}
    write_rows(args.out, rows)
    errors = sum(r["status"] == "extraction_error" for r in results.values())
    print(f"read {len(results)}; extraction_error {errors}; wrote {args.out}")
    return 0


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _ci(pair: Any) -> str:
    lo, hi = pair
    return "n/a" if lo is None else f"{lo:.3f} to {hi:.3f}"


def _table(title: str, stats: dict[str, Any]) -> list[str]:
    return [
        f"| {title} | {stats['n']} | {stats['agree']} | {_fmt(stats['observed'])} "
        f"({_ci(stats['observed_ci'])}) | {_fmt(stats['kappa'])} ({_ci(stats['kappa_ci'])}) | "
        f"{_fmt(stats['pabak'])} ({_ci(stats['pabak_ci'])}) | {_fmt(stats['ac1'])} "
        f"({_ci(stats['ac1_ci'])}) | {_fmt(stats['prevalence'])} |"
    ]


HEADER = [
    "| Field | Pairs | Agree | Observed (95% CI) | Cohen's kappa | PABAK | Gwet's AC1 "
    "| Prevalence |",
    "|---|---|---|---|---|---|---|---|",
]


def render_report(
    gold: dict[str, dict[str, str]],
    second: dict[str, dict[str, str]],
    drafts: list[dict[str, str]],
    checks: dict[str, dict[str, str]],
) -> str:
    sample = sr.sample_ids(list(gold))
    read = [second[w] for w in sample if w in second]
    ok = [row for row in read if row["status"] == "ok"]
    errors = sum(row["status"] == "extraction_error" for row in read)
    report = sr.agreement_report([(sr.gold_key(gold[r["work_id"]]), r["second_key"]) for r in ok])
    owner_pairs = [
        (checks[row["work_id"]]["first_key"], lc.claude_key(row))
        for row in drafts
        if checks.get(row["work_id"], {}).get("first_key")
    ]
    owner = sr.agreement_report(owner_pairs)
    models = sorted({row["model"] for row in read if row.get("model")})
    lines = [
        "# BQ-G5 second reader: agreement on the global gold set",
        "",
        "Generated by `py -3.14 scripts/bq_second_reader.py report`; do not edit by hand.",
        "Decision: ADR-BQ-G5-SECOND-READER-2026-12-16. Statistics: `atlas.second_reader`,",
        "`atlas.agreement` (bootstrap 95% intervals, 1,000 paired resamples; Wilson for observed).",
        "",
        "## 1. Independent second reader against the gold labels",
        "",
        f"Sample: seeded random {round(sr.SAMPLE_SHARE * 100)}% of the {len(gold)} complete gold "
        f"works ({len(sample)} works, seed {sr.SAMPLE_SEED}). "
        f"Reader: {', '.join(models) or 'not run'}, "
        "blind, per-criterion yes/no questions, key derived by fixed rules.",
        f"Read: {len(read)} of {len(sample)}; ok {len(ok)}; extraction_error {errors} "
        "(counted, not "
        f"analysed); pairs with an `adjudicate` side left out: {report['adjudicate_left_out']}.",
        "",
        *HEADER,
        *_table("Plastic-related (yes/no)", report["relevance"]),
        *_table("Key (relevance and tier)", report["key"]),
        *_table("Tier, both related", report["tier"]),
        "",
        "Disagreements (gold -> second reader): "
        + ("; ".join(f"{k}: {v}" for k, v in sorted(report["confusion"].items())) or "none")
        + ".",
        "",
        "## 2. Owner's blind first answer against the AI draft",
        "",
        "Every work the owner checked in the label check app (`claude_label_check_SC.csv`), first "
        "answer given before the draft was shown. Not a random sample: the check covered all low- "
        "and medium-confidence drafts, Gemini disagreements and a 10% random sample of the "
        "high-confidence ones, so agreement here is lower than over the whole set.",
        "",
        *HEADER,
        *_table("Plastic-related (yes/no)", owner["relevance"]),
        *_table("Key (relevance and tier)", owner["key"]),
        *_table("Tier, both related", owner["tier"]),
        "",
        "## 3. Reading the numbers",
        "",
        "- The gold labels are AI drafts checked by the owner, and the rules given to the second "
        "reader were refined from the owner's corrections, so section 1 measures how reproducible "
        "the labels are from the written rules by a different model; it is not a fully independent "
        "human double-label.",
        "- Kappa alone misleads at high prevalence (most drawn works are plastic-related); PABAK "
        "and AC1 are reported for that reason (A3 BQ-G5).",
        "",
    ]
    return "\n".join(lines)


def cmd_report(args: argparse.Namespace) -> int:
    text = render_report(
        complete_gold(args.gold),
        read_existing(args.out),
        lc.read_rows(DRAFTS),
        lc.load_checks(CHECKS),
    )
    if args.check:
        current = REPORT.read_text(encoding="utf-8") if REPORT.exists() else ""
        if current != text:
            print(f"stale: {REPORT}", file=sys.stderr)
            return 1
        print("report is current")
        return 0
    REPORT.write_text(text, encoding="utf-8")
    print(f"wrote {REPORT}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("run", "report"))
    parser.add_argument("--gold", type=Path, default=GOLD)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--check", action="store_true", help="report: fail if the file is stale")
    args = parser.parse_args(argv)
    return cmd_run(args) if args.command == "run" else cmd_report(args)


if __name__ == "__main__":
    raise SystemExit(main())
