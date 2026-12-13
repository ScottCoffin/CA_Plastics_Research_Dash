---
title: Search
head: '<meta name="robots" content="noindex, nofollow">'
---

<link rel="stylesheet" href="../components/scope_shell.css">
<div data-scope-shell="search"></div>

<header class="atlas-page-head">
  <p class="atlas-page-head__eyebrow">Search</p>
  <h1>Search regional research</h1>
  <p class="atlas-page-head__lead">Search ATLAS-SCOPE-NAME-TOKEN authors, institutions, and topic tags in the regional research export.</p>
</header>
<div class="rg-note-slot" data-region-note="search"><p class="rg-note-wait" aria-hidden="true"><small>Data files for this region are served from data.plastiverse.live.</small></p></div>

<form class="site-search-page__form" action="./search" method="get" role="search" aria-label="Search ATLAS-SCOPE-NAME-TOKEN research" data-atlas-search-page>
  <label for="site-search-page-input">Search for a name, place, topic or term</label>
  <div class="site-search-page__field">
    <input id="site-search-page-input" name="q" type="search" autocomplete="off" placeholder="e.g. microplastics, author, institution">
    <button type="submit">Search</button>
  </div>
</form>

<p class="site-search-page__status" role="status" aria-live="polite" data-atlas-search-status>Search ATLAS-SCOPE-NAME-TOKEN authors, institutions, and topics.</p>

<div class="site-search-page__results" data-atlas-search-results></div>

<noscript>

Search results need JavaScript. Browse [Authors](./authors) and [Institutions](./institutions) without search.

</noscript>

```js
import {ATLAS_REGIONS} from "../components/region_registry.js";
const scope = observable.params.scope;
if (!ATLAS_REGIONS.some((region) => region.slug === scope && region.templated)) throw new Error(`Unknown scope: ${scope}`);
import {mountRegionNote} from "../components/region_notes.js";
mountRegionNote(document.querySelector('[data-region-note="search"]'), scope);
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
```
