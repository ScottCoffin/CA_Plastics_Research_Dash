---
title: Overview
---

<link rel="stylesheet" href="../components/scope_shell.css">
<div data-scope-shell="index"></div>

<link rel="stylesheet" href="../components/overview.css">

<div class="atlas-overview">
<section class="overview-hero" aria-labelledby="overview-title">
    <div class="overview-hero__grid">
      <div class="overview-hero__copy">
        <h1 class="overview-title" id="overview-title">California plastics research, in four parts.</h1>
        <p class="overview-lead">Who studies plastics in California, what is monitored, what is funded, and what has been published. Rebuilt from open sources every day.</p>
        <p class="overview-added" id="overview-added" role="status" hidden></p>
        <nav class="overview-doors" aria-label="Start with a California research topic">
          <a class="overview-door" data-plane="people" href="./authors"><span class="overview-door__swatch" aria-hidden="true"></span><span class="overview-door__task">Find authors</span><span class="overview-door__count" data-count-group><span data-count="authors" data-suffix=" authors"></span></span></a>
          <a class="overview-door" data-plane="water" href="./monitoring"><span class="overview-door__swatch" aria-hidden="true"></span><span class="overview-door__task">Check monitoring data</span><span class="overview-door__count" data-count-group><span data-count="monitoring_samples" data-suffix=" samples"></span></span></a>
          <a class="overview-door" data-plane="money" href="./funding"><span class="overview-door__swatch" aria-hidden="true"></span><span class="overview-door__task">See funding</span><span class="overview-door__count" data-count-group><span data-count="awards" data-suffix=" awards"></span></span></a>
          <a class="overview-door" data-plane="evidence" href="./evidence"><span class="overview-door__swatch" aria-hidden="true"></span><span class="overview-door__task">Explore the evidence</span><span class="overview-door__count" data-count-group><span data-count="plastic_works" data-suffix=" works"></span></span></a>
        </nav>
        <form class="overview-search" action="./search" method="get" role="search" aria-label="Search from the California overview" data-atlas-site-search>
          <label class="visually-hidden" for="overview-q">Search the whole Atlas</label>
          <span class="overview-caps" aria-hidden="true">Or search the whole Atlas</span>
          <div class="overview-search__field"><input id="overview-q" type="search" name="q" placeholder="Authors, topics, places" autocomplete="off"><button type="submit">Search</button></div>
        </form>
        <div data-updates-entry="region" hidden></div>
      </div>
      <figure class="overview-figure" id="overview-figure" aria-label="Linked map of California research topics: authors, monitoring, funding and evidence">
        <svg viewBox="-470 -575 1010 1090" role="group" aria-labelledby="overview-fig-title">
          <title id="overview-fig-title">California research topics</title>
          <defs><clipPath id="overview-ca"><path d="M469,474L492,458L469,407L486,379L488,336L523,299L501,280L478,221L0,-221L0,-553L-375,-553L-379,-528L-361,-490L-376,-416L-369,-427L-363,-425L-392,-381L-343,-313L-331,-212L-278,-160L-252,-121L-266,-137L-269,-110L-225,-90L-213,-128L-189,-115L-150,-127L-158,-115L-149,-121L-143,-122L-132,-116L-129,-111L-150,-112L-210,-112L-181,-51L-211,-67L-214,-90L-224,-59L-208,-13L-160,18L-157,31L-176,46L-169,77L-79,173L-78,196L-57,206L-57,269L-40,283L39,286L77,321L132,329L141,360L167,360L221,405L256,494L469,474Z"/></clipPath></defs>
          <g class="overview-piece" data-plane="water"><g clip-path="url(#overview-ca)"><a href="./monitoring" tabindex="-1" aria-hidden="true"><polygon class="overview-plane" data-plane="water" points="-470,-575 560,-575 560,-150 -470,-150"/></a></g></g>
          <g class="overview-piece" data-plane="people"><g clip-path="url(#overview-ca)"><a href="./authors" tabindex="-1" aria-hidden="true"><polygon class="overview-plane" data-plane="people" points="-470,-150 70,-150 -70,205 -470,205"/></a></g></g>
          <g class="overview-piece" data-plane="money"><g clip-path="url(#overview-ca)"><a href="./funding" tabindex="-1" aria-hidden="true"><polygon class="overview-plane" data-plane="money" points="70,-150 560,-150 560,250 -70,205"/></a></g></g>
          <g class="overview-piece" data-plane="evidence"><g clip-path="url(#overview-ca)"><a href="./evidence" tabindex="-1" aria-hidden="true"><polygon class="overview-plane" data-plane="evidence" points="-470,205 -70,205 560,250 560,520 -470,520"/></a></g></g>
        </svg>
        <figcaption class="overview-caps">32.5° to 42° N</figcaption>
      </figure>
    </div>
  </section>
  <div class="overview-tasks">
