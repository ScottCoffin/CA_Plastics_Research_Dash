# A11Y-DESIGN-2 slice 4: performance note

## Method

Built Framework to `framework/dist-fe`, assembled `scratch/perf_site`, and served it at `127.0.0.1:8831`. Playwright Chromium ran each route in a fresh context at 1440×900 and 390×844. CDP CPU throttling was 4×; browser cache was disabled. Requests stayed on localhost. Transfer bytes are encoded response bytes from the local server, which sends no gzip or Brotli. CI Lighthouse uses different network, cache, and compression conditions, so these values are not CI scores. TBT is the sum of observed long tasks over 50 ms. “Ready” is the first `.gm-map` or `#map` element. CLS is cumulative layout shift through 3 s after the map element appears.

The full URL, type, byte count, start and end time relative to the first request, and duration for each request are in ignored `scratch/perf_measurements.json`.

## Measurements

| Page | Viewport | Requests; bytes (JS / CSS / JSON / image / other) | LCP element; time | TBT; long tasks | CLS | Map ready; DOM nodes |
|---|---:|---|---|---:|---:|---:|
| /groups | 1440×900 | 81; 8.76 MB (1.17 / 0.13 / 7.39 / 0.05 / 0.02 MB) | paragraph; 752 ms | 1,744 ms; 7 | 0.482 | 1,602 ms; 2,772 |
| /groups | 390×844 | 81; 8.76 MB (1.17 / 0.13 / 7.39 / 0.05 / 0.02 MB) | paragraph; 788 ms | 1,740 ms; 7 | 0.606 | 1,642 ms; 2,772 |
| /explore | 1440×900 | 25; 3.83 MB (0.30 / 0.11 / 3.35 / 0.05 / 0.01 MB) | footer logo; 688 ms | 1,045 ms; 5 | 0.397 | 1,980 ms; 2,144 |
| /explore | 390×844 | 25; 3.83 MB (0.30 / 0.11 / 3.35 / 0.05 / 0.01 MB) | footer logo; 632 ms | 881 ms; 5 | 0.652 | 1,756 ms; 2,144 |

Top 10 requests, transfer bytes per run:

- **/groups:** `groups/scopes.json` 3.44 MB; `groups/groups.json` 2.43 MB; `world.json` 1.17 MB; Plot 214 KB; `explore.json` 160 KB; Sigma 97 KB; `groups_tree.json` 81 KB; `ambassador_groups.js` 75 KB; `region_registry.js` 72 KB; Graphology 67 KB.
- **/explore:** `places.json` 1.91 MB; `world.json` 1.17 MB; `explore.json` 160 KB; `explore.js` 80 KB; `region_registry.js` 72 KB; `regions.json` twice at 56 KB each; logo 55 KB; `graph_viewer_model.js` 54 KB; base CSS 53 KB.

## /groups: ranked opportunities

1. **Fetch smaller, scoped data.** `framework/src/groups.md:113-123` waits for nine payloads; `groups/scopes.json` and `groups/groups.json` account for 5.87 MB. Keep world summaries small and fetch detailed scope or roster data when selected. **Saving:** up to 5.87 MB of initial transfer. **Risk:** scope changes need loading and error states. **Effort:** L.
2. **Defer below-fold charts and graph code.** `framework/src/groups.md:125-147` mounts the panels on initial load; `framework/src/components/groups_scope_panels.js:87-105` builds coverage, roster, composition, flows, and network together. Mount sections near the viewport and load Plot/Sigma/Graphology only when needed. **Saving:** about 0.5–1.2 s of startup work; about 380 KB of graph/chart libraries can wait. **Risk:** later sections appear on scroll. **Effort:** L.
3. **Use a smaller boundary file.** `framework/src/groups.md:122` fetches the 1.17 MB `world.json` to draw the groups map. Generate simplified boundaries for this view. **Saving:** 1.17 MB; up to about 60 ms measured transfer time. **Risk:** less boundary detail. **Effort:** M.
4. **Reserve map and panel space.** `framework/src/groups.md:64-65` replaces short loading messages with the map and charts; the measured CLS is 0.48–0.61. Set stable map and section dimensions before mounting. **Saving:** 0 bytes; target at least 0.3 CLS improvement. **Risk:** reserved blank space while a request fails. **Effort:** S.
5. **Remove the Explore stylesheet dependency.** `framework/src/groups.md:17-23` loads Explore CSS, five groups sheets, then imports the shell CSS. Split shared shell rules from Explore-only rules and avoid the CSS `@import`. **Saving:** up to 37 KB and one CSS request. **Risk:** shared styles can drift. **Effort:** M.

## /explore: ranked opportunities

1. **Load the place index on search.** `framework/src/components/explore.js:74-92` waits for `places.json` (1.91 MB) before mounting the view; `framework/src/components/world_map.js:155-170` uses its rows for place search. Fetch detailed place rows when search opens, with only the map markers needed initially. **Saving:** up to 1.91 MB initial transfer and likely 200–500 ms before map readiness. **Risk:** first search waits for data. **Effort:** M.
2. **Simplify the map boundaries.** `framework/src/components/explore.js:74-92` also waits for `world.json` (1.17 MB) to create boundary paths. Serve a reduced boundary set for this page. **Saving:** 1.17 MB and up to about 85 ms measured transfer time. **Risk:** less boundary detail. **Effort:** M.
3. **Avoid three copies of country paths.** `framework/src/components/explore.js:387-394` builds the main map and two inset SVGs from the same path string. Render the insets only when requested or visible. **Saving:** about 200–500 ms of map work; fewer path nodes in the initial DOM. **Risk:** inset comparisons are delayed. **Effort:** M.
4. **Reserve the dynamic map area.** `framework/src/explore.md:62-69` leaves the view panels to be filled after data loads; measured CLS is 0.40–0.65. Reserve map and panel dimensions before mounting. **Saving:** 0 bytes; target at least 0.3 CLS improvement. **Risk:** empty reserved area during slow loads. **Effort:** S.
5. **Load graph viewer code when its tab opens.** `framework/src/components/explore.js:8,782-801` statically imports graph helpers used by the Network tab. Move that import, and `framework/src/explore.md:19` graph CSS, behind the tab. **Saving:** about 65 KB and 200 ms of measured module time. **Risk:** first Network-tab open is slower. **Effort:** M.

## Recommended next task

1. Partition `/groups` scope and roster data so the initial view avoids the 5.87 MB payloads.
2. Defer `/groups` chart and network work until those sections are near the viewport.
3. Defer `/explore` place details and reduce the boundary payload used by the first map.

No unsized image was found. Both pages use a 55 KB footer logo with explicit width and height. The recorded LCP elements were a paragraph on `/groups` and that logo on `/explore`; the map and charts became available later. I did not measure production compression, real-device CPU, or Lighthouse scoring in this local run.
