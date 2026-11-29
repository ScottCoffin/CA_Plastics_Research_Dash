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

<div class="gx">
<a class="skip" href="#main">Skip to the content</a>
<header class="top">
  <a class="brand" href="./" aria-label="Plastiverse Live home"><svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g><line x1="20.60" y1="13.00" x2="23.40" y2="13.00"/><line x1="20.02" y1="15.91" x2="23.72" y2="17.44"/><line x1="18.37" y1="18.37" x2="20.35" y2="20.35"/><line x1="15.91" y1="20.02" x2="17.44" y2="23.72"/><line x1="13.00" y1="20.60" x2="13.00" y2="23.40"/><line x1="10.09" y1="20.02" x2="8.56" y2="23.72"/><line x1="7.63" y1="18.37" x2="5.65" y2="20.35"/><line x1="5.98" y1="15.91" x2="2.28" y2="17.44"/><line x1="5.40" y1="13.00" x2="2.60" y2="13.00"/><line x1="5.98" y1="10.09" x2="2.28" y2="8.56"/><line x1="7.63" y1="7.63" x2="5.65" y2="5.65"/><line x1="10.09" y1="5.98" x2="8.56" y2="2.28"/><line x1="13.00" y1="5.40" x2="13.00" y2="2.60"/><line x1="15.91" y1="5.98" x2="17.44" y2="2.28"/><line x1="18.37" y1="7.63" x2="20.35" y2="5.65"/><line x1="20.02" y1="10.09" x2="23.72" y2="8.56"/></g></svg><span class="wm" aria-hidden="true">PLASTIVERSE <b>LIVE</b></span></a>
  <nav class="nav" aria-label="Main">
    <a href="./explore">Explore the data</a>
    <a href="./ambassadors">Ambassadors</a>
    <a href="./groups">Community groups</a>
    <a href="./quality" aria-current="page">Data quality</a>
    <a href="./california/about#how-works-are-screened">Methods</a>
    <a href="./california/about">About</a>
  </nav>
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
<p>The <a href="./california/quality">California quality page</a> reports the matching checks for the California corpus, and the <a href="./california/about">About page</a> describes the limits of the labels.</p>
</section>
</main>

<footer class="foot">
  <div><b>Plastiverse Live</b><br>Created by <a href="https://scottcoff.in" rel="noreferrer">Scott Coffin</a>. Not a State product.</div>
  <div><b>Read more</b><br><a href="./california/about">About</a> · <a href="./california/glossary">Glossary</a> · <a href="./explore">Explore the data</a></div>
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
