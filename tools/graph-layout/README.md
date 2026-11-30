# graph-layout (experimental, not used by the build)

Node script `layout.mjs`: global ForceAtlas2 (graphology 0.26.0, graphology-layout-forceatlas2
0.10.1, graphology-layout-noverlap 0.4.2; Barnes-Hut, log-linear, outbound attraction
distribution) from given start positions, optionally followed by noverlap.

Setup: `cd tools/graph-layout && npm install` (exact versions are pinned in `package.json`).
Run: `node layout.mjs input.json output.json`, input `{"pos": [[x, y], ...], "edges": [[a, b, w], ...],
"options": {"iterations": 400, "scale": 30, "scalingRatio": 2, "gravity": 0.3, "noverlapIterations": 0}}`.

Result (2026-11-29, 20,000-author thinned graph): about 2 min for 400 iterations without noverlap,
about 10 min with 1,500 iterations plus noverlap. The picture was a hairball with long spokes and no
visible communities, so the author layout uses the community-aware method in
`atlas.build.global_graphs` instead (docs/NETWORK_BUILD.md section 16b). Kept for future tuning.
