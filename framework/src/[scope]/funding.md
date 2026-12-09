---
title: Funding in ATLAS-SCOPE-NAME-TOKEN
---

<link rel="stylesheet" href="../components/scope_shell.css">
<link rel="stylesheet" href="../components/scope_module.css">

<div data-scope-shell="funding"></div>

<header class="atlas-page-head">
<p class="atlas-page-head__eyebrow">Funding</p>
<h1>Funding in ATLAS-SCOPE-NAME-TOKEN</h1>
<p class="atlas-page-head__lead">Funding sources and opportunities related to ATLAS-SCOPE-NAME-TOKEN.</p>
</header>

<section id="scope-module-content" aria-label="Funding sources"></section>

```js
import {ATLAS_REGIONS} from "../components/region_registry.js";
const scope = observable.params.scope;
if (!ATLAS_REGIONS.some((region) => region.slug === scope && region.templated && (region.modules || []).includes("funding"))) throw new Error(`Unknown scope: ${scope}`);
import {mountScopeShell} from "../components/scope_shell.js";
import {mountScopeModule} from "../components/scope_module.js";
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
mountScopeModule(document.querySelector("#scope-module-content"), "funding", scope);
```
