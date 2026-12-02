---
name: evidence-map-framing
description: "Owner 2026-11-29/12-02 - the site is GLOBAL: a living evidence map with scopes, not a California/per-region atlas; no region status wording; keep the live region design; never remove the landing story map"
metadata:
  node_type: memory
  type: project
  originSessionId: 408f87cd-94ef-4243-a3e8-5132bd670a83
  modified: 2026-11-29T15:35:09.768Z
---

Plastiverse Live is a **living systematic evidence map and bibliometrics dashboard** (owner, 2026-11-29), not an "atlas". Regions are scopes (world, continent, country, region) on one template; Methods/About/Glossary/Search are global. Plan and accepted defaults D1-D7: `docs/EVIDENCE_MAP_IA.md`, ADR-EVIDENCE-MAP-SCOPES-2026-11-29.

**Why:** the per-region mini-atlas does not scale (China Authors page 31 MB, Institutions 136k DOM nodes; median region 30 works) and the owner wants every California feature at every scope.

**How to apply:**
- Never delete or replace the landing page story map component (`framework/src/components/landing_story.js`); owner said "definitely DO NOT delete" it.
- New UI work follows the scope model and per-view payload budgets; avoid per-region duplicated text.
- Large graphs need focus/ego views and fading of non-neighbours (owner found the global author graph unusable), but network views must always show SILOS vs BRIDGES (who collaborates only within a group, who crosses institutions/topics/regions); the world graph opens on a silo overview (community map), not an ego view.
- Owner 2026-12-02: "This site has MOVED OUT of just California! We are global now." Never write region-by-region status text ("California is live", "Norway is in preparation", "in preparation with local collaborators", "California first"); every country has a region page. Plans and data sources (e.g. funding) must be national/global, not CA-only.
- Owner 2026-12-02 (H80): the live country region design (e.g. /brazil/) "works great": new scopes and route refactors reuse it as is; do not ship stripped-down previews for design review.
- Hold the five largest remaining countries in the rollout until the data-diet slice lands.

Related: [[owner-priorities-2026-11-25]], [[every-country-at-zero-cost]].
