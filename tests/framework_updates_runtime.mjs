// Runtime checks for the research-updates model (ALERTS-GLOBAL slice 4a). The pure rules live in
// framework/src/components/updates_model.js; the DOM flow (Turnstile, fetch, focus) is checked in a browser.
import assert from "node:assert/strict";
import {
  CONTINENTS,
  CITEDNESS_REFERENCE,
  LIMITS,
  TOPIC_CATALOG,
  addExclusion,
  addFollow,
  addPlace,
  buildRules,
  buildSettingsPayload,
  buildSubscribePayload,
  choicesProblem,
  clearTopics,
  effectivePlaces,
  placesAreDefault,
  emptyState,
  errorMessage,
  isInvalidToken,
  isNotOpen,
  minCitednessProblem,
  parseOpenAlexId,
  parsePrefill,
  placeCatalog,
  removePlace,
  searchPlaces,
  setMinCitedness,
  siteRootUrl,
  stateFromPreferences,
  stateFromPrefill,
  summaryRows,
  summarySentence,
  tokenFromSearch,
  toggleTopic,
} from "../framework/src/components/updates_model.js";
import {resolveNames, searchEntities, sourceCitedness} from "../framework/src/components/updates_lookup.js";
import {PRIVACY_NOTICE, esc, mountConfirm, mountManage, mountShellMenu, mountUnsubscribe} from "../framework/src/components/updates.js";

let passed = 0;
const queue = [];
const check = (name, fn) => {
  queue.push(async () => {
    await fn();
    passed += 1;
    console.log(`ok - ${name}`);
  });
};

const TOKEN = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJ0123456";
const COUNTRIES = [
  {iso: "KE", name: "Kenya", works_total: 12},
  {iso: "NO", name: "Norway", works_total: 1402},
  {iso: "TV", name: "Tuvalu", works_total: 0},
];
const REGIONS = [{slug: "california", name: "California"}, {slug: "kenya", name: "Kenya"}];
const CATALOG = placeCatalog({countries: COUNTRIES, regions: REGIONS});

check("token is read only when 43 url-safe characters", () => {
  assert.equal(tokenFromSearch(`?token=${TOKEN}`), TOKEN);
  assert.equal(tokenFromSearch("?token=short"), null);
  assert.equal(tokenFromSearch(`?token=${TOKEN}!`), null);
  assert.equal(tokenFromSearch(""), null);
});

check("catalog keeps zero-work countries, continents, Worldwide and registry regions", () => {
  assert.equal(CATALOG[0].key, "world");
  assert.equal(CATALOG[0].label, "Worldwide");
  assert.ok(CATALOG.some((p) => p.key === "TV" && p.kind === "country"), "zero-work country present");
  assert.ok(CATALOG.some((p) => p.key === "california" && p.kind === "region"));
  assert.equal(Object.keys(CONTINENTS).length, 7);
  assert.ok(CATALOG.some((p) => p.key === "north-america" && p.label === "North America"));
});

check("search matches labels and keys, ignores accents and empty queries", () => {
  assert.deepEqual(searchPlaces(CATALOG, "").matches, []);
  const kenya = searchPlaces(CATALOG, "kEN").matches.map((p) => p.key);
  assert.deepEqual(kenya.slice(0, 2), ["KE", "kenya"]);
  assert.equal(searchPlaces(CATALOG, "TV").matches[0].key, "TV");
  assert.equal(searchPlaces(CATALOG, "zzz").total, 0);
  assert.equal(searchPlaces(CATALOG, "Norw").matches[0].key, "NO");
});

