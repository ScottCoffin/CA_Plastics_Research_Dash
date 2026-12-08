// ALERTS-GLOBAL slice 4a: pure model for the research-updates pages (/updates, /updates/confirm,
// /updates/manage, /updates/unsubscribe). No DOM access, so Node tests can import it.
// Limits and key formats mirror worker/src/alerts.ts and worker/src/alerts_places.ts.

// Topic IDs and labels mirror site/assets/topics.js (TOPICS). The experimental topic is left out.
export const TOPIC_CATALOG = Object.freeze([
  {id: "occurrence_and_monitoring", label: "Occurrence & monitoring"},
  {id: "fate_transport_and_sorption", label: "Fate & transport"},
  {id: "soil_and_agriculture", label: "Soil & agriculture"},
  {id: "analytical_methods", label: "Analytical methods"},
  {id: "ecotoxicology_and_trophic_transfer", label: "Ecotoxicology & food webs"},
  {id: "wastewater_and_treatment", label: "Wastewater & treatment"},
  {id: "human_exposure_and_health_risk", label: "Human exposure & health"},
  {id: "air", label: "Air & atmosphere"},
  {id: "risk_assessment", label: "Risk assessment"},
  {id: "plastisphere", label: "Plastisphere"},
  {id: "plastic_associated_chemicals", label: "Plastic-associated chemicals"},
  {id: "lca_and_sustainability", label: "Life-cycle & sustainability"},
  {id: "waste_management_and_recycling", label: "Waste management & recycling"},
  {id: "waste_trade_and_global_flows", label: "Waste trade & global flows"},
  {id: "policy_law_and_governance", label: "Policy, law & governance"},
  {id: "behaviour_and_perception", label: "Behaviour & perception"},
  {id: "justice_colonialism_and_power", label: "Justice, colonialism & power"},
  {id: "litter_and_trash", label: "Litter & trash"},
  {id: "bioplastics_and_alternatives", label: "Bioplastics & alternatives"},
  {id: "safe_and_sustainable_by_design", label: "Safe & sustainable by design"},
]);
// The first topics shown before "Show more topics" (the rest stay one click away).
export const COMPACT_TOPIC_COUNT = 8;

// Continent keys and labels mirror worker/src/alerts_places.ts (CONTINENTS).
export const CONTINENTS = Object.freeze({
  africa: "Africa",
  asia: "Asia",
  europe: "Europe",
  "north-america": "North America",
  "south-america": "South America",
  oceania: "Oceania",
  antarctica: "Antarctica",
});

export const WORLDWIDE = "world";
export const LIMITS = Object.freeze({
  rules: 5,
  topics: 3,
  places: 10,
  authors: 10,
  institutions: 10,
  exclusions: 20,
  minCitednessFloor: 0.01,
  minCitednessCeiling: 1000,
});
export const DEFAULT_MIN_CITEDNESS = 1.0;
export const CITEDNESS_REFERENCE = Object.freeze({
  asOf: "2026-12-08",
  journals: Object.freeze([
    Object.freeze({name: "Nature", citedness: 21.5}),
    Object.freeze({name: "Water Research", citedness: 14.2}),
    Object.freeze({name: "Environmental Science & Technology", citedness: 12.9}),
    Object.freeze({name: "Microplastics and Nanoplastics", citedness: 10.5}),
    Object.freeze({name: "Science of the Total Environment", citedness: 9.9}),
    Object.freeze({name: "Microplastics (MDPI)", citedness: 6.5}),
  ]),
});
export const TOKEN_RE = /^[A-Za-z0-9_-]{43}$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// The folder that holds data/ for a /updates page, as an absolute URL. atlas.js siteRoot() only knows
// region folders, so /updates/confirm would resolve one level short; this cuts the path at /updates.
export function siteRootUrl(base = "http://localhost/updates") {
  const url = new URL(base);
  const at = url.pathname.search(/\/updates(\/|$)/);
  return new URL(at >= 0 ? url.pathname.slice(0, at + 1) : "/", url);
}

