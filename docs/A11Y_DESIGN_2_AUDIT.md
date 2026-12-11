# A11Y-DESIGN-2 Slice 3 Audit

Reviewed the site against DESIGN.md and the harmonized Plane Poster plan. The browser pass covered 39 routes at 1440, 1024, and 390 px. It included the landing, Explore, Groups, Funding, Updates, Author, Methods, About, Quality, all 17 California pages, Norway's seven scope pages, four sparse Rwanda views, World, and Asia. The captures are in `scratch/a3_shots`.

The H/M audit found three Medium failures. All three are fixed. No High failures were found. One Low item remains open because World and Asia data are served remotely and cannot load in the offline preview. Their retry state was visible at all three widths. Sparse Rwanda pages used the local `regiondata` override to review their small-scope states. No data or California GP-1 contract changed.

`scripts/design_snapshots.py` wrote its 1440/390 captures, then stopped while measuring the retired `framework/src/design/shell.css`. A scratch Playwright runner captured the full route set at all three requested widths. A second run captured changed pages after the fixes and the header at 833 and 900 px. Chromium was available.

| Route | Viewport | Element / selector | Rule broken (DESIGN.md line) | Severity | Fix | Status |
|---|---:|---|---|:---:|---|---|
| California Topics and Evidence; country Topics and Evidence | 1440, 1024, 390 | `.topic-chip`, `.topic-dot` | The shape system uses square corners and reserves curves for data marks (407–409). Categorical topic markers and chips were round. | M | Use square topic chips and markers in the shared renderer and Evidence filter. | Fixed |
| California Authors and Institutions; country Authors and Institutions; Institution detail | 1440, 1024, 390 | `header.atlas-page-head > .motif` | The page-head form should follow the flat, square system (407–409). Retired motif spans remained in public page-head markup. | M | Remove the empty motif spans from the page templates and Institution component. | Fixed |
| California and country pages | 833, 900 | `.pv-region-search` | The app layout calls for a usable search control as the header compresses (391, 422). The search field was capped at 250 px across this range. | M | Raise the search basis to 320 px and cap it at 350 px from 833 to 912 px. Menu stays visible; no page overflow at either check width. | Fixed |
| World and Asia overview | 1440, 1024, 390 | `.rg-state-error`, `[data-region-retry]` | Preview states use a ruled paper notice (477–478). The preview could not render these scopes' remote data, so only the unpopulated retry state was available to review. | L | Re-run the populated-state visual check when scope data can be served locally. | Open |

## Proposed DESIGN.md updates

- Clarify that topic/category markers and their chips are square; round marks are for plotted data and network nodes.
- Add the 833–912 px shared-header search width rule: 320 px basis, up to 350 px, with navigation retained.
- State that World and continent populated states require an online or locally served data source for visual review.
