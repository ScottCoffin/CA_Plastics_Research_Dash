// Scope panels mount on approach, keeping chart and graph code off the initial path.
const list = (value) => (Array.isArray(value) ? value : []);
const scopeKey = (scope) => String(scope?.key || "world");

export function mountGroupsScopePanels(root, {scopeDetail, scopeRoster, scopePrecision, mountRoster = async (host, data) => {
  const {mountGroups} = await import("./groups.js");
  return mountGroups(host, data, {showCoverage: false});
}} = {}) {
  if (!root) throw new Error("mountGroupsScopePanels needs a root element");
  let activeScope = {key: "world", kind: "world", label: "World"};
  let generation = 0;
  let disposed = false;
  const sections = [
    ["coverage", "Coverage"], ["roster", ""],
    ["composition", "Group composition"], ["flows", "Group flows"], ["network", "Network"],
  ];
  root.classList.add("gv");
  root.innerHTML = sections.map(([key, title]) => {
    const headingId = key === "network" ? "gv-scope-network-title" : `groups-title-${key}`;
    const heading = title ? `<h2 id="${headingId}">${title}</h2>` : "";
    const label = title ? ` aria-labelledby="${headingId}"` : "";
    return `<section class="gv-panel gv-lazy-section" id="groups-section-${key}" data-groups-section="${key}" tabindex="0"${label}>${heading}${key === "network" ? '<p class="gv-caption">This view shows tagged groups only. Assignments connect each group to its tags; co-occurrence links show tags used together.</p>' : ""}<div class="gv-lazy-content" aria-live="polite">Loading when this section is near…</div></section>`;
  }).join("");
  const hosts = new Map(sections.map(([key]) => [key, root.querySelector(`[data-groups-section="${key}"] .gv-lazy-content`)]));
  const mounted = new Set();
  const detailPromises = new Map();
  const rosterPromises = new Map();
  const precisionPromises = new Map();
  const acquire = (cache, key, loader) => {
    if (!cache.has(key)) {
      const promise = Promise.resolve().then(loader).catch((error) => { cache.delete(key); throw error; });
      cache.set(key, promise);
    }
    return cache.get(key);
  };
  const loadDetail = (scope) => acquire(detailPromises, scopeKey(scope), () => scopeDetail(scope));
  const loadRoster = () => acquire(rosterPromises, "global", () => scopeRoster());
  const loadPrecision = () => acquire(precisionPromises, "global", scopePrecision);
  const mountSection = async (key) => {
    if (disposed || mounted.has(key)) return;
    mounted.add(key);
    const current = generation;
    const host = hosts.get(key);
    host.textContent = "Loading this view…";
    try {
      const detail = await loadDetail(activeScope);
      const roster = key === "roster" || key === "composition" || key === "flows" ? await loadRoster() : null;
      if (disposed || current !== generation) { mounted.delete(key); return; }
      const allGroups = list(roster);
      const groupIds = Array.isArray(detail.group_ids) ? new Set(detail.group_ids) : null;
      const groups = groupIds ? allGroups.filter((group) => groupIds.has(group.group_id)) : allGroups;
      if (key === "coverage") {
        const [{mountGroupsCoverage}, {default: Plot}] = await Promise.all([import("./groups_coverage.js"), import("npm:@observablehq/plot")]);
        if (disposed || current !== generation) { mounted.delete(key); return; }
        mountGroupsCoverage(host, {coverage: detail.coverage, californiaSummary: detail.california_summary, groups, Plot, showMap: false});
      } else if (key === "roster") {
        if (disposed || current !== generation) { mounted.delete(key); return; }
        const dispose = await mountRoster(host, {groups, coverage: detail.coverage, tree: detail.tree});
        host._groupsDispose = dispose;
      } else if (key === "composition") {
        const [{mountGroupsComposition}, {default: Plot}, d3, precision] = await Promise.all([import("./groups_composition.js"), import("npm:@observablehq/plot"), import("npm:d3@7"), loadPrecision()]);
        if (disposed || current !== generation) { mounted.delete(key); return; }
        mountGroupsComposition(host, {groups, precision, Plot, d3, precisionGlobalOnly: activeScope.kind !== "world"});
      } else if (key === "flows") {
        const [{mountGroupsFlows}, {default: Plot}] = await Promise.all([import("./groups_flows.js"), import("npm:@observablehq/plot")]);
        if (disposed || current !== generation) { mounted.delete(key); return; }
        mountGroupsFlows(host, {flows: detail.flows, groups, Plot});
      } else {
        const {mountGroupsNetwork} = await import("./groups_network.js");
        if (disposed || current !== generation) { mounted.delete(key); return; }
        host._groupsDispose = mountGroupsNetwork(host, detail.graph, {onOpenGroup: (id) => {
          const params = new URLSearchParams(location.hash.replace(/^#/, "")); params.set("group", id); location.hash = params.toString();
        }});
      }
    } catch (error) {
      mounted.delete(key);
      host.innerHTML = 'This section could not be loaded. <button type="button" class="gv-btn" data-groups-retry>Retry</button>';
      host.dataset.error = String(error?.message || error);
    }
  };
  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) if (entry.isIntersecting) mountSection(entry.target.dataset.groupsSection);
  }, {rootMargin: "600px 0px"});
  root.querySelectorAll("[data-groups-section]").forEach((section) => observer.observe(section));
  root.addEventListener("focusin", (event) => {
    const section = event.target.closest("[data-groups-section]");
    if (section) mountSection(section.dataset.groupsSection);
  });
  root.addEventListener("click", (event) => {
    const section = event.target.closest("[data-groups-section]");
    if (section && event.target.closest("[data-groups-retry]")) mountSection(section.dataset.groupsSection);
  });
  const mountHashTarget = () => {
    const hash = location.hash.slice(1);
    const params = new URLSearchParams(hash);
    const id = decodeURIComponent(hash.startsWith("groups-section-") ? hash.split("&")[0] : params.get("section") || "");
    const target = id ? root.querySelector(`#${CSS.escape(id)}`) : null;
    const section = target?.closest("[data-groups-section]") || (params.has("group") ? root.querySelector('[data-groups-section="roster"]') : null);
    if (section) { mountSection(section.dataset.groupsSection); requestAnimationFrame(() => (target || section).scrollIntoView()); }
  };
  window.addEventListener("hashchange", mountHashTarget);
  mountHashTarget();
  const update = async (scope) => {
    if (!scope || scopeKey(scope) === scopeKey(activeScope)) return;
    activeScope = scope;
    generation += 1;
    for (const [key] of sections) {
      const section = root.querySelector(`[data-groups-section="${key}"]`);
      if (section && (section.getBoundingClientRect().top < innerHeight + 600)) {
        mounted.delete(key); hosts.get(key).replaceChildren(); mountSection(key);
      } else mounted.delete(key);
    }
  };
  update.dispose = () => { disposed = true; generation += 1; observer.disconnect(); window.removeEventListener("hashchange", mountHashTarget); for (const host of hosts.values()) host._groupsDispose?.(); };
  return update;
}
