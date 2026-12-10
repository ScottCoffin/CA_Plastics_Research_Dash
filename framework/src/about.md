---
title: About · Plastiverse Live
sidebar: false
header: false
footer: false
toc: false
pager: false
---

<link rel="stylesheet" href="./components/explore.css">
<link rel="stylesheet" href="./components/about.css">
<link rel="stylesheet" href="./components/groups_scope_map.css">
<link rel="stylesheet" href="./components/global_reference.css">
<style>@import url("./assets/region_shell.css");</style>

<div class="gx gx-reference">
<a class="skip" href="#main">Skip to the content</a>
<header class="top">
  <a class="brand" href="./" aria-label="Plastiverse Live home"><svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g><line x1="20.60" y1="13.00" x2="23.40" y2="13.00"/><line x1="20.02" y1="15.91" x2="23.72" y2="17.44"/><line x1="18.37" y1="18.37" x2="20.35" y2="20.35"/><line x1="15.91" y1="20.02" x2="17.44" y2="23.72"/><line x1="13.00" y1="20.60" x2="13.00" y2="23.40"/><line x1="10.09" y1="20.02" x2="8.56" y2="23.72"/><line x1="7.63" y1="18.37" x2="5.65" y2="20.35"/><line x1="5.98" y1="15.91" x2="2.28" y2="17.44"/><line x1="5.40" y1="13.00" x2="2.60" y2="13.00"/><line x1="5.98" y1="10.09" x2="2.28" y2="8.56"/><line x1="7.63" y1="7.63" x2="5.65" y2="5.65"/><line x1="10.09" y1="5.98" x2="8.56" y2="2.28"/><line x1="13.00" y1="5.40" x2="13.00" y2="2.60"/><line x1="15.91" y1="5.98" x2="17.44" y2="2.28"/><line x1="18.37" y1="7.63" x2="20.35" y2="5.65"/><line x1="20.02" y1="10.09" x2="23.72" y2="8.56"/></g></svg><span class="wm" aria-hidden="true">PLASTIVERSE <b>LIVE</b></span></a>
  <nav class="nav" aria-label="Main">
    <a href="./explore">Explore the data</a>
    <a href="./ambassadors">Ambassadors</a>
    <a href="./groups">Community groups</a>
    <a href="./#regions">Regions</a>
    <a href="./methods">Methods</a>
    <a href="./about" aria-current="page">About</a>
    <a class="btn solid keep" href="./updates">Get updates</a>
  </nav>
  <details class="gm-mobile-menu">
  <summary>Menu</summary>
  <nav class="gm-mobile-links" aria-label="Site">
    <a href="./explore">Explore the data</a>
    <a href="./groups">Community groups</a>
    <a href="./ambassadors">Ambassadors</a>
    <a href="./#regions">Regions</a>
    <a href="./methods">Methods</a>
    <a href="./about" aria-current="page">About</a>
    <a href="./updates">Get updates</a>
  </nav>
</details>
</header>

```js
import {bindSiteMenus} from "./components/site_menu.js";
bindSiteMenus();
import {globalDataUrl} from "./components/atlas.js";
import {mountGlobalFlow} from "./components/about_flow.js";
const globalFlow = await fetch(globalDataUrl("flow.json"), {cache: "no-cache"})
  .then((response) => response.ok ? response.json() : null)
  .catch(() => null);
mountGlobalFlow(document.getElementById("global-about-flow"), globalFlow);
```

<div id="main" class="wrap" tabindex="-1">
<article class="global-reference">
<h1>About</h1>
<p class="statement">Plastiverse Live is a free public atlas of research on plastics and plastic pollution worldwide.</p>
<section aria-labelledby="who-it-is-for">
<h2 id="who-it-is-for">Who it is for</h2>
<p>Researchers can find publications, authors and institutions. Funders and policy staff can see where research is concentrated. Journalists, community groups and anyone interested in plastics can explore topics and follow links to the sources.</p>
<p>Start with <a href="./explore">Explore the data</a> or the <a href="./groups">Community groups directory</a>. <a href="./ambassadors">Local ambassadors</a> help document organisations and their work.</p>
</section>

