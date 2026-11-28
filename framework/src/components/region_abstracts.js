// Lazy loader for the compact per-region work abstract index used by researcher drawers.

const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;"
})[character]);

export function abstractHtml(text) {
  return `<p>${escapeHtml(text)}</p>`;
}

// fetchFn is injected for tests; url resolves a path through atlas.js's region-aware helper.
// The request starts on first use and a rejected request can be retried on a later open.
export function createRegionAbstractLoader(fetchFn, {regionSlug, url}) {
  let abstractsPromise;

  return async function loadRegionAbstract(workId) {
    if (regionSlug === "california") return null;
    if (!abstractsPromise) {
      abstractsPromise = (async () => {
        const response = await fetchFn(url("work_text/abstracts.json"), {cache: "no-cache"});
        if (!response.ok) throw new Error(`abstracts returned HTTP ${response.status}`);
        const payload = await response.json();
        return payload?.abstracts && typeof payload.abstracts === "object" ? payload.abstracts : {};
      })().catch((error) => {
        abstractsPromise = undefined;
        throw error;
      });
    }

    const abstracts = await abstractsPromise;
    return typeof abstracts[workId] === "string" ? abstracts[workId] : null;
  };
}
