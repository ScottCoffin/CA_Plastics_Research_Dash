import {readFileSync} from "node:fs";
import {ATLAS_REGIONS, REGION_ROUTES} from "./src/components/region_registry.js";
// AT-5 Observable Framework shell (ADR-EM5-FRAMEWORK-2026-11-12, ADR-AT5-SHELL-2026-11-12).
// Since the owner's H16 switch (2026-11-13) the deploy puts this build at the site root over
// the classic site/ (scripts/assemble_site.py; /app/, grants.html, sem.html and expert.html
// become redirects). Pages read site/data at runtime (components/atlas.js).
// PLAT-1 (2026-11-17): the California pages live in src/california/ and deploy to /california/;
// src/index.md is the global Plastiverse Live page. data/ and assets/ stay at the site root, so
// California pages read ../data/ (atlas.js siteRoot) and postbuild rewrites their head's
// ./assets/ URLs to ../assets/.
// VD-25a, VD-27: the header brand mark (CA_MARK) is the Overview's paper California: the state
// outline cut from four flat planes, one per task (indigo water, vermilion people, gold money, ink evidence).
// FAVICON-MAIN (owner 2026-11-26): the favicon is the Plastiverse Live sun instead, read from the
// site/assets icon files (made by scripts/build_favicons.py); the header keeps the paper California.
const CA_OUTLINE = "M469,474L492,458L469,407L486,379L488,336L523,299L501,280L478,221L0,-221L0,-553L-375,-553L-379,-528L-361,-490L-376,-416L-369,-427L-363,-425L-392,-381L-343,-313L-331,-212L-278,-160L-252,-121L-266,-137L-269,-110L-225,-90L-213,-128L-189,-115L-150,-127L-158,-115L-149,-121L-143,-122L-132,-116L-129,-111L-150,-112L-210,-112L-181,-51L-211,-67L-214,-90L-224,-59L-208,-13L-160,18L-157,31L-176,46L-169,77L-79,173L-78,196L-57,206L-57,269L-40,283L39,286L77,321L132,329L141,360L167,360L221,405L256,494L469,474Z";
const PLANE_MARK = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-400 -560 930 1070" aria-hidden="true" focusable="false">' +
  '<defs><clipPath id="m"><path d="' + CA_OUTLINE + '"/></clipPath></defs><g clip-path="url(#m)">' +
  '<polygon fill="#23305e" points="-470,-575 560,-575 560,-150 -470,-150"/>' +
  '<polygon fill="#e2452b" points="-470,-150 70,-150 -70,205 -470,205"/>' +
  '<polygon fill="#e3a92b" points="70,-150 560,-150 560,250 -70,205"/>' +
  '<polygon fill="#141311" points="-470,205 -70,205 560,250 560,520 -470,520"/></g></svg>';
const CA_MARK = "data:image/svg+xml;base64," + Buffer.from(PLANE_MARK).toString("base64");
// Base64, like CA_MARK: Framework re-escapes "%" inside head hrefs (%23 became %2523), which turned every
// fill into an invalid colour and broke the clip, so browsers drew a black square (owner 2026-11-17).
// Both icons are read from site/assets at config time, so the favicon always matches the files (FAVICON-MAIN).
const FAVICON = "data:image/svg+xml;base64," + readFileSync(new URL("../site/assets/favicon.svg", import.meta.url)).toString("base64");
const FAVICON_PNG = "data:image/png;base64," + readFileSync(new URL("../site/assets/favicon-32.png", import.meta.url)).toString("base64");
const PAGE_GROUPS = [
  {name: "Explore", pages: [
    {name: "Authors", path: "/california/authors"},
    {name: "Collaboration network", path: "/california/network"},
    {name: "Institutions", path: "/california/institutions"},
  ]},
  {name: "Data", pages: [
    {name: "Monitoring", path: "/california/monitoring"},
    {name: "Funding", path: "/california/funding"},
    {name: "Evidence map", path: "/california/evidence"},
    {name: "Quality", path: "/california/quality"},
  ]},
  {name: "Context", pages: [
    {name: "Policy", path: "/california/policy"},
    {name: "Related resources", path: "/california/resources"},
  ]},
  {name: "Reference", pages: [
    {name: "About", path: "/california/about"},
    {name: "Glossary", path: "/california/glossary"},
  ]},
];
// Framework resolves header and footer links against the site root and then makes them relative
// to each page, so these fragments always write root-relative links ("./california/authors").
const PAGE_LABELS = new Map(PAGE_GROUPS.flatMap(({name, pages}) => pages.map(({name: label, path}) => [path, [label, name]])));

