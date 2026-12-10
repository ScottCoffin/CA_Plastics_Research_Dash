"""Public enrichment contact scrubber regression cases."""

import pytest

from atlas.ingest.contact_scrub import MARKER, redact_contacts


@pytest.mark.parametrize(
    "value",
    [
        "jane.doe@example.org",
        "jane.doe&#64;example.org",
        "jane.doe&#x40;example.org",
        "jane [at] example [dot] org",
        "jane (at) example (dot) org",
        "jane at example dot org",
        "jane at example.org",
        "+1 415 555 0123",
        "(415) 555-0123",
        "Tel: 415-555-0123",
        "Phone (415) 555-0123",
        "Fax: 415 555 0123",
        "Mobile: 415.555.0123",
    ],
)
def test_redacts_contact(value: str) -> None:
    assert redact_contacts(value) == MARKER


@pytest.mark.parametrize(
    "value",
    [
        "2010-2015",
        "1998–2003",
        "grant 12-345-678",
        "10.1234/abc-5678",
        "ISBN 978-3-16-148410-0",
        "She works at Stanford. She studies plastics.",
        "Professor at Ghent University since 2010.",
        "Member (2015) 2016-2020 of the board",
        "Postdoc at MIT. Then at ETH Zurich.",
        "Researcher at Univ. of Tokyo",
    ],
)
def test_preserves_non_contacts(value: str) -> None:
    assert redact_contacts(value) == value
