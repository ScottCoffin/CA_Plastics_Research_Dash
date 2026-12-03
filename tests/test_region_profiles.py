"""GP-2: region author-profile pages are generated from the California page and stay in step."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_region_profiles", ROOT / "scripts" / "build_region_profiles.py"
)
assert SPEC and SPEC.loader
BRP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BRP)


def test_committed_region_profiles_match_the_california_page() -> None:
    assert BRP.main(["--check"]) == 0


def test_profile_stylesheet_matches_the_canonical_brand_tokens() -> None:
    tokens = BRP.TOKENS.read_text(encoding="utf-8")
    css = BRP.render_profile_css(tokens)
    token_css = BRP.render_token_css(tokens)
    assert BRP.PROFILE_CSS.read_text(encoding="utf-8") == css
    assert BRP.PROFILE_TOKENS_CSS.read_text(encoding="utf-8") == token_css
    assert css.count("--pv-ground:") == 0
    assert token_css.count("--pv-ground:") == 1
    assert "SchibstedGrotesk-Variable-latin.woff2" in token_css
    assert "MartianMono-Regular-latin.woff2" in token_css
    assert "https://" not in css
    assert "https://" not in token_css


def test_profile_generator_checks_crlf_token_and_css_copies(tmp_path: Path, monkeypatch) -> None:
    canonical_tokens = BRP.TOKENS.read_text(encoding="utf-8")
    expected_css = BRP.render_profile_css(canonical_tokens)
    expected_token_css = BRP.render_token_css(canonical_tokens)
    tokens = tmp_path / "tokens.css"
    stylesheet = tmp_path / "pv-profile.css"
    token_stylesheet = tmp_path / "pv-tokens.css"
    source = tmp_path / "expert.html"
    tokens.write_bytes(canonical_tokens.replace("\n", "\r\n").encode("utf-8"))
    stylesheet.write_bytes(expected_css.replace("\n", "\r\n").encode("utf-8"))
    token_stylesheet.write_bytes(expected_token_css.replace("\n", "\r\n").encode("utf-8"))
    source.write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(BRP, "ROOT", tmp_path)
    monkeypatch.setattr(BRP, "SOURCE", source)
    monkeypatch.setattr(BRP, "TOKENS", tokens)
    monkeypatch.setattr(BRP, "PROFILE_CSS", stylesheet)
    monkeypatch.setattr(BRP, "PROFILE_TOKENS_CSS", token_stylesheet)
    monkeypatch.setattr(BRP, "REGIONS", ())

    assert BRP.main(["--check"]) == 0


def test_region_copy_reads_its_own_data_folder_only() -> None:
    page = BRP.render(BRP.SOURCE.read_text(encoding="utf-8"), "norway")
    assert "../data/california/" not in page
    assert "../data/" not in page
    assert 'import {regionDataUrl} from "../assets/region-data/atlas.js"' in page
    assert 'fetch(regionDataUrl(path), { cache: "no-cache" })' in page
    assert 'fetchJson("institutions.json")' in page
    assert 'fetchJson("index.json")' in page
    assert "fetchJson(`authors/${encodeURIComponent(raw)}.json`)" in page
    assert 'url.searchParams.delete("regiondata")' not in page
    remote = BRP.render(BRP.SOURCE.read_text(encoding="utf-8"), "norway", "r2")
    assert "Data files for this region are served from data.plastiverse.live." in remote
    assert "Data could not load" in remote
    assert "S.badgesPromise = Promise.resolve(null);" in page
    assert "../assets/pv-profile.css" in page
    assert '@import url("./pv-tokens.css")' in BRP.render_profile_css(
        BRP.TOKENS.read_text(encoding="utf-8")
    )
    assert 'href="../"' in page
    assert "logo_282.webp" in page


def test_region_copy_loads_abstracts_without_changing_california_source() -> None:
    source_bytes = BRP.SOURCE.read_bytes()
    committed_source = subprocess.run(
        ["git", "show", "HEAD:site/california/expert.html"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout
    assert source_bytes == committed_source

    page = BRP.render(source_bytes.decode("utf-8"), "norway")
    assert 'fetchJson("work_text/abstracts.json")' in page
    assert "abstractsPromise = null" in page
    assert "abstracts[work.work_id]" in page
    assert "token !== S.loadToken" in page
    assert "if (filled) renderList();" in page
    assert "Loading abstract…" in page
    assert "loadRegionAbstracts" not in source_bytes.decode("utf-8")


def test_r2_profiles_require_current_author_membership() -> None:
    source = BRP.SOURCE.read_text(encoding="utf-8")
    remote = BRP.render(source, "canada", "r2")
    profile_loader = remote.split("async function loadAuthorProfile(id) {", 1)[1].split(
        "async function route()", 1
    )[0]
    assert 'fetchJson("views/authors_search.json")' in remote
    assert "loadAuthorProfile(raw)" in remote
    assert profile_loader.index("if (!names.has(id)) return null;") < profile_loader.index(
        "return fetchJson"
    )
    assert "loadAuthorProfile" not in BRP.render(source, "norway", "pages")


def test_a_changed_california_page_fails_loudly() -> None:
    with pytest.raises(ValueError):
        BRP.render("<html>no expected markers</html>", "norway")
