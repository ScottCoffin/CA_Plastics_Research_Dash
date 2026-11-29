import {mountAlertsMap, searchablePlaces} from "./alerts-map.js";

const topics = [
  ["All topics"], ["Occurrence & monitoring", "#2a78d6"], ["Analytical methods", "#eda100"],
  ["Fate & transport", "#eb6834"], ["Wastewater & treatment", "#008300"],
  ["Ecotoxicology & food webs", "#e87ba4"], ["Soil & agriculture", "#1baf7a"],
  ["Human exposure & health", "#6250d6"], ["Air & atmosphere", "#e34948"],
  ["Risk assessment", "#6250d6"], ["Plastisphere", "#e87ba4"],
  ["Plastic-associated chemicals", "#6f7b82"], ["Life-cycle & sustainability"],
  ["Waste management & recycling"], ["Waste trade & global flows"], ["Policy, law & governance"],
  ["Behaviour & perception"], ["Justice, colonialism & power"], ["Litter & trash"],
  ["Bioplastics & alternatives"], ["Safe & sustainable by design"], ["Culture, media & discourse"],
];

const sampleProfiles = [
  {label: "Dr. Maya Chen", kind: "Author", detail: "Author · Pacific Coastal Research Institute"},
  {label: "Ingrid Solheim", kind: "Author", detail: "Author · Nordic Marine University"},
  {label: "Pacific Coastal Research Institute", kind: "Institution", detail: "Institution · San Francisco, California"},
  {label: "Nordic Marine University", kind: "Institution", detail: "Institution · Bergen, Norway"},
  {label: "Amina Otieno", kind: "Author", detail: "Author · Coastal Systems Lab"},
  {label: "Coastal Systems Lab", kind: "Institution", detail: "Institution · Mombasa, Kenya"},
];

const get = (id) => document.getElementById(id);
const list = (items, type = "conjunction") => new Intl.ListFormat("en", {type}).format([...items]);
const topicSet = new Set();
const followed = new Set();
const excluded = new Set();
const screen = get("screen-journals");
const minimum = get("minimum-citedness");
let placeNames = [];

function renderSummary() {
  const hasRule = topicSet.size || placeNames.length;
  const topicsText = list(topicSet) || (hasRule ? "All topics" : "None yet");
  const placesText = list(placeNames, "disjunction") || (hasRule ? "Worldwide" : "None yet");
  const followsText = list([...followed].map(({label}) => label));
  const exclusionsText = excluded.size ? excluded.size + (excluded.size === 1 ? " journal excluded" : " journals excluded") : "";
  const minimumText = screen.checked ? (minimum.validity.valid ? "minimum citedness " + minimum.value : "minimum citedness needs a value") : "";
  const screeningText = list([exclusionsText, minimumText].filter(Boolean));
  const screening = screeningText ? screeningText[0].toUpperCase() + screeningText.slice(1) : "";
  const rule = hasRule
    ? (topicsText === "All topics" ? "works on any topic" : "works about " + topicsText)
      + (placesText === "Worldwide" ? " worldwide" : " with affiliations in " + placesText)
    : "";
  const follows = followsText ? "works from " + followsText : "";
  const sentence = rule || follows
    ? "Get " + [rule, follows].filter(Boolean).join(", plus ") + " in one weekly email."
    : "Choose a topic, place, author or institution to get started.";
  get("summary-topics").textContent = topicsText;
  get("summary-places").textContent = placesText;
  get("summary-follows").textContent = followsText || "None yet";
  get("summary-journals").textContent = screening || "Off";
  get("summary-sentence").textContent = sentence;
  get("review-summary").textContent = sentence + (screening ? " " + screening + "." : "");
}

function renderChips(container, items, onRemove) {
  container.replaceChildren();
  for (const item of items) {
    const chip = document.createElement("span");
    chip.className = "follow-chip";
    const label = document.createElement("span");
    label.textContent = item.label;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "×";
    remove.setAttribute("aria-label", "Remove " + item.label);
    remove.addEventListener("click", () => onRemove(item));
    chip.append(label, remove);
    container.append(chip);
  }
}

