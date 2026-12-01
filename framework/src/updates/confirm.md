---
title: Confirm research updates · Plastiverse Live
sidebar: false
header: false
footer: false
toc: false
pager: false
head: |
  <meta name="referrer" content="no-referrer">
  <meta name="robots" content="noindex">
  <meta name="theme-color" content="#f6f8f9">
---

<!-- ALERTS-GLOBAL slice 4a: Confirm research updates. The page shell is static; components/updates.js draws the page.
     Styles: components/updates.css. No third-party resources on this page. -->

<link rel="stylesheet" href="../components/explore.css">
<link rel="stylesheet" href="../components/updates.css">
<style>@import url("../assets/region_shell.css");</style>

<div class="gx">
<a class="skip" href="#main">Skip to the content</a>
<header class="top">
  <a class="brand" href="../" aria-label="Plastiverse Live home"><svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g><line x1="20.60" y1="13.00" x2="23.40" y2="13.00"/><line x1="20.02" y1="15.91" x2="23.72" y2="17.44"/><line x1="18.37" y1="18.37" x2="20.35" y2="20.35"/><line x1="15.91" y1="20.02" x2="17.44" y2="23.72"/><line x1="13.00" y1="20.60" x2="13.00" y2="23.40"/><line x1="10.09" y1="20.02" x2="8.56" y2="23.72"/><line x1="7.63" y1="18.37" x2="5.65" y2="20.35"/><line x1="5.98" y1="15.91" x2="2.28" y2="17.44"/><line x1="5.40" y1="13.00" x2="2.60" y2="13.00"/><line x1="5.98" y1="10.09" x2="2.28" y2="8.56"/><line x1="7.63" y1="7.63" x2="5.65" y2="5.65"/><line x1="10.09" y1="5.98" x2="8.56" y2="2.28"/><line x1="13.00" y1="5.40" x2="13.00" y2="2.60"/><line x1="15.91" y1="5.98" x2="17.44" y2="2.28"/><line x1="18.37" y1="7.63" x2="20.35" y2="5.65"/><line x1="20.02" y1="10.09" x2="23.72" y2="8.56"/></g></svg><span class="wm" aria-hidden="true">PLASTIVERSE <b>LIVE</b></span></a>
  <nav class="nav" aria-label="Main">
    <a href="../explore">Explore the data</a>
    <a href="../ambassadors">Ambassadors</a>
    <a href="../groups">Community groups</a>
    <button type="button" class="btn keep" id="upd-regions-btn" aria-expanded="false" aria-controls="upd-regions-pop">Regions <svg width="10" height="7" viewBox="0 0 10 7" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5"/></svg></button>
    <a href="../methods">Methods</a>
    <a href="../about">About</a>
    <a class="btn solid keep" href="../updates">Get updates</a>
  </nav>
  <details class="gm-mobile-menu">
  <summary>Menu</summary>
  <div class="gm-mobile-links" aria-label="Site links">
    <a href="../explore">Explore the data</a>
    <a href="../groups">Community groups</a>
    <a href="../ambassadors">Ambassadors</a>
    <a href="../california/">California evidence map</a>
    <a href="../norway/">Norway profile</a>
    <a href="../methods">Methods</a>
    <a href="../about">About</a>
    <a href="../updates">Get updates</a>
  </div>
</details>
</header>
<div class="pop" id="upd-regions-pop" hidden style="right:var(--pv-gut);top:64px;position:fixed;width:min(420px, calc(100vw - 32px))">
  <div class="pop-h">Regional views <span>2 regions</span></div>
  <a class="opt live" href="../california/"><i class="sw live"></i><span>California<small>live evidence map view, daily build</small></span><span class="go">Open view</span></a>
  <a class="opt" href="../ambassadors"><i class="sw prep"></i><span>Norway<small>in preparation</small></span><span class="go quiet">Help build it</span></a>
  <a class="opt" href="../ambassadors"><i class="sw ask"></i><span>Your region<small>opens on request</small></span><span class="go quiet">Request</span></a>
  <p class="pop-note">Every country already has an automatic profile here. A regional view adds local researchers, monitoring, funding and policy.</p>
</div>
<div class="upd">
<div id="main" tabindex="-1">
<div class="upd-wrap upd-page" id="updates-app"><p class="upd-status" role="status">Checking your link.</p></div>
</div>
<footer class="upd-foot"><div class="upd-wrap"><p>Plastiverse Live research updates are based on OpenAlex records. Questions: theplastiverse@gmail.com</p></div></footer>
</div>
</div>

```js
import {mountConfirm, mountShellMenu} from "../components/updates.js";
mountShellMenu();
mountConfirm(document.querySelector("#updates-app")).catch((error) => console.error("updates confirm:", error));
```
