"""Scrub public enrichment text of email and clear telephone contacts.

Postal addresses are not detected or removed here.
"""

from __future__ import annotations

import html
import re

MARKER = "[email removed]"
EMAIL_RE = re.compile(r"(?i)[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
_DOT = r"(?:\s*\[dot\]\s*|\s*\(dot\)\s*|\s+dot\s+)"
# "[at]" and "(at)" are always obfuscation. A plain " at " counts only when the domain is
# written like a domain: with an obfuscated dot ("example dot org") or with dots and no spaces
# ("example.org"). A sentence such as "works at Stanford. She" is left alone.
OBFUSCATED_EMAIL_RE = re.compile(
    r"(?i)\b[a-z0-9._%+-]+\s*(?:\[at\]|\(at\))\s*[a-z0-9-]+(?:(?:" + _DOT + r"|\.)[a-z0-9-]+)+\b"
    r"|\b[a-z0-9._%+-]+\s+at\s+[a-z0-9-]+(?:" + _DOT + r"[a-z0-9-]+)+\b"
    r"|\b[a-z0-9._%+-]+\s+at\s+[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,6}\b(?!\.?[a-z0-9])"
)
# International numbers start with "+". An "(area) 555-0123" number needs the 3-4 then 4 digit
# shape, and a year in the parentheses is not an area code, so "(2015) 2016-2020" stays.
PHONE_RE = re.compile(
    r"(?<![\w/])(?:\+\d{1,3}[\s.-]?(?:\(\d{1,5}\)[\s.-]?)?\d{1,4}(?:[\s.-]?\d{2,4}){2,4}"
    r"|\((?!(?:19|20)\d{2}\))\d{2,5}\)\s?\d{3,4}[\s.-]\d{4})(?![\w/])"
)
LABELED_PHONE_RE = re.compile(
    r"(?i)\b(?:tel(?:ephone)?|phone|fax|mobile)\s*:?\s*(?:\+?\d|\(\d)[\d\s().-]{5,}\d(?![\w/])"
)


def redact_contacts(text: str) -> str:
    """Replace email addresses and unambiguous phone numbers with one marker."""
    clean = html.unescape(text)
    clean = EMAIL_RE.sub(MARKER, clean)
    clean = OBFUSCATED_EMAIL_RE.sub(MARKER, clean)

    def redact_phone(match: re.Match[str]) -> str:
        return MARKER if len(re.findall(r"\d", match.group())) >= 7 else match.group()

    clean = LABELED_PHONE_RE.sub(redact_phone, clean)
    return PHONE_RE.sub(redact_phone, clean)
