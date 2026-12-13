"""Public URL and first-party licence regression checks."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from atlas.build.grants_export import export_row
from atlas.build.monitoring import _public_dataset
from atlas.ingest.grants import open_calls
from atlas.util.safe_url import safe_http_url

ROOT = Path(__file__).resolve().parents[1]
LICENCE = "https://creativecommons.org/licenses/by-nc/4.0/"


@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        "data:text/html,<b>x</b>",
        " https://example.org/",
        "\x01https://example.org/",
        "//host/path",
        '"><img onerror=alert(1)>',
        "https://user:pass@example.org/",
        "https://example.org\\@evil.test/",
    ],
)
def test_unsafe_public_url_is_null(value: str) -> None:
    assert safe_http_url(value) is None


def test_current_public_urls_are_safe() -> None:
    for name, rows in [
        ("site/data/california/grants.json", "rows"),
        ("site/data/california/open_calls.json", "calls"),
        ("site/data/california/monitoring.json", "datasets"),
    ]:
        payload = json.loads((ROOT / name).read_text())
        for row in payload[rows]:
            for key in ("url", "provenance_url"):
                value = row.get(key)
                assert value is None or safe_http_url(value) == value, (name, key, value)
            licence = row.get("publication_license") or {}
            value = licence.get("url")
            assert value is None or safe_http_url(value) == value


def test_public_producers_drop_unsafe_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    assert (
        export_row(
            {"grant_key": "g", "source": "nih", "title": "Grant", "url": "javascript:alert(1)"},
            {},
            {},
        )["url"]
        is None
    )
    dataset = json.loads((ROOT / "site/data/california/monitoring.json").read_text())["datasets"][0]
    dataset.update(url="data:text/html,x", provenance_url="//host/path")
    public = _public_dataset(dataset)
    assert public["url"] is None and public["provenance_url"] is None
    monkeypatch.setattr(open_calls, "is_open", lambda *_: True)
    monkeypatch.setattr(open_calls, "is_plastic", lambda *_: True)
    payload, _ = open_calls.build_payload(
        [{"PortalID": "1", "Title": "Call", "GrantURL": "JaVaScRiPt:alert(1)"}],
        query_config={},
        today=date(2026, 12, 13),
        generated_at="2026-12-13",
    )
    assert payload["calls"][0]["url"] is None


def test_first_party_licence_statements_agree() -> None:
    assert LICENCE in (ROOT / "LICENSE-DATA.md").read_text()
    for name in ["site/llms.txt", "framework/src/about.md", "framework/src/california/about.md"]:
        assert LICENCE in (ROOT / name).read_text()
    for name in ["README.md", ".zenodo.json"]:
        assert "CC BY-NC 4.0" in (ROOT / name).read_text()
    html = (ROOT / "site/index.html").read_text()
    assert f'"license": "{LICENCE}"' in html
    assert '"license": "https://creativecommons.org/licenses/by/4.0/"' not in html