check("prefill: places normalised, topics checked, unknown values dropped", () => {
  const prefill = parsePrefill(
    "?place=ke&place=KE&place=africa&place=world&place=california&place=ZZ&topic=air&topic=bogus&author=a5023888391&author=https://openalex.org/A77&institution=https://openalex.org/institutions/I4210&institution=nope",
    {catalog: CATALOG},
  );
  assert.deepEqual(prefill.places, ["KE", "africa", "world", "california"]);
  assert.deepEqual(prefill.topics, ["air"]);
  assert.deepEqual(prefill.authors, ["A5023888391", "A77"]);
  assert.deepEqual(prefill.institutions, ["I4210"]);
  assert.deepEqual(prefill.dropped, ["ZZ", "bogus", "nope"]);
});

check("prefill caps each list at the worker limits", () => {
  const places = Array.from({length: 14}, (_, i) => `place=${String.fromCharCode(65 + i)}${String.fromCharCode(65 + i)}`).join("&");
  const catalog = placeCatalog({countries: Array.from({length: 14}, (_, i) => ({iso: `${String.fromCharCode(65 + i)}${String.fromCharCode(65 + i)}`, name: `C${i}`}))});
  const prefill = parsePrefill(`?${places}`, {catalog});
  assert.equal(prefill.places.length, LIMITS.places);
});

check("prefill first rule: topics stay empty (All topics) when none are given", () => {
  const state = stateFromPrefill(parsePrefill("?place=KE", {catalog: CATALOG}));
  assert.deepEqual(state.topics, []);
  assert.deepEqual(buildRules(state).rules, [{topics: "all", places: ["KE"]}]);
});

check("OpenAlex IDs accept bare IDs and openalex.org links", () => {
  assert.equal(parseOpenAlexId("A123", "A"), "A123");
  assert.equal(parseOpenAlexId("a123", "A"), "A123");
  assert.equal(parseOpenAlexId("https://openalex.org/authors/A123/", "A"), "A123");
  assert.equal(parseOpenAlexId("https://www.openalex.org/S99", "S"), "S99");
  assert.equal(parseOpenAlexId("https://example.org/A123", "A"), null);
  assert.equal(parseOpenAlexId("I123", "A"), null);
  assert.equal(parseOpenAlexId("A1234567890123456", "A"), null);
});

check("OpenAlex name lookup maps autocomplete fields and short IDs", async () => {
  const calls = [];
  const fetch = async (url) => {
    calls.push(String(url));
    return {ok: true, json: async () => ({results: [
      {id: "https://openalex.org/A123", display_name: "Chelsea M. Rochman", hint: "University of Toronto, Canada", works_count: 42},
    ]})};
  };
  assert.deepEqual(await searchEntities("authors", "Chelsea", {fetch}), [
    {id: "A123", name: "Chelsea M. Rochman", hint: "University of Toronto, Canada", works: 42},
  ]);
  assert.match(calls[0], /\/autocomplete\/authors\?q=Chelsea$/);
  assert.deepEqual(await searchEntities("authors", "x", {fetch}), []);
});

check("OpenAlex lookup failures return empty results and resolve stored IDs in one batch", async () => {
  assert.deepEqual(await searchEntities("institutions", "MIT", {fetch: async () => { throw new Error("offline"); }}), []);
  let requestUrl = "";
  const names = await resolveNames("authors", ["A1", "A2", "A1"], {
    fetch: async (url) => {
      requestUrl = String(url);
      return {ok: true, json: async () => ({results: [
        {id: "https://openalex.org/A1", display_name: "One Author"},
      ]})};
    },
  });
  assert.equal(names.get("A1"), "One Author");
  assert.equal(names.size, 1);
  assert.match(requestUrl, /filter=ids\.openalex%3AA1%7CA2/);
  assert.match(requestUrl, /per-page=50/);
});

check("citedness lookup and reference values use OpenAlex measures in descending order", async () => {
  const citedness = await sourceCitedness("S123", {fetch: async (url) => {
    assert.match(String(url), /sources\/S123\?/);
    return {ok: true, json: async () => ({summary_stats: {"2yr_mean_citedness": 6.5}})};
  }});
  assert.equal(citedness, 6.5);
  assert.deepEqual(CITEDNESS_REFERENCE.journals.map(({citedness: value}) => value), [21.5, 14.2, 12.9, 10.5, 9.9, 6.5]);
  assert.equal(CITEDNESS_REFERENCE.asOf, "2026-12-08");
});

