// Search and keyboard navigation for the expanded region index menu.
export function normalizeName(text) {
  return String(text ?? "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .trim()
    .replace(/\s+/g, " ");
}

export function matchRegions(names, query) {
  const needle = normalizeName(query);
  return names.map((name) => needle === "" || normalizeName(name).includes(needle));
}

export function mountRegionMenu(details) {
  if (!details) return;
  const input = details.querySelector("[data-region-filter]");
  if (!input) return;

  const list = input.closest("ul");
  if (!list) return;
  const rows = Array.from(list.children).filter((row) =>
    row.tagName?.toLowerCase() === "li" &&
    !row.classList.contains("rg-regions-find") &&
    !row.classList.contains("rg-regions-none") &&
    !row.classList.contains("rg-regions-all") &&
    row.querySelector("a"),
  );
  const none = list.querySelector(".rg-regions-none");
  const links = rows.map((row) => row.querySelector("a"));

  const update = () => {
    const query = input.value;
    const matches = matchRegions(links.map((link) => link.textContent), query);
    rows.forEach((row, index) => { row.hidden = !matches[index]; });
    if (none) none.hidden = normalizeName(query) === "" || matches.some(Boolean);
  };

  input.addEventListener("input", update);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      input.value = "";
      update();
      return;
    }
    if (event.key !== "Enter") return;
    const firstVisible = rows.find((row) => !row.hidden);
    const link = firstVisible?.querySelector("a");
    if (!link) return;
    event.preventDefault();
    const location = details.ownerDocument?.defaultView?.location ?? globalThis.location;
    location?.assign(link.href);
  });
}
