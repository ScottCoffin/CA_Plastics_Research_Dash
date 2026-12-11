// EM-SCOPE-3 scope shell (docs/EVIDENCE_MAP_IA.md D1-D7, docs/SCOPE_SHELL_PROTOTYPE.md): under the global top bar
// (static, from observablehq.config.js) every scope page shows a scope bar with a breadcrumb, a searchable
// scope switcher and the view tabs. The switcher reads data/global/regions.json at runtime, so no page
// inlines the region list and a rollout stage never rewrites region pages. Pure helpers are exported for
// the Node runtime test (tests/test_scope_shell.py).
import {escapeHtml, formatCount, globalDataUrl, regionSlug, siteRoot} from "./atlas.js";

// D2: a scope with fewer works than this is one page; its tabs collapse into the Overview.
export const SMALL_SCOPE_WORKS = 50;
// Standard views: [label, route file ("" is the Overview), view id].
export const VIEW_TABS = Object.freeze([
  ["Overview", "", "index"],
  ["Evidence", "evidence", "evidence"],
  ["Authors", "authors", "authors"],
  ["Institutions", "institutions", "institutions"],
  ["Network", "network", "network"],
  ["Funding", "funding", "funding"],
]);
// Pages that belong to a tab although they are not one (the institution detail page, Topics).
const VIEW_PARENT = Object.freeze({institution: "institutions", topics: "evidence"});

export function normalizeName(text) {
  return String(text ?? "").toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").trim().replace(/\s+/g, " ");
}

// Regions whose name or slug contains the query (accents and case ignored); names that start with it first.
export function matchScopes(regions, query) {
  const needle = normalizeName(query);
  if (!needle) return regions.slice();
  const starts = [];
  const rest = [];
  for (const region of regions) {
    const name = normalizeName(region.name);
    if (name.startsWith(needle)) starts.push(region);
    else if (name.includes(needle) || region.slug.includes(needle.replace(/ /g, "-"))) rest.push(region);
  }
  return [...starts, ...rest];
}

export function isSmallScope(entry) {
  const works = Number(entry?.works);
  return entry?.works != null && Number.isFinite(works) && works < SMALL_SCOPE_WORKS;
}

export function navigableScopes(regions) {
  return regions.filter((region) =>
    region.kind !== "world" && region.kind !== "continent" || region.deepDiveReady === true
  );
}

// Topics remains a built route, grouped with Evidence in every scope.
export function evidenceSubTabs(view, views = null) {
  if (view !== "evidence" && view !== "topics") return [];
  const tabs = [
    {label: "Works and evidence", href: "./evidence", current: view === "evidence"},
    {label: "Topic trends", href: "./topics", current: view === "topics"},
  ];
  return Array.isArray(views) ? tabs.filter((tab) => views.includes("topics")) : tabs;
}

// The tab list for one scope: [{label, href, id, count, module, current}]. Small scopes get none (D2).
export function scopeTabs(entry, view) {
  if (!entry || isSmallScope(entry)) return [];
  const current = VIEW_PARENT[view] || view;
  // Views are capabilities from the registry. Missing metadata fails closed to Overview.
  const available = new Set(Array.isArray(entry.views) ? entry.views : []);
  const tabs = VIEW_TABS.filter(([, , id]) => id === "index" || available.has(id)).map(([label, file, id]) => ({
    label, id, href: file ? `./${file}` : "./", module: false, current: id === current,
    count: id === "evidence" ? entry.works : id === "authors" ? entry.authors : id === "institutions" ? entry.institutions : null,
  }));
  for (const [label, file] of Array.isArray(entry.modules) ? entry.modules : []) {
    if (available.has(file)) continue;
    tabs.push({label, id: file, href: `./${file}`, module: true, current: current === file, count: null});
  }
  return tabs;
}

