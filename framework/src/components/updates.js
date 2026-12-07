// ALERTS-GLOBAL slice 4a: the research-updates pages (/updates, /updates/confirm, /updates/manage,
// /updates/unsubscribe). Pure rules live in updates_model.js; this module draws the pages, calls the Worker
// (API_BASE from api_config.js) and handles the Turnstile widget. Styles: updates.css.
// The manage link is removed from the address bar and exchanged for an HttpOnly cookie.
// The CSRF token stays in page memory.
import {API_BASE, TURNSTILE_SCRIPT, TURNSTILE_SITE_KEY} from "./api_config.js";
import * as M from "./updates_model.js";
import {fillRegionsPops} from "./regions_pop.js";

export const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[c]);

// Only settings requests include the settings cookie. Network failures come back as status 0.
export async function alertsApi(path, {method = "GET", body, csrfToken} = {}) {
  const settings = path === "/alerts/settings" || path === "/alerts/settings/preview";
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: settings ? "include" : "omit",
      cache: "no-store",
      referrerPolicy: "no-referrer",
      headers: {
        ...(body === undefined ? {} : {"Content-Type": "application/json"}),
        ...(settings && csrfToken ? {"X-Alerts-CSRF": csrfToken} : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    return {ok: false, status: 0, error: "network"};
  }
  const data = await response.json().catch(() => null);
  if (response.ok && data && data.ok !== false) return {ok: true, status: response.status, data};
  return {ok: false, status: response.status, error: (data && data.error) || `http_${response.status}`};
}

// Place catalog: countries.json (every country, with or without works) and regions.json (registry).
// Both files sit in the site's data/global folder, found from the page URL (see M.siteRootUrl).
export async function loadPlaceCatalog(base = document.baseURI) {
  const root = M.siteRootUrl(base);
  const read = async (file) => {
    const response = await fetch(new URL(`data/global/${file}`, root), {cache: "no-cache"});
    if (!response.ok) throw new Error(`${file} returned HTTP ${response.status}`);
    return response.json();
  };
  const [countries, regions] = await Promise.all([read("countries.json"), read("regions.json")]);
  return M.placeCatalog({countries: countries.countries || [], regions: regions.regions || []});
}

let turnstileLoading = null;
function loadTurnstile() {
  if (window.turnstile) return Promise.resolve();
  if (!turnstileLoading) {
    turnstileLoading = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = TURNSTILE_SCRIPT;
      script.async = true;
      script.onload = resolve;
      script.onerror = () => reject(new Error("turnstile"));
      document.head.append(script);
    });
  }
  return turnstileLoading;
}

// Renders the widget in host and returns its id. onToken receives the token, or "" when it expires.
async function mountTurnstile(host, action, onToken) {
  await loadTurnstile();
  return window.turnstile.render(host, {
    sitekey: TURNSTILE_SITE_KEY,
    action,
    callback: (token) => onToken(token),
    "expired-callback": () => onToken(""),
    "error-callback": () => onToken(""),
  });
}

function resetTurnstile(widgetId) {
  if (widgetId !== null && window.turnstile) window.turnstile.reset(widgetId);
}

// Reads the token and removes it from the address bar. Called once per page load.
export function takeToken() {
  const fragment = location.hash.slice(1);
  const hasFragmentToken = new URLSearchParams(fragment).has("token");
  const token = M.tokenFromSearch(hasFragmentToken ? fragment : location.search);
  if (location.search || hasFragmentToken) {
    history.replaceState(null, "", location.pathname + (hasFragmentToken ? "" : location.hash));
  }
  return token;
}

const topicChip = (topic) => `<label class="upd-check"><input type="checkbox" data-topic="${esc(topic.id)}"><span>${esc(topic.label)}</span></label>`;

