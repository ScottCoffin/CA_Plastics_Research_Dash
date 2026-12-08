import {escapeHtml, regionDataUrl, regionFileUrl, regionHostingTier, regionSlug, siteRoot} from "./atlas.js";
import {ATLAS_REGIONS} from "./region_registry.js";

const VIEWS = new Set(["index", "authors", "institutions", "network", "topics", "evidence", "search"]);
const countText = (value) => Number.isSafeInteger(Number(value)) && Number(value) >= 0
  ? new Intl.NumberFormat("en-US").format(Number(value)) : "0";

// Return the callout for a region view, or an empty string when no qualification is needed.
// authorCount: authors listed in the region's index.json (two or more region works each), or null.
export function regionNoteMarkup(view, region, network = null, ambassadorsHref = "../ambassadors", authorCount = null) {
  if (!VIEWS.has(view) || !region || typeof region.name !== "string") return "";
  const name = escapeHtml(region.name);
  const works = Number(region.stats?.works_total);
  let message = "";
  if (works === 0) {
    message = `No plastics works from ${name} were found in the current search yet. If you research plastics in ${name}, <a href="${escapeHtml(ambassadorsHref)}">help build this page</a>.`;
  } else if ((view === "network" && Array.isArray(network?.nodes) && network.nodes.length === 0) ||
      (view === "authors" && authorCount === 0)) {
    message = `No author has two or more works from ${name} in the current search yet, so ${view === "network" ? "no collaboration network can be drawn" : "no author profiles are listed"}. Every work still appears on the <a href="./evidence">Evidence</a> page.`;
  } else if (view === "network") {
    const authors = Array.isArray(network?.nodes) ? network.nodes.length : 0;
    const links = Array.isArray(network?.edges) ? network.edges.length : 0;
    if (authors < 20) {
      const authorWord = authors === 1 ? "author" : "authors";
      const linkWord = links === 1 ? "link" : "links";
      message = `Small network: ${countText(authors)} ${authorWord} and ${countText(links)} ${linkWord}. It still shows every collaboration found.`;
    } else if (Number.isFinite(works) && works < 50) {
      message = `Small numbers: ${countText(works)} ${works === 1 ? "work" : "works"} from ${name}. Read trends and shares as rough; one new paper can change them.`;
    }
  } else if (Number.isFinite(works) && works < 50) {
    if (view === "topics") {
      message = `Small numbers: ${countText(works)} ${works === 1 ? "work" : "works"} from ${name}. Topic trends and shares are rough; one new paper can change them.`;
    } else {
      message = `Small numbers: ${countText(works)} ${works === 1 ? "work" : "works"} from ${name}. Read trends and shares as rough; one new paper can change them.`;
    }
  }
  if (!message) return "";
  return `<p class="atlas-callout atlas-callout--info rg-note-callout" role="note"><svg class="icon" viewBox="0 0 24 24" focusable="false" aria-hidden="true"><use href="#i-info"></use></svg> <span>${message}</span></p>`;
}

async function fetchJson(url) {
  const response = await fetch(url, {cache: "no-cache"});
  if (!response.ok) throw new Error(`Region note data returned HTTP ${response.status}`);
  return response.json();
}

// Show the host even if the region data is unavailable.
export async function mountRegionNote(el, scope = regionSlug()) {
  if (!el) return;
  const view = el.dataset.regionNote;
  if (!VIEWS.has(view)) return;
  const slug = scope;
  const dataUrl = (path) => scope === regionSlug() ? regionDataUrl(path) : regionFileUrl(scope, path);
  const remote = regionHostingTier(slug) === "r2";
  const source = slug === "california" ? "" : `<p><small>${remote
    ? "Data files for this region are served from data.plastiverse.live"
    : "Data files for this region are served from this site"}.</small></p>`;
  el.innerHTML = source;
  try {
    const baseUrl = dataUrl("region.json");
    const region = await fetchJson(baseUrl);
    // World and continent scopes keep their network with the other aggregate views.
    const kind = ATLAS_REGIONS.find((row) => row.slug === slug)?.kind;
    const networkFile = kind === "world" || kind === "continent" ? "views/network.json" : "network.json";
    const network = view === "network" ? await fetchJson(dataUrl(networkFile)) : null;
    // Only small regions need the author count, so large index files are never fetched for a note.
    const works = Number(region?.stats?.works_total);
    const authorCount = view === "authors" && works > 0 && works < 50
      ? (await fetchJson(dataUrl("index.json")))?.authors?.length ?? null : null;
    const ambassadorsHref = new URL("ambassadors", siteRoot()).href;
    el.innerHTML = source + regionNoteMarkup(view, region, network, ambassadorsHref, authorCount);
  } catch {
    if (remote) el.innerHTML = source + '<p role="status">Data could not load. Reload the page to try again.</p>';
  }
}
