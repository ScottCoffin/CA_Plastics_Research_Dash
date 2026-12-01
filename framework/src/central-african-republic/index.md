---
title: Central African Republic · Plastiverse Live
toc: false
pager: false
---
<!-- EM-SCOPE-3 scope overview (docs/EVIDENCE_MAP_IA.md): the global top bar comes from observablehq.config.js,
     the scope bar and view tabs from components/scope_shell.js (data/global/regions.json), and the overview
     body from components/region_page.js (data/central-african-republic/region.json). Small scopes (under 50 works) show their
     works and authors here. Styles: components/region_page.css (.rg), components/scope_shell.css (.ss). -->

<link rel="stylesheet" href="../components/scope_shell.css">
<link rel="stylesheet" href="../components/region_page.css">

<div data-scope-shell="index"></div>
<div class="rg" id="rg-main">
<div class="rg-note-slot" data-region-note="index"></div>
<div data-updates-entry="region" hidden></div>
<div class="rg-root" id="rg-root"></div>
</div>

```js
import {mountRegion} from "../components/region_page.js";
import {mountRegionNote} from "../components/region_notes.js";
mountRegionNote(document.querySelector('[data-region-note="index"]'));
mountRegion(document.querySelector("#rg-root"), "central-african-republic").catch((error) => console.error("region:", error));
import {mountRegionUpdatesLink} from "../components/updates_entry.js";
mountRegionUpdatesLink(document.querySelector('[data-updates-entry="region"]'), "central-african-republic").catch((error) => console.error("updates:", error));
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"));
```