function choicesMarkup() {
  const compact = M.TOPIC_CATALOG.slice(0, M.COMPACT_TOPIC_COUNT);
  const more = M.TOPIC_CATALOG.slice(M.COMPACT_TOPIC_COUNT);
  return `
<div class="upd-form-grid">
  <div class="upd-form-col">
    <fieldset class="upd-fieldset">
      <legend>Research topics</legend>
      <p class="upd-help">Works must match all the topics you choose. Pick up to three, or choose All topics.</p>
      <div class="upd-checks">
        <label class="upd-check"><input type="checkbox" data-all-topics><span>All topics</span></label>
        ${compact.map(topicChip).join("")}
      </div>
      <div class="upd-checks upd-more" data-more-topics-list hidden>${more.map(topicChip).join("")}</div>
      <button class="upd-text-button" type="button" data-more-topics aria-expanded="false" aria-controls="upd-more-topics">Show more topics</button>
      <p class="upd-status" data-status="topics" role="status"></p>
    </fieldset>

    <fieldset class="upd-fieldset">
      <legend>Places</legend>
      <p class="upd-help">Choose up to ten places or Worldwide. Places follow researchers’ affiliations. You can choose places with no matching work yet.</p>
      <label class="upd-label" for="upd-place-search">Search places</label>
      <input class="upd-input" id="upd-place-search" data-place-search type="search" autocomplete="off" placeholder="Try a continent, country or region" aria-describedby="upd-place-help">
      <p class="upd-help" id="upd-place-help">Press Enter to add the first match. Or use Browse below.</p>
      <div class="upd-results" data-place-results hidden></div>
      <p class="upd-status" data-status="place-search" role="status"></p>
      <div class="upd-browse">
        <label class="upd-label" for="upd-place-browse">Browse places</label>
        <div class="upd-row">
          <select class="upd-input" id="upd-place-browse" data-browse></select>
          <button class="upd-btn" type="button" data-add-browse>Add place</button>
        </div>
      </div>
      <div class="upd-chips" data-places-chips aria-label="Selected places"></div>
      <p class="upd-status" data-status="places" role="status"></p>
    </fieldset>

    <fieldset class="upd-fieldset">
      <legend>Follow an author or institution</legend>
      <p class="upd-help">Paste an OpenAlex author or institution link or ID. You can follow up to ten authors and ten institutions. Matches depend on the ID appearing in OpenAlex.</p>
      <label class="upd-label" for="upd-follow-input">OpenAlex link or ID</label>
      <div class="upd-row">
        <input class="upd-input" id="upd-follow-input" data-follow-input type="text" autocomplete="off" placeholder="https://openalex.org/A5023888391 or A5023888391">
        <select class="upd-input upd-narrow" id="upd-follow-kind" data-follow-kind aria-label="Kind of ID">
          <option value="authors">Author</option>
          <option value="institutions">Institution</option>
        </select>
        <button class="upd-btn" type="button" data-add-follow>Follow</button>
      </div>
      <div class="upd-chips" data-follow-chips aria-label="Followed authors and institutions"></div>
      <p class="upd-status" data-status="follow" role="status"></p>
    </fieldset>

    <fieldset class="upd-fieldset">
      <legend>Journal screening <span class="upd-optional">Optional</span></legend>
      <p class="upd-help">Choose journals to exclude, set a minimum citedness, or use both. Screening also applies to works from people and institutions you follow.</p>
      <label class="upd-label" for="upd-journal-input">Journal to exclude</label>
      <div class="upd-row">
        <input class="upd-input" id="upd-journal-input" data-journal-input type="text" autocomplete="off" placeholder="https://openalex.org/S1234567 or S1234567">
        <button class="upd-btn" type="button" data-add-journal>Exclude journal</button>
      </div>
      <div class="upd-chips" data-journal-chips aria-label="Excluded journals"></div>
      <p class="upd-status" data-status="journal" role="status"></p>
      <div class="upd-switch">
        <input type="checkbox" id="upd-min-on" data-min-on>
        <label for="upd-min-on"><strong>Set a minimum for OpenAlex two-year mean citedness</strong></label>
      </div>
      <div class="upd-min-setting" data-min-setting hidden>
        <label class="upd-label" for="upd-min-value">Minimum citedness</label>
        <input class="upd-input upd-narrow" id="upd-min-value" data-min-value type="number" min="0.01" step="0.01" value="${M.DEFAULT_MIN_CITEDNESS.toFixed(1)}" disabled>
      </div>
      <p class="upd-help" id="upd-screen-help">Two-year mean citedness is an open citation measure. It is not Clarivate’s Journal Impact Factor (JIF). Works below your minimum are excluded. Unknown values stay eligible, unless you explicitly excluded the journal.</p>
      <p class="upd-status" data-status="minimum" role="status"></p>
    </fieldset>
  </div>

  <aside class="upd-summary" aria-labelledby="upd-summary-title">
    <h3 id="upd-summary-title">Your weekly update</h3>
    <p class="upd-estimate" data-summary-sentence></p>
    <dl>
      <div><dt>Topics</dt><dd data-summary="topics"></dd></div>
      <div><dt>Places</dt><dd data-summary="places"></dd></div>
      <div><dt>Following</dt><dd data-summary="follows"></dd></div>
      <div><dt>Journal screening</dt><dd data-summary="journals"></dd></div>
    </dl>
  </aside>
</div>`;
}

