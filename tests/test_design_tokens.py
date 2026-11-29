from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_design_tokens", ROOT / "scripts" / "check_design_tokens.py"
)
assert SPEC is not None and SPEC.loader is not None
check_design_tokens = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_design_tokens)


# The live baselines are all 0 since VD-17, so the mechanism tests use their own baseline.
MECHANISM_BASELINE = {"style.css": (1, frozenset({"#0b3d31"}))}


def test_token_stylesheet_is_excluded_from_the_literal_ratchet() -> None:
    count, problems = check_design_tokens.audit_stylesheets(
        {
            "style.css": ".facet { color: #0b3d31; }",
            "design/tokens.css": ":root { --atlas-ink: #abcdef; }",
        },
        baseline=MECHANISM_BASELINE,
        max_total=292,
    )

    assert count == 1
    assert problems == []


def test_generated_asset_token_values_are_excluded_but_authored_asset_css_is_checked() -> None:
    count, problems = check_design_tokens.audit_stylesheets(
        {
            "site/assets/pv-tokens.css": ":root { --pv-ink: #17263d; }",
            "site/assets/region_shell.css": ".shell { color: #17263d; }",
        }
    )

    assert count == 1
    assert any("site/assets/region_shell.css" in problem for problem in problems)


def test_checker_rejects_new_colours_outside_tokens() -> None:
    _, problems = check_design_tokens.audit_stylesheets(
        {"style.css": ".facet { color: #0b3d31; background: #abcdef; }"},
        baseline=MECHANISM_BASELINE,
        max_total=292,
    )

    assert any("new unapproved hex colours: #abcdef" in problem for problem in problems)


def test_checker_rejects_more_uses_than_the_file_baseline() -> None:
    _, problems = check_design_tokens.audit_stylesheets(
        {"style.css": ".facet { color: #0b3d31; border-color: #0b3d31; }"},
        baseline=MECHANISM_BASELINE,
        max_total=292,
    )

    assert any("2 hex uses exceeds baseline 1" in problem for problem in problems)


def test_checker_rejects_hex_colours_in_new_stylesheets() -> None:
    _, problems = check_design_tokens.audit_stylesheets(
        {"components/new.css": ".new { color: #123456; }"}
    )

    assert any("has no VD-1 baseline" in problem for problem in problems)


def test_checker_enforces_the_global_ceiling() -> None:
    baseline = {"sample.css": (2, frozenset({"#000", "#fff"}))}
    _, problems = check_design_tokens.audit_stylesheets(
        {"sample.css": ".a { color: #000; background: #fff; }"},
        baseline=baseline,
        max_total=1,
    )

    assert any("2 authored CSS hex uses exceeds limit 1" in problem for problem in problems)


def test_tokens_are_imported_after_theme_and_running_links_stay_underlined() -> None:
    style = (ROOT / "framework" / "src" / "style.css").read_text(encoding="utf-8")
    tokens = (ROOT / "framework" / "src" / "design" / "tokens.css").read_text(encoding="utf-8")

    assert style.index('url("observablehq:theme-air.css")') < style.index(
        'url("./design/tokens.css")'
    )
    assert "#observablehq-main p a" in style
    assert "text-decoration: underline;" in style
    assert "--theme-foreground-focus: var(--atlas-brand);" in tokens
    assert "--theme-foreground-muted: var(--atlas-muted);" in tokens


def test_required_sequential_ramp_is_centralized_in_tokens() -> None:
    tokens = (ROOT / "framework" / "src" / "design" / "tokens.css").read_text(encoding="utf-8")
    expected = {
        "--seq-100": "#e9f1ef",
        "--seq-200": "#c5eadf",
        "--seq-300": "#86a9bf",
        "--seq-400": "#436487",
        "--seq-500": "#2d4462",
        "--seq-600": "#17263d",
        "--seq-700": "#000000",
    }

    for name, value in expected.items():
        assert f"{name}: {value};" in tokens


def test_async_foundation_surfaces_reserve_viewport_space() -> None:
    style = (ROOT / "framework" / "src" / "style.css").read_text(encoding="utf-8")
    institution = (ROOT / "framework" / "src" / "components" / "institution.css").read_text(
        encoding="utf-8"
    )

    assert ".atlas-stats { min-height: 10rem; }" in style
    assert ".atlas-stats { min-height: 31rem; }" in style
    assert "min-height: calc(100vh - 6rem);" in institution


