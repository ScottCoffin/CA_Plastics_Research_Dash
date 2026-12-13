(function (root, factory) {
  "use strict";
  const helpers = factory();
  if (typeof module === "object" && module.exports) module.exports = helpers;
  if (root) root.notFoundHelpers = helpers;
})(typeof globalThis === "undefined" ? this : globalThis, function () {
  "use strict";

  const fixedRoutes = {
    authors: ["/world/authors", "Explore authors worldwide"],
    network: ["/world/network", "Explore the worldwide network"],
    institutions: ["/world/institutions", "Explore institutions worldwide"],
    evidence: ["/world/evidence", "Explore evidence worldwide"],
    topics: ["/world/topics", "Explore topics worldwide"],
    policy: ["/california/policy", "Explore policy in California"],
    monitoring: ["/california/monitoring", "Explore monitoring in California"]
  };

  function suggestion(pathname, regions) {
    const path = typeof pathname === "string" ? pathname : "";
    const author = path.match(/^\/(?:authors|experts)\/(A\d+)\/?$/);
    if (author) return { href: "/author#author=" + author[1], label: "Open author " + author[1] };

    const parts = path.split("/").filter(Boolean);
    if (parts.length === 1 && Object.hasOwn(fixedRoutes, parts[0])) {
      return { href: fixedRoutes[parts[0]][0], label: fixedRoutes[parts[0]][1] };
    }
    if (parts.length === 1 && parts[0] === "experts") {
      return { href: "/world/authors", label: "Explore authors worldwide" };
    }

    if (parts.length === 2 && Array.isArray(regions)) {
      const region = regions.find((item) => item && item.slug === parts[0]);
      if (region && typeof region.name === "string") {
        const validViews = new Set(["index", ...(region.views || []), ...(region.modules || [])]);
        if (!validViews.has(parts[1])) {
          return { href: "/" + region.slug + "/", label: "Visit the " + region.name + " region page" };
        }
      }
    }
    return null;
  }

  return { suggestion };
});

(function () {
  "use strict";
  if (typeof document === "undefined") return;
  const target = document.getElementById("not-found-suggestion");
  if (!target) return;
  import("/assets/region-data/region_registry.js")
    .then(({ ATLAS_REGIONS }) => {
      const result = window.notFoundHelpers.suggestion(window.location.pathname, ATLAS_REGIONS);
      if (!result) return;
      const link = document.createElement("a");
      link.href = result.href;
      link.textContent = result.label;
      target.replaceChildren("You may be looking for: ", link);
      target.hidden = false;
    })
    .catch(() => {});
})();