// The manage, confirm and unsubscribe links carry a 43-character token. Returns it, or null.
export function tokenFromSearch(search = "") {
  const token = new URLSearchParams(search).get("token") || "";
  return TOKEN_RE.test(token) ? token : null;
}

export function isEmail(value) {
  return EMAIL_RE.test(String(value ?? "").trim());
}

// Place catalog from the country list (countries.json, every country including zero-work ones)
// and the registry (regions.json). Each entry: {key, label, kind}.
export function placeCatalog({countries = [], regions = []} = {}) {
  const out = [{key: WORLDWIDE, label: "Worldwide", kind: "world"}];
  for (const [key, label] of Object.entries(CONTINENTS)) out.push({key, label, kind: "continent"});
  for (const c of countries) {
    if (c && /^[A-Z]{2}$/.test(String(c.iso)) && c.name) out.push({key: c.iso, label: String(c.name), kind: "country"});
  }
  for (const r of regions) {
    if (r && /^[a-z0-9][a-z0-9_-]{0,63}$/.test(String(r.slug)) && r.name) out.push({key: r.slug, label: String(r.name), kind: "region"});
  }
  return out;
}

const KIND_LABELS = {world: "Worldwide", continent: "Continent", country: "Country", region: "Registry region"};
export function placeKindLabel(kind) {
  return KIND_LABELS[kind] || "";
}

export function placeLabel(catalog, key) {
  const hit = catalog.find((p) => p.key === key);
  return hit ? hit.label : String(key);
}

export function topicLabel(id) {
  const hit = TOPIC_CATALOG.find((t) => t.id === id);
  return hit ? hit.label : String(id);
}

function fold(text) {
  return String(text ?? "").normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim();
}

// Search matches by label prefix first, then by any word or key. An empty query returns no matches
// (the browse list covers that case).
export function searchPlaces(catalog, query, {limit = 12} = {}) {
  const q = fold(query);
  if (!q) return {matches: [], total: 0};
  const scored = [];
  for (const place of catalog) {
    const label = fold(place.label);
    const key = fold(place.key);
    if (label.startsWith(q) || key === q) scored.push({place, rank: 0});
    else if (label.includes(q)) scored.push({place, rank: 1});
  }
  scored.sort((a, b) => a.rank - b.rank || a.place.label.localeCompare(b.place.label));
  return {matches: scored.slice(0, limit).map((s) => s.place), total: scored.length};
}

// Groups for the native browse list (keyboard and phone friendly).
export function placeGroups(catalog) {
  const groups = [
    {label: "Continents", items: catalog.filter((p) => p.kind === "world" || p.kind === "continent")},
    {label: "Countries", items: catalog.filter((p) => p.kind === "country")},
    {label: "Registry regions", items: catalog.filter((p) => p.kind === "region")},
  ];
  return groups.filter((g) => g.items.length);
}

// OpenAlex IDs: a bare ID (A123, I456, S789) or an openalex.org link to it. Returns the ID or null.
export function parseOpenAlexId(raw, prefix) {
  const text = String(raw ?? "").trim();
  const re = new RegExp(
    `^(?:https?:\\/\\/(?:www\\.)?openalex\\.org\\/(?:authors\\/|institutions\\/|sources\\/)?)?(${prefix}\\d{1,15})\\/?$`,
    "i",
  );
  const match = re.exec(text);
  return match ? match[1].toUpperCase() : null;
}

function placeKeyFrom(raw) {
  const text = String(raw ?? "").trim();
  return /^[A-Za-z]{2}$/.test(text) ? text.toUpperCase() : text.toLowerCase();
}

