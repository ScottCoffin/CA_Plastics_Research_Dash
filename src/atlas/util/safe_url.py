"""Validation for public http(s) link targets."""

from __future__ import annotations

import re
from urllib.parse import urlsplit


def safe_http_url(value: object) -> str | None:
    if not isinstance(value, str) or not re.fullmatch(
        r"https?://[^\s<>\"'\\]+", value, re.IGNORECASE
    ):
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return None
    if re.match(r"https?://[^/?#]*@", value, re.IGNORECASE):
        return None
    try:
        parsed = urlsplit(value)
        return (
            value
            if parsed.scheme.lower() in {"http", "https"}
            and parsed.hostname
            and not parsed.username
            and not parsed.password
            else None
        )
    except ValueError:
        return None
