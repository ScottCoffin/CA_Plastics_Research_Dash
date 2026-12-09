---
title: Related resources in ATLAS-SCOPE-NAME-TOKEN
---

<link rel="stylesheet" href="../components/scope_shell.css">
<link rel="stylesheet" href="../components/scope_module.css">

<div data-scope-shell="resources"></div>

<header class="atlas-page-head">
<p class="atlas-page-head__eyebrow">Related resources</p>
<h1>Related resources in ATLAS-SCOPE-NAME-TOKEN</h1>
<p class="atlas-page-head__lead">Related resources for ATLAS-SCOPE-NAME-TOKEN.</p>
</header>

<section id="scope-module-content" aria-label="Related resources"></section>

```js
import {ATLAS_REGIONS} from "../components/region_registry.js";
const scope = observable.params.scope;
if (!ATLAS_REGIONS.some((region) => region.slug === scope && region.templated && (region.modules || []).includes("resources"))) throw new Error(`Unknown scope: ${scope}`);
import {mountScopeShell} from "../components/scope_shell.js";
import {mountScopeModule} from "../components/scope_module.js";
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
mountScopeModule(document.querySelector("#scope-module-content"), "resources", scope);
```
