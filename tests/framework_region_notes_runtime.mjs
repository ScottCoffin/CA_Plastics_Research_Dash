import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";

const moduleUrl = pathToFileURL(`${process.cwd()}/framework/src/components/region_notes.js`).href;
const mod = await import(moduleUrl);
const region = (name, works) => ({name, stats: {works_total: works}});

const zero = mod.regionNoteMarkup("index", region("Palau", 0), null, "https://example.test/ambassadors");
assert.match(zero, /No plastics works from Palau were found in the current search yet\./);
assert.match(zero, /If you research plastics in Palau, <a href=.*>help build this page<\/a>\./);
assert.match(zero, /href="https:\/\/example\.test\/ambassadors"/);

const small = mod.regionNoteMarkup("authors", region("Bhutan", 11));
assert.match(small, /Small numbers: 11 works from Bhutan\./);
assert.match(small, /one new paper can change them/);
assert.equal(mod.regionNoteMarkup("index", region("Norway", 50)), "");
assert.match(mod.regionNoteMarkup("topics", region("Palau", 1)), /1 work from Palau\./);
assert.match(mod.regionNoteMarkup("topics", region("Palau", 1)), /Topic trends and shares are rough/);

const network = mod.regionNoteMarkup("network", region("Bhutan", 11), {
  nodes: [{id: "a"}, {id: "b"}, {id: "c"}], edges: [{source: "a", target: "b"}, {source: "b", target: "c"}],
});
assert.match(network, /Small network: 3 authors and 2 links\./);
assert.match(network, /It still shows every collaboration found\./);
assert.match(mod.regionNoteMarkup("network", region("One", 1), {nodes: [{}], edges: [{}]}), /1 author and 1 link/);
assert.doesNotMatch(small, /expert/i);

const noNet = mod.regionNoteMarkup("network", region("Palau", 1), {nodes: [], edges: []});
assert.match(noNet, /No author has two or more works from Palau in the current search yet, so no collaboration network can be drawn\./);
assert.match(noNet, /href="\.\/evidence"/);
const noAuthors = mod.regionNoteMarkup("authors", region("Palau", 1), null, "../ambassadors", 0);
assert.match(noAuthors, /no author profiles are listed/);
assert.match(mod.regionNoteMarkup("authors", region("Bhutan", 11), null, "../ambassadors", 3), /Small numbers: 11 works/);

const originalFetch = globalThis.fetch;
try {
  const slot = {dataset: {regionNote: "network"}, innerHTML: "", replaceChildren() { this.innerHTML = ""; }};
  const requested = [];
  globalThis.fetch = async (url) => {
    requested.push(String(url));
    const payload = String(url).endsWith("network.json")
      ? {nodes: [{}, {}, {}], edges: [{}, {}]}
      : region("Bhutan", 11);
    return {ok: true, json: async () => payload};
  };
  await mod.mountRegionNote(slot);
  assert.match(slot.innerHTML, /Small network: 3 authors and 2 links/);
  assert.equal(requested.length, 2);
  assert.ok(requested[0].endsWith("region.json"));
  assert.ok(requested[1].endsWith("network.json") && !requested[1].includes("views/"));

  globalThis.fetch = async () => ({ok: false, status: 503});
  const failed = {dataset: {regionNote: "index"}, innerHTML: "old", replaceChildren() { this.innerHTML = ""; }};
  await mod.mountRegionNote(failed);
  assert.equal(failed.innerHTML, "");
} finally {
  globalThis.fetch = originalFetch;
}

console.log("region notes runtime checks passed");