// Prefill for /updates?place=&topic=&author=&institution=. Unknown values are dropped and reported.
// Places and topics fill the first rule; authors and institutions fill follows.
export function parsePrefill(search = "", {catalog = placeCatalog(), topicIds = TOPIC_CATALOG.map((t) => t.id)} = {}) {
  const params = new URLSearchParams(search);
  const placeKeys = new Set(catalog.map((p) => p.key));
  const topicSet = new Set(topicIds);
  const dropped = [];
  const places = [];
  const topics = [];
  const authors = [];
  const institutions = [];
  for (const raw of params.getAll("place")) {
    const key = placeKeyFrom(raw);
    if (!placeKeys.has(key)) dropped.push(String(raw));
    else if (!places.includes(key)) places.push(key);
  }
  for (const raw of params.getAll("topic")) {
    const id = String(raw).trim();
    if (!topicSet.has(id)) dropped.push(String(raw));
    else if (!topics.includes(id)) topics.push(id);
  }
  for (const raw of params.getAll("author")) {
    const id = parseOpenAlexId(raw, "A");
    if (!id) dropped.push(String(raw));
    else if (!authors.includes(id)) authors.push(id);
  }
  for (const raw of params.getAll("institution")) {
    const id = parseOpenAlexId(raw, "I");
    if (!id) dropped.push(String(raw));
    else if (!institutions.includes(id)) institutions.push(id);
  }
  return {
    places: places.slice(0, LIMITS.places),
    topics: topics.slice(0, LIMITS.topics),
    authors: authors.slice(0, LIMITS.authors),
    institutions: institutions.slice(0, LIMITS.institutions),
    dropped,
  };
}

export function emptyState() {
  return {topics: [], places: [], authors: [], institutions: [], excludeSources: [], minCitedness: null, labels: {}};
}

// Builds the starting state from a prefill (see parsePrefill). Nothing else is preset.
export function stateFromPrefill(prefill) {
  return {...emptyState(), topics: [...prefill.topics], places: [...prefill.places], authors: [...prefill.authors], institutions: [...prefill.institutions]};
}

// Each function returns {state, message}. message is "" when the change worked, else a plain sentence
// for the status line. The input state is never changed.
export function toggleTopic(state, id) {
  if (state.topics.includes(id)) return {state: {...state, topics: state.topics.filter((t) => t !== id)}, message: ""};
  if (state.topics.length >= LIMITS.topics) {
    return {state, message: `Choose up to ${LIMITS.topics} topics, or All topics.`};
  }
  return {state: {...state, topics: [...state.topics, id]}, message: ""};
}

export function clearTopics(state) {
  return {...state, topics: []};
}

export function addPlace(state, key) {
  if (state.places.includes(key)) return {state, message: ""};
  if (state.places.length >= LIMITS.places) {
    return {state, message: `Choose up to ${LIMITS.places} places.`};
  }
  return {state: {...state, places: [...state.places, key]}, message: ""};
}

export function removePlace(state, key) {
  return {...state, places: state.places.filter((p) => p !== key)};
}

// kind: "authors" or "institutions". raw: a pasted OpenAlex ID or link.
export function addFollow(state, kind, raw) {
  const prefix = kind === "institutions" ? "I" : "A";
  const max = kind === "institutions" ? LIMITS.institutions : LIMITS.authors;
  const label = kind === "institutions" ? "institution" : "author";
  const id = parseOpenAlexId(raw, prefix);
  if (!id) {
    return {state, message: `Paste an OpenAlex ${label} link or ID, such as ${prefix}1234567.`};
  }
  if (state[kind].includes(id)) return {state, message: ""};
  if (state[kind].length >= max) return {state, message: `Follow up to ${max} ${kind}.`};
  return {state: {...state, [kind]: [...state[kind], id]}, message: ""};
}

export function removeFollow(state, kind, id) {
  return {...state, [kind]: state[kind].filter((x) => x !== id)};
}

export function addExclusion(state, raw) {
  const id = parseOpenAlexId(raw, "S");
  if (!id) return {state, message: "Paste an OpenAlex journal link or source ID, such as S1234567."};
  if (state.excludeSources.includes(id)) return {state, message: ""};
  if (state.excludeSources.length >= LIMITS.exclusions) {
    return {state, message: `Exclude up to ${LIMITS.exclusions} journals.`};
  }
  return {state: {...state, excludeSources: [...state.excludeSources, id]}, message: ""};
}