// The browse list is filled from the loaded catalog, so it always matches the data files.
function browseOptionsFor(catalog) {
  const groups = M.placeGroups(catalog);
  return '<option value="">Choose a place</option>' + groups.map((g) =>
    `<optgroup label="${esc(g.label)}">${g.items.map((p) => `<option value="${esc(p.key)}">${esc(p.label)}</option>`).join("")}</optgroup>`,
  ).join("");
}

// Draws the choices (topics, places, follows, journals and the summary) into host and returns a controller.
// onChange receives the state after every change. The controller's status(key, text) writes a status line.
export function mountChoices(host, {catalog, initial = M.emptyState(), onChange = () => {}}) {
  let state = initial;
  host.innerHTML = choicesMarkup();
  host.querySelector("[data-browse]").innerHTML = browseOptionsFor(catalog);
  const $ = (sel) => host.querySelector(sel);
  const status = (key, text = "") => {
    const el = host.querySelector(`[data-status="${key}"]`);
    if (el) el.textContent = text;
  };

  function render() {
    const topicsFull = state.topics.length >= M.LIMITS.topics;
    host.querySelector("[data-all-topics]").checked = state.topics.length === 0;
    host.querySelectorAll("[data-topic]").forEach((input) => {
      input.checked = state.topics.includes(input.dataset.topic);
      input.disabled = !input.checked && topicsFull;
    });
    $("[data-places-chips]").innerHTML = state.places.map((key) =>
      `<span class="upd-chip-item">${esc(M.placeLabel(catalog, key))}<button type="button" data-remove-place="${esc(key)}" aria-label="Remove ${esc(M.placeLabel(catalog, key))}">×</button></span>`).join("");
    $("[data-follow-chips]").innerHTML = [
      ...state.authors.map((id) => followChip("authors", id, "Author")),
      ...state.institutions.map((id) => followChip("institutions", id, "Institution")),
    ].join("");
    $("[data-journal-chips]").innerHTML = state.excludeSources.map((id) =>
      `<span class="upd-chip-item">Journal ${esc(id)}<button type="button" data-remove-journal="${esc(id)}" aria-label="Remove journal ${esc(id)}">×</button></span>`).join("");
    const on = state.minCitedness !== null;
    host.querySelector("[data-min-on]").checked = on;
    $("[data-min-setting]").hidden = !on;
    $("[data-min-value]").disabled = !on;
    const rows = M.summaryRows(state, catalog);
    host.querySelector("[data-summary-sentence]").textContent = M.summarySentence(state, catalog);
    host.querySelector('[data-summary="topics"]').textContent = rows.topics;
    host.querySelector('[data-summary="places"]').textContent = rows.places;
    host.querySelector('[data-summary="follows"]').textContent = rows.follows;
    host.querySelector('[data-summary="journals"]').textContent = rows.journals;
    onChange(state);
  }

  // Applies a model result. A message keeps the state and shows the message on its line.
  function apply(result, key) {
    state = result.state;
    status(key, result.message || "");
    render();
  }

  function renderResults(query) {
    const box = $("[data-place-results]");
    const searchStatus = "place-search";
    if (!query.trim()) {
      box.hidden = true;
      box.innerHTML = "";
      status(searchStatus, "");
      return;
    }
    const {matches, total} = M.searchPlaces(catalog, query, {limit: 12});
    box.hidden = false;
    box.innerHTML = matches.map((p) =>
      `<button type="button" data-add-place="${esc(p.key)}"><span>${esc(p.label)}</span><small>${esc(M.placeKindLabel(p.kind))}</small></button>`).join("");
    if (total === 0) status(searchStatus, "No places match. Try a country, continent or region name, or use Browse.");
    else if (total > matches.length) status(searchStatus, `Showing ${matches.length} of ${total}. Type more letters to narrow the list.`);
    else status(searchStatus, "");
  }

  host.addEventListener("input", (event) => {
    if (event.target.matches("[data-place-search]")) renderResults(event.target.value);
  });

  host.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    const target = event.target;
    if (target.matches("[data-place-search]")) {
      event.preventDefault();
      const {matches} = M.searchPlaces(catalog, target.value, {limit: 1});
      if (matches.length) {
        apply(M.addPlace(state, matches[0].key), "places");
        target.value = "";
        renderResults("");
      }
    } else if (target.matches("[data-follow-input]")) {
      event.preventDefault();
      $("[data-add-follow]").click();
    } else if (target.matches("[data-journal-input]")) {
      event.preventDefault();
      $("[data-add-journal]").click();
    }
  });

  host.addEventListener("change", (event) => {
    const t = event.target;
    if (t.matches("[data-topic]")) {
      apply(M.toggleTopic(state, t.dataset.topic), "topics");
    } else if (t.matches("[data-all-topics]")) {
      // Only a switch to All topics changes anything; unticking it while no topic is chosen does nothing.
      if (t.checked) apply({state: M.clearTopics(state), message: ""}, "topics");
      else render();
    } else if (t.matches("[data-min-on]")) {
      state = M.setMinCitedness(state, t.checked, Number($("[data-min-value]").value));
      status("minimum", "");
      render();
    } else if (t.matches("[data-min-value]")) {
      const value = Number(t.value);
      state = M.setMinCitedness(state, true, value);
      status("minimum", M.minCitednessProblem(value));
      render();
    }
  });

  host.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button || !host.contains(button)) return;
    const ds = button.dataset;
    if (button.hasAttribute("data-more-topics")) {
      const list = $("[data-more-topics-list]");
      list.hidden = !list.hidden;
      button.setAttribute("aria-expanded", String(!list.hidden));
      button.textContent = list.hidden ? "Show more topics" : "Show fewer topics";
    } else if (ds.addPlace !== undefined) {
      apply(M.addPlace(state, ds.addPlace), "places");
      $("[data-place-search]").value = "";
      renderResults("");
    } else if (ds.removePlace !== undefined) {
      state = M.removePlace(state, ds.removePlace);
      render();
      $("[data-place-search]").focus();
    } else if (button.hasAttribute("data-add-browse")) {
      const value = $("[data-browse]").value;
      if (!value) status("places", "Choose a place from the list to add it.");
      else apply(M.addPlace(state, value), "places");
    } else if (button.hasAttribute("data-add-follow")) {
      const input = $("[data-follow-input]");
      const result = M.addFollow(state, $("[data-follow-kind]").value, input.value);
      if (!result.message) input.value = "";
      apply(result, "follow");
    } else if (ds.removeFollow !== undefined) {
      state = M.removeFollow(state, ds.kind, ds.removeFollow);
      render();
      $("[data-follow-input]").focus();
    } else if (button.hasAttribute("data-add-journal")) {
      const input = $("[data-journal-input]");
      const result = M.addExclusion(state, input.value);
      if (!result.message) input.value = "";
      apply(result, "journal");
    } else if (ds.removeJournal !== undefined) {
      state = M.removeExclusion(state, ds.removeJournal);
      render();
      $("[data-journal-input]").focus();
    }
  });

  render();
  return {
    get: () => state,
    set(next) {
      state = next;
      render();
    },
    status,
  };
}

