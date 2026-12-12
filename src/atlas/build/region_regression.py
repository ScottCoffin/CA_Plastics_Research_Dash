"""Pure summaries and regression checks for generated region data."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

METRIC_FIELDS = ("first_pub_year", "early_career", "h_index", "m_quotient", "cited_by_count")


@dataclass(frozen=True)
class RegionRegressionLimits:
    works_loss_share: float = 0.05
    works_loss_minimum: int = 20
    authors_loss_share: float = 0.05
    authors_loss_minimum: int = 20
    metric_loss_share: float = 0.02
    metric_loss_minimum: int = 2
    corpus_loss_share: float = 0.01


DEFAULT_LIMITS = RegionRegressionLimits()


def _nonnull(value: object) -> bool:
    return value is not None


def summarize_region(
    index: dict, region: dict | None, author_files: Iterable[dict] | None
) -> dict[str, int]:
    """Return works/authors and non-null field coverage counts for a region."""
    authors = index.get("authors") or []
    author_rows = [row for row in authors if isinstance(row, dict)]
    stats = (region or {}).get("stats") or {}
    works = stats.get("works_total", 0)
    summary = {
        "works": works if isinstance(works, int) and not isinstance(works, bool) else 0,
        "authors": len(author_rows),
    }
    summary.update(
        {field: sum(_nonnull(row.get(field)) for row in author_rows) for field in METRIC_FIELDS}
    )
    if author_files is not None:
        files = list(author_files)
        summary["citations_by_year"] = sum(
            bool((entry.get("author") or {}).get("citations_by_year"))
            for entry in files
            if isinstance(entry, dict)
        )
    return summary


def compare(
    before: dict[str, int] | None,
    after: dict[str, int] | None,
    limits: RegionRegressionLimits = DEFAULT_LIMITS,
) -> list[dict]:
    """Compare two summaries, returning findings as plain dictionaries."""
    if before is None:
        return []
    if after is None:
        return [{"slug": "", "field": "missing_slug", "before": 1, "after": 0, "limit": 0}]
    findings = []

    def add(field: str, old: int | float, new: int | float, limit: int | float) -> None:
        findings.append({"slug": "", "field": field, "before": old, "after": new, "limit": limit})

    old_works, new_works = before.get("works", 0), after.get("works", 0)
    if old_works > 0 and new_works == 0:
        add("works", old_works, new_works, "must remain positive")
    elif (
        old_works - new_works > limits.works_loss_minimum
        and (old_works - new_works) / old_works > limits.works_loss_share
    ):
        add(
            "works",
            old_works,
            new_works,
            f"loss > {limits.works_loss_share:.0%} and > {limits.works_loss_minimum}",
        )

    old_authors, new_authors = before.get("authors", 0), after.get("authors", 0)
    loss = old_authors - new_authors
    if (
        old_authors > 0
        and loss > limits.authors_loss_minimum
        and loss / old_authors > limits.authors_loss_share
    ):
        add(
            "authors",
            old_authors,
            new_authors,
            f"loss > {limits.authors_loss_share:.0%} and > {limits.authors_loss_minimum}",
        )

    for field in METRIC_FIELDS + ("citations_by_year",):
        if field not in before or field not in after:
            continue
        old_count, new_count = before[field], after[field]
        # Counts, not shares: new authors join without career data until the daily author job
        # reaches them, which lowers the share although nothing is lost. An author who left takes
        # their values along; the author limit above judges that.
        allowed = max(
            limits.metric_loss_share * old_count,
            limits.metric_loss_minimum,
            old_authors - new_authors,
        )
        if old_count > 0 and new_count == 0:
            add(field, old_count, new_count, "must remain positive")
        elif old_count - new_count > allowed:
            add(field, old_count, new_count, f"values lost > {limits.metric_loss_share:.0%}")
    return findings
