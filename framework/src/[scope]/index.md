---
title: ATLAS-SCOPE-NAME-TOKEN · Plastiverse Live
toc: false
pager: false
---
<!-- EM-SCOPE-3 scope overview (docs/EVIDENCE_MAP_IA.md): the global top bar comes from observablehq.config.js,
     the scope bar and view tabs from components/scope_shell.js (data/global/regions.json), and the overview
     body from components/region_page.js (data/scope/region.json). Small scopes (under 50 works) show their
     works and authors here. Styles: components/region_page.css (.rg), components/scope_shell.css (.ss). -->

<link rel="stylesheet" href="../components/scope_shell.css">
<link rel="stylesheet" href="../components/region_page.css">

<div data-scope-shell="index"></div>
<div class="rg" id="rg-main">
<div class="rg-note-slot" data-region-note="index"><p class="rg-note-wait" aria-hidden="true"><small>Data files for this region are served from data.plastiverse.live.</small></p></div>
<div data-updates-entry="region" hidden></div>
<div class="rg-root" id="rg-root"></div>
</div>

```js
import {ATLAS_REGIONS} from "../components/region_registry.js";
const scope = observable.params.scope;
if (!ATLAS_REGIONS.some((region) => region.slug === scope && region.templated)) throw new Error(`Unknown scope: ${scope}`);
import {mountRegion} from "../components/region_page.js";
import {mountRegionNote} from "../components/region_notes.js";
mountRegionNote(document.querySelector('[data-region-note="index"]'), scope);
mountRegion(document.querySelector("#rg-root"), scope).catch((error) => console.error("region:", error));
import {mountRegionUpdatesLink} from "../components/updates_entry.js";
mountRegionUpdatesLink(document.querySelector('[data-updates-entry="region"]'), scope).catch((error) => console.error("updates:", error));
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
```
