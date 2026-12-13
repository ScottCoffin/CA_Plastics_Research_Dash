// Explore the data (GA-2b): the GA-1 prototype's script (.impeccable/sketches/global_app.html) as a
// module. The markup is static in explore.md, inside <div class="gx">; this module fetches
// explore.json, then fills the scope bar, the statement, the tabs and the panels, and keeps the
// #scope= and &view= hash state. Every query runs inside root, so ids stay unique per page.
import {globalDataUrl, siteRoot} from "./atlas.js";
import {attachMapGestures, boundaryPaths, foldName, frameXY, mountPlaceSearch, placeExtent, placeRows} from "./world_map.js";
import {denominatorShare, readDenominators} from "./v4_trend_model.js";
import {mountExploreSignpost} from "./explore_signpost.js";
import {createModalDrawer} from "./modal_drawer.js";

// A page-local place index loader. Failed requests leave the country fallback available and can be retried.
export function createLazyPlaceLoader(fetchPlaces, fallbackRows, toRows = placeRows) {
  let data = null, loadedRows = null, inFlight = null;
  return {
    get data() { return data; },
    get rows() { return loadedRows ?? fallbackRows; },
    load() {
      if (loadedRows) return Promise.resolve(loadedRows);
      if (!inFlight) {
        inFlight = Promise.resolve().then(fetchPlaces).then((payload) => {
          if (!payload) throw new Error("places.json returned no data");
          data = payload;
          loadedRows = toRows(payload);
          return loadedRows;
        }).catch(() => {
          data = null;
          inFlight = null;
          return fallbackRows;
        });
      }
      return inFlight;
    },
  };
}

// Start optional place data after the map has had a chance to paint. The idle deadline keeps
// the request from being postponed indefinitely; browsers without idle callbacks use a timer.
export function scheduleIdlePlaceLoad(load, {
  requestFrame = globalThis.requestAnimationFrame,
  requestIdle = globalThis.requestIdleCallback,
  setTimer = globalThis.setTimeout,
} = {}) {
  const start = () => {
    if (requestIdle) requestIdle(load, {timeout: 1000});
    else setTimer(load, 1000);
  };
  if (requestFrame) requestFrame(start);
  else setTimer(start, 0);
}

export function loadAndApplyPlaces(loader, apply, afterApply) {
  return loader.load().then(() => {
    if (!loader.data) return false;
    apply();
    afterApply?.();
    return true;
  });
}

// Pure helpers over countries.json (PLAT-4 slice 4: unscreened query hits, schema plat4b-v1). Exported for the
// Node runtime test. A country absent from the file gives null, and the page keeps its sample or preview.
const COUNTRIES_SCHEMA = "plat4b-v1";
export function countrySeries(payload, iso) {
  if (payload?.schema_version !== COUNTRIES_SCHEMA || !Array.isArray(payload.countries)) return null;
  const entry = payload.countries.find((c) => c.iso === iso);
  if (!entry) return null;
  const years = payload.years || {};
  const rows = [];
  let partial = null;
  for (const g of entry.works_by_year || []) {
    if (g.partial) partial = [g.year, g.count];
    else rows.push([g.year, g.count]);
  }
  rows.sort((a, b) => a[0] - b[0]);
  return {entry, from: years.first ?? rows[0]?.[0] ?? null, last: years.last_complete ?? null, partial, rows};
}
export function tierNote(entry) {
  return entry?.tier === "C" ? "Few works (under 50); treat as indicative." : null;
}
export function topTopics(entry, n = 3) {
  return (entry?.top_primary_topics || []).slice(0, n);
}

export function continentScopeSlug(name) {
  return String(name).toLowerCase().replace(/\s+/g, "-");
}
export function continentSample(payload) {
  if (!payload || payload.kind !== "continent" || !Array.isArray(payload.recent_works)) return null;
  return {
    authors: (payload.top_researchers || []).map((x) => ({key: x.id, name: x.name, count: x.works})),
    institutions: (payload.top_institutions || []).map((x) => ({key: x.id, name: x.name, count: x.works})),
    topics: (payload.top_topics || []).map((x) => ({key: x.id, name: x.name, count: x.count})),
    years: (payload.works_by_year || []).map((x) => ({key: x.year, count: x.count})),
    recent: payload.recent_works,
    countries: payload.countries || [],
    country_links: payload.country_links || [],
  };
}

// The pure map helpers (projection, zoom, gestures, place search) live in world_map.js, which the ambassadors page
// shares. They are re-exported here so the runtime tests keep importing them from explore.js.
export {
  MIN_EXTENT_KM, TOUCH_HINT, WHEEL_HINT, ZOOM_MAX, clampView, clampWidth, dragMode, foldName, frameExtent, frameXY,
  minimumBox, nextActive, placeRows, searchPlaces, wheelFactor, wheelZooms, zoomView,
} from "./world_map.js";

// Listed regions (regions.json, schema regions-v1) keyed by ISO. California's entry is "US-CA", so it has
// a separate link from the United States country page.
const REGIONS_SCHEMA = "regions-v1";
export function regionsByIso(payload) {
  const byIso = new Map();
  if (payload?.schema_version !== REGIONS_SCHEMA || !Array.isArray(payload.regions)) return byIso;
  for (const r of payload.regions) if (r?.iso && r.slug) byIso.set(r.iso, r);
  return byIso;
}
// A region page URL under the site root (siteRoot), never a hard-coded host.
export function regionPageUrl(slug, route = "", root = siteRoot()) {
  const folder = String(slug).replace(/[^a-z0-9_-]/g, "");
  return new URL(route ? `${folder}/${route}` : `${folder}/`, root).href;
}

