/**
 * ALERTS-GLOBAL slice 3: place keys a reader can choose. A work carries "world", its ISO country codes (upper case),
 * the continents of those countries and its registry region slugs (lower case).
 */

export const CONTINENTS: Record<string, string> = {
  africa: "Africa",
  asia: "Asia",
  europe: "Europe",
  "north-america": "North America",
  "south-america": "South America",
  oceania: "Oceania",
  antarctica: "Antarctica",
};

const MEMBERS: Record<string, string> = {
  africa:
    "DZ AO BJ BW BF BI CV CM CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML MR MU YT MA MZ NA NE NG RE RW SH ST SN SC SL SO ZA SS SD TZ TG TN UG EH ZM ZW IO",
  asia:
    "AF AM AZ BH BD BT BN KH CN CY GE HK IN ID IR IQ IL JP JO KZ KW KG LA LB MO MY MV MN MM NP KP OM PK PS PH QA SA SG KR LK SY TW TJ TH TL TR TM AE UZ VN YE",
  europe:
    "AX AL AD AT BY BE BA BG HR CZ DK EE FO FI FR DE GI GR GG VA HU IS IE IM IT JE XK LV LI LT LU MT MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SJ SE CH UA GB",
  "north-america":
    "AI AG AW BS BB BZ BM BQ VG CA KY CR CU CW DM DO SV GL GD GP GT HT HN JM MQ MX MS NI PA PR BL KN LC MF PM VC SX TT TC US VI UM",
  "south-america": "AR BO BR CL CO EC FK GF GY PY PE SR UY VE GS",
  oceania: "AS AU CK FJ PF GU KI MH FM NR NC NZ NU NF MP PW PG PN WS SB TK TO TV VU WF HM CX CC",
  antarctica: "AQ TF BV",
};

/** ISO 3166-1 alpha-2 (plus the user-assigned XK for Kosovo) to continent key. */
export const COUNTRY_CONTINENT: Readonly<Record<string, string>> = (() => {
  const out: Record<string, string> = {};
  for (const [continent, codes] of Object.entries(MEMBERS)) for (const code of codes.split(" ")) out[code] = continent;
  return out;
})();

/** Canonical form of a chosen place key: country codes upper case, everything else lower case. */
export function normalizePlace(raw: string): string {
  const v = raw.trim();
  return /^[A-Za-z]{2}$/.test(v) ? v.toUpperCase() : v.toLowerCase();
}

/** Every place key a work counts in: world, each country, each country's continent and each region slug. */
export function placeKeysFor(countryCodes: readonly string[], regionIds: readonly string[]): string[] {
  const out = new Set<string>(["world"]);
  for (const raw of countryCodes) {
    const code = raw.trim().toUpperCase();
    if (!/^[A-Z]{2}$/.test(code)) continue;
    out.add(code);
    const continent = COUNTRY_CONTINENT[code];
    if (continent !== undefined) out.add(continent);
  }
  for (const raw of regionIds) {
    const slug = raw.trim().toLowerCase();
    if (/^[a-z0-9][a-z0-9_-]{0,63}$/.test(slug)) out.add(slug);
  }
  return [...out];
}

/** Reader-facing name of a place key. */
export function placeLabel(key: string): string {
  if (key === "world") return "Worldwide";
  const continent = CONTINENTS[key];
  if (continent !== undefined) return continent;
  if (/^[A-Z]{2}$/.test(key)) {
    try {
      return new Intl.DisplayNames(["en"], { type: "region" }).of(key) ?? key;
    } catch {
      return key;
    }
  }
  return key
    .split("-")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}