export function removeExclusion(state, id) {
  return {...state, excludeSources: state.excludeSources.filter((x) => x !== id)};
}

// on: whether the minimum is switched on. value: the number typed (kept when switched off and on again).
export function setMinCitedness(state, on, value = DEFAULT_MIN_CITEDNESS) {
  if (!on) return {...state, minCitedness: null};
  const number = Number(value);
  return {...state, minCitedness: Number.isFinite(number) ? number : DEFAULT_MIN_CITEDNESS};
}

export function minCitednessProblem(value) {
  if (value === null) return "";
  if (!Number.isFinite(value) || value < LIMITS.minCitednessFloor || value > LIMITS.minCitednessCeiling) {
    return `Enter a minimum between ${LIMITS.minCitednessFloor} and ${LIMITS.minCitednessCeiling}.`;
  }
  return "";
}

// Topics without a place default to Worldwide, so a reader who only picks topics is never blocked.
// Follow-only sign-ups (no topics, no place) send no rule at all.
export function effectivePlaces(state) {
  if (state.places.length > 0) return [...state.places];
  return state.topics.length > 0 ? ["world"] : [];
}

// True when the place list is the Worldwide default rather than the reader's own choice.
export function placesAreDefault(state) {
  return state.places.length === 0 && state.topics.length > 0;
}

// One rule: topics (or "all") and places (Worldwide when topics have no place).
export function buildRules(state) {
  const places = effectivePlaces(state);
  if (places.length === 0) return {rules: [], problem: ""};
  const topics = state.topics.length ? [...state.topics] : "all";
  return {rules: [{topics, places}], problem: ""};
}

export function buildFollows(state) {
  return {authors: [...state.authors], institutions: [...state.institutions]};
}

export function buildJournal(state) {
  return {excludeSources: [...state.excludeSources], minCitedness: state.minCitedness};
}

// Full checks before any request. Returns "" when the choices can be sent.
export function choicesProblem(state) {
  const {problem} = buildRules(state);
  if (problem) return problem;
  if (effectivePlaces(state).length === 0 && state.authors.length === 0 && state.institutions.length === 0) {
    return "Choose at least one place, or follow an author or institution.";
  }
  return minCitednessProblem(state.minCitedness);
}

// POST /alerts/subscribe body.
export function buildSubscribePayload({state, email, turnstileToken}) {
  return {
    email: String(email ?? "").trim(),
    consent: true,
    turnstileToken,
    rules: buildRules(state).rules,
    follows: buildFollows(state),
    journal: buildJournal(state),
  };
}

// POST /alerts/settings body. The session cookie and CSRF header are sent separately.
export function buildSettingsPayload(state) {
  return {rules: buildRules(state).rules, follows: buildFollows(state), journal: buildJournal(state)};
}

// Loads settings preferences into the one-rule state. A stored set with more rules
// keeps the first rule here; extraRules tells the page to warn that saving replaces them.
export function stateFromPreferences(preferences) {
  const prefs = preferences && typeof preferences === "object" ? preferences : {};
  const rules = Array.isArray(prefs.rules) ? prefs.rules : [];
  const first = rules[0] || {};
  const follows = prefs.follows || {};
  const journal = prefs.journal || {};
  const minCitedness = typeof journal.minCitedness === "number" ? journal.minCitedness : null;
  return {
    state: {
      topics: first.allTopics ? [] : [...(first.topics || [])],
      places: [...(first.places || [])],
      authors: [...(follows.authors || [])],
      institutions: [...(follows.institutions || [])],
      excludeSources: [...(journal.excludeSources || [])],
      minCitedness,
      labels: {},
    },
    extraRules: Math.max(0, rules.length - 1),
  };
}

