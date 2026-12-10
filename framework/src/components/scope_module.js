import {REGION_SLUGS, regionName, regionSlug, rootDataUrl} from "./atlas.js";
import {amountValue, formatAmount} from "./federal_awards.js";

const FUNDING_PAGE_SIZE = 25;
const FUNDING_CAVEAT = "Amounts are reported by each source on its own basis (shown with each award). They are not converted, and totals across sources or years are not comparable.";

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

  if (module === "funding") {
    renderFundingModule(container, payload, documentImpl);
    return true;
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

function fundingAmount(item) {
  const amount = amountValue(item);
  if (amount == null) return "";
  const currency = typeof item?.currency === "string" ? item.currency : "";
  const formatted = currency === "USD"
    ? formatAmount(amount, currency)
    : new Intl.NumberFormat("en-US", {maximumFractionDigits: 0}).format(amount);
  const currencySuffix = currency && currency !== "USD" ? ` ${currency}` : "";
  const basis = typeof item?.amount_basis === "string" && item.amount_basis.trim()
    ? item.amount_basis
    : "basis not reported";
  return `${formatted}${currencySuffix} (${basis})`;
}

function fundingMeta(item) {
  const parts = [item?.funder, item?.program]
    .filter((value) => typeof value === "string" && value.trim());
  if (item?.fiscal_year != null && String(item.fiscal_year).trim()) parts.push(`FY ${item.fiscal_year}`);
  return parts;
}

function fundingCard(documentImpl, item, provenance) {
  const card = element(documentImpl, "li", "scope-module-item scope-module-item--funding atlas-card");
  const heading = element(documentImpl, "h2", "scope-module-item__title");
  const title = String(item?.title ?? "");
  const href = httpsHref(item?.url);
  if (href) {
    const link = element(documentImpl, "a", "", title);
    link.href = href;
    link.rel = "noopener noreferrer";
    link.target = "_blank";
    heading.append(link);
  } else {
    heading.textContent = title;
  }
  card.append(heading);

  const meta = fundingMeta(item);
  if (meta.length) card.append(element(documentImpl, "p", "scope-module-item__meta", meta.join(" · ")));
  const recipient = [item?.recipient, item?.recipient_state]
    .filter((value) => typeof value === "string" && value.trim());
  if (recipient.length) card.append(element(documentImpl, "p", "scope-module-item__recipient", recipient.join(", ")));
  const amount = fundingAmount(item);
  if (amount) card.append(element(documentImpl, "p", "scope-module-item__amount", amount));
  const names = Array.isArray(item?.source_ids)
    ? item.source_ids.map((id) => provenance.get(id)).filter((name) => typeof name === "string" && name.trim())
    : [];
  if (names.length) card.append(element(documentImpl, "p", "scope-module-item__provenance", `Source: ${names.join("; ")}`));
  return card;
}

function renderFundingModule(container, payload, documentImpl) {
  const provenance = new Map(payload.provenance.map((source) => [source.source_id, source.name]));
  let selectedFunder = "";
  let showAll = false;
  const caveat = element(documentImpl, "p", "atlas-callout atlas-callout--info scope-module-caveat", FUNDING_CAVEAT);
  const controls = element(documentImpl, "div", "scope-module-controls");
  const label = element(documentImpl, "label", "", "Funder");
  const select = element(documentImpl, "select", "");
  select.setAttribute("aria-label", "Filter awards by funder");
  const funders = [...new Set(payload.items
    .map((item) => typeof item?.funder === "string" ? item.funder.trim() : "")
    .filter(Boolean))].sort((a, b) => a.localeCompare(b));
  const allOption = element(documentImpl, "option", "", "All funders");
  allOption.value = "";
  select.append(allOption);
  for (const funder of funders) {
    const option = element(documentImpl, "option", "", funder);
    option.value = funder;
    select.append(option);
  }
  select.value = selectedFunder;
  label.append(select);
  controls.append(label);

  const status = element(documentImpl, "p", "scope-module-status", "");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  const list = element(documentImpl, "ul", "scope-module-list scope-module-list--funding");
  const showAllButton = element(documentImpl, "button", "btn", "");
  showAllButton.type = "button";

  function updateList() {
    const filtered = payload.items.filter((item) => !selectedFunder || item?.funder === selectedFunder);
    const visible = showAll ? filtered : filtered.slice(0, FUNDING_PAGE_SIZE);
    const cards = visible.map((item) => fundingCard(documentImpl, item, provenance));
    list.replaceChildren(...cards);
    status.textContent = `Showing ${visible.length} of ${filtered.length} awards.`;
    showAllButton.textContent = `Show all ${filtered.length}`;
    showAllButton.hidden = showAll || filtered.length <= FUNDING_PAGE_SIZE;
    return cards;
  }

  select.addEventListener("change", () => {
    selectedFunder = select.value;
    showAll = false;
    updateList();
  });
  showAllButton.addEventListener("click", () => {
    showAll = true;
    const cards = updateList();
    const first = cards[FUNDING_PAGE_SIZE];
    if (first) {
      first.tabIndex = -1; // a list item takes focus only with a tabindex
      first.focus?.();
    }
  });
  updateList();
  container.replaceChildren(caveat, controls, status, list, showAllButton);
}

export async function mountScopeModule(container, module, slug = regionSlug(), fetchImpl = globalThis.fetch) {
  try {
    if (!Object.hasOwn(MODULE_LABELS, module)) throw new RangeError("Unknown scope module");
    const scope = String(slug);
    if (!REGION_SLUGS.includes(scope)) throw new RangeError(`Unknown region scope: ${scope}`);
    const url = rootDataUrl(`${scope}/modules/${module}.json`);
    const response = await fetchImpl(url, {cache: "no-cache"});
    if (!response.ok) throw new Error(`module returned HTTP ${response.status}`);
    const payload = await response.json();
    return renderScopeModule(container, payload, scope, module);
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