def test_policy_timeline_reserves_successful_payload_height() -> None:
    policy = (ROOT / "framework" / "src" / "components" / "policy.css").read_text(encoding="utf-8")

    # Re-measured 2026-11-17 after the Policy text went full width.
    for value in ("56rem", "63rem", "75rem", "86rem", "110rem", "137rem"):
        assert f"min-height: {value};" in policy


def test_shared_pv_faces_are_self_hosted_once() -> None:
    tokens = (ROOT / "framework" / "src" / "design" / "tokens.css").read_text(encoding="utf-8")
    config = (ROOT / "framework" / "observablehq.config.js").read_text(encoding="utf-8")
    shell = (ROOT / "site" / "assets" / "region_shell.css").read_text(encoding="utf-8")
    fonts = ROOT / "site" / "assets" / "fonts"

    assert config.count("@font-face {") == 2
    assert config.count('font-family: "Schibsted Grotesk";') == 1
    assert config.count('font-family: "Martian Mono";') == 1
    assert 'url("./assets/fonts/SchibstedGrotesk-Variable-latin.woff2") format("woff2")' in config
    assert 'url("./assets/fonts/MartianMono-Regular-latin.woff2") format("woff2")' in config
    assert "font-display: swap;" in config
    assert "Barlow" not in config
    assert "@font-face" not in shell
    assert "fonts.googleapis.com" not in f"{config}\n{tokens}"
    assert "fonts.gstatic.com" not in f"{config}\n{tokens}"
    assert (fonts / "SchibstedGrotesk-Variable-latin.woff2").is_file()
    assert (fonts / "MartianMono-Regular-latin.woff2").is_file()
    combined_bytes = (fonts / "SchibstedGrotesk-Variable-latin.woff2").stat().st_size + (
        fonts / "MartianMono-Regular-latin.woff2"
    ).stat().st_size
    assert combined_bytes <= 60 * 1024
    assert "--atlas-font-display: var(--pv-sans);" in tokens
    assert "--atlas-font-body: var(--pv-sans);" in tokens
    assert "--atlas-font-mono: var(--pv-mono);" in tokens
    assert "Palatino Linotype" not in tokens
    assert "Times New Roman" not in tokens
    assert 'rel="preload"' not in config
    assert 'rel="icon"' in config
    assert "Archivo-Variable-latin.woff2" not in config
    for path in (
        ROOT / "framework/src/index.md",
        ROOT / "framework/src/explore.md",
        ROOT / "framework/src/groups.md",
        ROOT / "framework/src/quality.md",
        ROOT / "framework/region_templates/index.md",
    ):
        assert "@font-face" not in path.read_text(encoding="utf-8")
    assert not (ROOT / "framework" / "src" / "assets" / "fonts").exists()


def test_type_scale_and_surface_tokens_are_applied() -> None:
    tokens = (ROOT / "framework" / "src" / "design" / "tokens.css").read_text(encoding="utf-8")
    style = (ROOT / "framework" / "src" / "style.css").read_text(encoding="utf-8")
    expected = {
        "--atlas-type-page-size": "clamp(2.16rem, 1.68rem + 1.68vw, 2.88rem)",
        "--atlas-type-section-size": "1.58rem",
        "--atlas-type-subsection-size": "1.3rem",
        "--atlas-type-eyebrow-size": "0.75rem",
        "--atlas-type-body-size": "1rem",
        "--atlas-type-small-size": "0.875rem",
        "--atlas-type-caption-size": "0.82rem",
        "--atlas-type-stat-size": "2rem",
        "--atlas-type-table-size": "0.9rem",
        "--atlas-type-id-size": "0.82rem",
    }

    for name, value in expected.items():
        assert f"{name}: {value};" in tokens
    assert "font: 400 var(--atlas-type-body-size) / 1.6 var(--atlas-font-body);" in tokens
    assert "font-size: var(--atlas-type-page-size);" in tokens
    assert "font-weight: 650;" in tokens
    assert "font-size: var(--atlas-type-eyebrow-size);" in tokens
    assert "line-height: 1.2;" in tokens
    assert "font-size: var(--atlas-type-caption-size);" in tokens
    assert "background-color: var(--atlas-page);" in tokens
    assert "--atlas-page: #f6f8f9;" in tokens
    assert "--atlas-surface: #f6f8f9;" in tokens
    assert ".card { background-color: var(--atlas-surface); }" in style
    assert "background-color: var(--atlas-surface);" in style
    assert "--theme-background: var(--atlas-page);" in tokens
    assert "--theme-background-alt: var(--atlas-surface);" in tokens
    assert "#observablehq-main p { max-width: 70ch; }" in style
    assert "prefers-reduced-motion: reduce" in style
    assert "transition: none !important;" in style
    assert "animation: none !important;" in style
