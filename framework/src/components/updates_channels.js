// Filtered feed and phone-alert options for the site-wide /updates page.
import {API_BASE, TURNSTILE_SCRIPT, TURNSTILE_SITE_KEY} from "./api_config.js";
import {buildRules} from "./updates_model.js";

const uniqueSorted = (values) => [...new Set((values || []).map((value) => String(value).trim()).filter(Boolean))].sort();

function plainNumber(value) {
  const number = Number(value);
  return Number.isFinite(number) ? String(number) : "";
}

// The query format is shared by the filtered feed and phone-topic registration. The rule comes from the
// email form's buildRules, so all three channels read the same choices the same way (topics without a
// place mean Worldwide; follow-only choices send no rule).
export function canonicalQuery(state = {}) {
  const full = {topics: [], places: [], authors: [], institutions: [], excludeSources: [], minCitedness: null, ...state};
  const {rules} = buildRules(full);
  const authors = uniqueSorted(full.authors);
  const institutions = uniqueSorted(full.institutions);
  const excluded = uniqueSorted(full.excludeSources);
  if (!rules.length && !authors.length && !institutions.length) return "";

  const params = rules.map((rule) => {
    const all = rule.topics === "all";
    const json = JSON.stringify({allTopics: all, topics: all ? [] : uniqueSorted(rule.topics), places: uniqueSorted(rule.places)});
    return `rule=${encodeURIComponent(json)}`;
  });
  for (const author of authors) params.push(`author=${encodeURIComponent(author)}`);
  for (const institution of institutions) params.push(`institution=${encodeURIComponent(institution)}`);
  for (const source of excluded) params.push(`exclude=${encodeURIComponent(source)}`);
  if (full.minCitedness !== null && full.minCitedness !== undefined && full.minCitedness !== "") {
    const value = plainNumber(full.minCitedness);
    if (value) params.push(`min_citedness=${encodeURIComponent(value)}`);
  }
  return params.join("&");
}

export function feedUrl(state, apiBase = API_BASE) {
  const query = canonicalQuery(state);
  return query ? `${String(apiBase).replace(/\/$/, "")}/alerts/atom?${query}` : "";
}

function copyAddress(panel, address, status, successText) {
  return async () => {
    try {
      await navigator.clipboard.writeText(address);
      status.textContent = successText;
    } catch {
      const range = document.createRange();
      range.selectNodeContents(panel.querySelector("code"));
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      status.textContent = "Copying is not available here. The address is selected: press Ctrl+C or Cmd+C to copy it.";
    }
  };
}

let turnstileLoading;
function loadTurnstile() {
  if (window.turnstile) return Promise.resolve();
  if (turnstileLoading) return turnstileLoading;
  turnstileLoading = new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${TURNSTILE_SCRIPT}"]`);
    if (existing) {
      existing.addEventListener("load", resolve, {once: true});
      existing.addEventListener("error", () => reject(new Error("security_check")), {once: true});
      return;
    }
    const script = document.createElement("script");
    script.src = TURNSTILE_SCRIPT;
    script.async = true;
    script.onload = resolve;
    script.onerror = () => reject(new Error("security_check"));
    document.head.append(script);
  });
  return turnstileLoading;
}

async function mountTurnstile(host, onToken) {
  await loadTurnstile();
  return window.turnstile.render(host, {
    sitekey: TURNSTILE_SITE_KEY,
    action: "alerts_ntfy",
    callback: onToken,
    "expired-callback": () => onToken(""),
    "error-callback": () => onToken(""),
  });
}

async function probeFeed(url) {
  try {
    const response = await fetch(url, {method: "GET", cache: "no-store", referrerPolicy: "no-referrer"});
    return response.ok;
  } catch {
    return false;
  }
}

