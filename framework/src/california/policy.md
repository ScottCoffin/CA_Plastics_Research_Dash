---
title: Policy
---

<link rel="stylesheet" href="../components/scope_shell.css">
<div data-scope-shell="policy"></div>

<header class="atlas-page-head">
<p class="atlas-page-head__eyebrow"><svg class="icon" viewBox="0 0 24 24" focusable="false" aria-hidden="true"><use href="#i-scale"></use></svg> Context</p>
<h1>Policy and regulation</h1>
<p class="atlas-page-head__lead">Reference information with outbound links; it makes no statement about implementation, enforcement or effectiveness.</p>
</header>

Terms used on this page. The Department of Toxic Substances Control (<abbr title="Department of Toxic Substances Control">DTSC</abbr>) runs the Safer Consumer Products program. The <abbr title="DTSC Safer Consumer Products list of chemicals that may be considered for regulation">Candidate Chemicals list</abbr> is that list of chemicals that may be considered for regulation. A <abbr title="A product–chemical combination that DTSC lists for regulation under Safer Consumer Products">Priority Product</abbr> is a product–chemical combination that DTSC lists for regulation under Safer Consumer Products. The <abbr title="DTSC's Priority Product Work Plan: the three-year list of product categories it will evaluate">Work Plan</abbr> is DTSC's Priority Product Work Plan, the three-year list of product categories it will evaluate. The Ocean Protection Council (<abbr title="Ocean Protection Council">OPC</abbr>) recommends 22 early actions in its statewide microplastics strategy. The OPC Solutions track at the end of this page lists each action, with a draft link to the matching Global Plastic Laws topic and a link to the Atlas.

<link rel="stylesheet" href="../components/policy.css">

## DTSC microplastics timeline

<div id="policy-timeline"></div>

## OPC Solutions track

<div id="policy-opc" class="opc-panel"></div>

```js
import {injectIconSprite} from "../components/shared/icons.js";
import {mountOpcActions, mountPolicy} from "../components/policy.js";
injectIconSprite();
mountPolicy();
mountOpcActions();
import {mountScopeShell} from "../components/scope_shell.js";
mountScopeShell(document.querySelector("[data-scope-shell]"));
```
