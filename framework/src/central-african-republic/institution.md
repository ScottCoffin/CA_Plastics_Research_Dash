---
title: Central African Republic institution
---

<link rel="stylesheet" href="../components/scope_shell.css">
<div data-scope-shell="institution"></div>

<link rel="stylesheet" href="../components/ev_table.css">
<link rel="stylesheet" href="../components/institution.css">

<div class="rg-note-slot" data-region-note="institutions"></div>
<div data-updates-entry="institution" hidden></div>
<div id="institution-root" class="institution-page">
<p class="result-count" role="status" aria-live="polite">Loading institution…</p>
</div>

```js
import {mountInstitution} from "../components/institution.js";
import {mountRegionNote} from "../components/region_notes.js";
mountRegionNote(document.querySelector('[data-region-note="institutions"]'));
mountInstitution();
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"));
import {parseInstitutionHash} from "../components/institution_model.js";
import {cleanInstitutionId, fillUpdatesSlot, updatesBlockHtml} from "../components/updates_entry.js";
const updatesSlot = document.querySelector('[data-updates-entry="institution"]');
const paintInstitutionUpdates = () => {
  const instId = cleanInstitutionId(parseInstitutionHash(location.hash).instId);
  fillUpdatesSlot(updatesSlot, instId ? updatesBlockHtml("Get new work from this institution by email.", "Follow this institution", {institutions: [instId]}, {className: "institution-updates", linkClass: "atlas-btn"}) : "");
};
paintInstitutionUpdates();
window.addEventListener("hashchange", paintInstitutionUpdates);
```
