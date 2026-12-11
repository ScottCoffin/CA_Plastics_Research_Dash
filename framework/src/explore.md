---
title: Explore the data · Plastiverse Live
sidebar: false
header: false
footer: false
toc: false
pager: false
head: |
  <style>
  </style>
  <meta name="theme-color" content="#000000">
---

<!-- GA-2b: /explore, the approved GA-1 prototype (.impeccable/sketches/global_app.html) ported to Framework.
     Markup below is static; components/explore.js fills the scope bar, statement, tabs and panels.
     Styles: components/explore.css. Data: data/global/explore.json (fetched at runtime). -->

<link rel="stylesheet" href="./components/explore.css">
<link rel="stylesheet" id="graph-viewer-css-resource" href="./components/graph_viewer.css" disabled>
<style>@import url("./assets/region_shell.css");</style>

<div class="gx">
<a class="skip" href="#main">Skip to the data</a>
<header class="top">
  <a class="brand" href="./" aria-label="Plastiverse Live home"><svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g><line x1="20.60" y1="13.00" x2="23.40" y2="13.00"/><line x1="20.02" y1="15.91" x2="23.72" y2="17.44"/><line x1="18.37" y1="18.37" x2="20.35" y2="20.35"/><line x1="15.91" y1="20.02" x2="17.44" y2="23.72"/><line x1="13.00" y1="20.60" x2="13.00" y2="23.40"/><line x1="10.09" y1="20.02" x2="8.56" y2="23.72"/><line x1="7.63" y1="18.37" x2="5.65" y2="20.35"/><line x1="5.98" y1="15.91" x2="2.28" y2="17.44"/><line x1="5.40" y1="13.00" x2="2.60" y2="13.00"/><line x1="5.98" y1="10.09" x2="2.28" y2="8.56"/><line x1="7.63" y1="7.63" x2="5.65" y2="5.65"/><line x1="10.09" y1="5.98" x2="8.56" y2="2.28"/><line x1="13.00" y1="5.40" x2="13.00" y2="2.60"/><line x1="15.91" y1="5.98" x2="17.44" y2="2.28"/><line x1="18.37" y1="7.63" x2="20.35" y2="5.65"/><line x1="20.02" y1="10.09" x2="23.72" y2="8.56"/></g></svg><span class="wm" aria-hidden="true">PLASTIVERSE <b>LIVE</b></span></a>
  <nav class="nav" aria-label="Main">
    <a href="./explore" aria-current="page">Explore the data</a>
    <a href="./ambassadors">Ambassadors</a>
    <a href="./groups">Community groups</a>
    <button type="button" class="btn keep" id="regions-btn" aria-expanded="false" aria-controls="regions-pop">Regions <svg width="10" height="7" viewBox="0 0 10 7" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5"/></svg></button>
    <a href="./methods">Methods</a>
    <a href="./about">About</a>
    <a class="btn solid keep" href="./updates">Get updates</a>
  </nav>
  <details class="gm-mobile-menu">
  <summary>Menu</summary>
  <nav class="gm-mobile-links" aria-label="Site">
    <a href="./explore" aria-current="page">Explore the data</a>
    <a href="./groups">Community groups</a>
    <a href="./ambassadors">Ambassadors</a>
    <a href="./#regions">Regions</a>
    <a href="./california/">California evidence map</a>
    <a href="./norway/">Norway profile</a>
    <a href="./methods">Methods</a>
    <a href="./about">About</a>
    <a href="./updates">Get updates</a>
  </nav>
</details>
</header>
<div class="pop" id="regions-pop" hidden style="right:var(--pv-gut);top:64px;position:fixed;width:min(420px, calc(100vw - 32px))">
  <div class="pop-h">Region pages</div>
  <a class="opt live" href="./explore"><i class="sw live"></i><span>Explore every country<small>region pages for every country with published plastics research</small></span><span class="go">Open</span></a>
  <p class="pop-note">Every country with published plastics research has a region page. Local ambassadors add researchers, monitoring, funding and policy.</p>
</div>
<nav class="scope" aria-label="Scope">
  <div class="wrap">
    <ol class="ladder" id="ladder"></ol>
    <button type="button" class="btn scope-btn" id="scope-btn" aria-haspopup="dialog" aria-controls="drawer"></button>
    <div class="find" id="find-desk"></div>
  </div>
</nav>
<div id="main" class="wrap">
  <div class="head">
    <h1 id="h1"></h1>
    <p class="statement" id="statement"></p>
  </div>
  <div class="tabs" role="tablist" aria-label="Views" id="tabs"></div>
  <div id="panels"></div>
  <p class="sr" aria-live="polite" id="live"></p>
</div>
<footer class="foot" id="updates">
  <div><img src="./assets/landing/logo_564.webp" width="282" height="247" alt="Plastiverse Live logo: scattered plastic fragments flow into a bright node and a network of research" loading="lazy"></div>
  <div><b>Get updates</b><br>Weekly email (soon), <a href="./feed.xml">California RSS feed</a>, <a href="https://ntfy.sh/plastiverse-california" rel="noreferrer">California ntfy alerts</a>.</div>
  <div><b>Plastiverse Live</b><br><a href="./methods">Methods</a> · <a href="./about">About</a><br>Created by <a href="https://scottcoff.in" rel="noreferrer">Scott Coffin</a>. Not a State product.</div>
</footer>
<div class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-h">
  <button type="button" class="scrim" tabindex="-1" aria-label="Close menu"></button>
  <div class="sheet">
    <div class="sheet-h"><span id="drawer-h">Menu</span><button type="button" id="drawer-x" aria-label="Close"><svg class="i" viewBox="0 0 14 14" aria-hidden="true"><path d="M2 2l10 10M12 2L2 12" stroke="currentColor" stroke-width="1.6"/></svg></button></div>
    <div class="sheet-body">
      <div role="group" aria-labelledby="menu-views"><p class="lab" id="menu-views">Views</p><ul class="vlad" id="views"></ul></div>
      <div role="group" aria-labelledby="menu-scope"><p class="lab" id="menu-scope">Scope</p><div class="find" id="find-mob"></div><ul class="vlad" id="vlad"></ul></div>
    </div>
  </div>
</div>
</div>

```js
import {bindSiteMenus} from "./components/site_menu.js";
bindSiteMenus();
import {mountExplore} from "./components/explore.js";
mountExplore(document.querySelector(".gx")).catch((error) => console.error("explore:", error));
```

```js
import {fillRegionsPops} from "./components/regions_pop.js";
fillRegionsPops([document.getElementById("regions-pop")]).catch((error) => console.error("regions menu:", error));
```
