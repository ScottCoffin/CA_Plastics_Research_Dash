---
title: Glossary
head: '<meta name="robots" content="noindex, nofollow">'
---

<link rel="stylesheet" href="../components/scope_shell.css">

<div data-scope-shell="glossary"></div>

<header class="atlas-page-head">
<p class="atlas-page-head__eyebrow"><svg class="icon" viewBox="0 0 24 24" focusable="false" aria-hidden="true"><use href="#i-book"></use></svg> Reference</p>
<h1>Glossary</h1>
<p class="atlas-page-head__lead">The glossary is shared by every place. <a id="glossary-link" href="../glossary">Open the glossary</a>.</p>
</header>

```js
import {ATLAS_REGIONS} from "../components/region_registry.js";
const scope = observable.params.scope;
if (!ATLAS_REGIONS.some((region) => region.slug === scope && region.templated)) throw new Error(`Unknown scope: ${scope}`);
// Old links such as ./glossary#plastic-related keep their entry on the shared page.
const target = new URL("../glossary" + window.location.hash, window.location.href).href;
document.getElementById("glossary-link").href = target;
if (window.location.hash) window.location.replace(target);
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
```