<section class="overview-task" id="people" aria-labelledby="people-h">
      <div><h2 id="people-h">Find authors</h2><p>Search California-affiliated authors by topic, institution and output, and see who publishes with whom. Profiles are built from OpenAlex and ROR records.</p></div>
      <div><ul class="overview-facts"><li data-count-group><b data-count="authors"></b><span>authors</span></li><li data-count-group><b data-count="network_experts"></b><span>authors in the network, <span data-count="network_links"></span> links</span></li><li data-count-group><b data-count="california_institutions"></b><span>California institutions</span></li></ul><div class="overview-go"><a href="./authors">Authors</a><a href="./network">Collaboration network</a><a href="./institutions">Institutions</a></div></div>
    </section>
<section class="overview-task" id="water" aria-labelledby="water-h">
      <div><h2 id="water-h">Check monitoring data</h2><p>Browse public plastic samples from California waters on a map, with each source's licence and citation. Samples describe individual sites; they do not establish statewide coverage.</p></div>
      <div><ul class="overview-facts"><li data-count-group><b data-count="monitoring_samples"></b><span>sample observations</span></li><li data-count-group><b data-count="monitoring_sources"></b><span>verified sources</span></li></ul><div class="overview-go"><a href="./monitoring">Monitoring map</a></div></div>
    </section>
<section class="overview-task" id="money" aria-labelledby="money-h">
      <div><h2 id="money-h">See funding</h2><p>Browse plastic-related grants and awards connected to California, and open funding calls, drawn from public grant databases.</p></div>
      <div><ul class="overview-facts"><li data-count-group><b data-count="awards"></b><span>plastic-related awards</span></li></ul><div class="overview-go"><a href="./funding">Funding</a></div></div>
    </section>
<section class="overview-task" id="evidence" aria-labelledby="evidence-h">
      <div><h2 id="evidence-h">Explore the evidence</h2><p>Filter published plastic-related works by topic, year and sector, see trends and a topic heatmap, and follow the DTSC microplastics regulatory timeline. Topic tags come from keyword rules and are provisional.</p></div>
      <div><ul class="overview-facts"><li data-count-group><b data-count="plastic_works"></b><span>plastic-related works</span></li></ul><div class="overview-go"><a href="./evidence">Evidence map</a><a href="./policy">Policy</a><a href="./resources">Related resources</a></div></div>
    </section>
</div>
<section class="overview-engine" aria-labelledby="overview-engine-title">
    <div class="overview-engine__head">
      <h2 class="overview-engine__title" id="overview-engine-title">How this atlas is built</h2>
      <p class="overview-engine__lead">The Atlas is rebuilt every morning from open catalogues. It tracks plastics and microplastics research with at least one California-affiliated author: journal articles and reviews, conference papers and abstracts, preprints, theses and dissertations, book chapters, reports and datasets. It also tracks the researchers, institutions, monitoring data and funding around that work.</p>
      <p class="overview-engine__types" data-count-group hidden><span data-count="type_summary"></span></p>
    </div>
    <ol class="overview-pipeline">
      <li class="overview-pipe"><h3>Gather</h3><p>A reviewed search of titles and abstracts runs against <a href="https://openalex.org/" target="_blank" rel="noreferrer">OpenAlex</a>, an open index of scholarly works, authors and institutions. Records found through researchers' ORCID profiles, the University of California's eScholarship repository and DataCite are added, and recall is checked against Europe PMC.</p><p class="overview-pipe__also">Funding: NIH RePORTER, NSF awards, USAspending.gov, California Sea Grant, the Ocean Protection Council and State Water Board grants. Monitoring: rights-cleared sample datasets.</p></li>
      <li class="overview-pipe"><h3>Screen</h3><p>A work stays only if an author is tied to California: by a registered California institution, by the affiliation text itself, or by the author's recent California record. Keyword rules then decide whether plastic is central to the work. Uncertain cases get a second, language-model read, and the maintainer's review decisions override both.</p></li>
      <li class="overview-pipe"><h3>Classify and link</h3><p>Keyword rules tag each work with topics (such as monitoring, toxicity, wastewater or human health) and a study type; these tags are provisional. Authors are matched to institutions through the ROR registry, duplicate profiles are merged, and co-authorship becomes the collaboration network.</p></li>
      <li class="overview-pipe"><h3>Publish</h3><p>The build writes plain JSON and Parquet files and redeploys this static site. Nothing in your browser queries a server. Releases are archived on Zenodo with a citable DOI, and the <a href="./about#how-works-are-screened">About page</a> shows the full screening flow.</p></li>
    </ol>
  </section>
