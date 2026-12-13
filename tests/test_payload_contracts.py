from __future__ import annotations

import json

from atlas.payload_contracts import check_tree, validate_payload

FAMILY = "global explore"
GOOD = {
    "schema_version": "global-explore-v1",
    "grid": {},
    "countries": [{"iso": "US"}],
    "california": {},
    "totals": {},
    "trend_world": {},
    "sample": {},
}


def test_good_payload_passes():
    assert validate_payload(FAMILY, GOOD) == ([], [])


def test_missing_key_fails():
    errors, _ = validate_payload(
        FAMILY, {key: value for key, value in GOOD.items() if key != "grid"}
    )
    assert "missing required key: grid" in errors


def test_wrong_type_fails():
    errors, _ = validate_payload(FAMILY, {**GOOD, "countries": {}})
    assert "countries must be list" in errors


def test_wrong_marker_fails():
    errors, _ = validate_payload(FAMILY, {**GOOD, "schema_version": "wrong"})
    assert any("schema_version" in error for error in errors)


def test_missing_marker_warns():
    errors, warnings = validate_payload(
        FAMILY, {key: value for key, value in GOOD.items() if key != "schema_version"}
    )
    assert errors == []
    assert warnings == ["marker missing: schema_version"]


def test_truncated_file_fails_tree_check(tmp_path):
    path = tmp_path / "global" / "explore.json"
    path.parent.mkdir()
    path.write_text('{"schema_version":', encoding="utf-8")
    errors, _ = check_tree(tmp_path)
    assert any("invalid or truncated JSON" in error for error in errors)


def test_tree_accepts_valid_file(tmp_path):
    path = tmp_path / "global" / "explore.json"
    path.parent.mkdir()
    path.write_text(json.dumps(GOOD), encoding="utf-8")
    errors, _ = check_tree(tmp_path)
    assert errors == []