// Where the switcher sends the reader: preserve the view only when the target registry row supports it.
export function scopeHref(slug, view, root = siteRoot(), registry = null) {
  const file = view === "topics" ? "topics" : VIEW_TABS.find(([, , id]) => id === (VIEW_PARENT[view] || view))?.[1] || "";
  const entry = Array.isArray(registry) ? registry.find((row) => row.slug === slug) : registry?.slug === slug ? registry : null;
  if ((entry?.kind === "world" || entry?.kind === "continent") && entry.deepDiveReady !== true) {
    return new URL("explore", root).href;
  }
  const capability = view === "topics" ? "topics" : VIEW_PARENT[view] || view;
  const hasView = file && Array.isArray(entry?.views) && entry.views.includes(capability);
  return new URL(`${slug}/${hasView ? file : ""}`, root).href;
}

export function crumbsHtml(entry, root = siteRoot()) {
  if (entry.slug === "world") return `<li><span aria-current="page">${escapeHtml(entry.name)}</span></li>`;
  const explore = new URL("explore", root).href;
  const continent = entry.continent && entry.continent !== "Other" && entry.continent !== entry.name
    ? `<li><a href="${explore}#scope=cont:${encodeURIComponent(entry.continent)}">${escapeHtml(entry.continent)}</a></li>` : "";
  return `<li><a href="${explore}">World</a></li>${continent}<li><span aria-current="page">${escapeHtml(entry.name)}</span></li>`;
}

function tabsHtml(tabs, entry, view) {
  if (!tabs.length) {
    return view === "index" ? "" : `<p class="ss-small">${escapeHtml(entry.name)} is a small scope: <a href="./">everything is on the Overview</a>.</p>`;
  }
  let sawModule = false;
  return `<ul>` + tabs.map((tab) => {
    const sep = tab.module && !sawModule ? '<li class="ss-sep" aria-hidden="true"></li>' : "";
    if (tab.module) sawModule = true;
    const count = tab.count != null ? `<span class="ss-n">${escapeHtml(formatCount(tab.count))}</span>` : "";
    return `${sep}<li><a href="${tab.href}"${tab.current ? ' aria-current="page"' : ""}>${escapeHtml(tab.label)}${count}</a></li>`;
  }).join("") + `</ul>`;
}

function evidenceSubTabsHtml(tabs) {
  if (!tabs.length) return "";
  return `<nav class="ss-evidence-views" aria-label="Evidence views"><ul>${tabs.map((tab) =>
    `<li><a href="${tab.href}"${tab.current ? ' aria-current="page"' : ""}>${escapeHtml(tab.label)}</a></li>`
  ).join("")}</ul></nav>`;
}

function shellHtml(name) {
  return `<div class="ss-row">` +
    `<nav class="ss-crumbs" aria-label="Breadcrumb"><ol data-ss="crumbs"></ol></nav>` +
    `<div class="ss-switch"><label for="ss-input" class="ss-label">Switch scope</label>` +
    `<div class="ss-combo"><input id="ss-input" type="text" role="combobox" aria-expanded="false" aria-controls="ss-list" aria-autocomplete="list" aria-describedby="ss-hint" autocomplete="off" spellcheck="false" placeholder="Search places" value="${escapeHtml(name)}">` +
    `<ul id="ss-list" role="listbox" aria-label="Scopes" hidden></ul></div>` +
    `<p id="ss-hint" class="ss-sr">Type to filter scopes. Use the up and down arrows to move, Enter to open a scope, Escape to close.</p></div>` +
    `</div><nav class="ss-tabs" aria-label="Views of ${escapeHtml(name)}" data-ss="tabs"></nav>` +
    `<div data-ss="evidence-views"></div>`;
}