check("topics: up to three, toggling off always works, All topics clears", () => {
  let state = emptyState();
  for (const id of ["air", "soil_and_agriculture", "litter_and_trash"]) state = toggleTopic(state, id).state;
  assert.equal(state.topics.length, 3);
  const full = toggleTopic(state, "analytical_methods");
  assert.match(full.message, /up to 3 topics/);
  assert.equal(full.state.topics.length, 3);
  assert.equal(toggleTopic(state, "air").state.topics.length, 2);
  assert.deepEqual(clearTopics(state).topics, []);
});

check("places: up to ten, removal and duplicates", () => {
  let state = emptyState();
  for (const key of CATALOG.slice(0, 10).map((p) => p.key)) state = addPlace(state, key).state;
  assert.equal(state.places.length, 10);
  assert.match(addPlace(state, "TV").message, /up to 10 places/);
  assert.equal(addPlace(state, state.places[0]).state.places.length, 10);
  assert.equal(removePlace(state, state.places[0]).places.length, 9);
});

check("follows and exclusions validate pasted IDs and respect limits", () => {
  let state = emptyState();
  const bad = addFollow(state, "authors", "Maya Chen");
  assert.match(bad.message, /OpenAlex author link or ID/);
  assert.equal(bad.state, state, "input state unchanged on error");
  state = addFollow(state, "institutions", "https://openalex.org/I4210").state;
  assert.deepEqual(state.institutions, ["I4210"]);
  for (let i = 1; i <= 10; i += 1) state = addFollow(state, "authors", `A${i}`).state;
  assert.equal(state.authors.length, 10);
  assert.match(addFollow(state, "authors", "A11").message, /Follow up to 10 authors/);
  assert.match(addExclusion(emptyState(), "Nature").message, /OpenAlex journal link or source ID/);
  assert.deepEqual(addExclusion(emptyState(), "S4306463").state.excludeSources, ["S4306463"]);
});

check("minimum citedness is off by default and bounded when on", () => {
  assert.equal(emptyState().minCitedness, null);
  assert.equal(setMinCitedness(emptyState(), true).minCitedness, 1.0);
  assert.equal(setMinCitedness({...emptyState(), minCitedness: 2}, false).minCitedness, null);
  assert.equal(minCitednessProblem(null), "");
  assert.equal(minCitednessProblem(1.0), "");
  assert.match(minCitednessProblem(0), /between 0.01 and 1000/);
  assert.match(minCitednessProblem(Number.NaN), /between 0.01 and 1000/);
});

check("topics without a place default to Worldwide; a place alone uses All topics", () => {
  const withTopic = {...emptyState(), topics: ["air"]};
  assert.equal(buildRules(withTopic).problem, "");
  assert.equal(choicesProblem(withTopic), "");
  assert.match(choicesProblem(emptyState()), /Choose at least one place, or follow/);
  const followOnly = {...emptyState(), authors: ["A1"]};
  assert.equal(choicesProblem(followOnly), "");
  assert.deepEqual(buildRules(followOnly).rules, []);
  assert.deepEqual(buildRules(withTopic).rules, [{topics: ["air"], places: ["world"]}]);
  assert.deepEqual(effectivePlaces(withTopic), ["world"]);
  assert.equal(placesAreDefault(withTopic), true);
  assert.equal(placesAreDefault({...withTopic, places: ["KE"]}), false);
  assert.deepEqual(buildSubscribePayload({state: withTopic, email: "a@b.org", turnstileToken: "t"}).rules, [{topics: ["air"], places: ["world"]}]);
  assert.equal(summaryRows(withTopic, CATALOG).places, "Worldwide (default)");
  assert.equal(summaryRows(emptyState(), CATALOG).places, "None yet");
  assert.deepEqual(buildRules(withTopic).rules, [{topics: ["air"], places: ["world"]}]);
  assert.deepEqual(effectivePlaces(withTopic), ["world"]);
  assert.equal(placesAreDefault(withTopic), true);
  assert.equal(placesAreDefault({...withTopic, places: ["KE"]}), false);
  assert.deepEqual(buildSubscribePayload({state: withTopic, email: "a@b.org", turnstileToken: "t"}).rules, [{topics: ["air"], places: ["world"]}]);
  assert.equal(summaryRows(withTopic, CATALOG).places, "Worldwide (default)");
  assert.equal(summaryRows(emptyState(), CATALOG).places, "None yet");
  assert.equal(choicesProblem({...emptyState(), places: ["world"], topics: ["air", "soil_and_agriculture"]}), "");
});

