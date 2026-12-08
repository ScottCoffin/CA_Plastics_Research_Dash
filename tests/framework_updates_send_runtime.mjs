import assert from "node:assert/strict";
import {waitForToken} from "../framework/src/components/updates.js";

const immediate = await waitForToken(() => "ready-token", () => {
  throw new Error("immediate token should not subscribe");
}, 20);
assert.equal(immediate, "ready-token");

let token = "";
const listeners = new Set();
const later = waitForToken(() => token, (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
}, 100);
token = "arrived-token";
for (const listener of listeners) listener(token);
assert.equal(await later, "arrived-token");
assert.equal(listeners.size, 0, "resolved waits unsubscribe");

let timedOut = false;
const timeout = await waitForToken(() => "", (listener) => {
  listeners.add(listener);
  return () => {
    timedOut = true;
    listeners.delete(listener);
  };
}, 5);
assert.equal(timeout, "");
assert.equal(timedOut, true, "timed out waits unsubscribe");

console.log("ok - signup token wait resolves immediately, later, or on timeout");
