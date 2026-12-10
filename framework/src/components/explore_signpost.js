import {siteRoot} from "./atlas.js";

const DESTINATIONS = Object.freeze({
  countries: {route: "index", label: "Overview"},
  evidence: {route: "evidence", label: "Evidence"},
  trend: {route: "index", label: "Overview"},
  experts: {route: "authors", label: "Authors"},
  institutions: {route: "institutions", label: "Institutions"},
  network: {route: "network", label: "Network"},
  works: {route: "evidence", label: "Evidence"},
});

const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[character]));

function pageUrl(slug, route, root) {
  const folder = String(slug).replace(/[^a-z0-9_-]/g, "");
  const path = route === "index" ? `${folder}/` : `${folder}/${route}`;
  return new URL(path, root).href;
}

export function renderExploreSignpost({scopeName, scopeKind, view, registryEntry, root = siteRoot()}) {
  const name = escapeHtml(scopeName);
  const destination = DESTINATIONS[view] || DESTINATIONS.countries;
  const available = scopeKind === "country" && registryEntry?.slug && Array.isArray(registryEntry.views);
  if (!available || !registryEntry.views.includes(destination.route)) {
    if (available && registryEntry.views.includes("index")) {
      const overviewLabel = `Open the full ${scopeName} Overview page`;
      const href = escapeHtml(pageUrl(registryEntry.slug, "index", root));
      return `<p class="explore-signpost-copy">Explore preview · <a class="explore-signpost-link" href="${href}" aria-label="${escapeHtml(overviewLabel)}">Open the ${name} overview for the full page.</a></p>`;
    }
    return `<p class="explore-signpost-copy">Explore preview of ${name}.</p>`;
  }

  const label = destination.label;
  let context = `For the full ${name} ${label} page, open the deep dive.`;
  if (view === "trend") context = `The full yearly trend is on the ${name} Overview page.`;
  if (view === "works") context = `Browse all matching works on the ${name} Evidence page.`;
  const accessibleName = `Open the full ${scopeName} ${label} page`;
  const href = escapeHtml(pageUrl(registryEntry.slug, destination.route, root));
  return `<div class="explore-signpost-copy"><p>Explore preview · ${context}</p><a class="explore-signpost-link" href="${href}" aria-label="${escapeHtml(accessibleName)}">Open ${name} ${label} deep dive <span aria-hidden="true">→</span></a></div>`;
}

export function mountExploreSignpost(panel, options) {
  panel.querySelector(".explore-signpost")?.remove();
  const heading = panel.querySelector("h2");
  if (!heading) return;
  heading.insertAdjacentHTML("afterend", `<aside class="explore-signpost">${renderExploreSignpost(options)}</aside>`);
}