// VD-21: the four PAGE_GROUPS as disclosure buttons for the desktop header (hidden at <= 52rem, where
// the Framework sidebar drawer keeps the groups). Each button controls its own panel; the current
// page's link gets aria-current="page" and its group button is highlighted.
function topNav(path) {
  const groups = PAGE_GROUPS.map(({name, pages}) => {
    const id = "atlas-topnav-" + name.toLowerCase();
    const current = pages.some(page => page.path === path);
    const links = pages.map(page => '<li><a class="atlas-topnav__link" href=".' + page.path + '"' +
      (page.path === path ? ' aria-current="page"' : "") + ">" + page.name + "</a></li>").join("");
    return '<li class="atlas-topnav__item"><button type="button" class="atlas-topnav__button' +
      (current ? " atlas-topnav__button--current" : "") + '" aria-expanded="false" aria-controls="' + id + '">' +
      name + '</button><div class="atlas-topnav__panel" id="' + id + '" hidden><ul>' + links + "</ul></div></li>";
  });
  const aggregates = ATLAS_REGIONS.filter(({kind, deepDiveReady}) =>
    (kind === "world" || kind === "continent") && deepDiveReady === true
  );
  if (aggregates.length) {
    const name = "World and continents";
    const id = "atlas-topnav-world-and-continents";
    const current = aggregates.some(({slug}) => path.startsWith("/" + slug + "/"));
    const links = aggregates.map(({slug, name: label}) => '<li><a class="atlas-topnav__link" href="./' + slug + '/"' +
      (path.startsWith("/" + slug + "/") ? ' aria-current="page"' : "") + ">" + label + "</a></li>").join("");
    groups.push('<li class="atlas-topnav__item"><button type="button" class="atlas-topnav__button' +
      (current ? " atlas-topnav__button--current" : "") + '" aria-expanded="false" aria-controls="' + id + '">' +
      name + '</button><div class="atlas-topnav__panel" id="' + id + '" hidden><ul>' + links + "</ul></div></li>");
  }
  return '<nav class="atlas-topnav" aria-label="Primary"><ul class="atlas-topnav__list">' + groups.join("") + "</ul></nav>";
}

// VD-21: disclosure behaviour for the top nav, appended to the header's inline script. One group
// is open at a time; Esc closes it and returns focus to its button; focus leaving the group or a
// click outside the nav closes it. Closed panels use the hidden attribute, so their links are not tabbable.
const TOP_NAV_JS = `
(() => {
  const setOpen = (button, open) => {
    const panel = document.getElementById(button.getAttribute("aria-controls"));
    button.setAttribute("aria-expanded", String(open));
    if (panel) panel.hidden = !open;
  };
  const openButtons = () => Array.from(document.querySelectorAll('.atlas-topnav__button[aria-expanded="true"]'));
  const closeAll = except => openButtons().forEach(button => { if (button !== except) setOpen(button, false); });
  document.addEventListener("click", event => {
    const button = event.target.closest?.(".atlas-topnav__button");
    if (button) {
      const open = button.getAttribute("aria-expanded") !== "true";
      closeAll(button);
      setOpen(button, open);
    } else if (!event.target.closest?.(".atlas-topnav")) {
      closeAll(null);
    }
  });
  document.addEventListener("keydown", event => {
    const [open] = openButtons();
    if (event.key !== "Escape" || !open) return;
    const inNav = Boolean(event.target.closest?.(".atlas-topnav"));
    setOpen(open, false);
    if (inNav) open.focus();
  });
  document.addEventListener("focusout", event => {
    const item = event.target.closest?.(".atlas-topnav__item");
    if (!item || (event.relatedTarget && item.contains(event.relatedTarget))) return;
    const button = item.querySelector(".atlas-topnav__button");
    if (button && button.getAttribute("aria-expanded") === "true") setOpen(button, false);
  });
})();
`;