function mountCombo(root, regions, current, view, base) {
  const input = root.querySelector("#ss-input");
  const list = root.querySelector("#ss-list");
  let items = [];
  let active = -1;
  const visibleRegions = navigableScopes(regions);
  const label = (r) => `<span>${escapeHtml(r.name)}</span>${r.works != null ? `<small>${escapeHtml(formatCount(r.works))} works</small>` : ""}`;
  function build(query) {
    const matches = matchScopes(visibleRegions, query);
    const countries = matches.filter((region) => region.kind !== "world" && region.kind !== "continent");
    const aggregates = matches.filter((region) => region.kind === "world" || region.kind === "continent");
    items = [...countries, ...aggregates].slice(0, 80);
    const options = (rows, offset) => rows.map((r, i) => `<li role="option" id="ss-opt-${offset + i}" data-slug="${escapeHtml(r.slug)}" aria-selected="false">${label(r)}</li>`).join("");
    list.innerHTML = items.length
      ? options(countries.slice(0, items.length), 0) +
        (aggregates.length && items.length > countries.length
          ? `<li class="ss-group" role="presentation">World and continents</li>${options(aggregates.slice(0, items.length - countries.length), countries.length)}` : "")
      : `<li class="ss-empty" role="presentation">No scope matches "${escapeHtml(query)}".</li>`;
    active = -1;
    input.removeAttribute("aria-activedescendant");
  }
  const open = (query = "") => { build(query); list.hidden = false; input.setAttribute("aria-expanded", "true"); };
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); input.value = current.name; };
  const move = (n) => {
    const opts = list.querySelectorAll('[role="option"]');
    if (!opts.length) return;
    n = (n + opts.length) % opts.length;
    opts.forEach((o, i) => o.setAttribute("aria-selected", String(i === n)));
    active = n;
    input.setAttribute("aria-activedescendant", opts[n].id);
    opts[n].scrollIntoView({block: "nearest"});
  };
  const go = (slug) => { window.location.assign(scopeHref(slug, view, base, regions)); };
  input.addEventListener("focus", () => { input.select(); open(""); });
  input.addEventListener("click", () => { if (list.hidden) open(""); });
  input.addEventListener("input", () => { build(input.value); list.hidden = false; input.setAttribute("aria-expanded", "true"); });
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") { event.preventDefault(); if (list.hidden) open(""); move(active + 1); }
    else if (event.key === "ArrowUp") { event.preventDefault(); if (list.hidden) open(""); move(active < 0 ? -1 : active - 1); }
    else if (event.key === "Enter" && !list.hidden) {
      const pick = items[active >= 0 ? active : 0];
      if (pick && (active >= 0 || normalizeName(input.value) !== normalizeName(current.name))) { event.preventDefault(); go(pick.slug); }
    } else if (event.key === "Escape" && !list.hidden) { event.preventDefault(); close(); }
  });
  input.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== input && !list.hidden) close(); }, 120));
  list.addEventListener("mousedown", (event) => {
    event.preventDefault();
    const li = event.target.closest("[data-slug]");
    if (li) go(li.dataset.slug);
  });
}

// The scope registry is fetched once per page.
let registryPromise = null;
export function loadRegistry(fetchImpl = globalThis.fetch) {
  registryPromise ??= fetchImpl(globalDataUrl("regions.json"), {cache: "no-cache"})
    .then((response) => { if (!response.ok) throw new Error(`regions.json returned HTTP ${response.status}`); return response.json(); })
    .then((payload) => (Array.isArray(payload?.regions) ? payload.regions : []))
    .catch((error) => { registryPromise = null; throw error; });
  return registryPromise;
}

// Mounts the scope bar into `el` (<div data-scope-shell="authors">). Resolves to the scope's registry entry.
export async function mountScopeShell(el, slug = regionSlug()) {
  if (!el) return null;
  const view = el.dataset.scopeShell || "index";
  const base = siteRoot();
  el.classList.add("ss");
  let regions = [];
  try {
    regions = await loadRegistry();
  } catch (error) {
    console.error("scope shell:", error);
  }
  const entry = regions.find((r) => r.slug === slug) || {slug, name: slug, continent: "Other", works: null};
  el.innerHTML = shellHtml(entry.name);
  el.querySelector('[data-ss="crumbs"]').innerHTML = crumbsHtml(entry, base);
  const tabs = scopeTabs(entry, view);
  el.querySelector('[data-ss="tabs"]').innerHTML = tabsHtml(tabs, entry, view);
  el.querySelector('[data-ss="evidence-views"]').innerHTML = tabs.length
    ? evidenceSubTabsHtml(evidenceSubTabs(view, entry.views)) : "";
  if (regions.length) mountCombo(el, regions, entry, view, base);
  else el.querySelector(".ss-switch").hidden = true;
  return entry;
}
