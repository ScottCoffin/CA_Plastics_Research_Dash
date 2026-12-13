"use strict";

const assert = require("node:assert/strict");
const { suggestion } = require("../site/assets/not_found.js");

const regions = [
  { slug: "norway", name: "Norway", views: ["authors", "network"], modules: [] },
  { slug: "california", name: "California", views: ["authors"], modules: ["policy"] }
];

assert.deepEqual(suggestion("/authors/A123/", regions), {
  href: "/author#author=A123", label: "Open author A123"
});
assert.equal(suggestion("/experts/A123/", regions).href, "/author#author=A123");
assert.equal(suggestion("/authors/A123abc", regions), null);
assert.equal(suggestion("/constructor", regions), null);
assert.deepEqual(suggestion("/norway/unknown", regions), {
  href: "/norway/", label: "Visit the Norway region page"
});
assert.equal(suggestion("/norway/authors", regions), null);
assert.equal(suggestion("/made-up/unknown", regions), null);
for (const [path, href] of [
  ["/authors", "/world/authors"], ["/network", "/world/network"],
  ["/institutions", "/world/institutions"], ["/evidence", "/world/evidence"],
  ["/topics", "/world/topics"], ["/policy", "/california/policy"],
  ["/monitoring", "/california/monitoring"], ["/experts", "/world/authors"]
]) assert.equal(suggestion(path, regions).href, href);

const hostile = "/%3Cimg%20src=x%20onerror=alert(1)%3E/";
assert.equal(suggestion(hostile, regions), null);
assert.equal(suggestion(hostile, [{ slug: "%3Cimg%20src=x%20onerror=alert(1)%3E", name: "<img src=x onerror=alert(1)>" }]), null);
console.log("not-found suggestions: all checks passed");