function renderCalifornia(panel) {
  panel.hidden = false;
  panel.innerHTML = `<p class="upd-status" role="status">Feed and phone alerts for your own choices open soon.</p>
    <details class="upd-channels-old">
      <summary>Earlier California-only feed and phone topic</summary>
      <p>The earlier feed includes California research only.</p>
      <div class="upd-channel-address" data-old-feed><code>https://plastiverse.live/feed.xml</code><button class="upd-btn" type="button">Copy feed address</button></div>
      <p class="upd-status" data-old-status role="status"></p>
      <p>Earlier phone topic: <code>plastiverse-california</code></p>
    </details>`;
  const box = panel.querySelector("[data-old-feed]");
  box.querySelector("button").addEventListener("click", copyAddress(box, "https://plastiverse.live/feed.xml", panel.querySelector("[data-old-status]"), "Copied."));
}

export async function mountChannels(host, {getState = () => null, apiBase = API_BASE} = {}) {
  if (!host) return null;
  host.innerHTML = `<section class="upd-section upd-channels" aria-labelledby="upd-channels-title">
    <div class="upd-section-head"><h2 id="upd-channels-title">Other ways to get these updates</h2>
      <p>Use the same choices above for your feed reader or phone.</p></div>
    <div data-channel-content><p class="upd-status" role="status">Checking the feed.</p></div>
  </section>`;
  const content = host.querySelector("[data-channel-content]");
  const state = () => getState?.() || null;
  const initial = state();
  const sample = {...(initial || {}), topics: ["air"], places: [], authors: [], institutions: [], excludeSources: [], minCitedness: null};
  const ready = await probeFeed(feedUrl(sample, apiBase));
  if (!ready) {
    renderCalifornia(content);
    return null;
  }

  content.innerHTML = `<div class="upd-channel-grid">
    <article class="upd-channel">
      <h3>Feed reader</h3>
      <p>Add this address to a feed reader. It follows the choices above.</p>
      <div class="upd-channel-address" data-feed-panel><code data-feed-url></code><button class="upd-btn" type="button" data-copy-feed>Copy feed address</button></div>
      <p>Your feed address contains your choices. Anyone with it can see them.</p>
      <p class="upd-status" data-feed-status role="status" aria-live="polite"></p>
    </article>
    <article class="upd-channel">
      <h3>Phone alerts (ntfy)</h3>
      <ol class="upd-channel-steps"><li>Install the free <a href="https://ntfy.sh" target="_blank" rel="noopener noreferrer">ntfy app</a>.</li>
        <li>Press <strong>Get my phone topic</strong> below.</li>
        <li>Subscribe to the topic in ntfy (copy it, or Open in ntfy).</li>
        <li>Press <strong>Send a test message</strong> and check that it arrives in ntfy.</li></ol>
      <div class="upd-turnstile" data-channel-turnstile></div>
      <button class="upd-btn primary" type="button" data-register disabled>Get my phone topic</button>
      <div class="upd-topic-result" data-topic-result hidden><code data-topic></code><button class="upd-btn" type="button" data-copy-topic>Copy topic</button><a data-open-topic target="_blank" rel="noopener noreferrer">Open in ntfy</a></div>
      <p class="upd-status" data-phone-status role="status" aria-live="polite"></p>
      <p>One alert each Monday when new research matches. Topics are public names: anyone who knows the name can read the alerts. Topics stop after a year unless you get your topic again.</p>
    </article>
    </div>
    <details class="upd-channels-old"><summary>Earlier California-only feed and phone topic</summary>
      <p>The earlier feed includes California research only.</p>
      <div class="upd-channel-address" data-old-feed><code>https://plastiverse.live/feed.xml</code><button class="upd-btn" type="button">Copy feed address</button></div>
      <p class="upd-status" data-old-status role="status"></p>
      <p>Earlier phone topic: <code>plastiverse-california</code></p>
    </details>`;

  const feedPanel = content.querySelector("[data-feed-panel]");
  const feedCode = feedPanel.querySelector("[data-feed-url]");
  const feedStatus = content.querySelector("[data-feed-status]");
  const updateFeed = () => {
    const url = feedUrl(state(), apiBase);
    feedCode.textContent = url || "Choose a topic, place, author or institution above to make a feed address.";
    feedPanel.querySelector("[data-copy-feed]").disabled = !url;
    feedStatus.textContent = "";
  };
  feedPanel.querySelector("[data-copy-feed]").addEventListener("click", async () => {
    const url = feedUrl(state(), apiBase);
    if (url) await copyAddress(feedPanel, url, feedStatus, "Copied.")();
  });
  const oldBox = content.querySelector("[data-old-feed]");
  oldBox.querySelector("button").addEventListener("click", copyAddress(oldBox, "https://plastiverse.live/feed.xml", content.querySelector("[data-old-status]"), "Copied."));

  const button = content.querySelector("[data-register]");
  const phoneStatus = content.querySelector("[data-phone-status]");
  const resultBox = content.querySelector("[data-topic-result]");
  const topicCode = content.querySelector("[data-topic]");
  let token = "";
  let widgetId = null;
  let registering = false;
  let topicQuery = "";
  const topicReady = () => Boolean(topicQuery) && topicQuery === canonicalQuery(state());
  const updateRegisterButton = () => {
    button.disabled = !token || !canonicalQuery(state()) || registering;
    button.textContent = topicReady() ? "Send a test message" : "Get my phone topic";
  };
  const appRoot = document.querySelector("#updates-app");
  if (appRoot) {
    for (const eventName of ["input", "change", "click"]) {
      appRoot.addEventListener(eventName, () => {
        updateFeed();
        updateRegisterButton();
      });
    }
  }
  try {
    widgetId = await mountTurnstile(content.querySelector("[data-channel-turnstile]"), (value) => {
      token = value;
      updateRegisterButton();
    });
  } catch {
    phoneStatus.textContent = "The security check could not load. Reload this page to try again.";
  }
  button.addEventListener("click", async () => {
    const query = canonicalQuery(state());
    if (!query || !token || registering) return;
    registering = true;
    updateRegisterButton();
    phoneStatus.textContent = topicReady() ? "Sending a test message." : "Getting your phone topic.";
    resultBox.hidden = true;
    try {
      const response = await fetch(`${String(apiBase).replace(/\/$/, "")}/alerts/ntfy/register`, {
        method: "POST", cache: "no-store", referrerPolicy: "no-referrer",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({query, turnstileToken: token}),
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data?.topic || !/^[A-Za-z0-9_-]{1,128}$/.test(data.topic)) {
        phoneStatus.textContent = response.status === 503 ? "Phone alerts are not open yet. Try again soon." : "We could not get a phone topic. Try again in a moment.";
      } else {
        topicCode.textContent = data.topic;
        const link = content.querySelector("[data-open-topic]");
        link.href = `https://ntfy.sh/${encodeURIComponent(data.topic)}`;
        resultBox.hidden = false;
        topicQuery = query;
        phoneStatus.textContent = data.welcome === "sent"
          ? "Your phone topic is ready, and we sent it a test message. Subscribe to it in ntfy. If the message does not show up there, press Send a test message."
          : data.welcome === "throttled"
            ? "A test message was requested less than a minute ago. Wait a minute, then try again."
            : data.welcome === undefined
              ? "Your phone topic is ready."
              : "Your phone topic is ready. We could not send a test message right now; the Monday alert will still come.";
        content.querySelector("[data-copy-topic]").onclick = copyAddress(resultBox, data.topic, phoneStatus, "Copied.");
      }
    } catch {
      phoneStatus.textContent = "We could not reach the service. Try again in a moment.";
    }
    token = "";
    if (widgetId !== null && window.turnstile) window.turnstile.reset(widgetId);
    registering = false;
    updateRegisterButton();
  });

  content.addEventListener("click", updateFeed);
  updateFeed();
  return {updateFeed};
}
