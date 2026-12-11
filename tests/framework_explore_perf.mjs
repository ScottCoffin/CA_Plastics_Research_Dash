import assert from "node:assert/strict";
import test from "node:test";

import {createLazyPlaceLoader, loadAndApplyPlaces, scheduleIdlePlaceLoad} from "../framework/src/components/explore.js";

test("place index keeps the country fallback until one shared lazy fetch resolves", async () => {
  const fallback = [{name: "China", kind: "country", iso: "CN"}];
  const rows = [{name: "Beijing", kind: "city", iso: "CN"}];
  let calls = 0;
  let finish;
  const loader = createLazyPlaceLoader(() => {
    calls += 1;
    return new Promise((resolve) => { finish = resolve; });
  }, fallback, (payload) => payload.rows);

  assert.deepEqual(loader.rows, fallback);
  assert.equal(calls, 0);
  const first = loader.load();
  const second = loader.load();
  assert.equal(calls, 0);
  await Promise.resolve();
  assert.equal(calls, 1);
  finish({rows});
  assert.deepEqual(await first, rows);
  assert.deepEqual(await second, rows);
  assert.deepEqual(loader.rows, rows);
  assert.deepEqual(loader.data, {rows});
});

test("a failed place fetch keeps fallback rows and retries on the next request", async () => {
  const fallback = [{name: "China", kind: "country", iso: "CN"}];
  const rows = [{name: "Shanghai", kind: "city", iso: "CN"}];
  let calls = 0;
  const loader = createLazyPlaceLoader(() => {
    calls += 1;
    return calls === 1 ? Promise.reject(new Error("offline")) : Promise.resolve({rows});
  }, fallback, (payload) => payload.rows);

  assert.deepEqual(await loader.load(), fallback);
  assert.equal(loader.data, null);
  assert.deepEqual(loader.rows, fallback);
  assert.deepEqual(await loader.load(), rows);
  assert.equal(calls, 2);
  assert.deepEqual(loader.rows, rows);
});

test("idle place loading populates markers without a search focus", async () => {
  const payload = {entries: [], markers: [["PW", 134.5, 7.5]]};
  const loader = createLazyPlaceLoader(() => Promise.resolve(payload), [], () => []);
  let afterPaint, idleCallback, applyPromise, markers = [];
  scheduleIdlePlaceLoad(() => { applyPromise = loadAndApplyPlaces(loader, () => { markers = loader.data.markers; }); }, {
    requestFrame: (callback) => { afterPaint = callback; },
    requestIdle: (callback, options) => { assert.equal(options.timeout, 1000); idleCallback = callback; },
    setTimer: () => assert.fail("idle callback should be used"),
  });
  assert.deepEqual(markers, []);
  afterPaint();
  assert.deepEqual(markers, []);
  idleCallback();
  await applyPromise;
  assert.deepEqual(markers, payload.markers);
});

test("a tiny-country scope requested before places load reframes once after geometry arrives", async () => {
  const fallback = [{name: "Palau", kind: "country", iso: "PW"}];
  let finish;
  const loader = createLazyPlaceLoader(() => new Promise((resolve) => { finish = resolve; }), fallback,
    (payload) => payload.entries);
  let geometry = null, framed = null, frameCount = 0;
  const selectedKey = "PW";
  const apply = () => { geometry = loader.data.entries.find((row) => row.iso === "PW")?.geom || null; };
  const afterApply = () => {
    if (geometry && selectedKey === "PW" && framed !== selectedKey) {
      framed = selectedKey;
      frameCount += 1;
    }
  };
  const first = loadAndApplyPlaces(loader, apply, afterApply);
  const second = loadAndApplyPlaces(loader, apply, afterApply);
  await Promise.resolve();
  finish({entries: [{name: "Palau", kind: "country", iso: "PW", geom: [134, 6, 135, 8]}], markers: []});
  assert.equal(await first, true);
  assert.equal(await second, true);
  assert.deepEqual(geometry, [134, 6, 135, 8]);
  assert.equal(frameCount, 1);
});
