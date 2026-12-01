// Regions menus in the global headers (landing picker, Explore, Community groups, Get updates).
// The static markup used to hard-code "2 regions" with Norway "in preparation". This fills each menu from
// data/global/regions.json: the live count, a search box and a link to every region page.
import {escapeHtml, siteRoot} from "./atlas.js";

const VARIANTS = {
  // .gx headers (explore.css): .pop-h, .opt, .pop-note
  gx: {head: "pop-h", row: "opt", note: "pop-note", go: "go"},
  // landing story (landing_story.css): .plv-pk-h, .plv-row, .plv-pk-note
  plv: {head: "plv-pk-h", row: "plv-row", note: "plv-pk-note", go: "plv-go"},
};

// California first (the original region page), then by name.
export function sortRegions(list) {
  return [...(Array.isArray(list) ? list : [])]
    .filter((r) => r && typeof r.slug === "string" && /^[a-z0-9-]+$/.test(r.slug) && typeof r.name === "string")
    .sort((a, b) => (a.slug === "california" ? -1 : b.slug === "california" ? 1 : a.name.localeCompare(b.name)));
}

export function countLabel(n) {
  return `${n.toLocaleString("en-US")} ${n === 1 ? "region" : "regions"}`;
}

export function regionsPopHtml(regions, {variant = "gx", root = "./"} = {}) {
  const v = VARIANTS[variant] ?? VARIANTS.gx;
  const sorted = sortRegions(regions);
  const rows = sorted
    .map((r) => `<li data-name="${escapeHtml(r.name.toLowerCase())}"><a class="${v.row}" href="${escapeHtml(new URL(`${r.slug}/`, root).href)}" style="grid-template-columns:1fr auto"><span>${escapeHtml(r.name)}</span><span class="${v.go}">Open</span></a></li>`)
    .join("");
  return `<div class="${v.head}">Region pages <span>${escapeHtml(countLabel(sorted.length))}</span></div>
<div style="padding:10px 16px 6px"><label style="display:block;font-size:13px;font-weight:600;margin-bottom:4px" for="regions-pop-q-${variant}">Find a region</label><input id="regions-pop-q-${variant}" type="search" autocomplete="off" placeholder="Country or region" data-role="regions-pop-q" style="width:100%;box-sizing:border-box;min-height:2.25rem;padding:4px 8px;font:inherit"></div>
<p class="${v.note}" role="status" data-role="regions-pop-status" style="margin:0;padding:0 16px 6px"></p>
<ul data-role="regions-pop-list" style="list-style:none;margin:0;padding:0;max-height:min(50vh,360px);overflow-y:auto">${rows}</ul>
<a class="${v.row}" href="${escapeHtml(new URL("ambassadors", root).href)}" style="grid-template-columns:1fr auto"><span>Help with your region<br><small>local researchers check sources and data</small></span><span class="${v.go}">Join</span></a>`;
}

// Fills every given menu; leaves the static fallback in place if regions.json cannot load.
export async function fillRegionsPops(pops, {variant = "gx", root = siteRoot(), data = null} = {}) {
  const targets = [...pops].filter(Boolean);
  if (!targets.length) return 0;
  // Fetched from the given root, so nested pages (/updates/confirm) that pass their own root still find it.
  const payload = data ?? (await fetch(new URL("data/global/regions.json", root)).then((r) => (r.ok ? r.json() : null)).catch(() => null));
  const regions = payload?.regions;
  if (!Array.isArray(regions) || !regions.length) return 0;
  for (const pop of targets) {
    pop.innerHTML = regionsPopHtml(regions, {variant, root});
    const input = pop.querySelector("[data-role='regions-pop-q']");
    const status = pop.querySelector("[data-role='regions-pop-status']");
    const items = [...pop.querySelectorAll("[data-role='regions-pop-list'] > li")];
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      let shown = 0;
      for (const li of items) {
        li.hidden = Boolean(q) && !li.dataset.name.includes(q);
        if (!li.hidden) shown += 1;
      }
      status.textContent = q ? (shown ? `${shown} matching` : "No region matches yet. Every country is being added.") : "";
    });
  }
  return regions.length;
}
