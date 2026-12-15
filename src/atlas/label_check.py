"""Blind owner check of AI-drafted global gold labels (H39 pilot).

The agent drafts labels for drawn works in ``annotations_global_CL.csv``. The owner first gives
the key answer (plastic relevance and tier) without seeing the draft, then sees the draft and
confirms the remaining fields or writes what to change. Any answer can be changed later (a wrong
click, a change of mind); the first blind answer stays in ``first_key`` and a change after the
draft was shown is flagged, so the agreement rate stays honest.
"""

from __future__ import annotations

import csv
import io
import os
import tempfile
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

KEY_OPTIONS = (
    "not_related",
    "core",
    "chemicals-in-plastics",
    "lifecycle_and_society",
    "adjudicate",
)
KEY_LABELS = {
    "not_related": "Not plastic-related",
    "core": "core",
    "chemicals-in-plastics": "chemicals-in-plastics",
    "lifecycle_and_society": "lifecycle_and_society",
    "adjudicate": "Needs adjudication",
}
CHECK_FIELDS = (
    "work_id",
    "owner_key",
    "first_key",
    "changed_after_reveal",
    "claude_key",
    "rest_ok",
    "fix_note",
    "checked_at",
)
REVIEW_CONFIDENCE = ("low", "medium")
CONFIDENCE_ORDER = {"low": 0, "medium": 1, "high": 2}
HIGH_SAMPLE_SHARE = 0.10


def needs_check(confidence: str, work_id: str, sampled_high: set[str]) -> bool:
    """Owner checks every low and medium label and a random share of the high ones."""
    return confidence in REVIEW_CONFIDENCE or work_id in sampled_high


def claude_key(row: Mapping[str, str]) -> str:
    """The draft's key answer: relevance and tier folded into one value."""
    if row.get("decision_status") == "adjudication_required":
        return "adjudicate"
    if row.get("plastic_related") != "true":
        return "not_related"
    return str(row.get("plastic_tier") or "")


def read_rows(path: Path) -> list[dict[str, str]]:
    if not Path(path).exists():
        return []
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def load_checks(path: Path) -> dict[str, dict[str, str]]:
    """Check rows by work. Rows saved before ``first_key`` existed get it from ``owner_key``."""
    out = {}
    for row in read_rows(path):
        row = {field: row.get(field) or "" for field in CHECK_FIELDS}
        if row["owner_key"] and not row["first_key"]:
            row["first_key"] = row["owner_key"]
        out[row["work_id"]] = row
    return out


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(text.encode("utf-8"))
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def save_check(
    path: Path,
    work_id: str,
    *,
    owner_key: str | None = None,
    claude: str | None = None,
    rest_ok: str | None = None,
    fix_note: str | None = None,
    change: bool = False,
    now: datetime | None = None,
) -> dict[str, str]:
    """Write one work's check row atomically.

    The first answer is the blind one and is kept in ``first_key``. With ``change=True`` the
    current answer can be replaced; the row is then flagged when it differs from the blind
    answer, and "rest is right" must be clicked again because the rest may depend on the tier.
    """
    checks = load_checks(path)
    row = checks.get(work_id) or {field: "" for field in CHECK_FIELDS}
    row["work_id"] = work_id
    if owner_key is not None:
        if owner_key not in KEY_OPTIONS:
            raise ValueError(f"invalid answer: {owner_key!r}")
        if not row.get("owner_key"):
            row["owner_key"] = owner_key
            row["first_key"] = owner_key
        elif change and owner_key != row["owner_key"]:
            row["owner_key"] = owner_key
            row["rest_ok"] = ""
        if row.get("first_key"):
            row["changed_after_reveal"] = "yes" if row["owner_key"] != row["first_key"] else ""
    if claude is not None and not row.get("claude_key"):
        row["claude_key"] = claude
    if rest_ok is not None:
        if rest_ok not in ("yes", "no"):
            raise ValueError(f"invalid rest_ok: {rest_ok!r}")
        row["rest_ok"] = rest_ok
    if fix_note is not None:
        row["fix_note"] = fix_note.strip()
    row["checked_at"] = (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ")
    checks[work_id] = row
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, CHECK_FIELDS, lineterminator="\n")
    writer.writeheader()
    for key in sorted(checks):
        writer.writerow({field: checks[key].get(field, "") for field in CHECK_FIELDS})
    _write_atomic(Path(path), buffer.getvalue())
    return row