function listText(items) {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

function followText({authors, institutions}) {
  const parts = [];
  if (authors.length) parts.push(`${authors.length} ${authors.length === 1 ? "author" : "authors"}`);
  if (institutions.length) parts.push(`${institutions.length} ${institutions.length === 1 ? "institution" : "institutions"}`);
  return listText(parts);
}

// The plain-language line above the email field.
export function summarySentence(state, catalog = placeCatalog()) {
  const follows = followText(state);
  const hasFollows = state.authors.length + state.institutions.length > 0;
  const topicNames = listText(state.topics.map(topicLabel));
  if (state.places.length === 0 && state.topics.length === 0) {
    if (hasFollows) return `One weekly email with new work from ${follows}.`;
    return "Choose a topic, place, author or institution to get started.";
  }
  const topicText = state.topics.length ? topicNames : "all topics";
  const defaulted = placesAreDefault(state);
  const placeText = defaulted ? "Worldwide" : listText(state.places.map((key) => placeLabel(catalog, key)));
  const followPart = hasFollows ? `, plus new work from ${follows}` : "";
  const note = defaulted ? " You did not choose a place, so we use Worldwide. Add a place to narrow it." : "";
  return `One weekly email with new research on ${topicText} in ${placeText}${followPart}.${note}`;
}

// Short values for the summary panel.
export function summaryRows(state, catalog = placeCatalog(), labels = state.labels || {}) {
  const topics = state.topics.length ? listText(state.topics.map(topicLabel)) : "All topics";
  const places = state.places.length ? listText(state.places.map((key) => placeLabel(catalog, key))) : placesAreDefault(state) ? "Worldwide (default)" : "None yet";
  const followNames = [...state.authors, ...state.institutions].map((id) => labels[id]?.name || id);
  const follows = followNames.length ? listText(followNames) : "None yet";
  const journals = state.minCitedness === null && state.excludeSources.length === 0
    ? "Off"
    : [
        state.excludeSources.length ? `${state.excludeSources.map((id) => labels[id]?.name || id).join(", ")} excluded` : "",
        state.minCitedness !== null ? `minimum ${state.minCitedness}` : "",
      ].filter(Boolean).join(", ");
  return {topics, places, follows, journals};
}

// Reader-facing text for an API answer. Selections stay on the page for every error.
export function errorMessage(status, error) {
  if (status === 503 && error === "alerts_not_open") return "Research updates open soon. Your choices are kept on this page.";
  if (status === 0 || error === "network") return "We could not reach the service. Your choices are kept. Try again in a moment.";
  if (status === 403 || error === "bot_check_failed") return "The security check did not pass. Try the check again.";
  if (status === 429 || error === "rate_limited") return "Too many requests. Wait a few minutes and try again.";
  if (status === 503 || error === "alerts_busy") return "Updates are busy right now. Try again in a few minutes.";
  switch (error) {
    case "invalid_email": return "Enter a valid email address.";
    case "consent_required": return "Tick the consent box to continue.";
    case "invalid_topics": return "Choose one to three topics, or All topics.";
    case "invalid_places": return "Choose at least one place.";
    case "invalid_follows": return "One of the authors or institutions is not a valid OpenAlex ID.";
    case "invalid_journal": return "One of the excluded journals is not a valid OpenAlex source ID.";
    case "empty_preferences": return "Choose at least one place, or follow an author or institution.";
    case "invalid_session":
    case "invalid_csrf": return "Your settings session has expired. Request a fresh link.";
    case "invalid_token": return "This link has expired or was already used.";
    default:
      if (String(error || "").startsWith("too_many_")) return "Too many choices in one part. Remove some and try again.";
      return "Something went wrong. Your choices are kept. Try again.";
  }
}

export function isNotOpen(result) {
  return Boolean(result) && result.status === 503 && result.error === "alerts_not_open";
}

export function isInvalidToken(result) {
  return Boolean(result) && result.status === 400 && result.error === "invalid_token";
}