function atlasHeader({title, path}) {
  const current = PAGE_LABELS.get(path);
  const pageTitle = title || (path === "/california/index" ? "Overview" : "Plastiverse Live");
  const breadcrumb = current
    ? '<span class="atlas-header__group">' + current[1] + '</span><span aria-hidden="true">/</span><span class="atlas-header__page">' + pageTitle + '</span>'
    : '<span class="atlas-header__page">' + pageTitle + '</span>';
  return '<button id="atlas-menu-button" class="atlas-menu-button" type="button" aria-label="Toggle navigation menu" aria-controls="observablehq-sidebar" aria-expanded="false"><svg aria-hidden="true" focusable="false" viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h16"></path></svg></button>' +
    '<a class="atlas-header__brand" href="./california/"><img src="' + CA_MARK + '" alt=""><span>Plastiverse Live</span></a>' +
    topNav(path) +
    '<nav class="atlas-header__breadcrumb" aria-label="Page location">' + breadcrumb + '</nav>' +
    '<form class="atlas-header__search" action="./california/search" method="get" role="search" data-atlas-site-search data-atlas-search-scope="global"><label for="atlas-header-search-input">Search regions and authors</label><input id="atlas-header-search-input" name="q" type="search" placeholder="Regions or authors" autocomplete="off"><button type="submit">Search</button></form>' +
    '<button id="atlas-search-toggle" class="atlas-search-toggle" type="button" aria-label="Show search" aria-controls="atlas-header-search-input" aria-expanded="false"><svg aria-hidden="true" focusable="false" viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"></circle><path d="m16 16 4.5 4.5"></path></svg></button>' +
    '<script>document.addEventListener("DOMContentLoaded",()=>{const t=document.getElementById("observablehq-sidebar-toggle"),b=document.getElementById("atlas-menu-button");if(t&&b)b.setAttribute("aria-expanded",String(t.checked||t.indeterminate))});document.addEventListener("click",e=>{const m=e.target.closest("#atlas-menu-button"),s=e.target.closest("#atlas-search-toggle"),t=document.getElementById("observablehq-sidebar-toggle");if(m&&t){t.click();m.setAttribute("aria-expanded",String(t.checked||t.indeterminate))}if(s){const h=document.getElementById("observablehq-header"),i=document.getElementById("atlas-header-search-input"),x=s.getAttribute("aria-expanded")!=="true";h.classList.toggle("atlas-search-open",x);s.setAttribute("aria-expanded",String(x));s.setAttribute("aria-label",x?"Hide search":"Show search");if(x)i.focus()}if(t&&e.target===t){const b=document.getElementById("atlas-menu-button");if(b)b.setAttribute("aria-expanded",String(t.checked||t.indeterminate))}});' + TOP_NAV_JS + '</script>';
}

// California keeps its own page groups; every other templated region (region_registry.js) gets REGION_ROUTES.
const REGION_SHELLS = {
  california: {label: "California", path: "california", routes: PAGE_GROUPS.flatMap(({pages}) => pages.map(({name, path}) => [name, path.slice("/california/".length)]))},
  ...Object.fromEntries(ATLAS_REGIONS.filter(({templated}) => templated).map(({slug, name}) => [slug, {
    label: name, path: slug, routes: REGION_ROUTES.map(([label, route]) => [label, route]),
  }])),
};

// Generated registry membership is the allowlist for concrete pages. Aggregate scopes enter this
// list only when build_region_routes.py is run with ATLAS_AGGREGATE_ROUTES=1.
export function scopeDynamicPaths(regions = ATLAS_REGIONS, routes = REGION_ROUTES) {
  const moduleKeys = new Set(["monitoring", "funding", "policy", "resources"]);
  return regions.filter(({templated}) => templated).flatMap(({slug, modules, views}) => [
    ...new Set([
      "index", ...routes.map(([, route]) => route), "institution", "topics",
      ...(Array.isArray(modules) ? modules.filter((module) => moduleKeys.has(module)) : []),
        ...(Array.isArray(views) && views.includes("funding") ? ["funding"] : []),
    ]),
  ].map((route) => `/${slug}/${route}`));
}

