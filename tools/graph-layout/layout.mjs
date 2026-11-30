// Global ForceAtlas2 (Barnes-Hut, log-linear) then noverlap, from given start positions.
// Usage: node layout.mjs input.json output.json
// input: {"pos": [[x, y], ...], "edges": [[a, b, w], ...], "options": {...}}; output: [[x, y], ...]
import { readFileSync, writeFileSync } from "node:fs";
import Graph from "graphology";
import forceAtlas2 from "graphology-layout-forceatlas2";
import noverlap from "graphology-layout-noverlap";

const [, , inPath, outPath] = process.argv;
const data = JSON.parse(readFileSync(inPath, "utf8"));
const o = {
  iterations: 1500, scale: 300, gravity: 1.0, scalingRatio: 6.0, slowDown: 2.0,
  noverlapRatio: 1.1, noverlapMargin: 0.5, noverlapIterations: 150, ...(data.options || {}),
};
const g = new Graph({ type: "undirected" });
data.pos.forEach(([x, y], i) => g.addNode(String(i), { x: x * o.scale, y: y * o.scale, size: 1 }));
for (const [a, b, w] of data.edges) g.addEdge(String(a), String(b), { weight: w });

forceAtlas2.assign(g, {
  iterations: o.iterations,
  settings: {
    barnesHutOptimize: true, barnesHutTheta: 0.5, linLogMode: true,
    outboundAttractionDistribution: true, adjustSizes: false, edgeWeightInfluence: 1,
    gravity: o.gravity, scalingRatio: o.scalingRatio, strongGravityMode: false, slowDown: o.slowDown,
  },
});
if (o.noverlapIterations > 0) noverlap.assign(g, {
  maxIterations: o.noverlapIterations,
  settings: { ratio: o.noverlapRatio, margin: o.noverlapMargin },
});
const out = data.pos.map((_, i) => {
  const n = g.getNodeAttributes(String(i));
  return [n.x, n.y];
});
writeFileSync(outPath, JSON.stringify(out));
