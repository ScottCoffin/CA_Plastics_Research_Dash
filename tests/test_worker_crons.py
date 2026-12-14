"""The Worker's cron triggers: Cloudflare counts weekdays from 1 = Sunday, so names only."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_weekday_crons_use_names_and_match_the_handler():
    config = tomllib.loads((ROOT / "worker/wrangler.toml").read_text(encoding="utf-8"))
    crons = config["triggers"]["crons"]
    for cron in crons:
        assert not re.search(r"\d", cron.split()[4]), cron
    handled = re.findall(
        r'controller\.cron === "([^"]+)"', (ROOT / "worker/src/index.ts").read_text()
    )
    # A trigger that no branch names runs the nightly cleanup, so only that one may be unhandled.
    assert set(handled) == set(crons) - {"17 3 * * *"}
    assert "41 * * * MON,TUE" in handled