function regionShell(path) {
  const normalized = path.replace(/^\/+/, "");
  if (normalized === "author") {
    return {home: "./explore", context: "Explore all regions", current: "Author", search: "Plastiverse Live", routeLinks: ""};
  }
  const slug = normalized.split("/")[0];
  const region = REGION_SHELLS[slug];
  if (!region || (slug === "california" && !normalized.startsWith("california/"))) return null;
  const routeLinks = region.routes.map(([label, route]) =>
    `<li><a href="./${region.path}/${route}"${normalized === `${region.path}/${route}` ? ' aria-current="page"' : ""}>${label}</a></li>`
  ).join("");
  return {
    region, routeLinks, home: `./${region.path}/`, context: region.label, search: region.label,
    current: region.routes.find(([, route]) => normalized === `${region.path}/${route}`)?.[0],
  };
}

// EM-SCOPE-3: one global top bar for every scope. Static markup (no layout shift); the scope bar and the
// view tabs under it are mounted by components/scope_shell.js from data/global/regions.json.
const SUN_MARK = `<svg viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g>${Array.from({length: 16}, (_, i) => { const a = i * Math.PI / 8; const x1 = (13 + Math.cos(a) * 7.6).toFixed(2); const y1 = (13 + Math.sin(a) * 7.6).toFixed(2); const x2 = (13 + Math.cos(a) * 10.4).toFixed(2); const y2 = (13 + Math.sin(a) * 10.4).toFixed(2); return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>`; }).join("")}</g></svg>`;

function globalTopLinks(authorsHref) {
  return `<li><a href="./">Home</a></li><li><a href="./explore">Evidence map</a></li><li><a href="${authorsHref}">Authors</a></li><li><a href="./groups">Groups</a></li><li><a href="./methods">Methods</a></li><li><a href="./about">About</a></li><li><a class="pv-gnav-btn" href="./updates">Get updates</a></li>`;
}

function aggregateMenu() {
  const rows = ATLAS_REGIONS.filter(({kind, deepDiveReady}) =>
    (kind === "world" || kind === "continent") && deepDiveReady === true
  );
  if (!rows.length) return "";
  return `<ul class="pv-menu-aggregates" aria-label="World and continents">${rows.map(({slug, name}) =>
    `<li><a href="./${slug}/">${name}</a></li>`
  ).join("")}</ul>`;
}

function regionHeader({title, path}) {
  const shell = regionShell(path);
  if (!shell) return atlasHeader({title, path});
  const {region, routeLinks, home, context, current} = shell;
  const links = globalTopLinks(region ? `./${region.path}/authors` : "./explore");
  // The native disclosure keeps every menu page of the scope reachable (Search, About, Glossary...); on phones
  // it also carries the global links the top bar hides.
  const globalSearchList = `<ul aria-label="Global search"><li><a href="${region ? "../california/search?scope=global" : "./california/search?scope=global"}">Search all regions and authors</a></li></ul>`;
  return `<div class="pv-region-header pv-shell-header">
  <a class="pv-region-brand" href="./" aria-label="Plastiverse Live home">${SUN_MARK}<span class="pv-region-wordmark">PLASTIVERSE <b>LIVE</b></span></a>
  <span class="pv-region-context"><a href="${home}">${context}</a><span aria-hidden="true">/</span><span aria-current="page">${current || title || "Overview"}</span></span>
  <form class="pv-region-search" action="${region ? "./search" : "./california/search?scope=global"}" method="get" role="search" aria-label="${region ? `Search ${shell.search} evidence map` : "Search regions and authors"}" data-atlas-site-search${region ? "" : ' data-atlas-search-scope="global"'}><label for="pv-region-q">${region ? `Search ${shell.search}` : "Search regions and authors"}</label><input id="pv-region-q" name="q" type="search" placeholder="${region ? shell.search : "Regions or authors"}"/><button type="submit">Search</button></form>
  <nav class="pv-gnav" aria-label="Site"><ul>${links}</ul></nav>
  <details class="pv-region-menu"><summary>Menu</summary><nav aria-label="${shell.search} header pages">${region ? `<ul><li><a href="${home}">${region.label} home</a></li>${routeLinks}</ul>` : ""}${globalSearchList}${aggregateMenu()}<ul class="pv-menu-global pv-region-menu-main" aria-label="Site">${links}</ul></nav></details>
