---
title: Moderation · Plastiverse Live
sidebar: false
header: false
footer: false
toc: false
pager: false
head: '<meta name="robots" content="noindex, nofollow">'
---

<!-- AMB-1 slice 2c: the moderation page for the owner and region leads. Unlisted (not in the navigation, sitemap or
     llms.txt) and noindex. The markup is static here; components/ambassador_moderation.js reads /me and
     /moderation/queue and draws one item per screen. Styles: components/ambassadors.css and ambassador_moderation.css. -->

<link rel="stylesheet" href="./components/ambassadors.css">
<link rel="stylesheet" href="./components/ambassador_moderation.css">
<link rel="stylesheet" href="./components/ambassador_group_review.css">

<div class="am">
<a class="skip" href="#main">Skip to the content</a>
<header class="pv-region-header">
  <a class="pv-region-brand" href="./" aria-label="Plastiverse Live home"><svg viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="5"/><g><line x1="20.60" y1="13.00" x2="23.40" y2="13.00"/><line x1="20.02" y1="15.91" x2="23.72" y2="17.44"/><line x1="18.37" y1="18.37" x2="20.35" y2="20.35"/><line x1="15.91" y1="20.02" x2="17.44" y2="23.72"/><line x1="13.00" y1="20.60" x2="13.00" y2="23.40"/><line x1="10.09" y1="20.02" x2="8.56" y2="23.72"/><line x1="7.63" y1="18.37" x2="5.65" y2="20.35"/><line x1="5.98" y1="15.91" x2="2.28" y2="17.44"/><line x1="5.40" y1="13.00" x2="2.60" y2="13.00"/><line x1="5.98" y1="10.09" x2="2.28" y2="8.56"/><line x1="7.63" y1="7.63" x2="5.65" y2="5.65"/><line x1="10.09" y1="5.98" x2="8.56" y2="2.28"/><line x1="13.00" y1="5.40" x2="13.00" y2="2.60"/><line x1="15.91" y1="5.98" x2="17.44" y2="2.28"/><line x1="18.37" y1="7.63" x2="20.35" y2="5.65"/><line x1="20.02" y1="10.09" x2="23.72" y2="8.56"/></g></svg><span class="pv-region-wordmark">PLASTIVERSE <b>LIVE</b></span></a>
  <span class="pv-region-context"><a href="./ambassadors">Ambassadors</a><span aria-hidden="true">/</span><span aria-current="page">Moderation</span></span>
  <details class="pv-region-menu"><summary>Menu</summary><nav aria-label="Ambassador pages"><ul><li><a href="./ambassadors">Ambassador programme</a></li><li><a href="./ambassador_terms">Contribution terms</a></li></ul><ul class="pv-region-menu-main" aria-label="Main site"><li><a href="./california/search?scope=global">Search all regions and authors</a></li><li><a href="./explore">Explore all regions</a></li><li><a href="./groups">Community groups</a></li></ul></nav></details>
  <form class="pv-region-search" action="./california/search?scope=global" method="get" role="search" aria-label="Search regions and authors" data-atlas-site-search data-atlas-search-scope="global"><label for="pv-region-q">Search regions and authors</label><input id="pv-region-q" name="q" type="search" placeholder="Search regions and authors"/><button type="submit">Search</button></form>
  <nav class="pv-region-main-links" aria-label="Plastiverse Live"><a href="./explore">Explore</a><a href="./groups">Community groups</a><a href="./ambassadors">Ambassadors</a></nav>
</header>

<main id="main" tabindex="-1">

<section class="hero">
  <h1>Moderation</h1>
  <p class="lede">Review ambassador submissions and proposals one at a time. Each decision is saved as soon as you make it.</p>
</section>

<section class="sec mod" id="mod-root" aria-label="Moderation queue">
  <p class="sr" id="mod-status" role="status" aria-live="polite"></p>
  <div id="mod-body"><p class="status">Loading the queue.</p></div>
</section>

<section class="sec grv" id="grv-root" aria-label="Group tag checks">
  <p class="sr" id="grv-status" role="status" aria-live="polite"></p>
  <div id="grv-body"><p class="status">Loading the group tag checks.</p></div>
</section>

</main>

<footer class="foot">
  <div class="pv-region-footer"><div class="pv-region-footer-brand"><a href="./">Plastiverse Live</a><img src="./assets/landing/logo_564.webp" width="282" height="247" alt="Plastiverse Live logo: scattered plastic fragments flow into a bright node and a network of research" loading="lazy"><span>Ambassador review workspace</span></div><nav aria-label="Ambassador pages"><ul><li><a href="./ambassadors">Ambassador programme</a></li><li><a href="./ambassador_terms">Contribution terms</a></li></ul></nav><nav aria-label="Main site footer"><ul><li><a href="./explore">Explore all regions</a></li><li><a href="./groups">Community groups</a></li></ul></nav><p>Email <span class="addr">theplastiverse@gmail.com</span></p></div>
</footer>
</div>

```js
import {mountModeration} from "./components/ambassador_moderation.js";
import {mountGroupReview} from "./components/ambassador_group_review.js";
mountModeration(document.querySelector(".am")).catch((error) => console.error("moderation:", error));
mountGroupReview(document.querySelector("#grv-root")).catch((error) => console.error("group checks:", error));
```
