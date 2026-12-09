"""Federal open-call feeds (Grants.gov, EPA, and SERDP-ESTCP)."""

from __future__ import annotations

import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from atlas.ingest.grants.open_calls import is_plastic

GRANTS_API = "https://api.grants.gov/v1/api"
GRANTS_SEARCH = f"{GRANTS_API}/search2"
GRANTS_FETCH = f"{GRANTS_API}/fetchOpportunity"
EPA_URL = "https://www.epa.gov/research-grants/research-funding-opportunities"
SERDP_SITEMAP = "https://serdp-estcp.mil/sitemap/contentsitemapindex.xml"
USER_AGENT = "PlastiverseResearchAtlas/1.0 (public funding research)"
SEARCH_TERMS = (
    "microplastic",
    "nanoplastic",
    "plastic pollution",
    "marine debris",
    "plastic waste",
    "tire wear",
    "PFAS plastic",
)
SCHEMA = "funding-calls-v1"
_DATE_FORMATS = (
    "%m/%d/%Y",
    "%Y-%m-%d",
    "%b %d, %Y",
    "%B %d, %Y",
    "%b %d, %Y %I:%M:%S %p EST",
    "%b %d, %Y %I:%M:%S %p EDT",
)
_NOFO_RE = re.compile(r"\b[A-Z]{2,}(?:-[A-Z0-9]+){2,}\b")
_MONEY_RE = re.compile(r"\$\s*([\d,]+(?:\.\d+)?)")


def _text(value: object) -> str:
    return " ".join(str(value or "").split())


def _iso_date(value: object) -> str | None:
    raw = _text(value)
    if not raw:
        return None
    ordinal = re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", r"\1", raw, flags=re.I)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(ordinal, fmt).date().isoformat()
        except ValueError:
            pass
    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        return None


