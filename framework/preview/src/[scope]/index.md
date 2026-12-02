---
title: Scope overview · Plastiverse Live
toc: false
pager: false
---
<!-- Local owner preview of the parameterised scope overview. -->

<link rel="stylesheet" href="../components/scope_shell.css">
<link rel="stylesheet" href="../components/region_page.css">

<div data-scope-shell="index"></div>
<div class="rg" id="rg-main">
<div class="rg-note-slot" data-region-note="index"></div>
<div data-updates-entry="region" hidden></div>
<div class="rg-root" id="rg-root"></div>
</div>

```js
import {loadRegistry, mountScopeShell} from "../components/scope_shell.js";
import {mountRegion} from "../components/region_page.js";
import {mountRegionNote} from "../components/region_notes.js";
import {mountRegionUpdatesLink} from "../components/updates_entry.js";
const scope = observable.params.scope;
const registry = await loadRegistry();
const entry = registry.find((region) => region.slug === scope);
if (!entry) throw new Error(`Unknown preview scope: ${scope}`);
document.title = `${entry.name} · Plastiverse Live`;
if (entry.kind === "country") {
  mountRegionNote(document.querySelector('[data-region-note="index"]'), scope);
}
mountRegion(document.querySelector("#rg-root"), scope, {
  loadInstitutionIds: scope !== "africa" && scope !== "world",
}).catch((error) => console.error("region:", error));
mountRegionUpdatesLink(document.querySelector('[data-updates-entry="region"]'), scope).catch((error) => console.error("updates:", error));
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
```
