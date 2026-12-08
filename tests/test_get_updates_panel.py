"""The California About page points readers to the site-wide updates page."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "framework"
ABOUT = (FRAMEWORK / "src" / "california" / "about.md").read_text(encoding="utf-8")
GLOBAL_ABOUT = (FRAMEWORK / "src" / "about.md").read_text(encoding="utf-8")
CONFIG = (FRAMEWORK / "observablehq.config.js").read_text(encoding="utf-8")
LANDING = (FRAMEWORK / "src" / "index.md").read_text(encoding="utf-8")


def test_california_about_points_to_site_wide_updates_and_keeps_legacy_subscriptions() -> None:
    start = ABOUT.index('aria-labelledby="get-updates"')
    section = ABOUT[start : ABOUT.index('aria-labelledby="how-works-are-screened"')]
    assert "Research updates now live on one page for the whole site." in section
    assert "Choose topics, places, people and journals" in section
    assert 'href="../updates?place=california"' in section
    assert "https://plastiverse.live/feed.xml" in section
    assert "plastiverse-california" in section
    assert "navigator.clipboard" not in ABOUT


def test_global_about_explains_and_loads_the_global_flow() -> None:
    flow_section = GLOBAL_ABOUT[
        GLOBAL_ABOUT.index('aria-labelledby="how-works-get-in"') : GLOBAL_ABOUT.index(
            'aria-labelledby="data-and-licences"'
        )
    ]
    assert "How works get into the evidence map" in flow_section
    assert 'id="global-about-flow"' in flow_section
    assert "./california/about#how-works-are-screened" in flow_section
    assert 'globalDataUrl("flow.json")' in GLOBAL_ABOUT
    mount = 'mountGlobalFlow(document.getElementById("global-about-flow"), globalFlow)'
    assert mount in GLOBAL_ABOUT
    assert "components/about.css" in GLOBAL_ABOUT


def test_site_navigation_and_footers_point_to_the_shared_updates_page() -> None:
    assert 'href="./updates">Get updates</a>' in CONFIG
    assert "./california/about#get-updates" not in CONFIG
    assert 'href="./#updates"' not in CONFIG
    assert 'href="./updates">choose topics, places, people and journals</a>' in LANDING
    assert 'href="./feed.xml"' not in LANDING
    assert "ntfy.sh/plastiverse-california" not in LANDING
