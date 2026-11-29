import {attachMapGestures, clampView, frameExtent} from "../../framework/src/components/world_map.js";

// ISO 3166-1 and XK, including places absent from the Atlas research index.
// Country-wide Atlas entries use their country key. California is the current narrower registry scope.
const countryCodes = {
  Africa: "DZ AO BJ BW BF BI CV CM CF TD KM CG CD DJ EG GQ ER SZ ET GA GM GH GN GW CI IO KE LS LR LY MG MW ML MR MU YT MA MZ NA NE NG RE RW SH ST SN SC SL SO ZA SS SD TZ TG TN UG EH ZM ZW",
  Antarctica: "AQ BV GS HM TF",
  Asia: "AF AM AZ BH BD BT BN KH CN CX CC CY GE HK IN ID IR IQ IL JP JO KZ KP KR KW KG LA LB MO MY MV MN MM NP OM PK PS PH QA SA SG LK SY TW TJ TH TL TR TM AE UZ VN YE",
  Europe: "AX AL AD AT BY BE BA BG HR CZ DK EE FO FI FR DE GI GR GG VA HU IS IE IM IT JE XK LV LI LT LU MT MD MC ME NL MK NO PL PT RO RU SM RS SK SI ES SJ SE CH UA GB",
  "North America": "AI AG AW BS BB BZ BM BQ VG CA KY CR CU CW DM DO SV GL GD GP GT HT HN JM MQ MX MS NI PA PR BL KN LC MF PM VC SX TT TC US VI",
  Oceania: "AS AU CK FJ PF GU KI MH FM NR NC NZ NU NF MP PW PG PN WS SB TK TO TV UM VU WF",
  "South America": "AR BO BR CL CO EC FK GF GY PY PE SR UY VE",
};

// Main geographic extents for a useful first zoom, even for continents with outlying islands.
const continentBounds = {
  Africa: [-27, -37, 61, 39],
  Antarctica: [-180, -90, 180, -54],
  Asia: [24, -11, 180, 81],
  Europe: [-26, 33, 52, 72],
  "North America": [-168, 6, -11, 84],
  Oceania: [110, -51, 180, 23],
  "South America": [-85, -58, -30, 15],
};

const countryNames = new Intl.DisplayNames(["en"], {type: "region"});
const commonNames = {GB: "UK", US: "USA United States of America", CI: "Ivory Coast", CZ: "Czech Republic", KR: "Republic of Korea", TL: "East Timor", TR: "Turkey"};
const worldwide = {key: "world", label: "Worldwide", kind: "World"};
const places = [worldwide];
for (const [name, codes] of Object.entries(countryCodes)) {
  const continent = {key: "continent:" + name, label: name, kind: "Continent", parent: "world"};
  places.push(continent);
  for (const code of codes.split(" ")) {
    places.push({
      key: "country:" + code, label: countryNames.of(code), kind: "Country or territory",
      aliases: code + " " + (commonNames[code] || ""), parent: continent.key,
    });
  }
}
places.push({key: "region:california", label: "California", kind: "Atlas region", aliases: "US-CA", parent: "country:US"});
const byKey = new Map(places.map((place) => [place.key, place]));
const alphabetic = (first, second) => first.label.localeCompare(second.label);

export const searchablePlaces = places.map((place) => {
  const parent = byKey.get(place.parent);
  return {...place, detail: parent && parent !== worldwide ? place.kind + " · " + parent.label : place.kind};
}).sort((first, second) => first.key === "world" ? -1 : second.key === "world" ? 1 : alphabetic(first, second));

