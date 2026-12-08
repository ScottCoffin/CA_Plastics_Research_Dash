---
title: About ATLAS-SCOPE-NAME-TOKEN data
---

<link rel="stylesheet" href="../components/scope_shell.css">

<div data-scope-shell="about"></div>

<header class="atlas-page-head">
<p class="atlas-page-head__eyebrow"><svg class="icon" viewBox="0 0 24 24" focusable="false" aria-hidden="true"><use href="#i-info"></use></svg> Reference</p>
<h1>About ATLAS-SCOPE-NAME-TOKEN data</h1>
<p class="atlas-page-head__lead">Every place on the evidence map is described by the same pages. This page keeps old links working.</p>
</header>

<ul>
<li><a href="./">About this place's data</a>: coverage, local partners and ambassadors, and known gaps for ATLAS-SCOPE-NAME-TOKEN, on its Overview.</li>
<li><a href="../about">About Plastiverse Live</a>: what the evidence map is, where the data come from, how to cite and reuse it.</li>
<li><a href="../methods">Methods</a>: how works are found and screened, how places, topics, authors and institutions are assigned, and the limits.</li>
<li><a href="../glossary">Glossary</a>: plain-language meanings of every term used on these pages.</li>
<li><a href="../ambassadors">Help build the ATLAS-SCOPE-NAME-TOKEN page</a>.</li>
</ul>

<h2 id="how-to-cite">How to cite</h2>

<p>Coffin, S. <cite>Plastiverse Live: a living evidence map of plastics research</cite> [Data set and software]. Zenodo, concept DOI <a href="https://doi.org/10.5281/zenodo.24124016" rel="noreferrer">10.5281/zenodo.24124016</a>. Full citation and licences are on <a href="../about#how-to-cite">About Plastiverse Live</a>.</p>

```js
import {ATLAS_REGIONS} from "../components/region_registry.js";
const scope = observable.params.scope;
if (!ATLAS_REGIONS.some((region) => region.slug === scope && region.templated)) throw new Error(`Unknown scope: ${scope}`);
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
```