def _data(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    data = payload.get("data", payload)
    return data if isinstance(data, Mapping) else {}


def parse_search2(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Extract normalized opportunity summaries from a Grants.gov search2 body."""
    data = _data(payload)
    hits = data.get("oppHits", [])
    results = []
    for hit in hits if isinstance(hits, list) else []:
        if not isinstance(hit, Mapping):
            continue
        status = _text(hit.get("oppStatus")).casefold()
        if status not in {"posted", "forecasted"}:
            continue
        results.append(
            {
                "id": _text(hit.get("id")),
                "number": _text(hit.get("number")) or None,
                "title": _text(hit.get("title")),
                "agency_code": _text(hit.get("agencyCode")) or None,
                "agency_name": _text(hit.get("agency")) or None,
                "status": status,
                "open_date": _iso_date(hit.get("openDate")),
                "close_date": _iso_date(hit.get("closeDate")),
            }
        )
    return results


def _plain_html(value: object) -> str:
    class Strip(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self.parts: list[str] = []

        def handle_data(self, data: str) -> None:
            self.parts.append(data)

    parser = Strip()
    parser.feed(str(value or ""))
    return _text(" ".join(parser.parts))


def parse_opportunity(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Extract public opportunity text and funding amounts from a detail response."""
    data = _data(payload)
    synopsis = data.get("synopsis", {})
    synopsis = synopsis if isinstance(synopsis, Mapping) else {}
    ident = _text(data.get("id"))
    desc = _plain_html(synopsis.get("synopsisDesc"))
    amounts = [float(match.replace(",", "")) for match in _MONEY_RE.findall(desc)]
    ceiling = data.get("awardCeiling") or synopsis.get("awardCeiling")
    floor = data.get("awardFloor") or synopsis.get("awardFloor")
    total = data.get("estimatedTotalProgramFunding") or synopsis.get("estimatedTotalProgramFunding")
    ceiling_amount = _amount(ceiling)
    award_count = _amount(synopsis.get("numberOfAwards"))
    close_date = _iso_date(synopsis.get("responseDate") or data.get("closeDate"))
    return {
        "id": ident,
        "synopsis": desc,
        "award_ceiling": ceiling_amount,
        "award_floor": _amount(floor),
        "estimated_total": _amount(total)
        or (ceiling_amount * award_count if ceiling_amount is not None and award_count else None)
        or (max(amounts) if amounts else None),
        "close_date": close_date,
        "url": f"https://www.grants.gov/search-results-detail/{ident}" if ident else None,
    }


def _amount(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace("$", "").replace(",", "").strip())
    except ValueError:
        return None


class _EpaParser(HTMLParser):
    """Capture EPA heading cards and their nearby descriptive text/links."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, Any]] = []
        self.heading_depth = 0
        self.current: dict[str, Any] | None = None
        self.capture_depth = 0
        self.capture_kind = ""
        self.capture: list[str] = []
        self.capture_href: str | None = None
        self.section_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = dict(attrs)
        starting_capture = False
        if tag == "h2":
            self.current = None
        if tag in {"h3", "h4"}:
            self.capture_kind = "title"
            self.capture_depth = 1
            starting_capture = True
            self.capture = []
            self.capture_href = None
            self.heading_depth = 1
        elif tag in {"p", "li"} and self.current:
            self.capture_kind = "blurb"
            self.capture_depth = 1
            starting_capture = True
            self.capture = []
        elif tag == "a" and self.capture_kind and attrs_map.get("href"):
            self.capture_href = attrs_map["href"]
        if self.capture_depth and not starting_capture:
            self.capture_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self.capture_depth:
            self.capture_depth -= 1
            if self.capture_depth == 0:
                value = _text(" ".join(self.capture))
                if self.capture_kind == "title" and value:
                    self.current = {
                        "title": value,
                        "link": None,
                        "number": None,
                        "status_text": "",
                        "blurb": "",
                    }
                    self.items.append(self.current)
                elif self.capture_kind == "blurb" and self.current and value:
                    self.current["blurb"] = _text(self.current["blurb"] + " " + value)
                    if self.capture_href:
                        self.current["link"] = urljoin(EPA_URL, self.capture_href)
                    if not self.current["status_text"] and re.search(
                        r"\b(open|closes?|closed|anticipated|expected|upcoming)\b", value, re.I
                    ):
                        self.current["status_text"] = value
                    number = _NOFO_RE.search(value)
                    if number:
                        self.current["number"] = number.group(0)
                self.capture_kind = ""
                self.capture = []
                self.capture_href = None
        if tag in {"h3", "h4"}:
            self.heading_depth = 0

    def handle_data(self, data: str) -> None:
        if self.capture_depth:
            self.capture.append(data)


def parse_epa_page(html: str) -> list[dict[str, Any]]:
    """Parse EPA listed opportunity cards with only the standard library."""
    parser = _EpaParser()
    parser.feed(html)
    for item in parser.items:
        number = _NOFO_RE.search(item["title"] + " " + item["blurb"])
        item["number"] = number.group(0) if number else None
        item["status_text"] = item["status_text"] or ""
        dates = _dates_in_text(item["status_text"])
        item["open_date"] = dates[0] if dates else None
        item["close_date"] = dates[-1] if len(dates) > 1 else None
    return parser.items


def _dates_in_text(text: str) -> list[str]:
    normalized = re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", r"\1", text, flags=re.I)
    pattern = re.compile(
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+\d{1,2},\s+\d{4}\b",
        re.I,
    )
    return [value for match in pattern.finditer(normalized) if (value := _iso_date(match.group(0)))]


def parse_serdp_sitemap(xml: str) -> list[str]:
    """Return unique solicitation URLs from a SERDP sitemap or sitemap index."""
    root = ET.fromstring(xml)
    urls = []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] == "loc" and node.text:
            url = node.text.strip()
            if "/workwithus/callforproposal" in url:
                urls.append(url)
    return sorted(set(urls))


class _SerdpParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_depth = 0
        self.objective_depth = 0
        self.title_parts: list[str] = []
        self.objective_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = dict(attrs)
        if tag == "title" and not self.title_parts:
            self.title_depth = 1
        elif self.title_depth:
            self.title_depth += 1
        if tag == "div" and attrs_map.get("id") == "sonObjective":
            self.objective_depth = 1
        elif self.objective_depth:
            self.objective_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self.title_depth:
            self.title_depth -= 1
        if self.objective_depth:
            self.objective_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.title_depth:
            self.title_parts.append(data)
        if self.objective_depth:
            self.objective_parts.append(data)


def parse_serdp_solicitation(html: str) -> dict[str, str]:
    """Extract the page title and objective text from a SERDP solicitation."""
    parser = _SerdpParser()
    parser.feed(html)
    title = _text(" ".join(parser.title_parts))
    objective = _text(" ".join(parser.objective_parts))
    return {"title": title, "objective": objective}


def _request(
    url: str,
    *,
    data: bytes | None = None,
    timeout: float = 45,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    with opener(request, timeout=timeout) as response:
        return response.read()


def fetch_search2(
    term: str, *, opener: Callable[..., Any] = urllib.request.urlopen
) -> Mapping[str, Any]:
    body = json.dumps({"keyword": term, "oppStatuses": "forecasted|posted", "rows": 100}).encode()
    return json.loads(_request(GRANTS_SEARCH, data=body, opener=opener))


def fetch_opportunity(
    ident: str, *, opener: Callable[..., Any] = urllib.request.urlopen
) -> Mapping[str, Any]:
    body = json.dumps({"opportunityId": ident}).encode()
    return json.loads(_request(GRANTS_FETCH, data=body, opener=opener))


def fetch_epa(*, opener: Callable[..., Any] = urllib.request.urlopen) -> str:
    return _request(EPA_URL, opener=opener).decode("utf-8", errors="replace")


def fetch_serdp(url: str, *, opener: Callable[..., Any] = urllib.request.urlopen) -> str:
    return _request(url, opener=opener).decode("utf-8", errors="replace")


def _serdp_delay(robots: str) -> float:
    delays = [
        float(m.group(1)) for m in re.finditer(r"(?im)^\s*Crawl-delay:\s*(\d+(?:\.\d+)?)", robots)
    ]
    return max(10.0, max(delays, default=10.0))


def fetch_serdp_pages(
    urls: Sequence[str],
    *,
    max_pages: int,
    robots: str,
    opener: Callable[..., Any] = urllib.request.urlopen,
    sleep: Callable[[float], None] = time.sleep,
) -> list[tuple[str, str]]:
    """Fetch up to max_pages, spacing every request by the robots delay."""
    results = []
    delay = _serdp_delay(robots)
    for url in list(urls)[:max_pages]:
        if results:
            sleep(delay)
        results.append((url, fetch_serdp(url, opener=opener)))
    return results


def classify_text(title: str, synopsis: str, query_config: Mapping[str, Any]) -> bool:
    return is_plastic({"Title": title, "Purpose": synopsis}, query_config)


def _matched_terms(text: str, fallback: str) -> list[str]:
    lowered = text.casefold()
    matches = [term for term in SEARCH_TERMS if term.casefold() in lowered]
    return matches or [fallback]


def _call_id(source: str, key: str) -> str:
    return f"{source}:{key}"


def _status_text(text: str) -> str:
    lowered = text.casefold()
    return (
        "posted"
        if "open" in lowered
        else "anticipated"
        if any(x in lowered for x in ("anticipated", "upcoming", "intent to issue"))
        else "posted"
    )


def build_calls(
    *,
    search_payloads: Sequence[Mapping[str, Any]],
    detail_payloads: Mapping[str, Mapping[str, Any]],
    epa_html: str,
    serdp_pages: Sequence[tuple[str, str]],
    query_config: Mapping[str, Any],
    generated_at: str,
    previous: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build calls from fetched responses; return payload and dropped summaries."""
    previous_seen = {
        c.get("id"): c.get("first_seen")
        for c in (previous or {}).get("calls", [])
        if isinstance(c, Mapping)
    }
    found: dict[str, dict[str, Any]] = {}
    dropped: list[dict[str, Any]] = []
    for response in search_payloads:
        params = _data(response).get("searchParams", {})
        term = _text(params.get("keyword")) if isinstance(params, Mapping) else ""
        for summary in parse_search2(response):
            detail = detail_payloads.get(summary["id"])
            if not detail:
                if not classify_text(summary["title"], summary["title"], query_config):
                    dropped.append({"id": summary["id"], "title": summary["title"]})
                continue
            parsed = parse_opportunity(detail)
            text = summary["title"] + " " + parsed["synopsis"]
            if not classify_text(summary["title"], parsed["synopsis"], query_config):
                dropped.append({"id": summary["id"], "title": summary["title"]})
                continue
            ident = _call_id("grants_gov", summary["id"])
            matched_terms = [term] if term else _matched_terms(text, "Grants.gov keyword search")
            call = _new_call(
                ident,
                "grants_gov",
                summary["agency_name"] or summary["agency_code"] or "Federal agency",
                summary["number"],
                summary["title"],
                summary["status"],
                summary["open_date"],
                parsed["close_date"] or summary["close_date"],
                parsed["award_ceiling"],
                parsed["url"],
                matched_terms,
                previous_seen,
                generated_at,
            )
            if ident in found:
                call["matched_terms"] = sorted(set(found[ident]["matched_terms"] + matched_terms))
            found[ident] = call
    for item in parse_epa_page(epa_html):
        title = item["title"]
        text = title + " " + item["blurb"]
        status_text = item["status_text"] + " " + item["blurb"]
        if "closed" in status_text.casefold() and "open" not in status_text.casefold():
            continue
        if not classify_text(title, text, query_config):
            dropped.append({"id": item.get("number") or title, "title": title})
            continue
        number = item.get("number")
        key = number or re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")
        ident = _call_id("epa_page", key)
        status = _status_text(status_text)
        found[ident] = _new_call(
            ident,
            "epa_page",
            "U.S. Environmental Protection Agency",
            number,
            title,
            status,
            item["open_date"],
            item["close_date"],
            None,
            item["link"] or EPA_URL,
            _matched_terms(text, "EPA Research Funding Opportunities"),
            previous_seen,
            generated_at,
        )
    for url, html in serdp_pages:
        data = parse_serdp_solicitation(html)
        combined_text = data["title"] + " " + data["objective"]
        if not data["title"] or not classify_text(data["title"], data["objective"], query_config):
            dropped.append({"id": url, "title": data["title"] or url})
            continue
        ident = _call_id("serdp", url.rstrip("/").split("id=")[-1])
        found[ident] = _new_call(
            ident,
            "serdp",
            "SERDP-ESTCP",
            None,
            data["title"],
            "anticipated",
            None,
            None,
            None,
            url,
            _matched_terms(combined_text, "SERDP solicitation"),
            previous_seen,
            generated_at,
        )
    # One entry per call: an EPA page or SERDP item whose number Grants.gov already lists is the
    # same call (Grants.gov has the richer record), so keep only the Grants.gov entry.
    grants_numbers = {
        c["number"] for c in found.values() if c["source"] == "grants_gov" and c.get("number")
    }
    calls = sorted(
        (
            c
            for c in found.values()
            if c["source"] == "grants_gov" or c.get("number") not in grants_numbers
        ),
        key=lambda c: (c["close_date"] is None, c["close_date"] or "", c["id"]),
    )
    return {"schema": SCHEMA, "generated_at": generated_at, "calls": calls}, dropped


def _new_call(
    ident: str,
    source: str,
    agency: str,
    number: str | None,
    title: str,
    status: str,
    open_date: str | None,
    close_date: str | None,
    award_ceiling: float | None,
    url: str,
    matched_terms: Sequence[str],
    previous_seen: Mapping[str, Any],
    generated_at: str,
) -> dict[str, Any]:
    return {
        "id": ident,
        "source": source,
        "agency": agency,
        "number": number,
        "title": title,
        "status": status,
        "open_date": open_date,
        "close_date": close_date,
        "award_ceiling": award_ceiling,
        "currency": "USD",
        "url": url,
        "first_seen": previous_seen.get(ident) or generated_at[:10],
        "matched_terms": list(matched_terms),
    }


def check_canaries(
    calls: Sequence[Mapping[str, Any]], canaries: Sequence[Mapping[str, Any]], today: date
) -> list[Mapping[str, Any]]:
    """Return active, unexpired canaries with no matching output call."""
    missing = []
    for canary in canaries:
        if canary.get("status", "active") == "inactive":
            continue
        until = _iso_date(canary.get("until"))
        if until is None or until < today.isoformat():
            continue
        source = canary.get("source")
        number_pattern = canary.get("number_pattern")
        id_pattern = canary.get("id_pattern")
        keywords = [str(word).casefold() for word in canary.get("title_keywords", [])]
        matched = False
        for call in calls:
            if source and call.get("source") != source:
                continue
            fields = " ".join(str(call.get(k) or "") for k in ("id", "number")).casefold()
            title = str(call.get("title") or "").casefold()
            if number_pattern and re.search(str(number_pattern), fields, re.I):
                matched = True
            if id_pattern and re.search(str(id_pattern), fields, re.I):
                matched = True
            if keywords and all(word in title for word in keywords):
                matched = True
            if matched:
                break
        if not matched:
            missing.append(canary)
    return missing


def write_payload(payload: Mapping[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(encode_payload(payload))
    tmp.replace(path)


def encode_payload(payload: Mapping[str, Any]) -> bytes:
    """Serialize output deterministically as UTF-8 JSON with LF and final newline."""
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return text.encode("utf-8")