export function mountAlertsMap({onChange, renderChips}) {
  const map = document.querySelector("#place-map");
  const trail = document.querySelector("#place-trail");
  const browse = document.querySelector("#place-child");
  const browseButton = document.querySelector("#browse-button");
  const addButton = document.querySelector("#add-place");
  const selection = document.querySelector("#selected-places");
  const status = document.querySelector("#place-status");
  const frame = [0, 0, 1000, 520];
  const picked = new Map();
  const shapes = [];
  const countryShapes = new Map();
  let current = worldwide;
  let view = frame.slice();
  let regionShape;

  function setView(next) {
    view = clampView(next, frame);
    map.setAttribute("viewBox", view.join(" "));
  }

  function fitBounds([left, top, right, bottom]) {
    const width = Math.max(right - left, (bottom - top) * frame[2] / frame[3], 24) * 1.13;
    const height = width * frame[3] / frame[2];
    setView([(left + right - width) / 2, (top + bottom - height) / 2, width, height]);
  }

  function fitScope() {
    if (current.kind === "Continent") {
      fitBounds(frameExtent(continentBounds[current.label]));
      return;
    }
    const shape = current.kind === "Atlas region" ? regionShape : countryShapes.get(current.key);
    if (shape) {
      const {x, y, width, height} = shape.getBBox();
      fitBounds([x, y, x + width, y + height]);
      return;
    }
    const parent = byKey.get(current.parent);
    if (parent?.kind === "Continent") fitBounds(frameExtent(continentBounds[parent.label]));
    else setView(frame);
  }

  function makePath(attrs, title) {
    const element = document.createElementNS("http://www.w3.org/2000/svg", "path");
    for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
    if (title) {
      const label = document.createElementNS(element.namespaceURI, "title");
      label.textContent = title;
      element.append(label);
    }
    map.append(element);
    return element;
  }

  function paint() {
    for (const {element, place} of shapes) {
      if (!place) continue;
      const continent = byKey.get(place.parent);
      const target = current === worldwide ? continent : current === continent ? place : null;
      if (target) element.dataset.place = target.key;
      else delete element.dataset.place;
      element.firstElementChild.textContent = current === worldwide ? place.label + " · Browse " + continent.label : place.label;
      const inScope = current === worldwide || current === continent || current === place || current.parent === place.key;
      element.classList.toggle("is-muted", !inScope);
      element.classList.toggle("is-current", current === place);
      element.classList.toggle("is-added", inScope && (picked.has(place.key) || picked.has(continent.key)));
    }
    if (regionShape) {
      regionShape.toggleAttribute("hidden", current.key !== "country:US" && current.key !== "region:california");
      regionShape.classList.toggle("is-current", current.key === "region:california");
      regionShape.classList.toggle("is-added", picked.has("region:california"));
    }
    addButton.textContent = picked.has(current.key) ? current.label + " added" : "Add " + current.label;
    addButton.setAttribute("aria-disabled", String(picked.has(current.key)));
    map.setAttribute("aria-label", "Research places map: " + current.label);
  }

  function browseTo(place, focusTarget) {
    current = byKey.get(place.key);
    const ancestors = [];
    for (let item = current; item; item = byKey.get(item.parent)) ancestors.unshift(item);
    trail.replaceChildren(...ancestors.map((item) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = item === worldwide ? "World" : item.label;
      if (item === current) button.setAttribute("aria-current", "location");
      button.addEventListener("click", () => browseTo(item, "trail"));
      return button;
    }));

    const children = places.filter((item) => item.parent === current.key).sort(alphabetic);
    document.querySelector("#browse-places").hidden = !children.length;
    if (children.length) {
      const level = current === worldwide ? "continent" : current.kind === "Continent" ? "country or territory" : "region";
      document.querySelector("#place-child-label").textContent = "Browse by " + level;
      browse.replaceChildren(new Option("Choose a " + level, ""), ...children.map((item) => new Option(item.label, item.key)));
      browseButton.disabled = true;
    }
    paint();
    fitScope();
    if (focusTarget === "trail") trail.lastElementChild.focus();
    if (focusTarget === "add") addButton.focus();
  }

  function updateSelection() {
    renderChips(selection, picked.values(), (place) => {
      picked.delete(place.key);
      updateSelection();
      status.textContent = place.label + " removed.";
      addButton.focus();
    });
    paint();
    onChange(Array.from(picked.values(), (place) => place.label));
  }

  function addPlace(place) {
    if (picked.has(place.key)) return;
    if (place === worldwide) picked.clear();
    else picked.delete(worldwide.key);
    if (picked.size >= 10) {
      status.textContent = "You can add up to 10 places. Remove a place to add another.";
      return;
    }
    picked.set(place.key, place);
    updateSelection();
    status.textContent = place.label + " added.";
  }

  addButton.addEventListener("click", () => addPlace(current));
  browse.addEventListener("change", () => { browseButton.disabled = !browse.value; });
  browseButton.addEventListener("click", () => browseTo(byKey.get(browse.value), "add"));
  document.querySelectorAll("[data-place]").forEach((link) => {
    link.addEventListener("click", () => {
      const place = byKey.get(link.dataset.place);
      browseTo(place);
      addPlace(place);
    });
  });

  const gestures = attachMapGestures(map, {frame, view: () => view, apply: setView, reset: fitScope});
  document.querySelector("#zoom-in").addEventListener("click", () => gestures.zoomBy(1.5));
  document.querySelector("#zoom-out").addEventListener("click", () => gestures.zoomBy(1 / 1.5));
  document.querySelector("#zoom-reset").addEventListener("click", fitScope);
  map.addEventListener("click", (event) => {
    const key = event.target.closest("[data-place]")?.dataset.place;
    if (key && !gestures.dragged()) browseTo(byKey.get(key));
  });

  browseTo(worldwide);
  async function loadMap() {
    const response = await fetch("../../site/assets/world/world.json");
    if (!response.ok) throw new Error("World map unavailable");
    const world = await response.json();
    makePath({d: world.sphere, class: "map-sphere"});
    for (const country of world.countries) {
      const code = country.iso_a2 || (country.name === "Kosovo" ? "XK" : "");
      const place = byKey.get("country:" + code);
      const element = makePath({d: country.d, class: "map-country"}, place?.label || country.name);
      shapes.push({element, place});
      if (place) countryShapes.set(place.key, element);
    }
    for (const {iso, x, y} of [...world.small, {iso: "AQ", x: 500, y: 508}]) {
      const place = byKey.get("country:" + iso);
      if (!place) continue;
      const element = makePath({d: "M" + x + "," + y + "h.05", class: "map-country map-small"}, place.label);
      shapes.push({element, place});
      if (!countryShapes.has(place.key)) countryShapes.set(place.key, element);
    }
    if (world.disputed) makePath({d: world.disputed, class: "map-disputed"});
    regionShape = makePath({d: world.ca, class: "map-country", "data-place": "region:california"}, "California");
    paint();
    fitScope();
  }
  loadMap().catch(() => {
    document.querySelector("#map-help").textContent = "Map unavailable. Search or browse to choose a place.";
  });

  return { browseTo: (place) => browseTo(place, "add") };
}
