import assert from "node:assert/strict";
import {canonicalQuery, feedUrl, mountChannels} from "../framework/src/components/updates_channels.js";

const state = {
  topics: ["fate_transport_and_sorption", "air", "air"],
  places: ["norway", "US", "US"],
  authors: ["A9", "A2", "A9"],
  institutions: ["I8", "I3"],
  excludeSources: ["S7", "S1", "S7"],
  minCitedness: 2.5,
};
const rule = encodeURIComponent(JSON.stringify({
  allTopics: false,
  topics: ["air", "fate_transport_and_sorption"],
  places: ["US", "norway"],
}));
assert.equal(
  canonicalQuery(state),
  `rule=${rule}&author=A2&author=A9&institution=I3&institution=I8&exclude=S1&exclude=S7&min_citedness=2.5`,
  "parameters keep their canonical order and each list is sorted and deduplicated",
);

const allTopics = canonicalQuery({topics: [], places: ["US"], authors: [], institutions: [], excludeSources: [], minCitedness: null});
assert.equal(allTopics, `rule=${encodeURIComponent('{"allTopics":true,"topics":[],"places":["US"]}')}`);
assert.equal(canonicalQuery({topics: [], places: [], authors: [], institutions: [], excludeSources: ["S2"], minCitedness: 4}), "");
assert.equal(canonicalQuery({topics: [], places: [], authors: [], institutions: [], excludeSources: [], minCitedness: null}), "");

const followed = canonicalQuery({topics: [], places: [], authors: ["A42"], institutions: [], excludeSources: [], minCitedness: null});
assert.equal(followed, "author=A42", "follow-only choices send no rule, as in the email payload");
const topicsOnly = canonicalQuery({topics: ["air"], places: [], authors: [], institutions: [], excludeSources: [], minCitedness: null});
assert.equal(topicsOnly, `rule=${encodeURIComponent('{"allTopics":false,"topics":["air"],"places":["world"]}')}`, "topics without a place mean Worldwide");
assert.match(canonicalQuery({...state, minCitedness: 2.500}), /&min_citedness=2\.5$/);
assert.equal(feedUrl(state, "https://api.example.test/"), `https://api.example.test/alerts/atom?${canonicalQuery(state)}`);
assert.equal(feedUrl({topics: [], places: [], authors: [], institutions: [], excludeSources: []}), "");

class FakeElement {
  constructor(selector = "") {
    this.selector = selector;
    this.textContent = "";
    this.innerHTML = "";
    this.hidden = false;
    this.disabled = false;
    this.listeners = new Map();
  }
  addEventListener(name, listener) {
    const callbacks = this.listeners.get(name) || [];
    callbacks.push(listener);
    this.listeners.set(name, callbacks);
  }
  async click() {
    for (const listener of this.listeners.get("click") || []) await listener();
    if (this.onclick) await this.onclick();
  }
}

const oldGlobals = {fetch: globalThis.fetch, window: globalThis.window, document: globalThis.document};
const oldNavigator = Object.getOwnPropertyDescriptor(globalThis, "navigator");
const elements = new Map();
const element = (selector) => {
  if (!elements.has(selector)) elements.set(selector, new FakeElement(selector));
  return elements.get(selector);
};
const content = element("content");
const feedPanel = element("feed-panel");
feedPanel.querySelector = (selector) => element(`feed:${selector}`);
element("feed:[data-copy-feed]").disabled = false;
const oldFeedBox = element("old-feed-box");
oldFeedBox.querySelector = (selector) => element(`old-feed:${selector}`);
const selectors = {
  "[data-channel-content]": content,
  "[data-feed-panel]": feedPanel,
  "[data-feed-status]": element("feed-status"),
  "[data-old-feed]": oldFeedBox,
  "[data-register]": element("register-button"),
  "[data-phone-status]": element("phone-status"),
  "[data-topic-result]": element("topic-result"),
  "[data-topic]": element("topic-code"),
  "[data-open-topic]": element("open-topic"),
  "[data-copy-topic]": element("copy-topic"),
  "[data-channel-turnstile]": element("turnstile"),
};
const host = new FakeElement("host");
host.querySelector = (selector) => selectors[selector];
content.querySelector = (selector) => selectors[selector] || element(selector);
content.addEventListener = FakeElement.prototype.addEventListener;
let tokenCallback;
let postCount = 0;
const registrationBodies = [];
globalThis.window = {turnstile: {
  render(_target, options) { tokenCallback = options.callback; tokenCallback("test-token"); return 4; },
  reset() { tokenCallback("test-token"); },
}};
globalThis.document = {
  querySelector: () => null,
  createElement: () => new FakeElement("script"),
  head: {append() {}},
};
Object.defineProperty(globalThis, "navigator", {configurable: true, value: {}});
globalThis.fetch = async (_url, init = {}) => {
  if (init.method !== "POST") return new Response("ok");
  registrationBodies.push(JSON.parse(init.body));
  postCount += 1;
  return Response.json({topic: "pv-abcdefghijklmnopqrstuvwxyz", welcome: postCount === 1 ? "sent" : "failed"});
};
try {
  await mountChannels(host, {getState: () => ({topics: ["air"], places: [], authors: [], institutions: [], excludeSources: [], minCitedness: null}), apiBase: "https://api.example.test"});
  const registerButton = selectors["[data-register]"];
  const phoneStatus = selectors["[data-phone-status]"];
  assert.equal(registerButton.textContent, "Get my phone topic");
  assert.match(content.innerHTML, /Subscribe to the topic in ntfy/);
  assert.match(content.innerHTML, /Press <strong>Send a test message<\/strong>/);
  await registerButton.click();
  assert.equal(registerButton.textContent, "Send a test message");
  assert.equal(phoneStatus.textContent, "Your phone topic is ready, and we sent it a test message. Subscribe to it in ntfy. If the message does not show up there, press Send a test message.");
  await registerButton.click();
  assert.equal(registerButton.textContent, "Send a test message");
  assert.equal(phoneStatus.textContent, "Your phone topic is ready. We could not send a test message right now; the Monday alert will still come.");
  assert.deepEqual(registrationBodies[0], registrationBodies[1], "test message request re-registers the same rule");
} finally {
  globalThis.fetch = oldGlobals.fetch;
  globalThis.window = oldGlobals.window;
  globalThis.document = oldGlobals.document;
  if (oldNavigator) Object.defineProperty(globalThis, "navigator", oldNavigator);
  else delete globalThis.navigator;
}

console.log("updates channels runtime checks passed");