<section class="overview-clock" aria-labelledby="overview-clock-title">
    <div class="overview-clock__inner">
      <h2 class="overview-clock__title" id="overview-clock-title">How the Atlas stays current</h2>
      <p class="overview-clock__text">Scheduled GitHub Actions jobs run in a two-hour window each morning, UTC (about 2 to 4 a.m. in California in winter). Times below are drawn to scale.</p>
      <div class="overview-chart" tabindex="0" role="region" aria-label="Scheduled jobs, drawn to scale"><div class="overview-chart__frame" id="overview-chart"></div></div>
      <div class="overview-notes">
        <div><h3>Static by design</h3><p>No server or database. Data ship as versioned JSON and Parquet files beside the pages.</p></div>
        <div><h3>Open methods</h3><p>Code, queries and decisions are public on GitHub. <a href="./about">Read the methods</a>. Terms are defined in the <a href="./glossary">glossary</a>.</p></div>
        <div><h3>Every number has a source</h3><p>Counts on this page come from the latest Atlas snapshot.</p><p class="stat-note" data-stat-note="Authors" hidden></p><p class="stat-note" data-stat-note="California institutions" hidden></p><p class="overview-refresh" id="overview-refresh" aria-live="polite">Loading snapshot refresh time…</p></div>
      </div>
    </div>
  </section>
</div>

```js
import {loadJson, aboutViewModel, formatCount} from "../components/atlas.js";
import {addedLine, countAddedByDay} from "../components/ev_table_model.js";
const metadata = await loadJson("build_metadata.json");
const snapshot = aboutViewModel(metadata, null);
const statRows = new Map(snapshot.stats.map((row) => [row.label, row]));
const metadataCounts = metadata?.counts ?? {};
const countText = (text) => (text && text !== "Unavailable" ? text : null);
const counts = new Map([
  ["authors", countText(statRows.get("Authors")?.value)],
  ["california_institutions", countText(statRows.get("California institutions")?.value)],
  ...["awards", "monitoring_samples", "monitoring_sources", "network_experts", "network_links", "plastic_works"]
    .map((key) => [key, countText(formatCount(metadataCounts[key]))]),
  ["type_summary", typeSummary(metadata?.flow?.by_type)],
]);
function typeSummary(byType) {
  const names = {article: "articles", review: "reviews", "conference-paper": "conference papers", preprint: "preprints",
    "book-chapter": "book chapters", "conference-abstract": "conference abstracts", dataset: "datasets",
    dissertation: "theses and dissertations", report: "reports", book: "books"};
  const counted = Object.entries(byType ?? {}).filter(([, n]) => n > 0);
  const rows = counted.filter(([type]) => Object.hasOwn(names, type)).sort((a, b) => b[1] - a[1]);
  const other = counted.filter(([type]) => !Object.hasOwn(names, type)).reduce((sum, [, n]) => sum + n, 0);
  const parts = rows.map(([type, n]) => `${formatCount(n)} ${names[type]}`);
  if (other > 0) parts.push(`${formatCount(other)} ${other === 1 ? "work" : "works"} of other types`);
  return parts.length ? `Now, all published works: ${parts.join(" · ")}.` : null;
}
// Works added to the map in the last 14 days (aggregates.json added_by_day); the link opens the table with the New chip on.
const addedByDay = (await loadJson("aggregates.json", {optional: true}).catch(() => null))?.added_by_day;
if (addedByDay && typeof addedByDay === "object") {
  const line = addedLine(countAddedByDay(addedByDay, new Date()));
  const host = document.querySelector("#overview-added");
  host.textContent = `${line.text} `;
  if (line.linked) {
    const link = document.createElement("a");
    link.href = "./evidence#new=1";
    link.textContent = "Show them";
    host.append(link);
  }
  host.hidden = false;
}
for (const group of document.querySelectorAll("[data-count-group]")) {
  const pieces = [...group.querySelectorAll("[data-count]")];
  const values = pieces.map((node) => counts.get(node.dataset.count) ?? null);
  const ready = values.every(Boolean);
  group.hidden = !ready;
  if (ready) pieces.forEach((node, i) => { node.textContent = `${values[i]}${node.dataset.suffix ?? ""}`; });
}
for (const note of document.querySelectorAll("[data-stat-note]")) {
  const row = statRows.get(note.dataset.statNote);
  const shown = Boolean(countText(row?.value));
  note.textContent = shown ? row.note : "";
  note.hidden = !shown;
}
const refreshHost = document.querySelector("#overview-refresh");
if (snapshot.refreshDisplay && snapshot.refreshIso) {
  refreshHost.replaceChildren(html`Last refresh: <time datetime=${snapshot.refreshIso}>${snapshot.refreshDisplay}</time>`);
} else {
  refreshHost.textContent = snapshot.refreshText;
}
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"));
```