check("subscribe payload has exactly the contract keys and excludes display labels", () => {
  const state = {...emptyState(), topics: ["air"], places: ["KE", "world"], authors: ["A1"], minCitedness: 1, labels: {A1: {name: "Chelsea M. Rochman"}}};
  const body = buildSubscribePayload({state, email: " reader@example.org ", turnstileToken: "tok"});
  assert.deepEqual(Object.keys(body).sort(), ["consent", "email", "follows", "journal", "rules", "turnstileToken"]);
  assert.equal(body.email, "reader@example.org");
  assert.equal(JSON.stringify(body).includes("Chelsea M. Rochman"), false);
  assert.equal(body.consent, true);
  assert.deepEqual(body.rules, [{topics: ["air"], places: ["KE", "world"]}]);
  assert.deepEqual(body.follows, {authors: ["A1"], institutions: []});
  assert.deepEqual(body.journal, {excludeSources: [], minCitedness: 1});
});

check("settings payload contains only preferences", () => {
  const body = buildSettingsPayload({...emptyState(), places: ["NO"]});
  assert.deepEqual(Object.keys(body).sort(), ["follows", "journal", "rules"]);
  assert.deepEqual(body.journal, {excludeSources: [], minCitedness: null});
});

check("summary rows show resolved follow and excluded-journal names", () => {
  const state = {...emptyState(), authors: ["A1"], excludeSources: ["S1"], labels: {
    A1: {name: "Chelsea M. Rochman"}, S1: {name: "Microplastics", citedness: 6.5},
  }};
  const rows = summaryRows(state, CATALOG);
  assert.equal(rows.follows, "Chelsea M. Rochman");
  assert.equal(rows.journals, "Microplastics excluded");
});

check("preferences load into the one-rule state and warn about extra rules", () => {
  const loaded = stateFromPreferences({
    rules: [{allTopics: true, topics: [], places: ["KE"]}, {allTopics: false, topics: ["air"], places: ["NO"]}],
    follows: {authors: ["A1"], institutions: []},
    journal: {excludeSources: ["S1"], minCitedness: 1.5},
  });
  assert.deepEqual(loaded.state.topics, []);
  assert.deepEqual(loaded.state.places, ["KE"]);
  assert.deepEqual(loaded.state.authors, ["A1"]);
  assert.equal(loaded.state.minCitedness, 1.5);
  assert.equal(loaded.extraRules, 1);
  assert.equal(stateFromPreferences({rules: [], journal: {minCitedness: null}}).state.minCitedness, null);
});

