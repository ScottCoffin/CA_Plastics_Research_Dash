---
title: Funding
---

<link rel="stylesheet" href="../components/scope_shell.css">
<div data-scope-shell="funding"></div>
<link rel="stylesheet" href="../components/funding.css">
<link rel="stylesheet" href="../components/funding_viz.css">

<div id="funding-page"></div>

```js
import "../components/shared/topics.js";
import {fundingScopeConfig, renderFundingMarkup} from "../components/funding_scope.js";
import {mountFunding} from "../components/funding.js";
import {initTooltips} from "../components/shared/tooltip.js";
import {mountScopeShell} from "../components/scope_shell.js";
const scope = "california";
document.querySelector("#funding-page").innerHTML = renderFundingMarkup(scope);
initTooltips(document);
mountFunding(document.querySelector("#funding-root"), {scope});
mountScopeShell(document.querySelector("[data-scope-shell]"), scope);
```
