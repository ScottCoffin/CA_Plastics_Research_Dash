---
title: Funding in ATLAS-SCOPE-NAME-TOKEN
---

<link rel="stylesheet" href="../components/scope_shell.css">
<link rel="stylesheet" href="../components/scope_module.css">
<link rel="stylesheet" href="../components/funding.css">
<link rel="stylesheet" href="../components/funding_viz.css">
<div data-scope-shell="funding"></div>
<div id="funding-page"></div>

```js
import "../components/shared/topics.js";
import {ATLAS_REGIONS} from "../components/region_registry.js";
import {fundingScopeConfig, renderFundingMarkup} from "../components/funding_scope.js";
import {mountFunding} from "../components/funding.js";
import {mountScopeShell} from "../components/scope_shell.js";
import {mountScopeModule} from "../components/scope_module.js";
import {initTooltips} from "../components/shared/tooltip.js";
const scope = observable.params.scope;
if (!ATLAS_REGIONS.some((region) => region.slug === scope && region.templated)) throw new Error(`Unknown scope: ${scope}`);
const config = fundingScopeConfig(scope);
document.querySelector("#funding-page").innerHTML = renderFundingMarkup(scope);
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
if (config.hasAwards) {
  initTooltips(document);
  mountFunding(document.querySelector("#funding-root"), {scope});
  if (config.hasFundingModule) {
    const entry = ATLAS_REGIONS.find((region) => region.slug === scope);
    if ((entry.modules || []).includes("funding")) mountScopeModule(document.querySelector("#scope-module-content"), "funding", scope);
  }
} else {
  mountScopeModule(document.querySelector("#scope-module-content"), "funding", scope);
}
```