def is_done(check: Mapping[str, str] | None) -> bool:
    return bool(check and check.get("owner_key") and check.get("rest_ok"))


def queue(
    labels: Sequence[Mapping[str, str]],
    checks: Mapping[str, Mapping[str, str]],
    view: str,
) -> list[Mapping[str, str]]:
    """Works for a view: 'To check', 'Disagreements' or 'All'.

    'To check' holds the unfinished works marked ``needs_check`` (a missing column means yes),
    least confident first, so the owner can stop at any point having seen the riskiest labels.
    """
    if view == "All":
        return list(labels)
    if view == "Disagreements":
        return [
            row
            for row in labels
            if checks.get(row["work_id"], {}).get("owner_key")
            and checks[row["work_id"]]["owner_key"] != claude_key(row)
        ]
    todo = [
        row
        for row in labels
        if row.get("needs_check", "yes") != "no" and not is_done(checks.get(row["work_id"]))
    ]
    return sorted(todo, key=lambda row: CONFIDENCE_ORDER.get(row.get("confidence", ""), 3))


def merge_gold(
    labels: Sequence[Mapping[str, str]],
    checks: Mapping[str, Mapping[str, str]],
    redrafts: Sequence[Mapping[str, str]],
    fields: Sequence[str],
) -> list[dict[str, str]]:
    """Gold rows for the owner's sheet: the draft, or its redraft where the owner differed.

    The owner's answer wins: a checked work whose final answer differs from the draft needs a
    redraft with that answer, and a redraft must match the owner's answer. Works still flagged
    for a check refuse the merge, so no gold row is written from an unchecked flagged draft.
    """
    fixed = {row["work_id"]: row for row in redrafts}
    out = []
    problems = []
    for row in labels:
        work_id = row["work_id"]
        check = checks.get(work_id, {})
        if row.get("needs_check", "yes") != "no" and not is_done(check):
            problems.append(f"{work_id}: flagged for a check that is not done")
            continue
        chosen = fixed.get(work_id, row)
        owner = check.get("owner_key")
        if owner and claude_key(chosen) != owner:
            problems.append(f"{work_id}: owner said {owner}, label says {claude_key(chosen)}")
            continue
        out.append({field: chosen.get(field, "") for field in fields})
    if problems:
        raise ValueError("cannot merge:\n" + "\n".join(problems))
    return out


def agreement(
    labels: Sequence[Mapping[str, str]], checks: Mapping[str, Mapping[str, str]]
) -> dict[str, int]:
    """Counts over answered works: blind and final key matches, changes, 'rest is right'."""
    answered = [row for row in labels if checks.get(row["work_id"], {}).get("owner_key")]
    key_match = sum(checks[row["work_id"]]["owner_key"] == claude_key(row) for row in answered)
    blind_match = sum(
        (checks[row["work_id"]].get("first_key") or checks[row["work_id"]]["owner_key"])
        == claude_key(row)
        for row in answered
    )
    changed = sum(checks[row["work_id"]].get("changed_after_reveal") == "yes" for row in answered)
    rest_ok = sum(checks[row["work_id"]].get("rest_ok") == "yes" for row in answered)
    return {
        "total": len(labels),
        "answered": len(answered),
        "key_match": key_match,
        "blind_match": blind_match,
        "changed": changed,
        "rest_ok": rest_ok,
    }
