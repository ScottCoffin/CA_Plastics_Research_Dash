---
title: Get research updates · Plastiverse Live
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

<!-- ALERTS-GLOBAL slice 4a: Get research updates. The signup and channels are drawn by components/updates.js and updates_channels.js.
     Styles: components/updates.css and components/updates_channels.css. Turnstile checks and OpenAlex place search load when used. -->

<link rel="stylesheet" href="./components/explore.css">
<link rel="stylesheet" href="./components/updates.css">
<link rel="stylesheet" href="./components/updates_channels.css">
<style>@import url("./assets/region_shell.css");</style>

<div class="gx">
<a class="skip" href="#main">Skip to the content</a>
<header class="top">
  <a class="brand" href="./" aria-label="Plastiverse Live home"><svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g><line x1="20.60" y1="13.00" x2="23.40" y2="13.00"/><line x1="20.02" y1="15.91" x2="23.72" y2="17.44"/><line x1="18.37" y1="18.37" x2="20.35" y2="20.35"/><line x1="15.91" y1="20.02" x2="17.44" y2="23.72"/><line x1="13.00" y1="20.60" x2="13.00" y2="23.40"/><line x1="10.09" y1="20.02" x2="8.56" y2="23.72"/><line x1="7.63" y1="18.37" x2="5.65" y2="20.35"/><line x1="5.98" y1="15.91" x2="2.28" y2="17.44"/><line x1="5.40" y1="13.00" x2="2.60" y2="13.00"/><line x1="5.98" y1="10.09" x2="2.28" y2="8.56"/><line x1="7.63" y1="7.63" x2="5.65" y2="5.65"/><line x1="10.09" y1="5.98" x2="8.56" y2="2.28"/><line x1="13.00" y1="5.40" x2="13.00" y2="2.60"/><line x1="15.91" y1="5.98" x2="17.44" y2="2.28"/><line x1="18.37" y1="7.63" x2="20.35" y2="5.65"/><line x1="20.02" y1="10.09" x2="23.72" y2="8.56"/></g></svg><span class="wm" aria-hidden="true">PLASTIVERSE <b>LIVE</b></span></a>
  <nav class="nav" aria-label="Main">
    <a href="./explore">Explore the data</a>
    <a href="./ambassadors">Ambassadors</a>
    <a href="./groups">Community groups</a>
    <button type="button" class="btn keep" id="upd-regions-btn" aria-expanded="false" aria-controls="upd-regions-pop">Regions <svg width="10" height="7" viewBox="0 0 10 7" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5"/></svg></button>
    <a href="./methods">Methods</a>
    <a href="./about">About</a>
    <a class="btn solid keep" href="./updates">Get updates</a>
  </nav>
  <details class="gm-mobile-menu">
  <summary>Menu</summary>
  <nav class="gm-mobile-links" aria-label="Site">
    <a href="./explore">Explore the data</a>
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
<div class="pop" id="upd-regions-pop" hidden style="right:var(--pv-gut);top:64px;position:fixed;width:min(420px, calc(100vw - 32px))">
  <div class="pop-h">Region pages</div>
  <a class="opt live" href="./explore"><i class="sw live"></i><span>Explore every country<small>region pages for every country with published plastics research</small></span><span class="go">Open</span></a>
  <p class="pop-note">Every country with published plastics research has a region page. Local ambassadors add researchers, monitoring, funding and policy.</p>
</div>
<div class="upd">
<div id="main" tabindex="-1">
<section class="upd-hero upd-wrap" aria-labelledby="upd-title">
  <h1 id="upd-title">Stay informed with custom research alerts</h1>
  <p class="upd-lede">Choose the topics, places, people and journals you care about. Get a weekly email, a feed for your reader, or phone alerts when new research matches.</p>
</section>
<div id="updates-app" class="upd-app" aria-live="off"><p class="upd-status upd-loading" role="status">Loading the form.</p></div>
<section id="updates-channels"></section>
<section class="upd-sample"><div class="upd-sample-inner">
  <details>
    <summary>View sample email</summary>
    <article class="upd-mail" aria-label="Sample weekly update email">
      <header class="upd-mail-head"><strong>PLASTIVERSE LIVE</strong><p>Your weekly research update · example week</p></header>
      <div class="upd-mail-body">
        <h3>This week, 3 publications matched your choices</h3>
        <p>2 in California · 1 in Norway · 1 through a follow only. One paper matched both places. Counts reflect author affiliations.</p>
        <div class="upd-work"><h4>Seasonal patterns in microplastic abundance across San Francisco Bay</h4><p>Example author · California · Occurrence &amp; monitoring</p></div>
        <div class="upd-work"><h4>Tire-wear particles in urban runoff: a source-to-estuary assessment</h4><p>Example author · Followed author</p></div>
        <div class="upd-work"><h4>Tracking plastic fragments through a northern fjord system</h4><p>Example author · California and Norway · Fate &amp; transport</p></div>
      </div>
      <footer class="upd-mail-foot"><p>You signed up for weekly Plastiverse Live research updates based on OpenAlex records. Manage or stop updates from the link in every email.</p><p>Example email with fictional research records.</p></footer>
    </article>
  </details>
</div></section>
</div>
<footer class="upd-foot"><div class="upd-wrap"><p>Plastiverse Live research updates are based on OpenAlex records. Questions: theplastiverse@gmail.com</p></div></footer>
</div>
</div>

```js
import {bindSiteMenus} from "./components/site_menu.js";
bindSiteMenus();
import {mountSignup, mountShellMenu} from "./components/updates.js";
import {mountChannels} from "./components/updates_channels.js";
mountShellMenu();
// The static menu is a fallback; the live list (count, search, every region page) replaces it.
import {fillRegionsPops} from "./components/regions_pop.js";
fillRegionsPops([document.getElementById("upd-regions-pop")]).catch((error) => console.error("regions menu:", error));
const choices = await mountSignup(document.querySelector("#updates-app")).catch((error) => {
  console.error("updates sign-up:", error);
  return null;
});
await mountChannels(document.querySelector("#updates-channels"), {getState: () => choices?.get()});
```
