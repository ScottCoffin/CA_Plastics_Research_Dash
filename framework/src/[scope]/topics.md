---
title: Topics
---

<link rel="stylesheet" href="../components/scope_shell.css">
<div data-scope-shell="topics"></div>

<header class="atlas-page-head">
<h1>Topic evolution in ATLAS-SCOPE-NAME-TOKEN</h1>
<p class="atlas-page-head__lead">Yearly counts and shares for provisional topic tags on unscreened ATLAS-SCOPE-NAME-TOKEN works. These are OpenAlex query hits, not a screened or ranked set of research from ATLAS-SCOPE-NAME-TOKEN.</p>
</header>
<div class="rg-note-slot" data-region-note="topics"><p class="rg-note-wait" aria-hidden="true"><small>Data files for this region are served from data.plastiverse.live.</small></p></div>

<link rel="stylesheet" href="../components/topics_page.css">

## What this is and is not

- Topic tags are **provisional domain labels**. Regional relevance has not been screened and no regional tag has been validated against human-labelled gold data.
- Figures are **counts and shares of unscreened ATLAS-SCOPE-NAME-TOKEN works** by publication year. They are not a measure of importance.
- A rule-only rising-share screen uses a volume threshold and leave-one-institution-out checks. Owner/model sensitivity variants and gold-label accuracy are unavailable. Flags have no correction for multiple testing and are prompts for review, not confirmed findings.
- Analytic lenses are not computed for this region.

Accuracy states are indicative only: no ATLAS-SCOPE-NAME-TOKEN gold labels are available. Fewer than 10 works in complete years is marked insufficient data; other tags are experimental.

<section class="tp-content" aria-label="Topic data">
<div id="topics-root" class="tp">
<p class="tp-status">Loading the topic series.</p>
</div>
</section>

```js
import {ATLAS_REGIONS} from "../components/region_registry.js";
const scope = observable.params.scope;
if (!ATLAS_REGIONS.some((region) => region.slug === scope && region.templated)) throw new Error(`Unknown scope: ${scope}`);
import {loadJson, regionFileUrl} from "../components/atlas.js";
import {mountRegionTopics} from "../components/region_topics_page.js";
import {mountRegionNote} from "../components/region_notes.js";
mountRegionNote(document.querySelector('[data-region-note="topics"]'), scope);
const root = document.getElementById("topics-root");
// A scope lists Topics in its registry views only once its works carry topic tags.
const views = ATLAS_REGIONS.find((region) => region.slug === scope)?.views;
if (Array.isArray(views) && !views.includes("topics")) {
  root.innerHTML = '<p class="tp-status">Topic trends are not available for this scope yet. See <a href="./evidence">works and evidence</a>.</p>';
} else {
  await mountRegionTopics(root, {
    series: () => loadJson("topics_timeseries.json", {url: (file) => regionFileUrl(scope, file)}),
    bursts: () => loadJson("topic_bursts.json", {url: (file) => regionFileUrl(scope, file)}),
    Plot,
  });
}
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
```

Browse [ATLAS-SCOPE-NAME-TOKEN authors](./authors), [institutions](./institutions), or [works and evidence](./evidence). Use [regional search](./search) to find a topic or author.