check("summary sentence covers each combination in plain language", () => {
  assert.equal(summarySentence(emptyState()), "Choose a topic, place, author or institution to get started.");
  assert.equal(
    summarySentence({...emptyState(), topics: ["air"]}, CATALOG),
    "One weekly email with new research on Air & atmosphere in Worldwide. You did not choose a place, so we use Worldwide. Add a place to narrow it.",
  );
  assert.equal(
    summarySentence({...emptyState(), authors: ["A1"], institutions: ["I1", "I2"]}, CATALOG),
    "One weekly email with new work from 1 author and 2 institutions.",
  );
  assert.equal(
    summarySentence({...emptyState(), topics: ["air", "soil_and_agriculture"], places: ["KE", "world"], authors: ["A1"]}, CATALOG),
    "One weekly email with new research on Air & atmosphere and Soil & agriculture in Kenya and Worldwide, plus new work from 1 author.",
  );
  assert.equal(summarySentence({...emptyState(), places: ["NO"]}, CATALOG), "One weekly email with new research on all topics in Norway.");
  const rows = summaryRows({...emptyState(), places: ["NO"], excludeSources: ["S1"], minCitedness: 1}, CATALOG);
  assert.equal(rows.topics, "All topics");
  assert.equal(rows.journals, "S1 excluded, minimum 1");
});

check("API errors map to calm sentences; 503 alerts_not_open is not a crash", () => {
  const notOpen = {ok: false, status: 503, error: "alerts_not_open"};
  assert.equal(isNotOpen(notOpen), true);
  assert.match(errorMessage(503, "alerts_not_open"), /open soon/);
  assert.match(errorMessage(403, "bot_check_failed"), /security check/);
  assert.match(errorMessage(429, "rate_limited"), /Too many requests/);
  assert.match(errorMessage(503, "alerts_busy"), /busy/);
  assert.match(errorMessage(400, "invalid_email"), /valid email/);
  assert.match(errorMessage(400, "too_many_places"), /Too many choices/);
  assert.match(errorMessage(0, "network"), /could not reach/);
  assert.match(errorMessage(500, "http_500"), /Your choices are kept/);
  assert.equal(isInvalidToken({ok: false, status: 400, error: "invalid_token"}), true);
  assert.equal(isInvalidToken(notOpen), false);
});

check("site root is found from /updates, /updates/* and a path prefix", () => {
  assert.equal(siteRootUrl("https://plastiverse.live/updates").href, "https://plastiverse.live/");
  assert.equal(siteRootUrl("https://plastiverse.live/updates/confirm?token=x").href, "https://plastiverse.live/");
  assert.equal(siteRootUrl("https://plastiverse.live/app/updates/manage").href, "https://plastiverse.live/app/");
  assert.equal(siteRootUrl("https://plastiverse.live/explore").href, "https://plastiverse.live/");
});

check("the topic catalog excludes the experimental topic and keeps the others in order", () => {
  assert.equal(TOPIC_CATALOG.length, 20);
  assert.ok(!TOPIC_CATALOG.some((t) => t.id === "culture_media_and_discourse"));
  assert.equal(TOPIC_CATALOG[0].id, "occurrence_and_monitoring");
});