export async function mountExplore(root) {
  const regionsResponse = fetch(globalDataUrl("regions.json"), {cache: "no-cache"}).catch(() => null);
  const [response, worldResponse] = await Promise.all([
    fetch(globalDataUrl("explore.json"), {cache: "no-cache"}),
    fetch(new URL("assets/world/world_simple.json", siteRoot()), {cache: "no-cache"}).catch(() => null),
  ]);
  if (!response.ok) throw new Error(`explore.json returned HTTP ${response.status}`);
  const D = await response.json();
  // regions.json is optional: without it every country gets the plain rollout note.
  const REGION_BY_ISO = new Map();
  // The boundary layers come from world.json (same frame as the raster). Without it the map has no boundary lines.
  const WORLD = worldResponse?.ok ? await worldResponse.json().catch(() => null) : null;
  const BOUNDARY = boundaryPaths(WORLD);
  const G = D.grid, S = D.sample.scopes;
  const fmt = (n) => Number(n).toLocaleString("en-US");
  const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0) + "%";
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const $ = (s, r = root) => r.querySelector(s);
  const ARROW = '<svg class="i" viewBox="0 0 14 10" aria-hidden="true"><path d="M1 5h11M8 1l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
  const CHEV = '<svg width="10" height="7" viewBox="0 0 10 7" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>';
  const MENU = '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 4h12M2 8h12M2 12h12" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>';
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  // Global listeners outlive the page when Framework's router swaps pages; they stop once root is gone.
  const attached = () => root.isConnected;
  const menuModal = createModalDrawer($("#drawer"), document);
  const menuObserver = new MutationObserver(() => {
    if (!attached()) { menuModal.close(); menuObserver.disconnect(); }
  });
  menuObserver.observe(document.documentElement, {childList: true, subtree: true});
  window.addEventListener("pagehide", () => menuModal.close(), {once: true});

  // ---- model ----------------------------------------------------------------------------
  const C = Object.fromEntries(D.countries.map((c) => [c.iso, c]));
  const COUNTRIES = D.countries.filter((c) => c.works > 0).sort((a, b) => b.works - a.works);
  COUNTRIES.forEach((c, i) => (c.rank = i + 1));
  const COUNTRY_SEARCH_ROWS = COUNTRIES.map((c) => ({name: c.name, kind: "country", parent: "", iso: c.iso, geom: null, key: foldName(c.name), alt: [], population: c.works}));
  const placeLoader = createLazyPlaceLoader(async () => {
    const r = await fetch(globalDataUrl("places.json"), {cache: "no-cache"});
    if (!r.ok) throw new Error(`places.json returned HTTP ${r.status}`);
    return r.json();
  }, COUNTRY_SEARCH_ROWS);
  let PLACE_GEO = {}, PLACE_NAME = {}, MARKERS = [], placeDataApplied = false, framedPlaceScope = null;
  function applyPlaceData() {
    const rows = placeLoader.rows;
    const credit = $("#places-credit");
    if (credit) credit.textContent = " Place names: GeoNames (CC BY 4.0) and Natural Earth.";
    PLACE_GEO = Object.fromEntries(rows.filter((r) => r.kind === "country").map((r) => [r.iso, r.geom]));
    PLACE_NAME = Object.fromEntries(rows.filter((r) => r.kind === "country").map((r) => [r.iso, r.name]));
    MARKERS = Array.isArray(placeLoader.data?.markers) ? placeLoader.data.markers : [];
    if (mapEl && MARKERS.length) {
      root.querySelectorAll("#map, svg.map-inset[data-ready]").forEach((svg) => {
        svg.querySelectorAll(".sm").forEach((marker) => marker.remove());
        if (svg.id === "map") $("#extent", svg)?.insertAdjacentHTML("beforebegin", markerSvg());
        else svg.insertAdjacentHTML("beforeend", markerSvg({inset: true}));
      });
      sizeMarkers();
    }
  }
  function updatePlaceData(reframeKey = null) {
    return loadAndApplyPlaces(placeLoader, () => {
      if (placeDataApplied) return;
      applyPlaceData();
      placeDataApplied = true;
    }, () => {
      if (reframeKey && scopeKey(scope) === reframeKey && scope.kind === "country" &&
          !C[scope.iso].runs.length && PLACE_GEO[scope.iso] && framedPlaceScope !== reframeKey && mapEl) {
        framedPlaceScope = reframeKey;
        paintMapScope(true);
      }
    });
  }
  function loadPlaceGeometryForScope() {
    if (scope.kind !== "country" || C[scope.iso].runs.length || PLACE_GEO[scope.iso]) return;
    const key = scopeKey(scope);
    updatePlaceData(key);
  }
  const CONTS = ["Asia", "Europe", "North America", "South America", "Africa", "Oceania"].map((name) => {
    const list = COUNTRIES.filter((c) => c.continent === name);
    return {name, list, works: list.reduce((s, c) => s + c.works, 0), week: list.reduce((s, c) => s + c.week, 0)};
  }).sort((a, b) => b.works - a.works);
  const contOf = (name) => CONTS.find((c) => c.name === name);
  const NOW_Y = new Date().getFullYear();
  const years = Object.entries(D.trend_world).map(([y, n]) => [+y, n]).filter(([y]) => y <= NOW_Y);
  const lastYear = Math.max(...years.map((y) => y[0]));
  const recentWorld = years.filter(([y]) => y > lastYear - 5).reduce((s, [, n]) => s + n, 0);
  const totalWorld = D.totals.works_all;
  const fetched = new Date(D.fetched_at).toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric"});
  const SRC = `OpenAlex, plastics query ${D.query_version}, fetched ${fetched}.`;

  // scope: {kind: "world"} | {kind: "cont", name} | {kind: "country", iso}
  let scope = {kind: "world"}, tab = "countries";
  // A place picked from search (a region or city) zooms to its box inside its country's scope; null otherwise.
  let focusGeo = null, focusIso = null;
  const scopeKey = (s) => (s.kind === "world" ? "world" : s.kind === "cont" ? "cont:" + s.name : s.iso);
  const parseScope = (k) => (!k || k === "world" ? {kind: "world"} : k.startsWith("cont:") && contOf(k.slice(5)) ? {kind: "cont", name: k.slice(5)} : C[k] && C[k].works ? {kind: "country", iso: k} : {kind: "world"});
  const THE = new Set(["US", "GB", "NL", "AE", "PH", "DO", "CF", "BS", "GM", "MV", "KM", "SB", "SC", "CD", "CG", "CZ"]);
  const inName = (iso) => (THE.has(iso) ? "the " : "") + C[iso].name;
  const scopeName = (s = scope) => (s.kind === "world" ? "World" : s.kind === "cont" ? s.name : C[s.iso].name);
  const scopeWorks = (s = scope) => (s.kind === "world" ? totalWorld : s.kind === "cont" ? contOf(s.name).works : C[s.iso].works);
  const sampleOf = (s = scope) => (s.kind === "world" ? S.world : s.kind === "country" ? S[s.iso] : null);
  const continentLoads = new Map();
  const continentPayload = new Map();
  function loadContinent(name) {
    const slug = continentScopeSlug(name);
    if (!continentLoads.has(slug)) {
      const request = fetch(globalDataUrl(`scopes/${slug}.json`), {cache: "no-cache"})
        .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
        .then((p) => {
          const adapted = continentSample(p);
          if (!adapted) throw new Error("invalid continent scope payload");
          continentPayload.set(slug, adapted);
          return adapted;
        })
        .catch(() => { continentPayload.set(slug, null); return null; });
      continentLoads.set(slug, request);
    }
    return continentLoads.get(slug);
  }
  function sampleForScope() {
    if (scope.kind !== "cont") return sampleOf();
    return continentPayload.get(continentScopeSlug(scope.name)) || null;
  }
  function continentLoadNotice(what) {
    const slug = continentScopeSlug(scope.name);
    if (!continentLoads.has(slug)) {
      const name = scope.name;
      const activeTab = tab;
      loadContinent(name).then(() => {
        if (root.isConnected && scope.kind === "cont" && scope.name === name && tab === activeTab) renderPanel();
      });
      return `<p class="lede">Loading ${esc(what.toLowerCase())} for ${esc(scope.name)}.</p>`;
    }
    if (continentPayload.get(slug) === null) {
      return `<p class="lede">${esc(what)} for ${esc(scope.name)} could not load. Reload the page to try again.</p>`;
    }
    return `<p class="lede">Loading ${esc(what.toLowerCase())} for ${esc(scope.name)}.</p>`;
  }
  // countries.json, fetched once when a country scope first needs it. undefined: not loaded yet; null: absent.
  let countryFile;
  let countryLoad = null;
  function loadCountryFile() {
    if (!countryLoad) {
      countryLoad = fetch(globalDataUrl("countries.json"), {cache: "no-cache"})
        .then((r) => (r.ok ? r.json() : null))
        .then((p) => (countryFile = p?.schema_version === COUNTRIES_SCHEMA ? p : null))
        .catch(() => (countryFile = null));
    }
    return countryLoad;
  }

  // ---- popovers -------------------------------------------------------------------------
  let openPop = null;
  function closePop(focusBack = true) {
    if (!openPop) return;
    const {el, btn, temp} = openPop;
    if (temp) el.remove(); else el.hidden = true;
    btn?.setAttribute("aria-expanded", "false");
    if (focusBack) btn?.focus();
    openPop = null;
  }
  function showPop(btn, el, temp) {
    closePop(false);
    el.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    openPop = {el, btn, temp};
    el.querySelector("a, button")?.focus();
  }
  document.addEventListener("click", (e) => {
    if (attached() && openPop && !openPop.el.contains(e.target) && !openPop.btn.contains(e.target)) closePop(false);
  });
  document.addEventListener("keydown", (e) => {
    if (!attached()) return;
    if (e.key === "Escape") { if (openPop) closePop(); else if ($("#drawer").classList.contains("open")) closeDrawer(); }
    if ($("#drawer").classList.contains("open")) menuModal.keydown(e);
    if (openPop && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      const items = [...openPop.el.querySelectorAll(".opt")];
      const i = items.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
    }
  });
  const regionsBtn = $("#regions-btn");
  regionsBtn.addEventListener("click", () => (openPop?.btn === regionsBtn ? closePop() : showPop(regionsBtn, $("#regions-pop"))));

  function optHTML(o) {
    return `<button type="button" class="opt" data-scope="${esc(o.key)}"${o.cur ? ' aria-current="true"' : ""}><span></span><span>${esc(o.label)}</span><span class="n">${fmt(o.works)}</span></button>`;
  }
  function listPop(btn, title, note, opts) {
    const el = document.createElement("div");
    el.className = "pop";
    el.innerHTML = `<div class="pop-h">${esc(title)}<span>${note}</span></div><div class="pop-list">${opts.map(optHTML).join("")}</div>`;
    const r = btn.getBoundingClientRect();
    el.style.position = "fixed";
    el.style.left = Math.min(r.left, innerWidth - 376) + "px";
    el.style.top = r.bottom + 6 + "px";
    root.append(el); // inside root, so the .gx rules apply to the list
    el.addEventListener("click", (e) => { const b = e.target.closest("[data-scope]"); if (b) { closePop(false); go(parseScope(b.dataset.scope)); } });
    showPop(btn, el, true);
  }

  // ---- the ladder -----------------------------------------------------------------------
  function ladderSteps() {
    const steps = [{label: "World", works: totalWorld, kind: "world"}];
    const cont = scope.kind === "cont" ? scope.name : scope.kind === "country" ? C[scope.iso].continent : null;
    steps.push(cont ? {label: cont, works: contOf(cont).works, kind: "cont", name: cont} : {label: "Choose a continent", ghost: true, kind: "cont"});
    if (cont) steps.push(scope.kind === "country" ? {label: C[scope.iso].name, works: C[scope.iso].works, kind: "country", iso: scope.iso} : {label: "Choose a country", ghost: true, kind: "country", cont});
    return steps;
  }
  function renderLadder() {
    const steps = ladderSteps(), last = steps.filter((s) => !s.ghost).length - 1;
    const ol = $("#ladder");
    ol.innerHTML = steps.map((s, i) => `<li><button type="button" class="step${s.ghost ? " ghost" : ""}${i === last ? " cur" : ""}" data-i="${i}" aria-haspopup="true" aria-expanded="false"${i === last ? ' aria-current="location"' : ""}>${esc(s.label)}${s.works ? ` <span class="n">${fmt(s.works)}</span>` : ""}${CHEV}</button></li>`).join("");
    const region = scope.kind === "country" && REGION_BY_ISO.get(scope.iso);
    if (region) ol.insertAdjacentHTML("beforeend", `<li><a class="step region-link" href="${regionPageUrl(region.slug)}">Open the ${esc(region.name)} region page ${ARROW}</a></li>`);
    ol.querySelectorAll("button.step").forEach((b) => b.addEventListener("click", () => {
      if (openPop?.btn === b) return closePop();
      const s = steps[+b.dataset.i];
      if (s.kind === "world") listPop(b, "World", "continent counts sum their countries", [{key: "world", label: "Whole world", works: totalWorld, cur: scope.kind === "world"}, ...CONTS.map((c) => ({key: "cont:" + c.name, label: c.name, works: c.works}))]);
      else if (s.kind === "cont") listPop(b, "Continents", "sums of country counts", CONTS.map((c) => ({key: "cont:" + c.name, label: c.name, works: c.works, cur: c.name === s.name})));
      else { const cont = s.cont || C[s.iso].continent; const list = contOf(cont).list; listPop(b, cont, `${list.length} countries`, list.map((c) => ({key: c.iso, label: c.name, works: c.works, cur: c.iso === s.iso}))); }
    }));
    paintMenuBtn();
  }
  // On phones this button is the menu: it names the current view and scope, then the scope's works.
  function paintMenuBtn() {
    const sb = $("#scope-btn"), label = viewLabel(tab);
    sb.innerHTML = `${MENU}<span class="menu-t">${esc(label)} · ${esc(scopeName())}</span> <span class="n">${fmt(scopeWorks())}</span>`;
    // The name starts with the visible text (WCAG 2.5.3); at phone width only the count shows.
    sb.setAttribute("aria-label", `${label} · ${scopeName()} ${fmt(scopeWorks())} works. Open views and scope`);
  }

  // Choosing a place. A country with works scopes the page to it; a region or city scopes to its country and zooms
  // to its own box; a place with no works in explore.json only zooms the map, and the scope stays the world.
  function selectPlace(iso, box = null) {
    focusIso = iso;
    if (C[iso]?.works > 0) go({kind: "country", iso}, {focus: box});
    else go({kind: "world"}, {focus: box || PLACE_GEO[iso] || null});
  }

  // ---- find a place (combobox): countries, first-level regions and cities ----------------------
  // A place is offered when its country has works to scope to. Without places.json the list is the countries.
  const KIND_LABEL = {country: "Country", admin1: "Region", city: "City"};
  // A place whose country has no works in explore.json still zooms the map (see selectPlace).
  // Matches come from world_map.js (the same search as the ambassadors page). A country with works scopes the page;
  // every other place zooms the map to its box.
  const placeSub = (r) => (r.kind === "country" ? C[r.iso]?.continent || "Country" : `${KIND_LABEL[r.kind]}, ${r.parent}`);
  const placeCount = (r) => (r.kind === "country" && C[r.iso] ? fmt(C[r.iso].works) : "");
  function pickPlace(r) { closeDrawer(false); selectPlace(r.iso, r.kind === "country" ? null : r.geom); }
  function mountFind(host, id) {
    const input = mountPlaceSearch(host, {id, rows: () => placeLoader.rows, sub: placeSub, count: placeCount, onPick: pickPlace});
    let refreshed = false;
    const load = () => updatePlaceData().then((loaded) => {
      if (!loaded || refreshed) return;
      refreshed = true;
      input.dispatchEvent(new Event("input", {bubbles: true}));
    });
    input.addEventListener("focus", load);
    input.addEventListener("input", load);
  }

  // ---- mobile drawer ---------------------------------------------------------------------
  function renderDrawer() {
    const cont = scope.kind === "cont" ? scope.name : scope.kind === "country" ? C[scope.iso].continent : null;
    const row = (key, label, works, d, on) => `<li><button type="button" class="opt${on ? " on" : ""}" style="--d:${d}" data-scope="${esc(key)}"${on ? ' aria-current="true"' : ""}><span></span><span>${esc(label)}</span><span class="n">${fmt(works)}</span></button></li>`;
    let h = row("world", "World", totalWorld, 0, scope.kind === "world");
    for (const c of CONTS) {
      h += row("cont:" + c.name, c.name, c.works, 1, scope.kind === "cont" && scope.name === c.name);
      if (c.name === cont) for (const k of c.list.slice(0, 40)) h += row(k.iso, k.name, k.works, 2, scope.kind === "country" && scope.iso === k.iso);
    }
    // The site header's Regions menu already lists every region page.
    $("#views").innerHTML = TABS.map(([id]) => `<li><button type="button" class="opt${id === tab ? " on" : ""}" data-view="${id}"${id === tab ? ' aria-current="page"' : ""}><span></span><span>${esc(viewLabel(id))}</span></button></li>`).join("");
    $("#vlad").innerHTML = h;
  }
  $("#vlad").addEventListener("click", (e) => { const b = e.target.closest("[data-scope]"); if (b) { closeDrawer(false); go(parseScope(b.dataset.scope)); } });
  $("#views").addEventListener("click", (e) => { const b = e.target.closest("[data-view]"); if (b) chooseView(b.dataset.view); });
  // A view picked from the menu: show it, then move focus to its panel and scroll it below the sticky bars.
  function chooseView(id) {
    closeDrawer(false);
    setTab(id);
    const panel = $("#panel-" + id);
    panel.focus({preventScroll: true});
    panel.scrollIntoView({block: "start"});
  }
  function openDrawer() { renderDrawer(); $("#drawer").classList.add("open"); menuModal.open(); $("#scope-btn").setAttribute("aria-expanded", "true"); $("#drawer-x").focus(); }
  function closeDrawer(focus = true) { $("#drawer").classList.remove("open"); menuModal.close(); $("#scope-btn").setAttribute("aria-expanded", "false"); if (focus) $("#scope-btn").focus(); }
  $("#scope-btn").addEventListener("click", openDrawer);
  $("#drawer-x").addEventListener("click", () => closeDrawer());
  $("#drawer .scrim").addEventListener("click", () => closeDrawer());

  // ---- head ----------------------------------------------------------------------------
  function renderHead() {
    const h1 = $("#h1"), st = $("#statement");
    if (scope.kind === "world") {
      h1.textContent = "Plastics research, worldwide.";
      st.innerHTML = `<span class="m">${fmt(totalWorld)}</span> works under the plastics query, with authors in <span class="m">${COUNTRIES.length}</span> countries. <span class="m">${pct(recentWorld, totalWorld)}</span> were published in the last five years; <span class="m">${fmt(D.totals.works_week)}</span> arrived this week.`;
    } else if (scope.kind === "cont") {
      const c = contOf(scope.name), lead = c.list[0];
      h1.textContent = scope.name;
      st.innerHTML = `<span class="m">${c.list.length}</span> countries with plastics research. <b>${esc(inName(lead.iso)).replace(/^the /, "The ")}</b> leads with <span class="m">${fmt(lead.works)}</span> works, followed by ${esc(inName(c.list[1].iso))} and ${esc(inName(c.list[2].iso))}.`;
    } else {
      const c = C[scope.iso];
      h1.textContent = c.name;
      st.innerHTML = `<span class="m">${fmt(c.works)}</span> works with at least one author in ${esc(inName(c.iso))}, <b>${ordinal(c.rank)}</b> of ${COUNTRIES.length} countries. <span class="m">${pct(c.recent5, c.works)}</span> appeared in the last five years; <span class="m">${fmt(c.week)}</span> this week.`;
    }
  }
  const ordinal = (n) => n + (["th", "st", "nd", "rd"][(n % 100 > 10 && n % 100 < 14) ? 0 : n % 10] || "th");

  // ---- tabs ----------------------------------------------------------------------------
  const TABS = [["countries", "Countries"], ["evidence", "Evidence map"], ["trend", "Trend"], ["experts", "Authors"], ["institutions", "Institutions"], ["network", "Network"], ["works", "Works"]];
  const viewLabel = (id) => (id === "countries" && scope.kind === "country" ? "Overview" : TABS.find((t) => t[0] === id)[1]);
  function renderTabs() {
    $("#tabs").innerHTML = TABS.map(([id]) => `<button type="button" role="tab" class="tab" id="tab-${id}" aria-controls="panel-${id}" aria-selected="${id === tab}" tabindex="${id === tab ? 0 : -1}">${viewLabel(id)}</button>`).join("");
    $("#panels").innerHTML = TABS.map(([id]) => `<section class="panel" role="tabpanel" id="panel-${id}" aria-labelledby="tab-${id}" tabindex="0"${id === tab ? "" : " hidden"}></section>`).join("");
  }
  $("#tabs").addEventListener("click", (e) => { const t = e.target.closest(".tab"); if (t) setTab(t.id.slice(4)); });
  $("#tabs").addEventListener("keydown", (e) => {
    const ids = TABS.map((t) => t[0]), i = ids.indexOf(tab);
    const j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? ids.length - 1 : null;
    if (j === null) return;
    e.preventDefault();
    setTab(ids[(j + ids.length) % ids.length]);
    $("#tab-" + tab).focus();
  });
  function setTab(id) {
    tab = id;
    root.querySelectorAll(".tab").forEach((t) => { const on = t.id === "tab-" + id; t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1; });
    root.querySelectorAll(".panel").forEach((p) => (p.hidden = p.id !== "panel-" + id));
    writeHash();
    paintMenuBtn();
    renderPanel();
  }

  // ---- the map -------------------------------------------------------------------------
  // The world frame carries an empty Arctic band above the first raster row, so labels never sit on land at the top.
  const BAND = 12 * G.v, H = G.rows * G.v, FULL = [0, G.y0 - BAND, G.w, H + BAND], ASPECT = G.w / (H + BAND), CELL = G.u * 0.8;
  // Narrow cards (under 640 px): a single map for a continent or country is portrait; a world scope is two panes over the raster.
  const PORTRAIT = 3 / 5;
  const PAIR = [["Americas", [0, G.y0, 78 * G.u, H]], ["Europe, Africa, Asia and Oceania", [76 * G.u, G.y0, 108 * G.u, H]]];
  const step = (w) => (w >= 3000 ? "s3" : w >= 300 ? "s2" : w >= 30 ? "s1" : w > 0 ? "s0" : "sx");
  const cellD = (cells) => cells.map(([c, r]) => `M${(c * G.u).toFixed(1)} ${(G.y0 + r * G.v).toFixed(1)}h${CELL.toFixed(2)}v${CELL.toFixed(2)}h-${CELL.toFixed(2)}z`).join("");
  const runsCells = (runs) => runs.flatMap(([c, r, n]) => Array.from({length: n}, (_, k) => [c + k, r]));
  let vb = FULL.slice(), vbAspect = ASPECT, mapEl = null, tween = 0;
  // Set on pointerdown and kept until the next one: a drag must not also count as a click on a country.
  const drag = {moved: false};

  // Small countries: one dot each at its centroid, focusable and clickable when the country has works.
  function markerSvg({inset = false} = {}) {
    return MARKERS.map(([iso, lon, lat]) => {
      const c = C[iso], name = c?.name || PLACE_NAME[iso] || iso, on = c?.works > 0;
      const [x, y] = frameXY(lon, lat);
      const at = `cx="${x.toFixed(1)}" cy="${y.toFixed(1)}"`;
      const works = on ? `${fmt(c.works)} works` : "no works counted";
      const interaction = inset ? 'tabindex="-1" aria-hidden="true"' : `tabindex="0" role="button" aria-label="${esc(name)}, ${works}. Select to zoom the map to it."`;
      return `<g class="sm${on ? "" : " none"}" data-iso="${iso}" ${interaction}><circle class="sm-hit" ${at} r="8"/><circle class="sm-dot" ${at} r="3"/></g>`;
    }).join("");
  }
  // Dots and hit areas keep a constant size on screen: their radius follows the viewBox width.
  function sizeMarkers() {
    const k = vb[2];
    mapEl?.querySelectorAll(".sm-dot").forEach((d) => d.setAttribute("r", (k * 0.005).toFixed(3)));
    mapEl?.querySelectorAll(".sm-hit").forEach((d) => d.setAttribute("r", (k * 0.014).toFixed(3)));
  }
  function mapHTML() {
    const paths = D.countries.filter((c) => c.runs.length).map((c) => `<path class="c ${step(c.works)}" data-iso="${c.iso}" d="${cellD(runsCells(c.runs))}"/>`).join("");
    const body = `${paths}<path class="pg" d="${BOUNDARY.pacific}"/><path class="bd" d="${BOUNDARY.disputed}"/>`;
    // Inset paths are filled on first display; the main map is the only path copy at mount.
    const pane = ([label, [x, y, w, h]]) => `<figure class="mp"><figcaption class="mcap">${label}</figcaption><div class="mp-box" style="aspect-ratio:${w} / ${h}"><svg class="map map-inset" viewBox="${x} ${y} ${w} ${h}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${label}: plastics works by country."></svg></div></figure>`;
    mapBody = body;
    return `<div class="mapcard"><div class="map-tools" id="map-tools"></div><div class="mapbox" id="mapbox" style="--ga-ar:${G.w} / ${(H + BAND).toFixed(1)}">
    <svg class="map" id="map" tabindex="0" viewBox="${vb.join(" ")}" preserveAspectRatio="xMidYMid meet" role="group" aria-label="World map of plastics works by country. Every country is also listed in the table below. Small countries are buttons. Hold Ctrl and scroll, or click the map first, to zoom; drag to pan; with the map focused, plus and minus zoom, arrow keys pan and 0 resets.">${body}${markerSvg()}<rect class="extent" id="extent" x="0" y="0" width="0" height="0" style="display:none"/></svg>
    <div class="panes" id="panes">${PAIR.map(pane).join("")}</div>
    <div class="maptip" id="tip" hidden></div>
    <div class="map-zoom" role="group" aria-label="Map zoom">
      <button type="button" class="btn" id="zoom-in" aria-label="Zoom in" title="Zoom in">+</button>
      <button type="button" class="btn" id="zoom-out" aria-label="Zoom out" title="Zoom out">&minus;</button>
      <button type="button" class="btn" id="zoom-reset" aria-label="Reset map view" title="Reset map view">Reset</button>
    </div>
    <div class="map-hint" id="map-hint" aria-live="polite"></div>
  </div>
  <div class="legend"><div class="ramp">works per country <i style="background:var(--pv-wash)"></i><i style="background:var(--pv-mint)"></i><i style="background:var(--pv-slate-2)"></i><i style="background:var(--pv-slate)"></i> under 30 · 30–299 · 300–2,999 · 3,000+</div><p>Select a country to scope every view to it. Countries too small for this map are in the table.</p><p class="keys"><span><svg width="26" height="8" aria-hidden="true"><line x1="0" y1="4" x2="26" y2="4" stroke="var(--pv-ink-2)" stroke-width="1" stroke-dasharray="4 3"/></svg>Disputed boundary, as drawn by Natural Earth</span><span><svg width="26" height="8" aria-hidden="true"><line x1="0" y1="4" x2="26" y2="4" stroke="var(--pv-slate-2)" stroke-width="1.2" stroke-linecap="round" stroke-dasharray="0 3.2"/></svg>Pacific grouping</span></p><p class="credit">Boundaries: Natural Earth, including its disputed-area lines. Hold Ctrl and scroll to zoom (or click the map first); two fingers pan and pinch on touch; double-click to zoom in; with the map focused, + and &minus; zoom, arrow keys pan, 0 resets.</p></div></div>`;
  }
  let mapBody = "";
  function ensureInsets() {
    if (!$(".mapcard.pair")) return;
    $("#panes").querySelectorAll("svg.map-inset:not([data-ready])").forEach((svg) => {
      svg.innerHTML = mapBody + markerSvg({inset: true});
      svg.dataset.ready = "true";
      svg.addEventListener("click", (e) => {
        if (drag.moved) return;
        const p = e.target.closest?.(".c, .sm");
        if (!p) return;
        if (p.classList.contains("c")) { if (C[p.dataset.iso]?.works) go({kind: "country", iso: p.dataset.iso}); }
        else selectPlace(p.dataset.iso, PLACE_GEO[p.dataset.iso] || null);
      });
      svg.addEventListener("pointermove", (e) => {
        const p = e.target.closest?.(".c, .sm");
        root.querySelectorAll(".c.hov").forEach((item) => item.classList.remove("hov"));
        if (p?.classList.contains("c")) root.querySelectorAll(`.c[data-iso="${p.dataset.iso}"]`).forEach((item) => item.classList.add("hov"));
        const tip = $("#tip"), box = $("#mapbox");
        if (!p) { tip.hidden = true; return; }
        const iso = p.dataset.iso, c = C[iso], r = box.getBoundingClientRect();
        tip.innerHTML = `${esc(c?.name || PLACE_NAME[iso] || iso)}<br><span class="m">${c?.works ? fmt(c.works) + " works · " + pct(c.recent5, c.works) + " last 5 y" : "no works counted"}</span>`;
        tip.hidden = false;
        const x = e.clientX - r.left, y = e.clientY - r.top;
        tip.style.left = Math.min(x + 14, r.width - tip.offsetWidth - 6) + "px";
        tip.style.top = Math.max(y - tip.offsetHeight - 12, 6) + "px";
      });
      svg.addEventListener("pointerleave", () => {
        root.querySelectorAll(".c.hov").forEach((item) => item.classList.remove("hov"));
        $("#tip").hidden = true;
      });
      svg.addEventListener("keydown", (e) => {
        const m = e.target.closest?.(".sm");
        if (m && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); selectPlace(m.dataset.iso, PLACE_GEO[m.dataset.iso] || null); }
      });
    });
  }
  function wireMap() {
    mapEl = $("#map");
    const tip = $("#tip"), box = $("#mapbox");
    let hov = null;
    // The panes repeat each country, so hover lights every copy of it.
    const hover = (iso) => {
      if (iso === hov) return;
      hov = iso;
      box.querySelectorAll(".c.hov").forEach((el) => el.classList.remove("hov"));
      if (iso) box.querySelectorAll(`.c[data-iso="${iso}"]`).forEach((el) => el.classList.add("hov"));
    };
    box.querySelectorAll("svg.map").forEach((svg) => {
      svg.addEventListener("pointermove", (e) => {
        const p = e.target.closest?.(".c, .sm");
        hover(p && p.classList.contains("c") ? p.dataset.iso : null);
        if (!p) { tip.hidden = true; return; }
        const iso = p.dataset.iso, c = C[iso], r = box.getBoundingClientRect();
        tip.innerHTML = `${esc(c?.name || PLACE_NAME[iso] || iso)}<br><span class="m">${c?.works ? fmt(c.works) + " works · " + pct(c.recent5, c.works) + " last 5 y" : "no works counted"}</span>`;
        tip.hidden = false;
        const x = e.clientX - r.left, y = e.clientY - r.top;
        tip.style.left = Math.min(x + 14, r.width - tip.offsetWidth - 6) + "px";
        tip.style.top = Math.max(y - tip.offsetHeight - 12, 6) + "px";
      });
      svg.addEventListener("pointerleave", () => { hover(null); tip.hidden = true; });
      svg.addEventListener("click", (e) => {
        if (drag.moved) return;
        const p = e.target.closest?.(".c");
        if (p) { if (C[p.dataset.iso].works) go({kind: "country", iso: p.dataset.iso}); return; }
        const m = e.target.closest?.(".sm");
        if (m) selectPlace(m.dataset.iso, PLACE_GEO[m.dataset.iso] || null);
      });
      svg.addEventListener("keydown", (e) => {
        const m = e.target.closest?.(".sm");
        if (m && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); selectPlace(m.dataset.iso, PLACE_GEO[m.dataset.iso] || null); }
      });
    });
    sizeMarkers();
    paintMapScope(false);
    wireZoom();
  }
  // Zoom and pan inside the map: the shared gestures (world_map.js) move the view. A wheel zooms only with Ctrl or Cmd
  // held, or while the map is active; otherwise the page scrolls. The how-to hint stays until the map is activated.
  function wireZoom() {
    const gestures = attachMapGestures(mapEl, {
      frame: FULL,
      view: () => vb,
      apply: (next) => { vb = next; mapEl.setAttribute("viewBox", vb.join(" ")); sizeMarkers(); },
      reset: () => paintMapScope(true),
      hint: $("#map-hint"),
      drag,
      before: () => cancelAnimationFrame(tween),
    });
    $("#zoom-in")?.addEventListener("click", () => gestures.zoomBy(1.6));
    $("#zoom-out")?.addEventListener("click", () => gestures.zoomBy(1 / 1.6));
    $("#zoom-reset")?.addEventListener("click", () => paintMapScope(true));
  }
  const CONT_BOX = {"Europe": [76, 2, 114, 26], "Asia": [108, 2, 176, 46], "North America": [22, 0, 78, 40], "South America": [44, 34, 78, 72], "Africa": [80, 12, 120, 68], "Oceania": [138, 38, 184, 72]};
  // A country's main body for framing: the contiguous US without Alaska and Hawaii; elsewhere drop cells far from
  // the median (French Guiana for France, outlying islands).
  const MAIN = {US: ([c, r]) => c > 22 && r > 9};
  function mainCells(cells, iso) {
    if (MAIN[iso]) return cells.filter(MAIN[iso]);
    const med = (a) => a.slice().sort((x, y) => x - y)[a.length >> 1];
    const mc = med(cells.map((c) => c[0])), mr = med(cells.map((c) => c[1]));
    const keep = cells.filter(([c, r]) => Math.hypot(c - mc, r - mr) <= 16);
    return keep.length ? keep : cells;
  }
  // The whole world in a box of the given aspect: the desktop frame itself, or centred on the raster when portrait.
  const worldFrame = (aspect) => (aspect === ASPECT ? FULL : [0, FULL[1] + FULL[3] / 2 - G.w / aspect / 2, G.w, G.w / aspect]);
  // A box of the given aspect around (cx, cy) that holds w by h. Desktop boxes stay inside the frame; a portrait box
  // may run past the raster, which is blank, so it keeps its centre.
  function frameOf(cx, cy, w, h, aspect) {
    w = Math.min(Math.max(w, h * aspect), FULL[2]); h = w / aspect;
    const x = Math.max(Math.min(cx - w / 2, G.w - w), 0);
    const y = aspect === ASPECT ? Math.max(Math.min(cy - h / 2, FULL[1] + FULL[3] - h), FULL[1]) : cy - h / 2;
    return [x, y, w, h];
  }
  // A place's geometry is a [west, south, east, north] box or a [lon, lat] point. Its zoom box is the minimum
  // box (about 300 km) projected into the frame, with the usual padding and at least 120 units wide.
  function geoFrame(g, aspect, iso) {
    const [x0, y0, x1, y1] = placeExtent(g, iso);
    const w = Math.max((x1 - x0) * 1.3, 120);
    return frameOf((x0 + x1) / 2, (y0 + y1) / 2, w, w / aspect, aspect);
  }
  // The dashed outline of a zoomed place that has no raster cells (its minimum box), or null.
  function extentBox() {
    if (focusGeo) return placeExtent(focusGeo, focusIso);
    if (scope.kind === "country" && !C[scope.iso].runs.length && PLACE_GEO[scope.iso]) return placeExtent(PLACE_GEO[scope.iso], scope.iso);
    return null;
  }
  function targetBox(aspect = ASPECT) {
    if (focusGeo) return geoFrame(focusGeo, aspect, focusIso);
    if (scope.kind === "world") return worldFrame(aspect);
    if (scope.kind === "country" && !C[scope.iso].runs.length && PLACE_GEO[scope.iso]) return geoFrame(PLACE_GEO[scope.iso], aspect, scope.iso);
    const cells = scope.kind === "cont" ? null : runsCells(C[scope.iso].runs);

    if (cells && !cells.length) return worldFrame(aspect);
    const [c0, r0, c1, r1] = cells ? bboxCells(mainCells(cells, scope.iso)) : CONT_BOX[scope.name];
    const pad = cells ? 1.3 : 1.08;
    const cx = ((c0 + c1) / 2) * G.u, cy = G.y0 + ((r0 + r1) / 2) * G.v;
    const w = Math.max((c1 - c0) * G.u * pad, scope.kind === "cont" ? 260 : 120), h = Math.max((r1 - r0) * G.v * pad, w / aspect);
    return frameOf(cx, cy, w, h, aspect);
  }
  function paintMapScope(animate = true) {
    if (!mapEl) return;
    const inScope = scope.kind === "world" ? null : new Set(scope.kind === "cont" ? contOf(scope.name).list.map((c) => c.iso) : [scope.iso]);
    const box = $("#mapbox");
    box.querySelectorAll("svg.map").forEach((s) => s.classList.toggle("scoped", !!inScope));
    box.querySelectorAll(".c, .sm").forEach((p) => p.classList.toggle("out", !!inScope && !inScope.has(p.dataset.iso)));
    const ex = box.querySelector("#extent"), ext = extentBox();
    if (ex) {
      ex.style.display = ext ? "" : "none";
      if (ext) { ex.setAttribute("x", ext[0]); ex.setAttribute("y", ext[1]); ex.setAttribute("width", ext[2] - ext[0]); ex.setAttribute("height", ext[3] - ext[1]); }
    }
    const mode = layoutMap();
    const tools = $("#map-tools");
    tools.innerHTML = scope.kind === "world" ? "" : `<button type="button" class="btn" id="map-up">${scope.kind === "country" ? "Back to " + esc(C[scope.iso].continent) : "Whole world"}</button>`;
    $("#map-up")?.addEventListener("click", () => go(scope.kind === "country" ? {kind: "cont", name: C[scope.iso].continent} : {kind: "world"}));
    cancelAnimationFrame(tween);
    // Pair mode shows fixed panes and leaves the desktop viewBox alone.
    if (mode === "pair") { ensureInsets(); return; }
    const aspect = mode === "portrait" ? PORTRAIT : ASPECT;
    const to = targetBox(aspect), from = vbAspect === aspect ? vb.slice() : worldFrame(aspect);
    vbAspect = aspect;
    if (!animate || reduced.matches) { vb = to.slice(); mapEl.setAttribute("viewBox", vb.join(" ")); sizeMarkers(); return; }
    const t0 = performance.now(), dur = 450, ease = (t) => 1 - Math.pow(1 - t, 3);
    const frame = (now) => {
      const t = Math.min((now - t0) / dur, 1), k = ease(t);
      vb = from.map((v, i) => v + (to[i] - v) * k);
      mapEl.setAttribute("viewBox", vb.join(" "));
      sizeMarkers();
      if (t < 1) tween = requestAnimationFrame(frame);
    };
    tween = requestAnimationFrame(frame);
  }
  // Card width sets the layout: desktop; narrow with a world scope (two panes); narrow otherwise (one portrait map).
  function layoutMap() {
    const box = $("#mapbox"), card = box?.closest(".mapcard");
    if (!card) return "desktop";
    const narrow = box.getBoundingClientRect().width < 640;
    const mode = !narrow ? "desktop" : scope.kind === "world" ? "pair" : "portrait";
    card.classList.toggle("narrow", narrow);
    card.classList.toggle("pair", mode === "pair");
    card.classList.toggle("portrait", mode === "portrait");
    return mode;
  }
  addEventListener("resize", () => { if (attached() && tab === "countries" && mapEl) paintMapScope(false); });

  // ---- panels --------------------------------------------------------------------------
  const TH = (label, key, sort, num) => `<th class="${num ? "n " : ""}col-${key}"${sort.key === key ? ` aria-sort="${sort.dir > 0 ? "ascending" : "descending"}"` : ""}><button type="button" data-sort="${key}">${label}${sort.key === key ? `<svg class="arr" viewBox="0 0 8 8" aria-hidden="true"><path d="${sort.dir > 0 ? "M1 6l3-4 3 4" : "M1 2l3 4 3-4"}" fill="none" stroke="currentColor" stroke-width="1.3"/></svg>` : ""}</button></th>`;
  const tableState = {q: "", cont: "", sort: {key: "works", dir: -1}, all: false};

  function countriesPanel(el) {
    const country = scope.kind === "country";
    el.innerHTML = `<div class="sec">${mapHTML()}<p class="src">${SRC} A work counts once for every country among its authors, so country totals overlap.<span id="places-credit"></span></p></div>
    <div class="sec" id="below"></div>`;
    if (placeLoader.data) $("#places-credit", el).textContent = " Place names: GeoNames (CC BY 4.0) and Natural Earth.";
    wireMap();
    if (country) overview($("#below")); else countryTable($("#below"));
  }
  function countryTable(el) {
    const st = tableState, inCont = scope.kind === "cont" ? scope.name : st.cont;
    let rows = COUNTRIES.filter((c) => (!inCont || c.continent === inCont) && (!st.q || c.name.toLowerCase().includes(st.q.toLowerCase())));
    const k = st.sort.key, val = (c) => (k === "name" ? c.name : k === "cont" ? c.continent : k === "share" ? c.recent5 / c.works : c[k]);
    rows.sort((a, b) => (val(a) < val(b) ? -1 : val(a) > val(b) ? 1 : 0) * st.sort.dir || b.works - a.works);
    const shown = st.all ? rows : rows.slice(0, 25), max = COUNTRIES[0].works;
    const body = shown.map((c) => {
      const region = REGION_BY_ISO.get(c.iso);
      const link = region ? `<a class="country-region-link" href="${regionPageUrl(region.slug)}" aria-label="${esc(region.name)} region page">region page</a>` : "";
      return `<tr class="row" data-iso="${c.iso}"><td class="rk">${c.rank}</td><td><button type="button" class="namebtn">${esc(c.name)}</button> ${link}</td><td class="cont col-cont">${esc(c.continent)}</td><td class="n">${fmt(c.works)}</td><td class="barcell col-bar"><div class="bar" style="width:${Math.max((c.works / max) * 100, 0.6)}%"><i style="width:${(c.recent5 / c.works) * 100}%"></i></div></td><td class="n col-share">${pct(c.recent5, c.works)}</td><td class="n col-week">${fmt(c.week)}</td></tr>`;
    }).join("");
    el.innerHTML = `<h2>${scope.kind === "cont" ? "Countries in " + esc(scope.name) : "Every country, ranked."}</h2>
    <p class="lede">Bars show all works; the darker part is the last five years. Select a country to open its profile.</p>
    <div class="toolbar"><label class="sr" for="cq">Filter countries</label><input class="field" id="cq" type="search" placeholder="Filter countries" value="${esc(st.q)}" style="width:min(280px,100%)">
    ${scope.kind === "cont" ? "" : `<label class="sr" for="cc">Continent</label><select class="field" id="cc"><option value="">All continents</option>${CONTS.map((c) => `<option${c.name === st.cont ? " selected" : ""}>${c.name}</option>`).join("")}</select>`}
    <span class="count">${rows.length} ${rows.length === 1 ? "country" : "countries"}</span></div>
    <div class="tw"><table class="t"><caption class="sr">Countries by plastics works</caption><thead><tr><th><span>#</span></th>${TH("country", "name", st.sort)}${TH("continent", "cont", st.sort)}${TH("works", "works", st.sort, 1)}<th class="col-bar"><span>all years / last 5</span></th>${TH("last 5 y", "share", st.sort, 1)}${TH("this week", "week", st.sort, 1)}</tr></thead>
    <tbody>${body || `<tr><td colspan="7" class="empty"><b>No country matches “${esc(st.q)}”.</b><button type="button" class="linkbtn" id="clear">Clear the filter</button></td></tr>`}</tbody></table></div>
    ${rows.length > 25 ? `<button type="button" class="btn more" id="all">${st.all ? "Show the top 25" : `Show all ${rows.length} countries`}</button>` : ""}`;
    mountSignpost(el, "countries");
    const re = () => countryTable(el);
    $("#cq", el).addEventListener("input", (e) => { st.q = e.target.value; const pos = e.target.selectionStart; re(); const i = $("#cq", el); i.focus(); i.setSelectionRange(pos, pos); });
    $("#cc", el)?.addEventListener("change", (e) => { st.cont = e.target.value; re(); });
    $("#clear", el)?.addEventListener("click", () => { st.q = ""; re(); $("#cq", el).focus(); });
    $("#all", el)?.addEventListener("click", () => { st.all = !st.all; re(); });
    el.querySelectorAll("[data-sort]").forEach((b) => b.addEventListener("click", () => {
      const key = b.dataset.sort; st.sort = {key, dir: st.sort.key === key ? -st.sort.dir : key === "name" || key === "cont" ? 1 : -1}; re(); el.querySelector(`[data-sort="${key}"]`).focus();
    }));
    el.querySelectorAll("tr.row").forEach((tr) => tr.addEventListener("click", (e) => { if (!e.target.closest("a")) go({kind: "country", iso: tr.dataset.iso}); }));
  }

  function hbars(items, {max, link} = {}) {
    const m = max || Math.max(...items.map((i) => i.count), 1);
    return items.map((i) => {
      const inner = `<span class="nm">${esc(i.name)}</span><span class="bar" style="width:${Math.max((i.count / m) * 100, 1)}%"></span><span class="n">${fmt(i.count)}</span>`;
      return link && i.iso ? `<button type="button" class="hb" data-iso="${i.iso}">${inner}</button>` : `<div class="hb">${inner}</div>`;
    }).join("");
  }
  // A country in the region registry links directly to its region page.
  function regionNotice(region) {
    const name = esc(region.name);
    return `<div class="notice region-links"><p><b>${name} has a region page.</b> Explore its authors, institutions, evidence and network.</p><a href="${regionPageUrl(region.slug)}">Open the ${name} region page ${ARROW}</a></div>`;
  }
  function regionProfile(region, california) {
    if (!region) return "";
    const name = esc(region.name);
    const caLink = california ? `<p><a href="${regionPageUrl(california.slug)}">California region page ${ARROW}</a></p>` : "";
    return `<div class="box region-page-box"><h3>Region page</h3><p class="lede">Authors, institutions, evidence and network for this country.</p><p><a href="${regionPageUrl(region.slug)}">Open the ${name} region page ${ARROW}</a></p>${caLink}</div>`;
  }
  function previewNotice(what) {
    if (scope.kind === "cont") return continentLoadNotice(what);
    if (scope.kind === "country") {
      const region = REGION_BY_ISO.get(scope.iso);
      if (region) return regionNotice(region);
      return `<div class="notice"><p>${what} for ${esc(scopeName())} are listed in the site's region pages menu.</p></div>`;
    }
    return `<div class="notice"><p>${what} for ${esc(scopeName())} could not load. Reload the page to try again.</p></div>`;
  }
  function wireGo(el) { el.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => go({kind: "country", iso: b.dataset.go}))); el.querySelectorAll("button.hb[data-iso]").forEach((b) => b.addEventListener("click", () => go({kind: "country", iso: b.dataset.iso}))); }

  function partnersOf(iso) {
    const s = S[iso]; if (!s?.countries) return null;
    return s.countries.filter((g) => g.key !== iso && C[g.key]).slice(0, 10).map((g) => ({name: C[g.key].name, count: g.count, iso: g.key}));
  }
  // Unscreened totals and top primary topics from countries.json; the first load re-renders the overview.
  function factsBox(entry) {
    const note = tierNote(entry);
    return `<div class="box"><h3>Works and topics, unscreened</h3><p class="lede">Query hits with at least one author in ${esc(inName(entry.iso))}. Not a relevance-screened count.</p>
    <p><span class="m">${fmt(entry.works_total)}</span> works, the first in ${entry.first_year}.${note ? ` ${note}` : ""}</p>
    ${hbars(topTopics(entry, 3).map((t) => ({name: t.name, count: t.count})))}</div>`;
  }
  function overview(el) {
    if (countryFile === undefined) loadCountryFile().then(() => { if (el.isConnected && tab === "countries" && scope.kind === "country") overview(el); });
    const series = countryFile ? countrySeries(countryFile, scope.iso) : null;
    const c = C[scope.iso], s = S[scope.iso], partners = partnersOf(scope.iso);
    const region = REGION_BY_ISO.get(scope.iso);
    const california = scope.iso === "US" ? REGION_BY_ISO.get("US-CA") : null;
    // Yearly counts: the countries.json series when the country is in the file (the same series as the Trend
    // tab); otherwise the fixed-seed sample, labelled as a sample.
    const ovSeries = series ? [...series.rows, ...(series.partial ? [series.partial] : [])] : null;
    const ovSample = !series && s?.years ? Object.fromEntries(s.years.map((g) => [+g.key, g.count])) : null;
    const ovPartial = series ? (series.partial ? series.partial[0] : null) : lastYear;
    const yearsLede = series
      ? `Works under the plastics query with an author in ${esc(inName(c.iso))}, unscreened query hits; the hatched year is to date.`
      : `Sample counts for ${esc(inName(c.iso))}, a fixed-seed preview; ${lastYear} is the year to date.`;
    el.innerHTML = `<h2>${esc(inName(c.iso)).replace(/^the /, "The ")} at a glance.</h2><p class="lede">Every panel below counts works with at least one author in ${esc(inName(c.iso))}.</p><div class="grid2">
    ${series ? factsBox(series.entry) : ""}
    <div class="box"><h3>Works per year</h3><p class="lede">${yearsLede}</p>${ovSeries?.length || ovSample ? `<div class="chart" id="ov-chart"></div>` : previewNotice("Yearly counts")}</div>
    <div class="box"><h3>Who they publish with</h3><p class="lede">Co-author countries on the same works. Select one to open it.</p>${partners ? hbars(partners, {link: true}) : previewNotice("Co-author countries")}</div>
    <div class="box"><h3>Most frequent topics</h3><p class="lede">OpenAlex primary topic of each work.</p>${s?.topics ? hbars(s.topics.slice(0, 8).map((t) => ({name: t.name, count: t.count}))) : previewNotice("Topics")}</div>
    <div class="box"><h3>Where it sits</h3><p class="lede">Rank among ${COUNTRIES.length} countries by works.</p>${hbars(COUNTRIES.slice(Math.max(c.rank - 3, 0), c.rank + 2).map((k) => ({name: `${k.rank}. ${k.name}`, count: k.works, iso: k.iso === c.iso ? null : k.iso})), {link: true})}</div>
  </div>${regionProfile(region, california)}<p class="src">${SRC}</p>`;
    if (ovSeries?.length) columns($("#ov-chart"), ovSeries, {h: 220, partial: ovPartial});
    else if (ovSample) columns($("#ov-chart"), Object.entries(ovSample).map(([y, n]) => [+y, n]).filter(([y]) => y >= 1990 && y <= lastYear), {h: 220});
    wireGo(el);
    mountSignpost(el, "countries");
  }

  // Column chart: real years, last year hatched as "to date".
  // partial: the year to hatch (null for none); the default is the world view's last year.
  function columns(el, data, {h = 300, ann, partial} = {}) {
    const part = partial === undefined ? lastYear : partial;
    const W = Math.max(el.clientWidth || 900, 300); h = W < 560 ? Math.round(h * 0.7) : h;
    const pad = {l: 52, r: 8, t: 16, b: 28}, iw = W - pad.l - pad.r, ih = h - pad.t - pad.b;
    const max = Math.max(...data.map((d) => d[1])), mag = Math.pow(10, Math.floor(Math.log10(max))), top = Math.ceil(max / mag) * mag;
    const ticks = [0, top / 4, top / 2, (3 * top) / 4, top];
    const bw = iw / data.length;
    const y = (v) => pad.t + ih - (v / top) * ih;
    const every = data.length > 40 || W < 560 ? 10 : 5;
    let s = `<svg viewBox="0 0 ${W} ${h}" role="img" aria-label="Works per year, ${data[0][0]} to ${data.at(-1)[0]}"><defs><pattern id="ga-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="var(--pv-paper)"/><rect width="3" height="6" fill="var(--pv-slate-2)"/></pattern></defs><g class="ax">`;
    for (const t of ticks) s += `<line class="gl" x1="${pad.l}" x2="${W - pad.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${pad.l - 8}" y="${y(t) + 3.5}" text-anchor="end">${fmt(t)}</text>`;
    data.forEach(([yr], i) => { if (yr % every === 0) s += `<text x="${pad.l + i * bw + bw / 2}" y="${h - 8}" text-anchor="middle">${yr}</text>`; });
    s += `</g>`;
    data.forEach(([yr, n], i) => { s += `<rect class="col${yr === part ? " part" : ""}" x="${(pad.l + i * bw + bw * 0.12).toFixed(1)}" y="${y(n).toFixed(1)}" width="${(bw * 0.76).toFixed(1)}" height="${(ih - (y(n) - pad.t)).toFixed(1)}"><title>${yr}${yr === part ? " (to date)" : ""}: ${fmt(n)} works</title></rect>`; });
    s += `<line class="base" x1="${pad.l}" x2="${W - pad.r}" y1="${pad.t + ih}" y2="${pad.t + ih}"/>`;
    if (ann) { const i = data.findIndex((d) => d[0] === ann.year); if (i >= 0) { const x = pad.l + i * bw + bw / 2; s += `<g class="ann"><line x1="${x}" x2="${x}" y1="${pad.t + ih - 4}" y2="${pad.t + ih * 0.45}"/><text x="${x + 6}" y="${pad.t + ih * 0.45 + 4}">${esc(ann.text)}</text></g>`; } }
    el.innerHTML = s + `</svg>`;
  }
  function trendPanel(el) {
    if (scope.kind === "country" && countryFile === undefined) {
      el.innerHTML = `<h2>Works per year</h2><p class="lede">Loading the yearly counts for ${esc(scopeName())}.</p>`;
      mountSignpost(el, "trend");
      return void loadCountryFile().then(() => { if (el.isConnected && tab === "trend") trendPanel(el); });
    }
    const series = scope.kind === "country" && countryFile ? countrySeries(countryFile, scope.iso) : null;
    if (series) return countryTrend(el, series);
    const s = sampleForScope();
    const data = scope.kind === "world" ? years : s?.years ? s.years.map((g) => [+g.key, g.count]).sort((a, b) => a[0] - b[0]) : null;
    if (!data) { el.innerHTML = `<h2>Works per year</h2><p class="lede">How fast research grows in ${esc(scopeName())}.</p>${previewNotice("Yearly counts")}`; return wireGo(el); }
    const view = trendPanel.view || "chart", from = scope.kind === "world" ? 1970 : 1990, rows = data.filter(([y]) => y >= from && y <= lastYear);
    el.innerHTML = `<div class="toolbar"><div><h2>Works per year</h2><p class="lede" style="margin:0">Works under the plastics query${scope.kind === "world" ? "" : " with an author in " + esc(scope.kind === "country" ? inName(scope.iso) : scopeName())}, ${from} to ${lastYear}; the hatched year is to date.</p></div>
    <div class="seg" style="margin-left:auto" role="group" aria-label="Show as"><button type="button" class="btn" aria-pressed="${view === "chart"}" data-v="chart">Chart</button><button type="button" class="btn" aria-pressed="${view === "table"}" data-v="table">Table</button></div></div>
    <div class="box">${view === "chart" ? `<div class="chart" id="tr-chart"></div>` : `<div class="tw" style="max-height:420px;overflow:auto" tabindex="0" role="region" aria-label="Works per year table, scrollable"><table class="t"><thead><tr><th><span>year</span></th><th class="n"><span>works</span></th></tr></thead><tbody>${rows.slice().reverse().map(([y, n]) => `<tr><td class="m">${y}${y === lastYear ? " (to date)" : ""}</td><td class="n">${fmt(n)}</td></tr>`).join("")}</tbody></table></div>`}</div>
    <p class="src">${SRC}${scope.kind === "world" ? " Carpenter et al. (1972), Science 178:749, first described plastic spherules in coastal waters." : ""}</p>`;
    if (view === "chart") columns($("#tr-chart"), rows, {h: 340, ann: scope.kind === "world" ? {year: 1972, text: "1972: first ocean microplastics paper"} : null});
    el.querySelectorAll("[data-v]").forEach((b) => b.addEventListener("click", () => { trendPanel.view = b.dataset.v; trendPanel(el); }));
    mountSignpost(el, "trend");
    if (scope.kind === "world") pollutionShare(el);
    // BQ-2.4: the pollution-core share (B/A) from denominators.json, fetched once when the Trend tab first
    // needs it. It is a line under the counts, with the same what-this-is-and-is-not text as the Evidence Map.
    async function pollutionShare(target) {
      if (!trendPanel.denoms) trendPanel.denoms = fetch(globalDataUrl("denominators.json"), {cache: "no-cache"}).then((r) => (r.ok ? r.json() : null)).then(readDenominators).catch(() => null);
      const denoms = await trendPanel.denoms;
      if (!denoms || !target.isConnected || scope.kind !== "world" || target.querySelector("[data-bq-share]")) return;
      const last = denominatorShare(denoms, "B", "A").at(-1);
      if (!last) return;
      const what = denoms.what_this_is_and_is_not || {};
      target.insertAdjacentHTML("beforeend", `<div class="box" data-bq-share><h3>Pollution-core share</h3>` +
        `<p class="lede">In ${last.year}, ${fmt(last.corpus)} of ${fmt(last.global)} works matching the plastics query (${(last.share * 100).toFixed(1)}%) also match the pollution-core terms.</p>` +
        `<p class="src"><b>What this is.</b> ${esc(what.is)} <b>What this is not.</b> ${esc(what.is_not)}</p></div>`);
    }
  }

  // Country scope with a countries.json entry: complete years from the file, the partial year hatched, and the
  // unscreened caption with the file's own what-this-is text. Chart/Table share the world view's controls.
  function countryTrend(el, {entry, from, last, partial, rows}) {
    const view = trendPanel.view || "chart";
    const data = partial ? [...rows, partial] : rows;
    const partialYear = partial ? partial[0] : null;
    const what = countryFile.what_this_is_and_is_not || {};
    const note = tierNote(entry);
    el.innerHTML = `<div class="toolbar"><div><h2>Works per year</h2><p class="lede" style="margin:0">Works under the plastics query with an author in ${esc(inName(entry.iso))}, unscreened query hits, ${from} to ${partialYear ?? last}; the hatched year is to date.</p></div>
    <div class="seg" style="margin-left:auto" role="group" aria-label="Show as"><button type="button" class="btn" aria-pressed="${view === "chart"}" data-v="chart">Chart</button><button type="button" class="btn" aria-pressed="${view === "table"}" data-v="table">Table</button></div></div>
    ${note ? `<p class="lede">${esc(note)}</p>` : ""}
    <div class="box">${view === "chart" ? `<div class="chart" id="tr-chart"></div>` : `<div class="tw" style="max-height:420px;overflow:auto" tabindex="0" role="region" aria-label="Works per year table, scrollable"><table class="t"><thead><tr><th><span>year</span></th><th class="n"><span>works</span></th></tr></thead><tbody>${data.slice().reverse().map(([y, n]) => `<tr><td class="m">${y}${y === partialYear ? " (to date)" : ""}</td><td class="n">${fmt(n)}</td></tr>`).join("")}</tbody></table></div>`}</div>
    <p class="src"><b>What this is.</b> ${esc(what.is)} <b>What this is not.</b> ${esc(what.is_not)} Source: OpenAlex, plastics query ${esc(countryFile.query_version)}.</p>`;
    if (view === "chart") columns($("#tr-chart"), data, {h: 340, partial: partialYear});
    el.querySelectorAll("[data-v]").forEach((b) => b.addEventListener("click", () => { trendPanel.view = b.dataset.v; trendPanel(el); }));
    mountSignpost(el, "trend");
  }

  const EV_ROWS = ["occurrence", "effects", "methods", "fate and transport", "solutions"];
  const EV_COLS = ["ocean", "freshwater", "soil", "air", "food and biota", "people"];
  const EV_SH_R = ["occur.", "effects", "methods", "fate", "solut."], EV_SH_C = ["ocean", "fresh", "soil", "air", "food", "people"];
  const EV_BASE = [[3900, 2600, 1040, 650, 1560, 520], [2340, 1300, 520, 130, 2080, 780], [1300, 780, 390, 260, 390, 130], [1040, 780, 390, 260, 130, 0], [520, 260, 0, 0, 130, 0]];
  let evFilter = null;
  function evidencePanel(el) {
    const k = scopeWorks() / totalWorld, cells = EV_BASE.map((r) => r.map((v) => Math.round(v * k)));
    const max = Math.max(...cells.flat());
    el.innerHTML = `<h2>Where the evidence is, and where it is missing.</h2>
    <p class="lede">Studies sorted by what they examine and where. Hatched cells are gaps. Select a cell to list its works.</p>
    <div class="evwrap"><table class="evt"><caption class="sr">Evidence map for ${esc(scopeName())}</caption><thead><tr><td></td>${EV_COLS.map((c, j) => `<th scope="col"><span class="lg">${c}</span><span class="sh" aria-hidden="true">${EV_SH_C[j]}</span></th>`).join("")}</tr></thead><tbody>
    ${cells.map((r, i) => `<tr><th scope="row"><span class="lg">${EV_ROWS[i]}</span><span class="sh" aria-hidden="true">${EV_SH_R[i]}</span></th>${r.map((v, j) => { const gap = v < 1; let f = gap ? 0 : Math.sqrt(v / max) * 0.95; const dk = f > 0.68; if (dk) f = Math.max(f, 0.9); return `<td class="${gap ? "gap" : dk ? "dk" : ""}" style="--v:${f.toFixed(3)}"><button type="button" data-r="${i}" data-c="${j}" aria-label="${EV_ROWS[i]} in ${EV_COLS[j]}: ${gap ? "gap, no studies" : fmt(v) + " works"}">${gap ? "gap" : fmt(v)}</button></td>`; }).join("")}</tr>`).join("")}
    </tbody></table></div>
    <p class="src">Illustrative counts, scaled to ${esc(scopeName())}. The live map counts works per cell with the reviewed query and the agreed cell definitions.</p>`;
    el.querySelectorAll("[data-r]").forEach((b) => b.addEventListener("click", () => { evFilter = `${EV_ROWS[b.dataset.r]} × ${EV_COLS[b.dataset.c]}`; setTab("works"); }));
  }

  function rankTable(el, {title, lede, items, unit, note, linkBase, q, authorProfiles = false}) {
    const max = Math.max(...items.map((i) => i.count), 1);
    const shown = items.filter((i) => !q.v || i.name.toLowerCase().includes(q.v.toLowerCase()));
    el.innerHTML = `<h2>${title}</h2><p class="lede">${lede}</p>
    <div class="toolbar"><label class="sr" for="rq">Filter</label><input class="field" id="rq" type="search" placeholder="Filter by name" value="${esc(q.v)}" style="width:min(280px,100%)"><span class="count">${shown.length} of ${items.length}</span></div>
    <div class="tw"><table class="t"><thead><tr><th><span>#</span></th><th><span>name</span></th><th class="n"><span>${unit}</span></th><th class="col-bar"><span>relative to the top</span></th><th class="n"><span>source</span></th></tr></thead><tbody>
    ${shown.map((i) => { const authorId = authorProfiles && Number(i.count) >= 3 && /^A\d+$/.test(String(i.key || "")) ? String(i.key) : ""; const name = authorId ? `<a href="./author#author=${encodeURIComponent(authorId)}">${esc(i.name)}</a>` : esc(i.name); return `<tr><td class="rk">${i.rank}</td><td>${name}</td><td class="n">${fmt(i.count)}</td><td class="barcell col-bar"><div class="bar" style="width:${(i.count / max) * 100}%;background:var(--pv-slate)"></div></td><td class="n"><a href="${linkBase}${i.key}" rel="noreferrer">OpenAlex</a></td></tr>`; }).join("") || `<tr><td colspan="5" class="empty"><b>Nothing matches “${esc(q.v)}”.</b><button type="button" class="linkbtn" id="rclear">Clear the filter</button></td></tr>`}
    </tbody></table></div><p class="src">${note} ${SRC}</p>`;
    const i = $("#rq", el);
    i.addEventListener("input", (e) => { q.v = e.target.value; const p = e.target.selectionStart; rankTable(el, arguments[1]); const n = $("#rq", el); n.focus(); n.setSelectionRange(p, p); });
    $("#rclear", el)?.addEventListener("click", () => { q.v = ""; rankTable(el, arguments[1]); $("#rq", el).focus(); });
  }
  const qExp = {v: ""}, qInst = {v: ""};
  function expertsPanel(el) {
    const s = sampleForScope();
    if (!s?.authors) { el.innerHTML = `<h2>Authors</h2><p class="lede">The most published researchers in ${esc(scopeName())}.</p>${previewNotice("Author rankings")}`; return wireGo(el); }
    rankTable(el, {title: scope.kind === "world" ? "The most published researchers." : `Most published researchers on ${esc(scopeName())} works.`,
      lede: "Ranked by works under the plastics query. Counts are works, not citations or quality.",
      items: s.authors.map((a, i) => ({...a, rank: i + 1})), unit: "works", linkBase: "https://openalex.org/authors/", q: qExp, authorProfiles: true,
      note: scope.kind === "world" ? "One person can hold more than one OpenAlex author record." : scope.kind === "cont" ? `Only authors with an affiliation in ${esc(scopeName())}.` : `Includes co-authors abroad on works with an author in ${esc(scopeName())}.`});
  }
  function institutionsPanel(el) {
    const s = sampleForScope();
    if (!s?.institutions) { el.innerHTML = `<h2>Institutions</h2><p class="lede">Universities, agencies and institutes in ${esc(scopeName())}.</p>${previewNotice("Institution rankings")}`; return wireGo(el); }
    rankTable(el, {title: scope.kind === "world" ? "Institutions with the most plastics works." : `Institutions on ${esc(scopeName())} works.`,
      lede: "Ranked by works under the plastics query that list the institution.",
      items: s.institutions.map((a, i) => ({...a, rank: i + 1})), unit: "works", linkBase: "https://openalex.org/institutions/", q: qInst,
      note: scope.kind === "world" ? "" : scope.kind === "cont" ? `Only institutions located in ${esc(scopeName())}.` : `Includes partner institutions abroad on works with an author in ${esc(scopeName())}.`});
  }

  // ---- Network tab: the global graph viewer (world scope) --------------------------------
  // graph_viewer.js loads only when this tab opens at world scope. Its hash keys sit under gv. (graph,
  // node, zoom, x, y) so scope= and view= stay explore's. closeNetwork() tears the viewer down (renderer.kill)
  // when the tab, the scope or the graph choice changes; a late import is ignored by the token check.
  const GRAPH_PREFIX = "gv.";
  const GRAPH_LABEL = {institutions: "Institutions", authors: "Authors", works: "Works"};
  let netViewer = null, netToken = 0, graphMeta = null, worksMeta = null;
  let graphStyles = null;
  function loadGraphStyles() {
    if (!graphStyles) graphStyles = new Promise((resolve, reject) => {
      const resource = document.getElementById("graph-viewer-css-resource");
      if (!resource?.href) { graphStyles = null; reject(new Error("graph_viewer.css resource URL is missing")); return; }
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = resource.href;
      link.onload = resolve;
      link.onerror = () => { link.remove(); graphStyles = null; reject(new Error("graph_viewer.css could not load")); };
      document.head.append(link);
    });
    return graphStyles;
  }
  function closeNetwork() { netToken += 1; netViewer?.teardown(); netViewer = null; }
  // graphs_manifest.json (captions) and exports/manifest.json (download files), fetched once per page.
  function loadGraphMeta() {
    graphMeta ??= Promise.all([
      fetch(globalDataUrl("graphs/graphs_manifest.json"), {cache: "no-cache"}).then((r) => (r.ok ? r.json() : null)),
      fetch(globalDataUrl("graphs/exports/manifest.json"), {cache: "no-cache"}).then((r) => (r.ok ? r.json() : null)),
    ]).catch(() => [null, null]);
    return graphMeta;
  }
  // works_manifest.json (the works caption) is fetched only when the Works graph is chosen, once per page.
  function loadWorksMeta() {
    worksMeta ??= fetch(globalDataUrl("graphs/works_manifest.json"), {cache: "no-cache"}).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    return worksMeta;
  }
  function globalGraphPanel(host) {
    const token = netToken;
    const graphChoice = new URLSearchParams(location.hash.slice(1)).get(`${GRAPH_PREFIX}graph`);
    const graph = GRAPH_LABEL[graphChoice] ? graphChoice : "institutions";
    host.innerHTML = `<section class="gg" aria-labelledby="gg-h">
      <div class="gg-tools">
        <h2 id="gg-h">${esc(GRAPH_LABEL[graph])} graph</h2>
        <div class="seg" role="group" aria-label="Graph to show">${["authors", "institutions", "works"].map((g) => `<button type="button" class="btn" data-g="${g}" aria-pressed="${g === graph}">${GRAPH_LABEL[g]}</button>`).join("")}</div>
      </div>
      <p class="lede gg-cap" id="gg-cap"></p>
      <p class="gg-dl">Download (GEXF, GraphML)</p>
      <ul class="gg-files" id="gg-files"><li>Loading the file list.</li></ul>
      <div class="gg-mount" id="gg-mount"></div>
    </section>`;
    host.querySelectorAll("[data-g]").forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.g === graph) return;
      // The new choice starts its own view: the old node, zoom and position do not carry over.
      import("./graph_viewer_model.js").then(({formatGraphHash}) => {
        history.replaceState(null, "", formatGraphHash({graph: b.dataset.g}, GRAPH_PREFIX, location.hash));
        closeNetwork();
        globalGraphPanel(host);
        host.querySelector(`[data-g="${b.dataset.g}"]`)?.focus();
      });
    }));
    Promise.all([import("./graph_viewer_model.js"), loadGraphStyles()]).then(async ([model]) => {
      const captionFrom = graph === "works" ? loadWorksMeta() : loadGraphMeta().then(([manifest]) => manifest);
      const [manifest, [, exportsManifest]] = await Promise.all([captionFrom, loadGraphMeta()]);
      if (token !== netToken || !host.isConnected) return;
      $("#gg-cap", host).textContent = model.manifestNoteFor(graph, manifest);
      const files = model.exportFiles(exportsManifest, graph);
      $("#gg-files", host).innerHTML = files.length
        ? files.map((f) => `<li><a href="${esc(globalDataUrl(`graphs/exports/${f.file}`))}" download>${esc(f.label)}</a>${f.bytes ? ` (${(f.bytes / 1048576).toFixed(1)} MB)` : ""}</li>`).join("")
        : "<li>No export files are listed for this graph yet.</li>";
      return import("./graph_viewer.js");
    }).then((viewer) => {
      if (token !== netToken || !host.isConnected) return;
      netViewer = viewer.mountGraph($("#gg-mount", host), {graph, phone: "auto", hashPrefix: GRAPH_PREFIX, note: false});
    }).catch((error) => {
      if (token !== netToken) return;
      $("#gg-mount", host).textContent = "The graph viewer could not load. Try again later.";
      console.error("graph viewer:", error);
    });
  }

  // Country and continent scopes keep the country network below; the world scope adds the viewer above it.
  function networkPanel(el) {
    closeNetwork();
    if (scope.kind !== "world") return countryNetworkPanel(el, scope.kind === "cont" ? sampleForScope() : null);
    el.innerHTML = `<div id="gx-global"></div><div id="gx-countries"></div>`;
    globalGraphPanel($("#gx-global", el));
    countryNetworkPanel($("#gx-countries", el));
  }

  function countryNetworkPanel(el, aggregate = null) {
    const ego = scope.kind === "country" ? scope.iso : null;
    let nodes, links;
    if (scope.kind === "cont" && !aggregate) {
      el.innerHTML = `<h2>Collaboration network</h2>${previewNotice("Co-author networks")}`;
      return wireGo(el);
    }
    if (ego) {
      const p = partnersOf(ego);
      if (!p) { el.innerHTML = `<h2>Collaboration network</h2>${previewNotice("Co-author networks")}`; return wireGo(el); }
      nodes = [{iso: ego, works: C[ego].works}, ...p.slice(0, 12).map((x) => ({iso: x.iso, works: C[x.iso].works, w: x.count}))];
      links = nodes.slice(1).map((n) => ({a: ego, b: n.iso, w: n.w}));
    } else if (aggregate) {
      const linked = new Set(aggregate.country_links.flatMap((link) => [link.a, link.b]));
      const set = aggregate.countries.filter((iso) => C[iso] && (scope.kind !== "world" || linked.has(iso)));
      if (set.length < 2 || !aggregate.country_links.length) { el.innerHTML = `<h2>Collaboration network</h2><p class="lede">No country links are available for ${esc(scope.name)}.</p>`; return; }
      nodes = set.map((iso) => ({iso, works: C[iso].works}));
      links = aggregate.country_links.filter((link) => set.includes(link.a) && set.includes(link.b)).map((link) => ({a: link.a, b: link.b, w: link.works}));
      if (!links.length) { el.innerHTML = `<h2>Collaboration network</h2><p class="lede">No country links are available for ${esc(scope.name)}.</p>`; return; }
    } else {
      const set = Object.keys(S).filter((k) => k !== "world" && C[k]).filter((k) => scope.kind !== "cont" || C[k].continent === scope.name);
      if (set.length < 2) { el.innerHTML = `<h2>Collaboration network</h2>${previewNotice("Co-author networks")}`; return wireGo(el); }
      nodes = set.map((iso) => ({iso, works: C[iso].works}));
      const seen = new Map();
      for (const a of set) for (const g of S[a].countries || []) if (g.key !== a && set.includes(g.key)) { const key = [a, g.key].sort().join("-"); seen.set(key, Math.max(seen.get(key) || 0, g.count)); }
      links = [...seen].map(([k, w]) => { const [a, b] = k.split("-"); return {a, b, w}; });
    }
    const W = 760, Hh = 560, cx = W / 2, cy = Hh / 2, R = 220, maxW = Math.max(...nodes.map((n) => n.works)), maxL = Math.max(...links.map((l) => l.w));
    const order = ego ? nodes : nodes.slice().sort((a, b) => (C[a.iso].continent + a.iso < C[b.iso].continent + b.iso ? -1 : 1));
    const pos = {};
    order.forEach((n, i) => { if (ego && i === 0) pos[n.iso] = [cx, cy]; else { const k = ego ? i - 1 : i, N = ego ? order.length - 1 : order.length, t = ((k + (ego ? 0 : 0.5)) / N) * Math.PI * 2 - Math.PI / 2; pos[n.iso] = [cx + R * Math.cos(t), cy + R * Math.sin(t)]; } });
    const r = (n) => 6 + Math.sqrt(n.works / maxW) * 26;
    const mg = el.clientWidth < 600 ? 170 : 80;
    const svg = `<svg viewBox="${-mg} -18 ${W + 2 * mg} ${Hh + 36}" role="group" aria-label="Co-authorship network between countries">
    ${links.sort((a, b) => a.w - b.w).map((l) => { const [x1, y1] = pos[l.a], [x2, y2] = pos[l.b], mx = (x1 + x2) / 2 + (cx - (x1 + x2) / 2) * 0.35, my = (y1 + y2) / 2 + (cy - (y1 + y2) / 2) * 0.35; return `<path class="lk" data-a="${l.a}" data-b="${l.b}" d="M${x1.toFixed(1)} ${y1.toFixed(1)}Q${mx.toFixed(1)} ${my.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}" fill="none" stroke-width="${(0.8 + (l.w / maxL) * 9).toFixed(2)}" stroke-opacity="${(0.25 + (l.w / maxL) * 0.6).toFixed(2)}"/>`; }).join("")}
    ${nodes.map((n) => { const [x, y] = pos[n.iso], rr = r(n), out = !ego || n.iso !== ego, ang = Math.atan2(y - cy, x - cx), lx = out ? x + Math.cos(ang) * (rr + 8) : x, ly = out ? y + Math.sin(ang) * (rr + 8) : y + rr + 16, anchor = !out ? "middle" : Math.cos(ang) > 0.1 ? "start" : Math.cos(ang) < -0.1 ? "end" : "middle";
      return `<g class="nd${n.iso === ego ? " me" : ""}" data-iso="${n.iso}" tabindex="0" role="button" aria-label="${esc(C[n.iso].name)}, ${fmt(n.works)} works"><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${rr.toFixed(1)}"/><text x="${lx.toFixed(1)}" y="${(ly + 4).toFixed(1)}" text-anchor="${anchor}">${esc(C[n.iso].name)}</text></g>`; }).join("")}</svg>`;
    const ranked = links.slice().sort((a, b) => b.w - a.w).slice(0, 10);
    el.innerHTML = `<h2>${ego ? `Who ${esc(inName(ego))} works with.` : "Which countries publish together."}</h2>
    <p class="lede">${ego ? "Circle size shows a country's works; line width shows the works it shares with each partner." : "The largest research countries and their shared works. Circle size shows a country's works; line width shows works they share. Hover or focus a country to isolate its links; select it to open its profile."}</p>
    <div class="netgrid"><div class="net" id="net">${svg}</div>
    <div class="box"><h3>Strongest links</h3><p class="lede">Works co-authored by both countries.</p><div id="net-list">${hbars(ranked.map((l) => ({name: `${C[l.a].name} · ${C[l.b].name}`, count: l.w})))}</div></div></div>
    <p class="src">${aggregate ? "Shared works between countries in this continent." : "Co-author countries from OpenAlex group_by on each country's works."} ${SRC}</p>`;
    const net = $("#net", el);
    net.style.setProperty("--fs", (12 * Math.min((760 + 2 * mg) / Math.max(net.clientWidth, 1), 3.2)).toFixed(1) + "px");
    const adj = (iso) => links.filter((l) => l.a === iso || l.b === iso);
    const focus = (iso) => {
      net.classList.toggle("focus", !!iso);
      net.querySelectorAll(".lk").forEach((p) => p.classList.toggle("on", !!iso && (p.dataset.a === iso || p.dataset.b === iso)));
      const nb = new Set(iso ? adj(iso).flatMap((l) => [l.a, l.b]) : []);
      net.querySelectorAll(".nd").forEach((g) => g.classList.toggle("on", nb.has(g.dataset.iso) || g.dataset.iso === iso));
      $("#net-list", el).innerHTML = hbars((iso ? adj(iso) : ranked).sort((a, b) => b.w - a.w).slice(0, 10).map((l) => ({name: `${C[l.a].name} · ${C[l.b].name}`, count: l.w})));
    };
    net.querySelectorAll(".nd").forEach((g) => {
      g.addEventListener("pointerenter", () => focus(g.dataset.iso)); g.addEventListener("focus", () => focus(g.dataset.iso));
      g.addEventListener("click", () => go({kind: "country", iso: g.dataset.iso}));
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go({kind: "country", iso: g.dataset.iso}); } });
    });
    net.addEventListener("pointerleave", () => focus(null));
    net.addEventListener("focusout", (e) => { if (!net.contains(e.relatedTarget)) focus(null); });
  }

  const qWorks = {v: ""};
  function worksPanel(el) {
    const s = sampleForScope();
    if (!s?.recent) { el.innerHTML = `<h2>Newest works</h2>${previewNotice("Works lists")}`; return wireGo(el); }
    const rel = s.recent.filter((w) => /plastic|polymer|microfib|tyre|tire/i.test(w.title || ""));
    const shown = rel.filter((w) => !qWorks.v || (w.title + " " + (w.source || "")).toLowerCase().includes(qWorks.v.toLowerCase()));
    el.innerHTML = `<h2>The newest works.</h2><p class="lede">Most recent first${scope.kind === "world" ? "" : ", with at least one author in " + esc(scope.kind === "country" ? inName(scope.iso) : scopeName())}.</p>
    <div class="toolbar">${evFilter ? `<span class="chip">Evidence cell: ${esc(evFilter)}<button type="button" id="evx" aria-label="Remove the evidence cell filter"><svg class="i" viewBox="0 0 14 14" aria-hidden="true"><path d="M3 3l8 8M11 3l-8 8" stroke="currentColor" stroke-width="1.5"/></svg></button></span>` : ""}
    <label class="sr" for="wq">Filter works</label><input class="field" id="wq" type="search" placeholder="Filter titles and journals" value="${esc(qWorks.v)}" style="width:min(320px,100%)"><span class="count">${shown.length} works</span></div>
    ${evFilter ? `<p class="lede">The evidence cell filter is not available in this list.</p>` : ""}
    <ol class="works">${shown.map((w) => `<li><a class="ti" href="${esc(w.doi || "https://openalex.org/" + w.id)}" rel="noreferrer">${esc(w.title)}</a><span class="dt">${esc(w.date)}</span><span class="meta">${esc(w.first_author || "Unknown author")}${w.n_authors > 1 ? " et al." : ""}${w.source ? " · " + esc(w.source) : ""}${w.countries.length ? `<span class="cc" aria-label="Author countries">${w.countries.slice(0, 5).map((c) => `<span>${esc(C[c]?.name || c)}</span>`).join("")}${w.countries.length > 5 ? `<span>+${w.countries.length - 5}</span>` : ""}</span>` : ""}</span></li>`).join("") || `<li class="empty"><b>No work matches “${esc(qWorks.v)}”.</b><button type="button" class="linkbtn" id="wclear">Clear the filter</button></li>`}</ol>
    <p class="src">Newest works under the plastics query; titles that do not name plastic are hidden. ${SRC}</p>`;
    mountSignpost(el, "works");
    $("#wq", el).addEventListener("input", (e) => { qWorks.v = e.target.value; const p = e.target.selectionStart; worksPanel(el); const n = $("#wq", el); n.focus(); n.setSelectionRange(p, p); });
    $("#wclear", el)?.addEventListener("click", () => { qWorks.v = ""; worksPanel(el); $("#wq", el).focus(); });
    $("#evx", el)?.addEventListener("click", () => { evFilter = null; worksPanel(el); $("#wq", el).focus(); });
  }

  const PANELS = {countries: countriesPanel, evidence: evidencePanel, trend: trendPanel, experts: expertsPanel, institutions: institutionsPanel, network: networkPanel, works: worksPanel};
  function mountSignpost(el, view = tab) {
    const entry = scope.kind === "country" ? REGION_BY_ISO.get(scope.iso) : null;
    mountExploreSignpost(el, {scopeName: scopeName(), scopeKind: scope.kind, view, registryEntry: entry});
  }
  function renderPanel() {
    if (tab !== "network") closeNetwork();
    if (tab !== "countries") mapEl = null;
    const el = $("#panel-" + tab);
    PANELS[tab](el);
    mountSignpost(el);
  }

  // ---- navigation ------------------------------------------------------------------------
  // explore owns scope= and view=; other keys in the hash (the graph viewer's gv.*) are kept.
  function hashFor() {
    const p = new URLSearchParams(location.hash.slice(1));
    p.set("scope", scopeKey(scope));
    if (tab !== "countries") p.set("view", tab); else p.delete("view");
    return `#${p}`;
  }
  function writeHash() {
    const h = hashFor();
    if (location.hash !== h) history.replaceState(null, "", h);
  }
  function go(next, {push = true, focus = null} = {}) {
    const prev = scope;
    scope = next;
    focusGeo = focus;
    if (scope.kind !== "country") tableState.q = "";
    if (push) history.pushState(null, "", hashFor());
    renderLadder(); renderHead();
    root.querySelectorAll(".tab").forEach((t) => { if (t.id === "tab-countries") t.textContent = scope.kind === "country" ? "Overview" : "Countries"; });
    if (tab === "countries" && mapEl && prev) {
      // Keep the map node so the zoom can run; rebuild only what sits below it.
      paintMapScope(true);
      const below = $("#below");
      if (scope.kind === "country") overview(below); else countryTable(below);
    } else renderPanel();
    loadPlaceGeometryForScope();
    $("#live").textContent = `Scope: ${scopeName()}, ${fmt(scopeWorks())} works.`;
    document.title = `${scope.kind === "world" ? "Explore the data" : scopeName()} · Plastiverse Live`;
  }
  function readHash() {
    const p = new URLSearchParams(location.hash.slice(1));
    scope = parseScope(p.get("scope"));
    focusGeo = null;
    tab = TABS.some((t) => t[0] === p.get("view")) ? p.get("view") : "countries";
  }
  addEventListener("popstate", () => { if (!attached()) return; readHash(); renderAll(); });
  function renderAll() { renderLadder(); renderHead(); renderTabs(); renderPanel(); loadPlaceGeometryForScope(); }

  mountFind($("#find-desk"), "fd");
  mountFind($("#find-mob"), "fm");
  readHash();
  renderAll();
  scheduleIdlePlaceLoad(() => { updatePlaceData(); });
  regionsResponse.then(async (regions) => {
    const loaded = regionsByIso(regions?.ok ? await regions.json().catch(() => null) : null);
    for (const [iso, region] of loaded) REGION_BY_ISO.set(iso, region);
    if (root.isConnected && tab === "countries" && scope.kind !== "country" && $("#below")) countryTable($("#below"));
  });
  window.__explore = {go, setTab, get scope() { return scope; }};
}