function followChip(kind, id, label) {
  return `<span class="upd-chip-item">${esc(label)} ${esc(id)}<button type="button" data-remove-follow="${esc(id)}" data-kind="${kind}" aria-label="Remove ${esc(label.toLowerCase())} ${esc(id)}">×</button></span>`;
}

// ---- /updates (sign-up) ----

export const PRIVACY_NOTICE = `<details class="upd-notice" id="upd-privacy-notice">
      <summary>How we handle your data</summary>
      <ul>
        <li><strong>Who runs this.</strong> Plastiverse Live, created and run by Scott Coffin. It is an unfunded community service project; no monetary gain is sought or expected. Contact: theplastiverse@gmail.com.</li>
        <li><strong>Why.</strong> To send the weekly research-update emails you asked for, and nothing else.</li>
        <li><strong>What we hold.</strong> Your email address, your choices, the time you agreed and the wording version you saw, and delivery records.</li>
        <li><strong>Who helps us.</strong> Cloudflare runs the Worker and a database in the EU jurisdiction. Resend delivers the email. Cloudflare Turnstile does the bot check at sign-up.</li>
        <li><strong>How long.</strong> Sign-ups you do not confirm are deleted after 48 hours. Delivery records are deleted after 30 days and weekly paper lists after 28 days. When you unsubscribe, your address and choices are deleted. For hard bounces, complaints and unsubscribes we keep only a keyed fingerprint of the address, for up to 90 days, so we can honour the stop.</li>
        <li><strong>No tracking.</strong> No open or click tracking, and no images that report back.</li>
        <li><strong>Your rights.</strong> You can ask for access, correction, a copy or deletion, and withdraw at any time. You can complain to your data-protection authority. We answer within one month.</li>
      </ul>
    </details>`;