check("hostile prefill values are dropped and escape() neutralises markup", () => {
  const hostile = [
    "<img src=x onerror=alert(1)>",
    '"><script>alert(1)</script>',
    "' onmouseover='alert(1)",
    "A5023888391<svg/onload=alert(1)>",
  ];
  const search = "?" + hostile.flatMap((h) => ["place", "topic", "author", "institution"].map((k) => `${k}=${encodeURIComponent(h)}`)).join("&");
  const prefill = parsePrefill(search, {catalog: CATALOG});
  assert.deepEqual([prefill.places, prefill.topics, prefill.authors, prefill.institutions], [[], [], [], []]);
  assert.equal(prefill.dropped.length, 16);
  assert.deepEqual(stateFromPrefill(prefill), emptyState());
  for (const h of hostile) {
    const out = esc(h);
    assert.ok(!/[<>"']/.test(out), out);
  }
  assert.equal(esc(null), "");
  assert.equal(esc("a&b"), "a&amp;b");
});

check("the privacy notice covers controller, purpose, data, processors, retention, tracking and rights", () => {
  const text = PRIVACY_NOTICE.toLowerCase();
  for (const needle of [
    "theplastiverse@gmail.com", "weekly research-update emails", "email address", "wording version", "delivery records",
    "cloudflare", "eu jurisdiction", "resend", "turnstile", "48 hours", "30 days", "28 days", "90 days", "keyed fingerprint",
    "no open or click tracking", "no images that report back", "access, correction, a copy or deletion", "withdraw", "data-protection authority", "one month",
  ]) {
    assert.ok(text.includes(needle), needle);
  }
  assert.match(PRIVACY_NOTICE, /^<details class="upd-notice" id="upd-privacy-notice">/);
});

// A tiny DOM stand-in for the token pages: records requests, storage use and address-bar changes.
function makeEl() {
  const children = new Map();
  const listeners = {};
  const el = {
    textContent: "", innerHTML: "", disabled: false, hidden: false, dataset: {}, listeners, focused: false,
    querySelector(sel) {
      if (!children.has(sel)) children.set(sel, makeEl());
      return children.get(sel);
    },
    querySelectorAll() { return []; },
    addEventListener(type, fn) { listeners[type] = fn; },
    focus() { el.focused = true; },
    async click() { await listeners.click({currentTarget: el, target: el}); },
  };
  return el;
}

function installBrowser({search = "", hash = "", responses}) {
  const requests = [];
  const urlCalls = [];
  const loc = {search, pathname: "/updates/x", hash};
  globalThis.location = loc;
  globalThis.history = {replaceState(_state, _title, url) { urlCalls.push(url); loc.search = ""; loc.hash = new URL(url, "https://plastiverse.live").hash; }};
  const trap = () => { throw new Error("browser storage must not be used"); };
  Object.defineProperty(globalThis, "localStorage", {configurable: true, get: trap});
  Object.defineProperty(globalThis, "sessionStorage", {configurable: true, get: trap});
  globalThis.document = {baseURI: "https://plastiverse.live/updates/x", createElement: makeEl, head: {append() {}}};
  globalThis.window = {turnstile: {render: () => 1, reset() {}}};
  globalThis.fetch = async (url, options = {}) => {
    const method = options.method || "GET";
    requests.push({url: String(url), method, body: options.body, headers: options.headers, fragment: loc.hash, credentials: options.credentials, referrerPolicy: options.referrerPolicy});
    const key = `${method} ${new URL(String(url)).pathname}`;
    const [status, data] = responses[key] || [404, {ok: false, error: "not_found"}];
    return {ok: status < 400, status, json: async () => data};
  };
  return {requests, urlCalls};
}

check("confirm page: token leaves the address bar, previews on load and confirms after the click", async () => {
  const {requests, urlCalls} = installBrowser({
    search: `?token=${TOKEN}`,
    responses: {"POST /alerts/confirm/preview": [200, {ok: true, valid: true}], "POST /alerts/confirm": [200, {ok: true, state: "active"}]},
  });
  const root = makeEl();
  await mountConfirm(root);
  assert.deepEqual(urlCalls, ["/updates/x"], "token removed with replaceState");
  assert.equal(location.search, "");
  assert.equal(requests.length, 1);
  assert.equal(new URL(requests[0].url).pathname, "/alerts/confirm/preview");
  await root.querySelector("[data-action]").querySelector("[data-confirm]").click();
  assert.equal(requests.length, 2);
  assert.equal(new URL(requests[1].url).pathname, "/alerts/confirm");
  for (const request of requests) {
    assert.equal(request.method, "POST");
    assert.equal(new URL(request.url).search, "");
    assert.deepEqual(JSON.parse(request.body), {token: TOKEN});
    assert.equal(request.credentials, "omit");
    assert.equal(request.referrerPolicy, "no-referrer");
  }
  assert.ok(!JSON.stringify(root).includes(TOKEN), "token is not written into the page");
});

check("unsubscribe page: no request on load, token stripped, one POST after the click", async () => {
  const {requests, urlCalls} = installBrowser({
    search: `?token=${TOKEN}`,
    responses: {"POST /alerts/unsubscribe": [200, {ok: true}]},
  });
  const root = makeEl();
  await mountUnsubscribe(root);
  assert.equal(requests.length, 0);
  assert.equal(urlCalls.length, 1);
  assert.ok(!urlCalls[0].includes("token"));
  await root.querySelector("[data-action]").querySelector("[data-stop]").click();
  assert.deepEqual(requests.map((r) => r.method), ["POST"]);
  const success = root.querySelector('[data-status="unsub"]');
  assert.match(success.textContent, /Weekly updates are stopped/);
  assert.equal(success.dataset.kind, "success");
  assert.equal(success.focused, true, "success is focused after the stop button is removed");
});

check("a malformed or missing token is stripped too and sends nothing", async () => {
  for (const search of ["?token=short", "?token=%3Cscript%3E", "?x=1"]) {
    const {requests, urlCalls} = installBrowser({search, responses: {}});
    const root = makeEl();
    await mountConfirm(root);
    assert.equal(requests.length, 0, search);
    assert.equal(urlCalls.length, 1, search);
    assert.match(root.querySelector('[data-status="confirm"]').textContent, /not valid/);
  }
});

check("manage page: token stripped, settings preview posts it in the body, refused links do not identify readers", async () => {
  const {requests, urlCalls} = installBrowser({
    search: `?token=${TOKEN}`,
    responses: {
      "POST /alerts/settings/preview": [400, {ok: false, error: "invalid_token"}],
      "GET /data/global/countries.json": [200, {countries: []}],
      "GET /data/global/regions.json": [200, {regions: []}],
    },
  });
  const root = makeEl();
  await mountManage(root);
  assert.equal(urlCalls.length, 1);
  assert.equal(requests.length, 0);
  await root.querySelector("[data-open-settings]").click();
  const posts = requests.filter((r) => r.method === "POST");
  assert.equal(posts.length, 1);
  assert.equal(new URL(posts[0].url).pathname, "/alerts/settings/preview");
  assert.equal(new URL(posts[0].url).search, "");
  assert.deepEqual(JSON.parse(posts[0].body), {token: TOKEN});
  assert.equal(posts[0].credentials, "include");
  const text = root.querySelector('[data-status="page"]').textContent;
  assert.match(text, /expired or was already used/);
  assert.ok(!/subscribed|no such|not found|unknown address/i.test(text));
});

check("manage page: exchanges once, then uses the cookie and CSRF header for saves and withdrawal", async () => {
  const csrfToken = "c".repeat(43);
  const {requests} = installBrowser({
    search: `?token=${TOKEN}`,
    responses: {
      "POST /alerts/settings/preview": [200, {
        ok: true, csrfToken, preferences: {rules: [{allTopics: true, topics: [], places: ["world"]}]},
      }],
      "POST /alerts/settings": [200, {ok: true}],
      "GET /data/global/countries.json": [200, {countries: []}],
      "GET /data/global/regions.json": [200, {regions: []}],
    },
  });
  const root = makeEl();
  await mountManage(root);
  assert.equal(requests.length, 0);
  await root.querySelector("[data-open-settings]").click();
  assert.equal(root.querySelector("[data-manage]").hidden, false);
  await root.querySelector("[data-save]").click();
  // The confirmation lands on the manage section's own save line, not inside the choices host.
  const saveLine = root.querySelector("[data-manage]").querySelector('[data-status="save"]');
  assert.match(saveLine.textContent, /^Saved at .+\. Your next weekly update uses these choices\.$/);
  assert.equal(saveLine.dataset.kind, "saved");
  assert.equal(root.querySelector("[data-save]").disabled, false);
  assert.equal(root.querySelector("[data-save]").textContent, "Save choices");
  await root.querySelector("[data-save]").click();
  await root.querySelector("[data-stop]").click();
  const [exchange, ...writes] = requests.filter((request) => request.method === "POST");
  assert.deepEqual(JSON.parse(exchange.body), {token: TOKEN});
  assert.equal(exchange.headers["X-Alerts-CSRF"], undefined);
  assert.equal(writes.length, 3);
  for (const request of [exchange, ...writes]) assert.equal(request.credentials, "include");
  for (const request of writes) {
    assert.equal(new URL(request.url).pathname, "/alerts/settings");
    assert.equal(request.headers["X-Alerts-CSRF"], csrfToken);
    assert.equal(JSON.parse(request.body).token, undefined);
  }
  assert.deepEqual(JSON.parse(writes[2].body), {action: "unsubscribe"});
  assert.equal(root.querySelector("[data-manage]").hidden, true);
  const stopped = root.querySelector('[data-status="page"]');
  assert.match(stopped.textContent, /Weekly updates are stopped/);
  assert.equal(stopped.dataset.kind, "success");
  assert.equal(stopped.focused, true, "manage page announces the visible stop confirmation");
});

check("all email pages strip fragment tokens before requesting anything and keep legacy link support", async () => {
  for (const [mount, path, click] of [
    [mountConfirm, "/alerts/confirm/preview", null],
    [mountManage, "/alerts/settings/preview", (root) => root.querySelector("[data-open-settings]").click()],
    [mountUnsubscribe, "/alerts/unsubscribe", (root) => root.querySelector("[data-action]").querySelector("[data-stop]").click()],
  ]) {
    const {requests, urlCalls} = installBrowser({
      search: `?token=${"s".repeat(43)}`, hash: `#token=${TOKEN}`,
      responses: {
        [`POST ${path}`]: [200, {ok: true, valid: true}],
        "GET /data/global/countries.json": [200, {countries: []}],
        "GET /data/global/regions.json": [200, {regions: []}],
      },
    });
    const root = makeEl();
    await mount(root);
    if (click) await click(root);
    assert.deepEqual(urlCalls, ["/updates/x"]);
    assert.equal(location.hash, "");
    assert.ok(requests.every((request) => request.fragment === ""));
    const post = requests.find((request) => new URL(request.url).pathname === path);
    assert.deepEqual(JSON.parse(post.body), {token: TOKEN});
  }
});

check("the shared header menu opens, closes on Escape and returns a cleanup", () => {
  const docListeners = {};
  const button = makeEl();
  button.setAttribute = () => {};
  button.focus = () => {};
  button.contains = () => false;
  const pop = makeEl();
  pop.hidden = true;
  pop.contains = () => false;
  const doc = {
    getElementById: (id) => (id === "upd-regions-btn" ? button : pop),
    addEventListener: (type, fn) => { docListeners[type] = fn; },
  };
  const off = mountShellMenu(doc);
  button.listeners.click();
  assert.equal(pop.hidden, false);
  docListeners.keydown({key: "Escape"});
  assert.equal(pop.hidden, true);
  assert.equal(typeof off, "function");
  assert.equal(typeof mountShellMenu({getElementById: () => null}), "function");
});

for (const run of queue) await run();
console.log(`${passed} updates model checks passed`);

// Regression (live smoke 2026-12-08): native fetch throws "Illegal invocation" unless called unbound.
{
  const {searchEntities} = await import("../framework/src/components/updates_lookup.js");
  const strictFetch = function (url) {
    if (this !== undefined && this !== globalThis) throw new TypeError("Illegal invocation");
    return Promise.resolve({ok: true, json: async () => ({results: [{id: "https://openalex.org/A5031423229", display_name: "Chelsea M. Rochman", hint: "University of Toronto, Canada", works_count: 282}]})});
  };
  const found = await searchEntities("authors", "rochman", {fetch: strictFetch});
  if (found.length !== 1 || found[0].id !== "A5031423229") throw new Error("searchEntities must call fetch unbound");
  console.log("ok - name search calls fetch unbound");
}
