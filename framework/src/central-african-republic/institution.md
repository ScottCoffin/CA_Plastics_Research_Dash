---
title: Central African Republic institution
---

<link rel="stylesheet" href="../components/scope_shell.css">
<div data-scope-shell="institution"></div>

<link rel="stylesheet" href="../components/ev_table.css">
<link rel="stylesheet" href="../components/institution.css">

<div class="rg-note-slot" data-region-note="institutions"></div>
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
```
