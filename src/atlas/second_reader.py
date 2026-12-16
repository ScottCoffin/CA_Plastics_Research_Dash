"""Blind second reader for the global gold set (BQ-G5, A3 section 4, A3-D6).

The global gold labels were drafted by Claude and checked by the owner
(ADR-H39-AI-DRAFT-2026-12-15), so a Claude second reader would partly re-read its own drafts.
The second reader is therefore a
different model (Gemini, through the ``agy`` CLI), run blind on a seeded random 20% of the complete
gold rows. It answers per-criterion yes/no questions with a short reason; the key label is derived
from the answers by fixed rules, never asked for directly. Output is parsed strictly: an item with
a missing or invalid field is re-asked, at most ``MAX_ATTEMPTS`` times in all, and is then recorded
as ``extraction_error`` and counted in the report, never dropped.

Pure logic here; the CLI is ``scripts/bq_second_reader.py``. Reasons may quote abstracts, so they
are never written to committed files.
"""

from __future__ import annotations

import json
import random
from collections import Counter
from collections.abc import Callable, Hashable, Mapping, Sequence
from typing import Any

from atlas import agreement as ag

SAMPLE_SHARE = 0.20
SAMPLE_SEED = 20261216
MAX_ATTEMPTS = 5
BATCH_SIZE = 14
ABSTRACT_CHARS = 6000
CRITERIA = (
    "plastic_subject",
    "pollution_framed",
    "chemicals_framed",
    "material_or_waste_framed",
    "cannot_decide",
)
KEYS = ("not_related", "core", "chemicals-in-plastics", "lifecycle_and_society", "adjudicate")
TIERS = ("core", "chemicals-in-plastics", "lifecycle_and_society")
OUTPUT_FIELDS = ("work_id", *CRITERIA, "second_key", "status", "attempts", "model", "run_at")

QUESTIONS = {
    "plastic_subject": (
        "Is plastic (plastics, microplastics, nanoplastics, plastic litter or waste, bioplastics, "
        "plastic additives, plastic policy) a subject of the work? Answer no for other senses of "
        "the word (metal microplasticity, phenotypic plasticity, leaf or poultry litter), for "
        "plastics named only in a passing list of many topics, for polymer science or composite "
        "materials engineering that only mentions recycling, for waste policy about non-plastic "
        "products (for example tobacco EPR), and for records with only keywords."
    ),
    "pollution_framed": (
        "Is plastic pollution the framed problem: plastic litter or debris, micro- or nanoplastics "
        "in the environment or organisms, exposure or toxicity, occurrence, methods to measure "
        "plastic pollution, or policy and treaties on plastic pollution? Micro- and nanoparticles "
        "in a plastics study count. An editorial notice follows its subject paper."
    ),
    "chemicals_framed": (
        "Is the framed problem chemical additives in or released from plastics (for example BPA "
        "leaching from polycarbonate or phthalates from foam), even as a side point? Waste "
        "management papers that only mention additives in plastic waste are no."
    ),
    "material_or_waste_framed": (
        "Are plastics treated as a material, product, waste stream or policy object: recycling, "
        "upcycling, degradation by microbes or catalysts, bioplastics and biodegradable "
        "alternatives, bag bans, waste collection and management, EPR covering plastic packaging "
        "or e-waste, waste trade?"
    ),
    "cannot_decide": (
        "Is it impossible to decide from the text (for example no abstract and a title that does "
        "not say what the work is about)? If the title and abstract do not match, judge the "
        "abstract."
    ),
}


def sample_ids(complete_ids: Sequence[str], *, share: float = SAMPLE_SHARE) -> list[str]:
    """Seeded simple random sample of round(share * n) work ids, returned sorted."""
    ids = sorted(set(complete_ids))
    size = round(share * len(ids))
    return sorted(random.Random(SAMPLE_SEED).sample(ids, size))


def derive_key(answers: Mapping[str, bool]) -> str:
    """The key label from the criterion answers (fixed precedence, guide_v3 tie-break)."""
    if answers["cannot_decide"]:
        return "adjudicate"
    if not answers["plastic_subject"]:
        return "not_related"
    if answers["pollution_framed"]:
        return "core"
    if answers["chemicals_framed"]:
        return "chemicals-in-plastics"
    if answers["material_or_waste_framed"]:
        return "lifecycle_and_society"
    return "not_related"


def gold_key(row: Mapping[str, str]) -> str:
    if row.get("decision_status") == "adjudication_required":
        return "adjudicate"
    if row.get("plastic_related") != "true":
        return "not_related"
    return str(row.get("plastic_tier") or "")


def build_prompt(items: Sequence[Mapping[str, str]]) -> str:
    """Prompt for one batch: the questions, then the works as JSON (id, title, abstract)."""
    lines = [
        "You are an independent second annotator. Do not run shell commands, use tools or edit "
        "files; answer from the text below only.",
        "For every work answer each question with true or false and give a one-sentence reason.",
        "Questions:",
    ]
    lines += [f"- {name}: {text}" for name, text in QUESTIONS.items()]
    works = [
        {
            "id": item["work_id"],
            "title": item.get("title") or "",
            "abstract": (item.get("abstract") or "")[:ABSTRACT_CHARS],
        }
        for item in items
    ]
    lines.append("Works (JSON):")
    lines.append(json.dumps(works, ensure_ascii=False))
    return "\n".join(lines)


def output_schema() -> dict[str, Any]:
    props: dict[str, Any] = {"id": {"type": "string"}, "reason": {"type": "string"}}
    props.update({name: {"type": "boolean"} for name in CRITERIA})
    return {
        "type": "object",
        "properties": {
            "labels": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": props,
                    "required": ["id", *CRITERIA, "reason"],
                },
            }
        },
        "required": ["labels"],
    }