</div>`;
}

function regionFooter({path}) {
  const shell = regionShell(path);
  if (!shell) return '<p class="atlas-footer__note">Created by <a href="https://scottcoff.in" target="_blank" rel="noreferrer">Scott Coffin</a>.</p>' +
    '<nav aria-label="Footer links"><ul class="atlas-footer__links">' +
    '<li><a href="./about">About</a></li><li><a href="./methods">Methods</a></li><li><a href="./california/glossary">Glossary</a></li>' +
    '<li><a href="./california/quality">Quality</a></li>' +
    '<li><a href="./about#how-to-cite">How to cite</a></li>' +
    '<li><a href="./updates">Get updates</a></li>' +
    '<li><a href="mailto:theplastiverse@gmail.com?subject=Atlas%20data%20correction" rel="external">Report a correction</a></li></ul></nav>';
  const {region, routeLinks} = shell;
  const californiaLinks = region?.path === "california"
    ? '<li><a href="./california/about#how-to-cite">How to cite</a></li><li><a href="./updates">Get updates</a></li><li><a href="mailto:theplastiverse@gmail.com?subject=Atlas%20data%20correction" rel="external">Report a correction</a></li>'
    : "";
  return `<div class="pv-region-footer"><div class="pv-region-footer-brand"><a href="./">Plastiverse Live</a><img src="./assets/landing/logo_564.webp" width="282" height="247" alt="Plastiverse Live logo: scattered plastic fragments flow into a bright node and a network of research" loading="lazy"><span>${region ? `${region.label} evidence map` : "Global research profiles"}</span></div>${region ? `
<nav aria-label="${region.label} footer pages"><ul>${routeLinks}${californiaLinks}</ul></nav>` : ""}
<nav aria-label="Main site footer"><ul><li><a href="./explore">Explore all regions</a></li><li><a href="./groups">Community groups</a></li><li><a href="./ambassadors">Become an ambassador</a></li>${region ? "" : '<li><a href="./methods">Methods</a></li><li><a href="./about">About</a></li>'}</ul></nav>
<p>Created by <a href="https://scottcoff.in" rel="noreferrer">Scott Coffin</a>.</p></div>`;
}

export default {
  title: "Plastiverse Live",
  root: "src",
  // ATLAS_FW_OUT lets parallel local builds use separate folders (dist-*/ is gitignored).
  output: process.env.ATLAS_FW_OUT || "dist",
  theme: "air",
  // Shared local faces serve every Framework route; postbuild adds one preload after asset parsing.
  head: `<style>
      /* PV_SHARED_FONT_FACES */
      @font-face {
        font-family: "Schibsted Grotesk";
        font-style: normal;
        font-weight: 400 700;
        font-display: swap;
        src: url("./assets/fonts/SchibstedGrotesk-Variable-latin.woff2") format("woff2");
      }
      @font-face {
        font-family: "Martian Mono";
        font-style: normal;
        font-weight: 400;
        font-display: swap;
        src: url("./assets/fonts/MartianMono-Regular-latin.woff2") format("woff2");
      }
    </style>
    <link rel="icon" href="${FAVICON}">
    <link rel="icon" type="image/png" sizes="32x32" href="${FAVICON_PNG}">
    <style>@import url("./assets/site_search.css");</style>
    <script>(function(){var s=document.createElement("script");s.src="./assets/site_search.js";document.head.appendChild(s)})();</script>`,
  style: "style.css",
  // No external CDNs (C5/S3.7): drop Framework's default Google Fonts link; display fonts are local.
  globalStylesheets: [],
  search: false,
  toc: false,
  pager: false,
  sidebar: true,
  home: '<span class="atlas-home-brand"><img src="' + CA_MARK + '" alt=""><span>Plastiverse Live</span></span>',  // links to the global page (/)
  // The sidebar's home link is the global page (/); the California overview is its first entry.
  pages: [{name: "California overview", path: "/california/"}, ...PAGE_GROUPS],
  // Country routes render from one parameterised Markdown set. Dynamic paths enumerate only
  // registry scopes that opted into the shared pages; California keeps its hand-written files.
  dynamicPaths: scopeDynamicPaths(),
  header: regionHeader,
  // Owner 2026-11-17: the footer credits the creator instead of the former disclaimer.
  footer: regionFooter
};
