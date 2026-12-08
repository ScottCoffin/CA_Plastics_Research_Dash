import assert from "node:assert/strict";
import {globalFlowRows, mountGlobalFlow, mountAboutFlow} from "../framework/src/components/about_flow.js";

const flow = {
  schema: "global-flow-v1",
  generated_at: "2026-12-08T00:00:00Z",
  as_of: "2026-12-07",
  query_version: "plastic-v3.1",
  steps: [
    {id: "retrieved", label: "Records retrieved", note: null, value: 100, out: {label: "Duplicates", value: 5}},
    {id: "screened", label: "Records screened", note: "Latest build", value: 95, out: {label: "Excluded", value: 20}},
    {id: "included", label: "Works included", note: null, value: 75, out: null},
  ],
  method: "Each step follows the published inclusion rules."
};

const rows = globalFlowRows(flow);
assert.equal(rows.length, 3);
assert.equal(rows[0].c, "--pv-slate-2");
assert.equal(rows[1].c, "--pv-gold");
assert.equal(rows[2].c, "--pv-ink");
assert.equal(rows[0].out.value, 5);
assert.equal(globalFlowRows({...flow, schema: "other"}), null);
assert.equal(globalFlowRows({...flow, steps: [{...flow.steps[0], value: 1.5}]}), null);

const globalContainer = {
  innerHTML: "",
  insertAdjacentHTML(_position, html) { this.innerHTML += html; }
};
mountGlobalFlow(globalContainer, flow);
assert.match(globalContainer.innerHTML, /Counts for the whole global corpus from the latest build/);
assert.match(globalContainer.innerHTML, /How each step is counted/);
assert.match(globalContainer.innerHTML, /Each step follows the published inclusion rules\./);

const californiaContainer = {innerHTML: ""};
mountAboutFlow(californiaContainer, {flow: {
  records_retrieved: 120,
  duplicates_collapsed: 10,
  unique_works: 110,
  no_ca_authorship: 20,
  removed_by_curation: 5,
  published: 85,
  not_plastic_related: 15,
  plastic_related: 70
}}, null);
assert.match(californiaContainer.innerHTML, /Records retrieved/);
assert.match(californiaContainer.innerHTML, /Plastic-related works/);

process.stdout.write("global flow validation and California live flow rendering passed\n");