def parse_items(payload: Any, wanted: set[str]) -> dict[str, dict[str, bool]]:
    """Strictly parsed answers by work id; anything malformed, unknown or duplicated is left out."""
    out: dict[str, dict[str, bool]] = {}
    seen: Counter[str] = Counter()
    labels = payload.get("labels") if isinstance(payload, dict) else None
    if not isinstance(labels, list):
        return out
    for item in labels:
        if not isinstance(item, dict):
            continue
        work_id = item.get("id")
        if not isinstance(work_id, str) or work_id not in wanted:
            continue
        seen[work_id] += 1
        answers = {name: item.get(name) for name in CRITERIA}
        if all(isinstance(value, bool) for value in answers.values()):
            out[work_id] = {name: bool(value) for name, value in answers.items()}
    return {work_id: answers for work_id, answers in out.items() if seen[work_id] == 1}


Runner = Callable[[str, dict[str, Any]], Any]


def read_all(
    works: Sequence[Mapping[str, str]],
    runner: Runner,
    *,
    batch_size: int = BATCH_SIZE,
    max_attempts: int = MAX_ATTEMPTS,
) -> dict[str, dict[str, Any]]:
    """Run the reader in batches; re-ask only the unparsed items, at most ``max_attempts`` times.

    ``runner(prompt, schema)`` returns the parsed structured output, or raises / returns None on a
    failed call (counted as an attempt). Each result row has the answers, ``second_key``,
    ``status`` (``ok`` or ``extraction_error``) and ``attempts``.
    """
    by_id = {str(work["work_id"]): work for work in works}
    pending = list(by_id)
    attempts: Counter[str] = Counter()
    results: dict[str, dict[str, Any]] = {}
    schema = output_schema()
    while pending:
        batch, pending = pending[:batch_size], pending[batch_size:]
        for work_id in batch:
            attempts[work_id] += 1
        try:
            payload = runner(build_prompt([by_id[w] for w in batch]), schema)
        except Exception:  # noqa: BLE001 - a failed call is an attempt, never fatal
            payload = None
        parsed = parse_items(payload, set(batch))
        for work_id in batch:
            if work_id in parsed:
                answers = parsed[work_id]
                results[work_id] = {
                    **answers,
                    "second_key": derive_key(answers),
                    "status": "ok",
                    "attempts": attempts[work_id],
                }
            elif attempts[work_id] >= max_attempts:
                results[work_id] = {
                    **{name: None for name in CRITERIA},
                    "second_key": "",
                    "status": "extraction_error",
                    "attempts": attempts[work_id],
                }
            else:
                pending.append(work_id)
    return results


def cohen_kappa(a: Sequence[Hashable], b: Sequence[Hashable]) -> float | None:
    """Unweighted Cohen's kappa for nominal labels (None when undefined)."""
    n = len(a)
    if n == 0 or n != len(b):
        return None
    p_o = sum(x == y for x, y in zip(a, b, strict=True)) / n
    left, right = Counter(a), Counter(b)
    p_e = sum(left[c] * right[c] for c in set(left) | set(right)) / (n * n)
    if p_e == 1:
        return None
    return (p_o - p_e) / (1 - p_e)


def _stats(a: list[str], b: list[str], categories: Sequence[str]) -> dict[str, Any]:
    def interval(fn: Callable[[list[Hashable], list[Hashable]], float | None]) -> Any:
        return ag.bootstrap_interval(fn, a, b)

    def kappa(x: list[Hashable], y: list[Hashable]) -> float | None:
        return cohen_kappa(x, y)

    def pabak(x: list[Hashable], y: list[Hashable]) -> float | None:
        return ag.pabak(x, y, categories)

    def ac1(x: list[Hashable], y: list[Hashable]) -> float | None:
        return ag.gwet_ac1(x, y, categories)

    agree = sum(x == y for x, y in zip(a, b, strict=True))
    return {
        "n": len(a),
        "agree": agree,
        "observed": ag.observed_agreement(a, b),
        "observed_ci": ag.wilson_interval(agree, len(a)) if a else (None, None),
        "kappa": cohen_kappa(a, b),
        "kappa_ci": interval(kappa),
        "pabak": ag.pabak(a, b, categories),
        "pabak_ci": interval(pabak),
        "ac1": ag.gwet_ac1(a, b, categories),
        "ac1_ci": interval(ac1),
        "prevalence": ag.prevalence(a, b),
    }


def agreement_report(pairs: Sequence[tuple[str, str]]) -> dict[str, Any]:
    """Statistics for (gold key, second key) pairs: relevance, key and tier among related pairs.

    Pairs where either side is ``adjudicate`` are left out of the statistics and counted.
    """
    decided = [(g, s) for g, s in pairs if g != "adjudicate" and s != "adjudicate"]
    rel_a = ["yes" if g != "not_related" else "no" for g, _ in decided]
    rel_b = ["yes" if s != "not_related" else "no" for _, s in decided]
    keys = [k for k in KEYS if k != "adjudicate"]
    tiers = [(g, s) for g, s in decided if g in TIERS and s in TIERS]
    return {
        "pairs": len(pairs),
        "adjudicate_left_out": len(pairs) - len(decided),
        "relevance": _stats(rel_a, rel_b, ("yes", "no")),
        "key": _stats([g for g, _ in decided], [s for _, s in decided], keys),
        "tier": _stats([g for g, _ in tiers], [s for _, s in tiers], TIERS),
        "confusion": Counter(f"{g} -> {s}" for g, s in pairs if g != s),
    }
