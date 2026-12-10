import {globalDataUrl} from "./atlas.js";

const PAGE_SIZE = 25;

function httpsHref(value) {
  try {
    const url = new URL(String(value));
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

function validDate(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(String(value ?? "")) ? String(value) : "";
}

function startDate(row) {
  return validDate(row?.start);
}

export function amountValue(row) {
  return typeof row?.amount === "number" && Number.isFinite(row.amount) ? row.amount : null;
}

export function formatAmount(amount, currency) {
  const code = /^[A-Z]{3}$/.test(String(currency || "")) ? currency : "USD";
  const number = new Intl.NumberFormat("en-US", {maximumFractionDigits: 0}).format(amount);
  return code === "USD" ? `$${number} USD` : `${number} ${code}`;
}

function orderedRows(rows, sortBy) {
  return [...rows].sort((a, b) => {
    if (sortBy === "amount") {
      const aAmount = amountValue(a);
      const bAmount = amountValue(b);
      if (aAmount == null || bAmount == null) {
        if (aAmount == null && bAmount != null) return 1;
        if (bAmount == null && aAmount != null) return -1;
      } else if (aAmount !== bAmount) {
        return bAmount - aAmount;
      }
    }
    const aStart = startDate(a);
    const bStart = startDate(b);
    if (!aStart && bStart) return 1;
    if (aStart && !bStart) return -1;
    return bStart.localeCompare(aStart)
      || String(a?.title ?? "").localeCompare(String(b?.title ?? ""));
  });
}

function element(document, tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = String(text);
  return node;
}

function addField(document, list, label, value, className = "") {
  const term = element(document, "dt", "", label);
  const detail = element(document, "dd", className, value);
  list.append(term, detail);
  return detail;
}

function makeCard(document, row) {
  const card = element(document, "article", "upd-work");
  card.setAttribute("tabindex", "-1");
  if (row?.record_type === "contract") {
    card.append(element(document, "span", "federal-awards-tag", "Contract"));
  }
  const heading = element(document, "h3", "");
  const title = String(row?.title || "Untitled federal award");
  const href = httpsHref(row?.url);
  if (href) {
    const link = element(document, "a", "", title);
    link.href = href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    heading.append(link);
  } else {
    heading.textContent = title;
  }
  card.append(heading);

  const details = element(document, "dl", "");
  const recipient = [row?.recipient, row?.recipient_state].filter(Boolean).join(", ") || "Recipient not listed";
  addField(document, details, "Recipient", recipient);
  const program = [row?.funder, row?.program].filter(Boolean).join(" · ") || "Funder or program not listed";
  addField(document, details, "Funder · program", program);
  const start = validDate(row?.start) || "Date not listed";
  const end = validDate(row?.end) || "Ongoing or end date not listed";
  addField(document, details, "Start–end", `${start} – ${end}`);
  addField(document, details, "Fiscal year", row?.fiscal_year ?? "Not listed");

  const amount = amountValue(row);
  const amountDetail = element(document, "dd", "federal-awards-amount");
  amountDetail.append(element(document, "span", "", amount == null
    ? "Amount not listed"
    : formatAmount(amount, row?.currency)));
  if (row?.amount_basis) {
    amountDetail.append(element(document, "small", "federal-awards-basis", row.amount_basis));
  }
  details.append(element(document, "dt", "", "Amount"), amountDetail);
  card.append(details);
  return card;
}

function sourceSummary(payload) {
  const sources = Object.values(payload.sources || {});
  const names = sources.map((source) => String(source?.name || "Federal source"));
  const dates = [...new Set(sources.map((source) => validDate(source?.checked_date)).filter(Boolean))].sort();
  const count = Number(payload.counts?.exported_rows);
  const formattedCount = Number.isFinite(count) ? new Intl.NumberFormat("en-US").format(count) : "0";
  return `${formattedCount} awards from ${names.join(", ") || "federal sources"}, checked ${dates.join(", ") || "date not available"}`;
}

function renderAwards(container, payload) {
  const document = container.ownerDocument || globalThis.document;
  let selectedFunder = "";
  let sortBy = "start";
  let showAll = false;

  const caveat = element(document, "p", "data-note", payload.caveat ?? "");
  const provenance = element(document, "p", "upd-status", sourceSummary(payload));
  const controls = element(document, "div", "federal-awards-controls");
  const funderLabel = element(document, "label", "", "Funder");
  const funderSelect = element(document, "select", "");
  funderSelect.setAttribute("aria-label", "Filter awards by funder");
  const funderValues = [...new Set(payload.rows.map((row) => String(row?.funder || "")).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b));
  const allOption = element(document, "option", "", "All funders");
  allOption.value = "";
  funderSelect.append(allOption);
  for (const funder of funderValues) {
    const option = element(document, "option", "", funder);
    option.value = funder;
    funderSelect.append(option);
  }
  funderSelect.value = selectedFunder;
  funderLabel.append(funderSelect);

  const sortLabel = element(document, "label", "", "Sort");
  const sortSelect = element(document, "select", "");
  sortSelect.setAttribute("aria-label", "Sort awards");
  for (const [value, label] of [["start", "Newest start first"], ["amount", "Largest amount"]]) {
    const option = element(document, "option", "", label);
    option.value = value;
    sortSelect.append(option);
  }
  sortSelect.value = sortBy;
  sortLabel.append(sortSelect);
  controls.append(funderLabel, sortLabel);

  const list = element(document, "div", "federal-awards-list");
  const shown = element(document, "p", "upd-status federal-awards-shown");
  shown.setAttribute("role", "status");
  shown.setAttribute("aria-live", "polite");
  const showAllButton = element(document, "button", "btn", "");
  showAllButton.type = "button";

  function updateList() {
    const filtered = payload.rows.filter((row) => !selectedFunder || row?.funder === selectedFunder);
    const ordered = orderedRows(filtered, sortBy);
    const visible = showAll ? ordered : ordered.slice(0, PAGE_SIZE);
    const cards = visible.map((row) => makeCard(document, row));
    list.replaceChildren(...cards);
    const number = new Intl.NumberFormat("en-US");
    shown.textContent = `Showing ${number.format(visible.length)} of ${number.format(ordered.length)} awards.`;
    const remaining = Math.max(0, ordered.length - PAGE_SIZE);
    showAllButton.textContent = !showAll && remaining > 0 ? `Show all ${new Intl.NumberFormat("en-US").format(ordered.length)}` : "";
    showAllButton.hidden = showAll || remaining === 0;
    return cards;
  }

  funderSelect.addEventListener("change", () => {
    selectedFunder = funderSelect.value;
    showAll = false;
    updateList();
  });
  sortSelect.addEventListener("change", () => {
    sortBy = sortSelect.value;
    updateList();
  });
  showAllButton.addEventListener("click", () => {
    showAll = true;
    const cards = updateList();
    // The button hides itself, so move focus to the first newly revealed card.
    cards[PAGE_SIZE]?.focus?.();
  });
  updateList();
  showAllButton.hidden = showAllButton.hidden || payload.rows.length <= PAGE_SIZE;
  container.replaceChildren(caveat, provenance, controls, shown, list, showAllButton);
}

export async function mountFederalAwards(container, fetchImpl = fetch) {
  try {
    const response = await fetchImpl(globalDataUrl("funding_awards.json"), {cache: "no-cache"});
    if (!response.ok) throw new Error("Federal awards request failed.");
    const payload = await response.json();
    if (payload?.schema_version !== "funding-awards-v1" || !Array.isArray(payload.rows)) {
      throw new TypeError("The federal awards feed has an unexpected format.");
    }
    renderAwards(container, payload);
    return payload;
  } catch {
    const document = container.ownerDocument || globalThis.document;
    const status = element(document, "p", "upd-status", "Federal awards are not available right now.");
    status.setAttribute("role", "status");
    container.replaceChildren(status);
    return null;
  }
}
