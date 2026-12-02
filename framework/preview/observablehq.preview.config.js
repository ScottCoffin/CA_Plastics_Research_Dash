import {resolve} from "node:path";
import {readFileSync} from "node:fs";
import productionConfig from "../observablehq.config.js";

const out = resolve(process.env.ATLAS_SCOPE_PREVIEW_OUT || "../scratch/scope-preview");
const scopes = (process.env.ATLAS_SCOPE_PREVIEW_SCOPES || "china,kenya,grenada,africa,world")
  .split(",").map((scope) => scope.trim()).filter(Boolean);

const aggregateScopes = new Set(["africa", "world"]);
const sunMark = `<svg viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g>${Array.from({length: 16}, (_, i) => { const a = i * Math.PI / 8; const x1 = (13 + Math.cos(a) * 7.6).toFixed(2); const y1 = (13 + Math.sin(a) * 7.6).toFixed(2); const x2 = (13 + Math.cos(a) * 10.4).toFixed(2); const y2 = (13 + Math.sin(a) * 10.4).toFixed(2); return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>`; }).join("")}</g></svg>`;

function scopeFromPath(path) {
  return String(path).replace(/^\/+/, "").split("/")[0];
}

function isPreviewScope(info) {
  return scopes.includes(scopeFromPath(info.path));
}

function scopeName(scope) {
  try {
    return JSON.parse(readFileSync(resolve(out, "src", "data", scope, "region.json"), "utf8")).name;
  } catch {
    return scope === "world" ? "World" : "Africa";
  }
}

function aggregateHeader(name) {
  const links = `<li><a href="./">${name}</a></li><li><a href="./explore">Evidence map</a></li><li><a href="./authors">Authors</a></li><li><a href="./groups">Groups</a></li><li><a href="./methods">Methods</a></li><li><a href="./about">About</a></li><li><a class="pv-gnav-btn" href="./#updates">Get updates</a></li>`;
  return `<div class="pv-region-header pv-shell-header">
  <a class="pv-region-brand" href="./" aria-label="Plastiverse Live home">${sunMark}<span class="pv-region-wordmark">PLASTIVERSE <b>LIVE</b></span></a>
  <span class="pv-region-context"><a href="./">${name}</a><span aria-hidden="true">/</span><span aria-current="page">Overview</span></span>
  <form class="pv-region-search" action="./search" method="get" role="search" aria-label="Search ${name} evidence map" data-atlas-site-search><label for="pv-region-q">Search ${name}</label><input id="pv-region-q" name="q" type="search" placeholder="Search ${name}"/><button type="submit">Search</button></form>
  <nav class="pv-gnav" aria-label="Site"><ul>${links}</ul></nav>
  <details class="pv-region-menu"><summary>Menu</summary><nav aria-label="${name} header pages"><ul><li><a href="./">${name} overview</a></li></ul><ul class="pv-menu-global pv-region-menu-main" aria-label="Site">${links}</ul></nav></details>
</div>`;
}

function aggregateFooter(name) {
  return `<div class="pv-region-footer"><div class="pv-region-footer-brand"><a href="./">Plastiverse Live</a><img src="./assets/landing/logo_564.webp" width="282" height="247" alt="Plastiverse Live logo: scattered plastic fragments flow into a bright node and a network of research" loading="lazy"><span>${name} evidence map</span></div>
<nav aria-label="${name} footer pages"><ul><li><a href="./">${name} overview</a></li></ul></nav>
<nav aria-label="Main site footer"><ul><li><a href="./explore">Explore all regions</a></li><li><a href="./groups">Community groups</a></li><li><a href="./ambassadors">Become an ambassador</a></li></ul></nav>
<p>Created by <a href="https://scottcoff.in" rel="noreferrer">Scott Coffin</a>.</p></div>`;
}

function previewHeader(info) {
  const scope = scopeFromPath(info.path);
  if (scopes.includes(scope) && aggregateScopes.has(scope)) {
    return aggregateHeader(scopeName(scope));
  }
  return productionConfig.header({...info, title: isPreviewScope(info) ? "Overview" : info.title});
}

function previewFooter(info) {
  const scope = scopeFromPath(info.path);
  if (scopes.includes(scope) && aggregateScopes.has(scope)) return aggregateFooter(scopeName(scope));
  return productionConfig.footer(info);
}

export default {
  ...productionConfig,
  root: resolve(out, "src"),
  output: resolve(out, "dist"),
  header: previewHeader,
  footer: previewFooter,
  pages: [],
  dynamicPaths: scopes.flatMap((scope) => scope === "world" || scope === "africa"
    ? [`/${scope}/index`]
    : [`/${scope}/index`, `/${scope}/evidence`])
};
