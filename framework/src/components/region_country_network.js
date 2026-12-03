import {formatCount, globalDataUrl, regionDataUrl, regionFileUrl, regionSlug, siteRoot} from "./atlas.js";

const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);
const count = (value) => Number.isSafeInteger(Number(value)) && Number(value) > 0 ? Number(value) : 0;

async function json(url) {
  const response = await fetch(url, {cache: "no-cache"});
  if (!response.ok) throw new Error(`${url} returned HTTP ${response.status}`);
  return response.json();
}

function regionMap(payload) {
  if (payload?.schema_version !== "regions-v1" || !Array.isArray(payload.regions)) throw new Error("Invalid regions registry");
  return new Map(payload.regions.filter((r) => r?.iso && r.slug).map((r) => [r.iso, r]));
}

function makeSvg(region, partners) {
  const width = 760, height = 520, cx = width / 2, cy = height / 2, orbit = 190;
  const items = [{...region, works: count(region.stats?.works_total), centre: true}, ...partners];
  const maxWorks = Math.max(1, ...items.map((item) => count(item.works)));
  const points = items.map((item, i) => {
    const angle = (i - 1) * (Math.PI * 2 / Math.max(partners.length, 1)) - Math.PI / 2;
    return {...item, x: item.centre ? cx : cx + orbit * Math.cos(angle), y: item.centre ? cy : cy + orbit * Math.sin(angle),
      radius: 12 + Math.sqrt(count(item.works) / maxWorks) * 25};
  });
  const links = points.slice(1).map((item) => `<path class="net-country-link" data-iso="${esc(item.iso)}" d="M${cx} ${cy}L${item.x.toFixed(1)} ${item.y.toFixed(1)}" stroke-width="${(1 + Math.sqrt(count(item.works) / Math.max(...partners.map((p) => count(p.works)))) * 7).toFixed(1)}"/>`).join("");
  const nodes = points.map((item) => {
    const label = item.centre ? `${item.name}, selected region, ${formatCount(item.works)} works` : `${item.name}, ${formatCount(item.works)} shared works`;
    const anchor = item.centre ? "middle" : item.x >= cx ? "start" : "end";
    const textX = item.centre ? item.x : item.x + (item.x >= cx ? item.radius + 8 : -item.radius - 8);
    const tag = !item.centre && item.href ? "a" : "g";
    const href = tag === "a" ? ` href="${esc(item.href)}"` : "";
    return `<${tag} class="net-country-node${item.centre ? " is-centre" : ""}" data-iso="${esc(item.iso || "")}"${href} tabindex="0" role="${item.centre ? "img" : tag === "a" ? "link" : "button"}" aria-label="${esc(label)}"><circle cx="${item.x.toFixed(1)}" cy="${item.y.toFixed(1)}" r="${item.radius.toFixed(1)}"/><text x="${textX.toFixed(1)}" y="${(item.y + item.radius + 18).toFixed(1)}" text-anchor="${anchor}">${esc(item.name)}</text></${tag}>`;
  }).join("");
  return `<svg viewBox="0 0 ${width} ${height}" role="group" aria-label="Countries whose authors co-wrote works with ${esc(region.name)} authors">${links}${nodes}</svg>`;
}

function render(el, region, partners, registry) {
  const root = siteRoot();
  const ranked = partners.slice().sort((a, b) => count(b.works) - count(a.works) || a.name.localeCompare(b.name));
  const networkPartners = ranked.map((partner) => {
    const target = registry.get(partner.iso);
    return {...partner, href: target ? new URL(`${target.slug}/network#graph=countries`, root).href : ""};
  });
  const max = Math.max(1, ...networkPartners.map((partner) => count(partner.works)));
  el.innerHTML = `<p class="net-countries__lede">Countries whose authors co-wrote works with ${esc(region.name)} authors. Lines are shared works.</p>
    <div class="net-countries__layout"><div class="net-countries__svg">${makeSvg(region, networkPartners)}</div>
    <section class="net-countries__ranked" aria-labelledby="net-country-rank-heading"><h2 id="net-country-rank-heading">Top co-author pairs</h2>
    <ol>${networkPartners.map((partner) => `<li data-iso="${esc(partner.iso)}"><span class="net-countries__pair">${partner.href ? `<a href="${esc(partner.href)}">${esc(region.name)} · ${esc(partner.name)}</a>` : `${esc(region.name)} · ${esc(partner.name)}`}</span><span class="net-countries__bar" aria-hidden="true"><span style="--net-country-bar:${(count(partner.works) / max * 100).toFixed(1)}%"></span></span><span class="net-countries__count">${formatCount(count(partner.works))} shared works</span></li>`).join("")}</ol></section></div>`;
  const rootEl = el.querySelector(".net-countries__svg");
  const highlight = (iso) => {
    rootEl.classList.toggle("has-focus", Boolean(iso));
    rootEl.querySelectorAll(".net-country-link").forEach((link) => link.classList.toggle("is-active", Boolean(iso) && link.dataset.iso === iso));
    rootEl.querySelectorAll(".net-country-node:not(.is-centre)").forEach((node) => node.classList.toggle("is-active", Boolean(iso) && node.dataset.iso === iso));
    el.querySelectorAll(".net-countries__ranked li").forEach((row) => row.classList.toggle("is-active", Boolean(iso) && row.dataset.iso === iso));
  };
  rootEl.querySelectorAll(".net-country-node:not(.is-centre)").forEach((node) => {
    node.addEventListener("pointerenter", () => highlight(node.dataset.iso));
    node.addEventListener("focus", () => highlight(node.dataset.iso));
    if (node.getAttribute("role") === "button") {
      node.addEventListener("click", () => highlight(node.dataset.iso));
      node.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          highlight(node.dataset.iso);
        }
      });
    }
  });
  rootEl.addEventListener("pointerleave", () => highlight(null));
  rootEl.addEventListener("focusout", (event) => { if (!rootEl.contains(event.relatedTarget)) highlight(null); });
}

export async function mountCountryNetwork(el, {slug} = {}) {
  if (!el) return;
  el.innerHTML = '<p class="net-countries__status" role="status"><span class="expert-spinner" aria-hidden="true"></span>Loading country network…</p>';
  try {
    const regionUrl = slug && slug !== regionSlug() ? regionFileUrl(slug, "region.json") : regionDataUrl("region.json");
    const [region, registryPayload] = await Promise.all([json(regionUrl), json(globalDataUrl("regions.json"))]);
    const registry = regionMap(registryPayload);
    const partners = (Array.isArray(region.partner_countries) ? region.partner_countries : [])
      .filter((partner) => partner?.iso && partner.iso !== "US-CA" && count(partner.works) > 0)
      .map((partner) => ({iso: String(partner.iso), name: String(partner.name || partner.iso), works: count(partner.works)}));
    if (!partners.length) {
      el.innerHTML = `<p class="net-countries__status" role="status">No partner countries are listed for ${esc(region.name || "this region")} yet.</p>`;
      return;
    }
    if (!region.name || !region.iso || !Number.isFinite(Number(region.stats?.works_total))) throw new Error("Invalid region payload");
    render(el, region, partners, registry);
  } catch {
    el.innerHTML = '<p class="net-countries__status" role="alert">Country network could not load. Reload the page to try again.</p>';
  }
}