<section aria-labelledby="coverage">
<h2 id="coverage">Coverage</h2>
<p>One OpenAlex search spans all countries. <a href="./#regions">Regional atlases</a> are rolling out country by country. California is one regional atlas, with its own screened collection and local sources.</p>
<dl class="reference-counts">
<div><dt>Works matching the global search</dt><dd data-coverage="works">See Explore</dd></div>
<div><dt>Country and territory profiles</dt><dd data-coverage="countries">See Explore</dd></div>
<div><dt>Atlases in the region registry</dt><dd data-coverage="regions">See Regions</dd></div>
<div><dt>Authors on works with core pollution terms</dt><dd data-coverage="authors">See Explore</dd></div>
</dl>
<p data-coverage="dates">The counts in Explore come from published snapshots.</p>
<p>The author count covers a subset of the global search. <a href="./explore">Explore</a> shows a smaller network drawn from that subset. <a href="./methods#author-profiles">Global author profiles</a> have a separate inclusion rule.</p>
</section>

<section class="about-section" aria-labelledby="how-works-get-in">
<h2 id="how-works-get-in">How works get into the evidence map</h2>
<p>This flow shows how records from across the global search are gathered, checked and included in the evidence map.</p>
<div id="global-about-flow" class="about-flow-host"></div>
<p>California uses stricter screening, including California-affiliated authors and a plastic-relevance review. <a href="./california/about#how-works-are-screened">See how California works are screened</a>.</p>
</section>

<section aria-labelledby="data-and-licences">
<h2 id="data-and-licences">Data sources and licences</h2>
<p><a href="https://openalex.org/">OpenAlex</a> supplies publication, author and affiliation metadata under CC0. The <a href="https://ror.org/">Research Organization Registry</a> supplies identifiers for institutions. The <a href="./groups#gv-methods">Community groups directory</a> draws on a roster informed by Break Free From Plastic, with permission. Regional sources such as monitoring programmes carry their own citations and terms.</p>
<p>You may reuse data we produce for noncommercial purposes with attribution under <a href="https://creativecommons.org/licenses/by-nc/4.0/">CC BY-NC 4.0</a>. Third-party material keeps its own terms. The source code uses the <a href="https://polyformproject.org/licenses/noncommercial/1.0.0">PolyForm Noncommercial License 1.0.0</a>.</p>
</section>

<section aria-labelledby="how-to-cite">
<h2 id="how-to-cite">How to cite</h2>
<p>Coffin, S. <cite>Plastiverse Live</cite>. https://plastiverse.live/. Include the page or view you used and the date you accessed it.</p>
<p>For archived <a href="./california/about#how-to-cite">California data and software</a>, cite the version and its Zenodo DOI.</p>
</section>

<section aria-labelledby="contact">
<h2 id="contact">Team and contact</h2>
<p><a href="https://scottcoff.in">Scott Coffin</a> created Plastiverse Live. Volunteer ambassadors contribute evidence about community groups. For project questions, email <a href="mailto:theplastiverse@gmail.com">theplastiverse@gmail.com</a>.</p>
</section>

<section aria-labelledby="corrections">
<h2 id="corrections">Corrections and removal requests</h2>
<p><a href="mailto:theplastiverse@gmail.com?subject=Atlas%20data%20correction">Email us to report a correction or request removal</a>. Include the page, what should change and an OpenAlex ID, DOI or source link if you have one. For a community group, include its name and see the <a href="./groups#gv-methods">directory's corrections and removal policy</a>.</p>
</section>
</article>
</div>

<footer class="foot" id="updates">
  <div><img src="./assets/landing/logo_564.webp" width="282" height="247" alt="Plastiverse Live logo: scattered plastic fragments flow into a bright node and a network of research" loading="lazy"></div>
  <div><b>Get updates</b><br><a href="./updates">Updates and alerts</a>.</div>
  <div><b>Plastiverse Live</b><br>Created by <a href="https://scottcoff.in" rel="noreferrer">Scott Coffin</a>.</div>
</footer>
</div>