function signupMarkup() {
  return `
<div data-choices></div>
<section class="upd-section" id="upd-details" aria-labelledby="upd-details-heading">
  <div class="upd-section-head">
    <h2 id="upd-details-heading">A quick review before we send</h2>
    <p>We’ll send a confirmation link to this address. Weekly updates start after you confirm.</p>
  </div>
  <p class="upd-review" data-review-sentence></p>
  <form class="upd-subscribe" data-subscribe novalidate>
    <p class="upd-status" data-signups-paused role="status"></p>
    <div class="upd-emailrow">
      <label class="upd-label" for="upd-email">Email address</label>
      <input class="upd-input" id="upd-email" name="email" type="email" autocomplete="email" placeholder="you@example.org" required aria-describedby="upd-email-hint">
      <button class="upd-btn primary" type="submit" data-send>Send confirmation email</button>
      <p class="upd-help" id="upd-email-hint">Weekly frequency. Change your choices any time.</p>
    </div>
    <label class="upd-consent"><input id="upd-consent" type="checkbox" required><span>Yes, email me new research that matches the choices above. I understand I can unsubscribe at any time. <a href="#upd-privacy-notice" data-open-notice>How we handle your data</a>.</span></label>
    <div class="upd-turnstile" data-turnstile></div>
    ${PRIVACY_NOTICE}
    <p class="upd-status" data-status="form" role="status"></p>
  </form>
  <div class="upd-panel" data-success tabindex="-1" hidden>
    <h3>Check your inbox and confirm your email.</h3>
    <p>Use the link within 48 hours of signing up to start receiving weekly updates.</p>
  </div>
</section>`;
}

export async function mountSignup(root) {
  if (!root) return null;
  root.innerHTML = '<p class="upd-status" role="status">Loading the place list.</p>';
  let catalog;
  try {
    catalog = await loadPlaceCatalog();
  } catch {
    root.innerHTML = '<p class="upd-status" role="status">The place list could not load. Reload this page to try again.</p>';
    return null;
  }
  const prefill = M.parsePrefill(location.search, {catalog});
  root.innerHTML = signupMarkup();
  const reviewEl = root.querySelector("[data-review-sentence]");
  const choices = mountChoices(root.querySelector("[data-choices]"), {
    catalog,
    initial: M.stateFromPrefill(prefill),
    onChange: (state) => {
      reviewEl.textContent = M.summarySentence(state, catalog);
    },
  });
  if (prefill.dropped.length) choices.status("topics", "Some links were not recognised and were skipped.");
  bindSignupForm(root, choices);
  root.addEventListener("click", (event) => {
    const link = event.target.closest("[data-open-notice]");
    if (!link) return;
    event.preventDefault();
    const notice = root.querySelector("#upd-privacy-notice");
    notice.open = true;
    notice.querySelector("summary").focus();
  });
  return choices;
}

function bindSignupForm(root, choices) {
  const form = root.querySelector("[data-subscribe]");
  const send = root.querySelector("[data-send]");
  const pauseNotice = root.querySelector("[data-signups-paused]");
  const pausedMessage = "Sign-ups are paused for now. The site and its feeds are still available.";
  const formStatus = (text) => {
    root.querySelector('[data-status="form"]').textContent = text;
  };
  alertsApi("/alerts/status").then((result) => {
    if (result.ok && result.data.paused && !send.disabled) pauseNotice.textContent = pausedMessage;
  });
  let token = "";
  let widgetId = null;
  mountTurnstile(root.querySelector("[data-turnstile]"), "alerts_subscribe", (value) => {
    token = value;
  })
    .then((id) => {
      widgetId = id;
    })
    .catch(() => formStatus("The security check could not load. Reload this page to try again."));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const state = choices.get();
    const email = form.querySelector("#upd-email").value.trim();
    const consent = form.querySelector("#upd-consent").checked;
    const problem = M.choicesProblem(state)
      || (!M.isEmail(email) && "Enter a valid email address.")
      || (!consent && "Tick the consent box to continue.")
      || (!token && "Complete the security check, then send.")
      || "";
    if (problem) {
      formStatus(problem);
      return;
    }
    send.disabled = true;
    pauseNotice.textContent = "";
    formStatus("Sending the confirmation email.");
    const result = await alertsApi("/alerts/subscribe", {
      method: "POST",
      body: M.buildSubscribePayload({state, email, turnstileToken: token}),
    });
    send.disabled = false;
    // Each token is single use, so the widget is reset after every attempt.
    token = "";
    resetTurnstile(widgetId);
    if (result.ok) {
      form.hidden = true;
      const success = root.querySelector("[data-success]");
      success.hidden = false;
      success.focus();
      return;
    }
    if (result.error === "signups_paused") {
      formStatus("");
      pauseNotice.textContent = pausedMessage;
      return;
    }
    formStatus(M.isNotOpen(result)
      ? "Research updates open soon. Your choices are kept on this page."
      : M.errorMessage(result.status, result.error));
  });
}

