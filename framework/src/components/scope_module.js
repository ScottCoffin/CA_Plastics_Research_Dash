import {regionFileUrl, regionName, regionSlug} from "./atlas.js";

export const MODULE_LABELS = Object.freeze({
  monitoring: "Monitoring",
  funding: "Funding",
  policy: "Policy",
  resources: "Related resources",
});

export const MODULE_CAVEAT = "Listed sources were confirmed by local ambassadors. A listing is not an endorsement, and a missing source does not mean there is no activity.";

export function validateScopeModule(payload, slug, module) {
  return Boolean(payload && typeof payload === "object" &&
    payload.schema_version === "scope-module-v1" &&
    payload.scope?.slug === slug && payload.module === module &&
    Array.isArray(payload.items) && payload.items.length > 0 &&
    payload.items.every((item) => item && typeof item === "object") &&
    Array.isArray(payload.provenance) && payload.provenance.length > 0 &&
    payload.provenance.every((source) => source && typeof source === "object"));
}

function element(documentImpl, tag, className, text) {
  const node = documentImpl.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

function httpsHref(value) {
  if (typeof value !== "string") return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.hostname ? url.href : null;
  } catch {
    return null;
  }
}

export function renderScopeModule(container, payload, slug, module, documentImpl = globalThis.document) {
  container.replaceChildren();
  if (!validateScopeModule(payload, slug, module)) {
    container.append(element(documentImpl, "p", "atlas-callout atlas-callout--info", "This section could not be loaded."));
    return false;
  }

  const provenance = new Map(payload.provenance.map((source) => [source.source_id, source.name]));
  const list = element(documentImpl, "ul", "scope-module-list");
  for (const item of payload.items) {
    const row = element(documentImpl, "li", "scope-module-item atlas-card");
    const heading = element(documentImpl, "h2", "scope-module-item__title");
    const href = httpsHref(item?.url);
    if (href) {
      const link = element(documentImpl, "a", "", item?.title ?? "");
      link.href = href;
      link.rel = "noopener noreferrer";
      link.target = "_blank";
      heading.append(link);
    } else {
      heading.textContent = String(item?.title ?? "");
    }
    row.append(heading);

    if (item?.kind) row.append(element(documentImpl, "span", "scope-module-item__kind", item.kind));
    if (item?.note) row.append(element(documentImpl, "p", "scope-module-item__note", item.note));
    const names = Array.isArray(item?.source_ids)
      ? item.source_ids.map((id) => provenance.get(id)).filter((name) => typeof name === "string" && name.trim())
      : [];
    if (names.length) row.append(element(documentImpl, "p", "scope-module-item__provenance", `Source: ${names.join("; ")}`));
    list.append(row);
  }
  container.append(list);
  container.append(element(documentImpl, "p", "atlas-callout atlas-callout--info scope-module-caveat", MODULE_CAVEAT));
  return true;
}

export async function mountScopeModule(container, module, slug = regionSlug(), fetchImpl = globalThis.fetch) {
  try {
    if (!Object.hasOwn(MODULE_LABELS, module)) throw new RangeError("Unknown scope module");
    const url = regionFileUrl(slug, `modules/${module}.json`);
    const response = await fetchImpl(url, {cache: "no-cache"});
    if (!response.ok) throw new Error(`module returned HTTP ${response.status}`);
    const payload = await response.json();
    return renderScopeModule(container, payload, slug, module);
  } catch {
    container.replaceChildren();
    container.append(element(globalThis.document, "p", "atlas-callout atlas-callout--info", "This section could not be loaded."));
    return false;
  }
}

export function scopeModuleHeading(module, slug = regionSlug()) {
  const label = MODULE_LABELS[module];
  if (!label) throw new RangeError("Unknown scope module");
  return `${label} in ${regionName(slug)}`;
}
