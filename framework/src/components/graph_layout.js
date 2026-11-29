// Shared layout helpers for the graph viewers (components/graph_viewer.js; the California network in
// network.js uses the same ForceAtlas2 package and the same short bursts per animation frame).
// A re-draw lays out a copy of the visible part of a graph, so the sigma graph is only written to when a
// frame is ready, and the copy can be dropped at any time (Stop, Restore, leaving the view).
import Graph from "npm:graphology@0.26.0";
import forceAtlas2 from "npm:graphology-layout-forceatlas2@0.10.1";

// A small working copy: the given nodes (x, y, size) and the edges among them (weight).
export function subgraphOf(view, keys) {
  const sub = new Graph({type: "undirected", multi: false, allowSelfLoops: false});
  const keep = new Set(keys);
  for (const key of keys) {
    if (!view.hasNode(key)) continue;
    const {x, y, size} = view.getNodeAttributes(key);
    sub.addNode(key, {x, y, size});
  }
  view.forEachEdge((edge, attributes, source, target) => {
    if (keep.has(source) && keep.has(target) && sub.hasNode(source) && sub.hasNode(target) && !sub.hasEdge(source, target)) {
      sub.addEdge(source, target, {weight: Number(attributes.weight) || 1});
    }
  });
  return sub;
}

export function layoutSettings(sub, {small = false} = {}) {
  const inferred = forceAtlas2.inferSettings(sub);
  return small
    ? {...inferred, edgeWeightInfluence: 0.3, scalingRatio: 24, slowDown: 2}
    : {...inferred, edgeWeightInfluence: 0.5, slowDown: 2};
}

// Runs ForceAtlas2 on `sub` for `iterations` passes. Animated: `burst` passes per animation frame, with
// onFrame(sub) after each. Reduced motion (or animate: false): every pass in one go, one onFrame call.
// onDone(stopped) runs once at the end. Returns {stop(), running()}.
export function runLayout(sub, {iterations = 300, burst = 3, animate = true, settings, onFrame = () => {}, onDone = () => {}}) {
  let frame = 0;
  let done = false;
  let left = Math.max(1, iterations);
  const finish = (stopped) => {
    if (done) return;
    done = true;
    window.cancelAnimationFrame(frame);
    onDone(stopped);
  };
  if (sub.order < 2) { finish(false); return {stop() {}, running: () => false}; }
  if (!animate) {
    forceAtlas2.assign(sub, {iterations: left, settings});
    onFrame(sub);
    finish(false);
    return {stop() {}, running: () => false};
  }
  const step = () => {
    if (done) return;
    const n = Math.min(burst, left);
    forceAtlas2.assign(sub, {iterations: n, settings});
    left -= n;
    onFrame(sub);
    if (left <= 0) finish(false);
    else frame = window.requestAnimationFrame(step);
  };
  frame = window.requestAnimationFrame(step);
  return {stop() { finish(true); }, running: () => !done};
}