```js
(() => {
  const figure = document.getElementById("overview-figure");
  const doors = [...document.querySelectorAll(".overview-door")];
  const planes = [...document.querySelectorAll(".overview-plane")];
  if (!figure || !doors.length || !planes.length) return;
  const light = (key) => {
    figure.classList.toggle("has-lit", Boolean(key));
    planes.forEach((plane) => plane.classList.toggle("is-lit", plane.dataset.plane === key));
    doors.forEach((door) => door.classList.toggle("is-lit", door.dataset.plane === key));
  };
  for (const element of [...doors, ...planes]) {
    element.addEventListener("mouseenter", () => light(element.dataset.plane));
    element.addEventListener("mouseleave", () => light(null));
    element.addEventListener("focus", () => light(element.dataset.plane));
    element.addEventListener("blur", () => light(null));
  }
})();
```

```js
(() => {
  const host = document.getElementById("overview-chart");
  const W = 1000, H = 260, L = 20, R = 20, t0 = 9 * 60 + 30, t1 = 12 * 60;
  const x = (m) => L + ((m - t0) / (t1 - t0)) * (W - L - R);
  const axisY = 150;
  const jobs = [
    {m: 9 * 60 + 42, label: "Keepalive", sub: "monthly, 1st", shape: "sq", c: "var(--pv-line)", up: true},
    {m: 10 * 60 + 15, label: "Build and deploy", sub: "daily 10:15", shape: "sq", c: "var(--pv-coral)", up: true, dx: -6},
    {m: 10 * 60 + 17, label: "Daily ingest from OpenAlex", sub: "daily 10:17", shape: "dot", c: "var(--pv-gold)", up: false},
    {m: 10 * 60 + 31, label: "Source watch", sub: "Mondays 10:31", shape: "tri", c: "var(--pv-slate-2)", up: true, dx: 70},
    {m: 11 * 60 + 47, label: "Watchdog", sub: "daily 11:47", shape: "dot", c: "var(--pv-on-dark)", up: false},
  ];
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="overview-chart-title"><title id="overview-chart-title">Scheduled jobs between 09:30 and 12:00 UTC</title>`;
  svg += `<line x1="${L}" x2="${W - R}" y1="${axisY}" y2="${axisY}" class="overview-chart__axis"/>`;
  for (let m = t0; m <= t1; m += 15) {
    const major = m % 30 === 0;
    svg += `<line x1="${x(m)}" x2="${x(m)}" y1="${axisY}" y2="${axisY + (major ? 12 : 6)}" class="overview-chart__tick"/>`;
    if (major) {
      const hh = String(Math.floor(m / 60)).padStart(2, "0"), mm = String(m % 60).padStart(2, "0");
      svg += `<text x="${x(m)}" y="${axisY + 32}" text-anchor="middle" class="overview-chart__label">${hh}:${mm}</text>`;
    }
  }
  jobs.forEach((job, index) => {
    const cx = x(job.m), ly = job.up ? 40 : 238, my = axisY, tx = cx + (job.dx || 0);
    svg += `<line x1="${cx}" x2="${cx}" y1="${my}" y2="${job.up ? ly + 14 : ly - 34}" class="overview-chart__stem overview-chart__mark-${index}"/>`;
    if (job.shape === "sq") svg += `<rect x="${cx - 8}" y="${my - 8}" width="16" height="16" class="overview-chart__shape overview-chart__mark-${index}"/>`;
    else if (job.shape === "tri") svg += `<polygon points="${cx},${my - 10} ${cx + 10},${my + 8} ${cx - 10},${my + 8}" class="overview-chart__shape overview-chart__mark-${index}"/>`;
    else svg += `<circle cx="${cx}" cy="${my}" r="9" class="overview-chart__shape overview-chart__mark-${index}"/>`;
    const anchor = job.m > 11 * 60 ? "end" : "start", ax = anchor === "end" ? cx + 4 : tx;
    svg += `<text x="${ax}" y="${job.up ? ly - 6 : ly - 14}" text-anchor="${anchor}" class="overview-chart__job">${job.label}</text>`;
    svg += `<text x="${ax}" y="${job.up ? ly + 12 : ly + 4}" text-anchor="${anchor}" class="overview-chart__sub">${job.sub}</text>`;
  });
  host.innerHTML = `${svg}</svg>`;
})();
```

```js
import {mountRegionUpdatesLink} from "../components/updates_entry.js";
mountRegionUpdatesLink(document.querySelector('[data-updates-entry="region"]'), "california").catch((error) => console.error("updates:", error));
```