// ---- /updates/confirm ----

const homeLink = `<p class="upd-links"><a href="../">Plastiverse Live home</a> · <a href="./manage">Manage updates</a></p>`;

export async function mountConfirm(root) {
  if (!root) return;
  const token = takeToken();
  root.innerHTML = `<section class="upd-panel" aria-labelledby="upd-confirm-title">
    <h1 id="upd-confirm-title">Confirm your research updates</h1>
    <p class="upd-status" data-status="confirm" role="status">Checking your link.</p>
    <div data-action></div>
    ${homeLink}
  </section>`;
  const status = (text) => {
    root.querySelector('[data-status="confirm"]').textContent = text;
  };
  const action = root.querySelector("[data-action]");
  if (!token) {
    status("This link is not valid. Open the confirmation link from your email again, or request a fresh link.");
    return;
  }
  const preview = await alertsApi("/alerts/confirm/preview", {method: "POST", body: {token}});
  if (M.isNotOpen(preview)) {
    status("Research updates open soon. Your confirmation link will work once updates open.");
    return;
  }
  if (!preview.ok) {
    status(M.errorMessage(preview.status, preview.error));
    return;
  }
  if (!preview.data.valid) {
    status("This link has expired or was already used. Request a fresh link on the manage page.");
    return;
  }
  status("Confirm to start your weekly research updates. Nothing changes until you press the button.");
  action.innerHTML = '<button class="upd-btn primary" type="button" data-confirm>Confirm updates</button>';
  action.querySelector("[data-confirm]").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    const result = await alertsApi("/alerts/confirm", {method: "POST", body: {token}});
    if (result.ok && result.data.state === "active") {
      action.innerHTML = "";
      status("Your weekly research updates are on. Use the manage link in any update email to change your choices.");
      return;
    }
    button.disabled = false;
    status(M.isNotOpen(result)
      ? "Research updates open soon. Your confirmation link will work once updates open."
      : result.error === "invalid_token"
        ? "This link has expired or was already used. Request a fresh link on the manage page."
        : M.errorMessage(result.status, result.error));
  });
}

// ---- /updates/manage ----

const recoverMarkup = `
<section class="upd-section upd-recover" data-recover aria-labelledby="upd-recover-title" hidden>
  <h2 id="upd-recover-title">Request a fresh link</h2>
  <p class="upd-help">Enter the email address you signed up with. If it has updates, we send a link to manage them. The link works for one hour.</p>
  <form class="upd-subscribe" data-recover-form novalidate>
    <div class="upd-emailrow">
      <label class="upd-label" for="upd-recover-email">Email address</label>
      <input class="upd-input" id="upd-recover-email" type="email" autocomplete="email" placeholder="you@example.org" required>
      <button class="upd-btn primary" type="submit">Send a fresh link</button>
    </div>
    <div class="upd-turnstile" data-turnstile></div>
    <p class="upd-status" data-status="recover" role="status"></p>
  </form>
</section>`;

