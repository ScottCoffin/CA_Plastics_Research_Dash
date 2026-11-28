import {escapeHtml, regionDataUrl, siteRoot} from "./atlas.js";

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

// Mount a note only when the available counts call for one. Failure leaves the slot empty.
export async function mountRegionNote(el) {
  if (!el) return;
  const view = el.dataset.regionNote;
  if (!VIEWS.has(view)) return;
  try {
    const baseUrl = regionDataUrl("region.json");
    const region = await fetchJson(baseUrl);
    const network = view === "network" ? await fetchJson(regionDataUrl("network.json")) : null;
    // Only small regions need the author count, so large index files are never fetched for a note.
    const works = Number(region?.stats?.works_total);
    const authorCount = view === "authors" && works > 0 && works < 50
      ? (await fetchJson(regionDataUrl("index.json")))?.authors?.length ?? null : null;
    const ambassadorsHref = new URL("ambassadors", siteRoot()).href;
    el.innerHTML = regionNoteMarkup(view, region, network, ambassadorsHref, authorCount);
  } catch {
    el.replaceChildren();
  }
}