function normalize(text) {
  return text.toLowerCase().normalize("NFD").replace(/\p{Mark}/gu, "").replace(/['’]/g, "");
}

function connectSearch({input, results, rows, status, more, noun, items, onChoose}) {
  const pageSize = 8;
  let shown = pageSize;

  function render() {
    const query = normalize(input.value.trim());
    const terms = query.split(/\s+/);
    const matches = query ? items().filter((item) => {
      const searchable = normalize([item.label, item.detail, item.aliases].join(" "));
      return terms.every((term) => searchable.includes(term));
    }) : [];
    matches.sort((first, second) => {
      const score = (item) => {
        const label = normalize(item.label);
        if (label === query || normalize(item.aliases || "").split(" ").includes(query)) return 0;
        return label.startsWith(query) ? 1 : 2;
      };
      return score(first) - score(second);
    });
    rows.replaceChildren();
    for (const item of matches.slice(0, shown)) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = item.label;
      const detail = document.createElement("small");
      detail.textContent = item.detail;
      button.append(detail);
      button.addEventListener("click", () => {
        if (onChoose(item) === false) return;
        const focusTarget = document.activeElement;
        input.value = "";
        render();
        if (focusTarget === button) input.focus();
      });
      rows.append(button);
    }
    results.hidden = !matches.length;
    if (more) more.hidden = matches.length <= shown;
    status.textContent = query
      ? (matches.length ? matches.length + (matches.length === 1 ? " match" : " matches") : "No matching " + noun + ".")
      : "";
  }

  input.addEventListener("input", () => {
    shown = pageSize;
    render();
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" && rows.firstElementChild) {
      event.preventDefault();
      rows.firstElementChild.focus();
    }
  });
  more?.addEventListener("click", () => {
    const previous = shown;
    shown += pageSize;
    render();
    rows.children[previous]?.focus();
  });
  return render;
}

const toggleTopics = get("toggle-topics");
const extraTopics = get("more-topics");
toggleTopics.addEventListener("click", () => {
  extraTopics.hidden = !extraTopics.hidden;
  toggleTopics.setAttribute("aria-expanded", String(!extraTopics.hidden));
  toggleTopics.textContent = extraTopics.hidden ? "Show more topics" : "Show fewer topics";
  if (!extraTopics.hidden) extraTopics.querySelector("input").focus();
});

const topicInputs = [];
for (const [index, [name, color]] of topics.entries()) {
  const label = document.createElement("label");
  label.className = "topic";
  if (color) label.style.setProperty("--topic", color);
  const input = document.createElement("input");
  input.type = "checkbox";
  input.value = name;
  const text = document.createElement("span");
  text.textContent = name;
  label.append(input, text);
  (index < 7 ? get("topic-list") : extraTopics).append(label);
  topicInputs.push(input);
  input.addEventListener("change", () => {
    get("topic-status").textContent = "";
    if (input.checked) {
      if (index === 0) topicSet.clear();
      else topicSet.delete("All topics");
      if (topicSet.size === 3) {
        get("topic-status").textContent = "Choose up to three topics. Remove a topic to add another.";
      } else {
        topicSet.add(name);
      }
    } else {
      topicSet.delete(name);
    }
    for (const option of topicInputs) option.checked = topicSet.has(option.value);
    renderSummary();
  });
}

const map = mountAlertsMap({
  onChange: (names) => { placeNames = names; renderSummary(); },
  renderChips,
});
connectSearch({
  input: get("place-search"), results: get("place-results"), rows: get("place-matches"),
  status: get("place-search-status"), more: get("more-places"), noun: "places",
  items: () => searchablePlaces, onChoose: map.browseTo,
});

function renderFollows() {
  renderChips(get("selected-follows"), followed, (item) => {
    followed.delete(item);
    renderFollows();
    get("follow-status").textContent = item.label + " removed.";
    get("follow-search").focus();
  });
  renderSummary();
}
connectSearch({
  input: get("follow-search"), results: get("suggestions"), rows: get("suggestions"),
  status: get("follow-status"), noun: "profiles", items: () => sampleProfiles.filter((item) => !followed.has(item)),
  onChoose: (item) => {
    if ([...followed].filter(({kind}) => kind === item.kind).length >= 10) {
      get("follow-status").textContent = "You can follow up to 10 of each profile type.";
      return false;
    }
    followed.add(item);
    renderFollows();
  },
});

