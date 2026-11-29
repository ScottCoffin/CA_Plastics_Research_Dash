"""Pure baseline comparison tests; no browser required."""

from scripts.check_a11y import compare_violations


def row(rule_id: str, impact: str, node_count: int) -> dict:
    return {
        "route": "/california/about",
        "viewport": "desktop",
        "rule_id": rule_id,
        "impact": impact,
        "node_count": node_count,
    }


def test_new_serious_violation_fails() -> None:
    assert compare_violations([row("color-contrast", "serious", 2)], []) == [
        row("color-contrast", "serious", 2)
    ]


def test_grown_node_count_fails() -> None:
    assert compare_violations(
        [row("color-contrast", "serious", 3)], [row("color-contrast", "serious", 2)]
    ) == [row("color-contrast", "serious", 3)]


def test_minor_never_fails() -> None:
    assert compare_violations([row("label", "minor", 4)], []) == []


def test_removed_violation_passes() -> None:
    assert compare_violations([], [row("color-contrast", "critical", 2)]) == []