export async function mountManage(root) {
  if (!root) return;
  let token = takeToken();
  root.innerHTML = `<p class="upd-status" data-status="page" role="status" aria-live="polite" aria-atomic="true" tabindex="-1"></p>
    <button class="upd-btn primary" type="button" data-open-settings hidden>Open settings</button>
    <section class="upd-section" data-manage hidden aria-labelledby="upd-manage-title">
      <h2 id="upd-manage-title">Your research alerts</h2>
      <div data-choices></div>
      <div class="upd-actions">
        <button class="upd-btn primary" type="button" data-save>Save choices</button>
        <button class="upd-btn" type="button" data-stop>Stop updates</button>
      </div>
      <p class="upd-help">Stop updates removes every choice from future emails. You can subscribe again at any time.</p>
      <p class="upd-status" data-status="save" role="status"></p>
    </section>
    ${recoverMarkup}
    ${homeLink}`;
  const pageStatus = (text, kind = "") => {
    const line = root.querySelector('[data-status="page"]');
    line.textContent = text;
    if (kind) line.dataset.kind = kind;
    else delete line.dataset.kind;
  };
  let csrfToken = null;
  let recoverWidget = null;
  let recoverToken = "";
  let recoverWidgetId = null;
  const manage = root.querySelector("[data-manage]");
  const recover = root.querySelector("[data-recover]");

  const showRecover = (message) => {
    recover.hidden = false;
    if (message) recover.querySelector('[data-status="recover"]').textContent = message;
    if (!recoverWidget) {
      recoverWidget = mountTurnstile(recover.querySelector("[data-turnstile]"), "alerts_recover", (value) => {
        recoverToken = value;
      })
        .then((id) => {
          recoverWidgetId = id;
        })
        .catch(() => {
          recover.querySelector('[data-status="recover"]').textContent = "The security check could not load. Reload this page to try again.";
        });
    }
  };
  const saveButton = () => root.querySelector("[data-save]");
  const sessionRefused = (result) => {
    csrfToken = null;
    if (saveButton()) saveButton().disabled = true;
    showRecover(M.errorMessage(result.status, result.error));
  };

  root.querySelector("[data-recover-form]").addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = root.querySelector("#upd-recover-email").value.trim();
    const problem = !M.isEmail(email) ? "Enter a valid email address."
      : !recoverToken ? "Complete the security check, then send."
      : "";
    const status = recover.querySelector('[data-status="recover"]');
    if (problem) {
      status.textContent = problem;
      return;
    }
    const result = await alertsApi("/alerts/recover", {method: "POST", body: {email, turnstileToken: recoverToken}});
    recoverToken = "";
    resetTurnstile(recoverWidgetId);
    status.textContent = result.ok
      ? "If this address has updates, we sent a fresh link. Check your inbox."
      : M.isNotOpen(result) ? "Research updates open soon."
      : M.errorMessage(result.status, result.error);
  });

  if (!token) {
    pageStatus("This page needs the manage link from one of your update emails. Request a fresh link below.");
    showRecover("");
    return;
  }

  const open = root.querySelector("[data-open-settings]");
  open.hidden = false;
  open.addEventListener("click", async () => {
    open.disabled = true;
    pageStatus("Loading your choices.");
    const catalog = await loadPlaceCatalog().catch(() => null);
    if (!catalog) {
      pageStatus("The place list could not load. Try opening settings again.");
      open.disabled = false;
      return;
    }
    const settings = await alertsApi("/alerts/settings/preview", {method: "POST", body: {token}});
    if (!settings.ok) {
      open.disabled = false;
      if (M.isNotOpen(settings)) {
        pageStatus("Research updates open soon. Your choices will appear here once updates open.");
        return;
      }
      pageStatus(M.errorMessage(settings.status, settings.error));
      if (M.isInvalidToken(settings) || settings.status === 400) {
        token = null;
        open.hidden = true;
        showRecover("");
      }
      return;
    }
    token = null;
    csrfToken = settings.data.csrfToken;
    open.hidden = true;
    const loaded = M.stateFromPreferences(settings.data.preferences);
    pageStatus("");
    manage.hidden = false;
    // The save line sits outside the choices host, so it has its own writer. kind "saved" shows the
    // confirmation box; any later edit marks the choices as not saved yet.
    const saveLine = manage.querySelector('[data-status="save"]');
    const saveStatus = (text, kind = "") => {
      saveLine.textContent = text;
      if (kind) saveLine.dataset.kind = kind;
      else delete saveLine.dataset.kind;
    };
    const choices = mountChoices(manage.querySelector("[data-choices]"), {
      catalog,
      initial: loaded.state,
      onChange: () => {
        if (saveLine.dataset.kind === "saved") saveStatus("You have changes that are not saved yet.");
      },
    });
    if (loaded.extraRules) {
      saveStatus(`Your saved choices have ${loaded.extraRules + 1} rules. This page shows the first one. Saving replaces all of them.`);
    }

    saveButton().addEventListener("click", async () => {
      const state = choices.get();
      const problem = M.choicesProblem(state);
      if (problem) {
        saveStatus(problem, "problem");
        return;
      }
      if (!csrfToken) {
        showRecover("Request a fresh link first. Your choices stay on this page.");
        return;
      }
      const button = saveButton();
      button.disabled = true;
      button.textContent = "Saving...";
      saveStatus("Saving your choices.");
      const result = await alertsApi("/alerts/settings", {
        method: "POST",
        body: M.buildSettingsPayload(state),
        csrfToken,
      });
      button.textContent = "Save choices";
      button.disabled = false;
      if (result.ok) {
        const time = new Date().toLocaleTimeString([], {hour: "numeric", minute: "2-digit"});
        saveStatus(`Saved at ${time}. Your next weekly update uses these choices.`, "saved");
        return;
      }
      if (M.isNotOpen(result)) {
        saveStatus("Research updates open soon. Your choices are kept on this page.", "problem");
        return;
      }
      if (result.error === "invalid_session" || result.error === "invalid_csrf") {
        sessionRefused(result);
        saveStatus("Not saved. Your choices are kept on this page. Request a fresh link to save them.", "problem");
        return;
      }
      saveStatus(`Not saved. ${M.errorMessage(result.status, result.error)}`, "problem");
    });

    root.querySelector("[data-stop]").addEventListener("click", async (event) => {
      if (!csrfToken) {
        showRecover("Request a fresh link first.");
        return;
      }
      const button = event.currentTarget;
      button.disabled = true;
      const result = await alertsApi("/alerts/settings", {method: "POST", body: {action: "unsubscribe"}, csrfToken});
      if (result.ok) {
        csrfToken = null;
        manage.hidden = true;
        recover.hidden = true;
        pageStatus("Weekly updates are stopped. You will not get more research emails.", "success");
        root.querySelector('[data-status="page"]').focus();
        return;
      }
      button.disabled = false;
      if (result.error === "invalid_session" || result.error === "invalid_csrf") sessionRefused(result);
      else pageStatus(M.errorMessage(result.status, result.error));
    });
  });
}

