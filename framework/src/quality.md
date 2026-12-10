---
title: Data quality · Plastiverse Live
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

<!-- BQ-1.4: /quality, the global quality page. Chrome and tokens: components/explore.css (scoped to .gx).
     Blocks: components/quality.css. Data: data/global/quality.json, rendered by components/quality.js. -->

<link rel="stylesheet" href="./components/explore.css">
<link rel="stylesheet" href="./components/quality.css">

<div class="gx gx-quality">
<a class="skip" href="#main">Skip to the content</a>
<header class="pv-region-header">
  <a class="pv-region-brand" href="./" aria-label="Plastiverse Live home"><svg viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g><line x1="20.60" y1="13.00" x2="23.40" y2="13.00"/><line x1="20.02" y1="15.91" x2="23.72" y2="17.44"/><line x1="18.37" y1="18.37" x2="20.35" y2="20.35"/><line x1="15.91" y1="20.02" x2="17.44" y2="23.72"/><line x1="13.00" y1="20.60" x2="13.00" y2="23.40"/><line x1="10.09" y1="20.02" x2="8.56" y2="23.72"/><line x1="7.63" y1="18.37" x2="5.65" y2="20.35"/><line x1="5.98" y1="15.91" x2="2.28" y2="17.44"/><line x1="5.40" y1="13.00" x2="2.60" y2="13.00"/><line x1="5.98" y1="10.09" x2="2.28" y2="8.56"/><line x1="7.63" y1="7.63" x2="5.65" y2="5.65"/><line x1="10.09" y1="5.98" x2="8.56" y2="2.28"/><line x1="13.00" y1="5.40" x2="13.00" y2="2.60"/><line x1="15.91" y1="5.98" x2="17.44" y2="2.28"/><line x1="18.37" y1="7.63" x2="20.35" y2="5.65"/><line x1="20.02" y1="10.09" x2="23.72" y2="8.56"/></g></svg><span class="pv-region-wordmark">PLASTIVERSE <b>LIVE</b></span></a>
  <span class="pv-region-context"><a href="./explore">Explore all regions</a><span aria-hidden="true">/</span><span aria-current="page">Data quality</span></span>
  <details class="pv-region-menu"><summary>Menu</summary><nav aria-label="Main site"><ul><li><a href="./california/search?scope=global">Search all regions and authors</a></li><li><a href="./explore">Explore all regions</a></li><li><a href="./groups">Community groups</a></li><li><a href="./ambassadors">Ambassadors</a></li><li><a href="./california/quality">California quality</a></li></ul></nav></details>
  <form class="pv-region-search" action="./california/search?scope=global" method="get" role="search" aria-label="Search regions and authors" data-atlas-site-search data-atlas-search-scope="global"><label for="pv-region-q">Search regions and authors</label><input id="pv-region-q" name="q" type="search" placeholder="Search regions and authors"/><button type="submit">Search</button></form>
  <nav class="pv-region-main-links" aria-label="Plastiverse Live"><a href="./explore">Explore</a><a href="./groups">Community groups</a><a href="./ambassadors">Ambassadors</a></nav>
</header>
<main id="main" tabindex="-1">
<div class="wrap">
<div class="head">
  <h1>How accurate is the global search?</h1>
  <p class="statement">Global works are unscreened query hits. A labelled sample will show how many are plastics research and how many relevant works the search misses.</p>
</div>
</div>

<div id="quality-root" class="qx">
<p class="qx-status">No validated estimate yet. The labelled sample is still being built.</p>
</div>

<section class="qx" aria-labelledby="quality-method">
<h2 id="quality-method">How it is measured</h2>
<p>A random sample of global works from the frozen query frame is labelled by hand against a written guide. Strata are defined by language block, theme group and relevance-score band. Each labelled work is weighted by its selection chance, so the sample stands for the whole frame. Until the sample is complete and analysed, no precision, recall or interval is published.</p>
<p>The <a href="./california/quality">California quality page</a> reports the matching checks for the California corpus, and <a href="./methods#quality-and-gold-labels">Methods</a> describes how the global sample works.</p>
</section>
</main>

<footer class="foot">
  <div class="pv-region-footer"><div class="pv-region-footer-brand"><a href="./">Plastiverse Live</a><img src="./assets/landing/logo_564.webp" width="282" height="247" alt="Plastiverse Live logo: scattered plastic fragments flow into a bright node and a network of research" loading="lazy"><span>Global research</span></div><nav aria-label="Main site footer"><ul><li><a href="./explore">Explore all regions</a></li><li><a href="./groups">Community groups</a></li><li><a href="./ambassadors">Become an ambassador</a></li><li><a href="./methods">Methods</a></li><li><a href="./about">About</a></li></ul></nav><nav aria-label="California pages"><ul><li><a href="./california/quality">California quality</a></li><li><a href="./california/glossary">Glossary</a></li></ul></nav><p>Created by <a href="https://scottcoff.in" rel="noreferrer">Scott Coffin</a>.</p></div>
</footer>
</div>

```js
import {mountQuality} from "./components/quality.js";
const root = document.getElementById("quality-root");
await mountQuality(root, async () => {
  const response = await fetch("./data/global/quality.json", {cache: "no-cache"});
  if (!response.ok) throw new Error("quality.json returned HTTP " + response.status);
  return response.json();
});
```
