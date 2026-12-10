"""Accessibility audit route and baseline tests; no browser required."""

from scripts.check_a11y import (
    BASELINE,
    VIEWPORTS,
    compare_violations,
    optional_page_routes,
    read_baseline,
)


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


def test_optional_routes_follow_existing_page_sources(tmp_path) -> None:
    framework_src = tmp_path / "framework" / "src"
    (framework_src / "updates").mkdir(parents=True)
    (framework_src / "[scope]").mkdir()
    (framework_src / "funding.md").touch()
    (framework_src / "updates" / "manage.md").touch()
    (framework_src / "[scope]" / "index.md").touch()

    assert optional_page_routes(framework_src) == ["/funding", "/updates/manage"]
    assert optional_page_routes(tmp_path / "missing") == []


def test_three_viewports_and_empty_baseline_remain_valid() -> None:
    assert list(VIEWPORTS) == ["desktop", "tablet", "mobile"]
    assert VIEWPORTS["tablet"] == {"width": 1024, "height": 768}
    assert read_baseline(BASELINE)["entries"] == []