// ---- /updates/unsubscribe ----

export async function mountUnsubscribe(root) {
  if (!root) return;
  const token = takeToken();
  root.innerHTML = `<section class="upd-panel" aria-labelledby="upd-unsub-title">
    <h1 id="upd-unsub-title">Stop research updates</h1>
    <p class="upd-status" data-status="unsub" role="status" aria-live="polite" aria-atomic="true" tabindex="-1"></p>
    <div data-action></div>
    ${homeLink}
  </section>`;
  const status = (text, kind = "") => {
    const line = root.querySelector('[data-status="unsub"]');
    line.textContent = text;
    if (kind) line.dataset.kind = kind;
    else delete line.dataset.kind;
  };
  const action = root.querySelector("[data-action]");
  if (!token) {
    status("This link is not valid. Open the link from one of your update emails, or request a fresh link on the manage page.");
    return;
  }
  action.innerHTML = '<button class="upd-btn primary" type="button" data-stop>Stop updates</button>';
  status("Press the button to stop your weekly research updates. You can subscribe again later.");
  action.querySelector("[data-stop]").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    const result = await alertsApi("/alerts/unsubscribe", {method: "POST", body: {token}});
    if (result.ok) {
      action.innerHTML = "";
      status("Weekly updates are stopped. You will not get more research emails.", "success");
      root.querySelector('[data-status="unsub"]').focus();
      return;
    }
    button.disabled = false;
    status(result.error === "invalid_token"
      ? "This link has expired or was already used. Request a fresh link on the manage page."
      : M.errorMessage(result.status, result.error));
  });
}

// ---- shared site header (the .gx top header used on /explore and /groups) ----

// Wires the Regions popover in the shared header. Returns a function that removes the listeners.
export function mountShellMenu(doc = document) {
  const button = doc.getElementById("upd-regions-btn");
  const pop = doc.getElementById("upd-regions-pop");
  if (!button || !pop) return () => {};
  if (doc.location) {
    fillRegionsPops([pop], {root: M.siteRootUrl(doc.location.href)}).catch((error) => console.error("regions menu:", error));
  }
  const events = new AbortController();
  const close = () => { pop.hidden = true; button.setAttribute("aria-expanded", "false"); };
  button.addEventListener("click", () => {
    const open = pop.hidden;
    pop.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
  }, {signal: events.signal});
  pop.addEventListener("click", (event) => { if (event.target.closest("a")) close(); }, {signal: events.signal});
  doc.addEventListener("pointerdown", (event) => {
    if (!pop.hidden && !pop.contains(event.target) && !button.contains(event.target)) close();
  }, {signal: events.signal});
  doc.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !pop.hidden) { close(); button.focus(); }
  }, {signal: events.signal});
  return () => events.abort();
}