function renderJournals() {
  renderChips(get("excluded-journals"), excluded, (item) => {
    excluded.delete(item);
    renderJournals();
    get("journal-status").textContent = item.label + " is eligible again.";
    get("journal-search").focus();
  });
  renderSummary();
}

const journalCatalog = new Map();
const refreshJournalSearch = connectSearch({
  input: get("journal-search"), results: get("journal-results"), rows: get("journal-matches"),
  status: get("journal-search-status"), more: get("more-journals"), noun: "journals",
  items: () => [...journalCatalog.values()].filter((item) => !excluded.has(item)),
  onChoose: (item) => {
    if (excluded.size >= 20) {
      get("journal-status").textContent = "You can exclude up to 20 journals. Remove an exclusion to add another.";
      return false;
    }
    excluded.add(item);
    renderJournals();
    get("journal-status").textContent = item.label + " excluded.";
  },
});

async function loadJournalCatalog() {
  const response = await fetch("../../site/data/california/journal_metrics.json");
  if (!response.ok) throw new Error("Journal catalog unavailable");
  for (const source of (await response.json()).journals) {
    if (source.type !== "journal" || !source.source_id || journalCatalog.has(source.source_id)) continue;
    const details = [];
    if (source.issn_l) details.push("ISSN " + source.issn_l);
    details.push("Citedness " + (source.two_yr_mean_citedness ?? "unavailable"));
    if (source.h_index != null) details.push("h-index " + source.h_index);
    journalCatalog.set(source.source_id, {
      label: source.name, detail: details.join(" · "), aliases: source.issn_l?.replace("-", "") || "",
    });
  }
  refreshJournalSearch();
}
loadJournalCatalog().catch(() => {
  get("journal-search").disabled = true;
  get("journal-search-status").textContent = "The sample journal catalog is unavailable.";
});

screen.addEventListener("change", () => {
  get("minimum-setting").hidden = !screen.checked;
  minimum.disabled = !screen.checked;
  renderSummary();
});
minimum.addEventListener("input", renderSummary);

const status = get("confirm-status");
const email = get("email");
function markStep(href) {
  for (const link of document.querySelectorAll(".stepnav")) {
    if (link.hash === href) link.setAttribute("aria-current", "step");
    else link.removeAttribute("aria-current");
  }
}
function showStatus(title, message) {
  status.querySelector("h3").textContent = title;
  status.querySelector("p").textContent = message;
  status.focus({preventScroll: true});
  get("confirmation").scrollIntoView();
  markStep("#confirmation");
}

get("subscribe-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (screen.checked && !minimum.reportValidity()) return;
  if (!event.currentTarget.reportValidity()) return;
  if (!topicSet.size && !placeNames.length && !followed.size) {
    get("choose-heading").focus();
    markStep("#chooser");
    return;
  }
  showStatus("Check your inbox to confirm", "In the live service, a confirmation link would be sent to " + email.value + ".");
});

get("review-choice").addEventListener("click", () => {
  get("choose-heading").focus({preventScroll: true});
  get("chooser").scrollIntoView();
  markStep("#chooser");
});
get("resend").addEventListener("click", () => showStatus("Resend confirmation", "The live service would resend the confirmation link to your address."));
get("edit-email").addEventListener("click", () => { email.focus(); markStep("#details"); });
get("settings-link").addEventListener("click", () => markStep("#chooser"));
get("unsubscribe-link").addEventListener("click", (event) => {
  event.preventDefault();
  showStatus("Unsubscribe preview", "The live service opens an unsubscribe page where you can stop weekly updates.");
});
for (const link of document.querySelectorAll(".stepnav, .topnav a, .entry .btn, .summarybox .btn")) {
  link.addEventListener("click", () => markStep(link.hash));
}

const excerpt = get("excerpt").textContent;
get("full-abstract").textContent = excerpt.replace(/…$/, ".") + " Paired sampling at tributaries and offshore stations may improve estimates of the timing and duration of these pulses. We recommend reporting recent rainfall alongside sample results so future surveys can compare similar conditions.";
get("read-more").addEventListener("click", (event) => {
  event.preventDefault();
  get("sample-abstract").hidden = false;
  get("sample-abstract-title").focus();
});
get("back-to-email").addEventListener("click", (event) => {
  event.preventDefault();
  get("sample-abstract").hidden = true;
  get("read-more").focus();
});

renderSummary();
