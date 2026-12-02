"""ISO 3166-1 alpha-2 country code to continent name, for the scope shell breadcrumb (EM-SCOPE-3).

A subnational code such as ``US-CA`` uses its country prefix.
"""

from __future__ import annotations

_GROUPS = {
    "Africa": (
        "DZ AO BJ BW BF BI CV CM CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG "
        "MW ML MR MU YT MA MZ NA NE NG RE RW SH ST SN SC SL SO ZA SS SD TZ TG TN UG EH ZM ZW"
    ),
    "Asia": (
        "AF AM AZ BH BD BT BN KH CN CY GE HK IN ID IR IQ IL JP JO KZ KW KG LA LB MO MY MV MN MM NP "
        "KP OM PK PS PH QA SA SG KR LK SY TW TJ TH TL TR TM AE UZ VN YE"
    ),
    "Europe": (
        "AL AD AT BY BE BA BG HR CZ DK EE FO FI FR DE GI GR GG HU IS IE IM IT JE XK LV LI LT LU MT "
        "MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SJ SE CH UA GB VA"
    ),
    "North America": (
        "AI AG AW BS BB BZ BM BQ VG CA KY CR CU CW DM DO SV GL GD GP GT HT HN JM MQ MX MS NI PA PR "
        "BL KN LC MF PM VC SX TT TC US VI"
    ),
    "South America": "AR BO BR CL CO EC FK GF GY PY PE SR UY VE",
    "Oceania": ("AS AU CK FJ PF GU KI MH FM NR NC NZ NU NF MP PW PG PN WS SB TK TO TV VU WF"),
}
CONTINENT_BY_ISO = {code: name for name, codes in _GROUPS.items() for code in codes.split()}
CONTINENT_SLUGS = {
    "Africa": "africa",
    "Asia": "asia",
    "Europe": "europe",
    "North America": "north-america",
    "South America": "south-america",
    "Oceania": "oceania",
}


def continent_for(iso: str | None) -> str:
    """Continent for an ISO code (``US-CA`` uses ``US``); ``Other`` when unknown."""
    code = (iso or "").split("-")[0].upper()
    return CONTINENT_BY_ISO.get(code, "Other")


def continent_slug(name: str) -> str | None:
    """Return the public scope slug for a mapped continent name."""
    return CONTINENT_SLUGS.get(name)
