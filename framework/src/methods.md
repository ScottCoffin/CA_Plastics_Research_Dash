---
title: Methods · Plastiverse Live
sidebar: false
header: false
footer: false
toc: false
pager: false
---

<link rel="stylesheet" href="./components/explore.css">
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
    <a href="./methods" aria-current="page">Methods</a>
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
    <a href="./methods" aria-current="page">Methods</a>
    <a href="./about">About</a>
    <a href="./updates">Get updates</a>
  </nav>
</details>
</header>
<div id="main" class="wrap" tabindex="-1">
<article class="global-reference">
<h1>Methods</h1>
<p class="statement">How Plastiverse Live finds, organises and publishes research on plastics.</p>
<section aria-labelledby="search">
<h2 id="search">Search</h2>
<p>We run a versioned search in <a href="https://openalex.org/">OpenAlex</a> across all countries. The search looks for plastics terms in titles and abstracts, including terms for plastic debris, microplastics, litter and tire-wear particles. We use the OpenAlex work ID to identify each record.</p>
</section>

<section aria-labelledby="screening">
<h2 id="screening">Screening</h2>
<p>Global counts are counts of unscreened query hits. Some hits will turn out to be off topic. The public California collection applies additional relevance screening. See <a href="./california/about#how-works-are-screened">how California screens works</a> for one regional example.</p>
</section>

<section aria-labelledby="region-assignment">
<h2 id="region-assignment">Region assignment</h2>
<p>We use country codes on OpenAlex institutions and authorships to group works by country. The region registry can apply local rules using institutions and affiliation text. A work can count in several countries. The world total counts each work once.</p>
<p>Affiliations identify where authors worked. A study may have taken place somewhere else.</p>
</section>

<section aria-labelledby="topic-tagging">
<h2 id="topic-tagging">Topic tagging</h2>
<p>Keyword rules assign provisional topic tags using titles and abstracts. A work can have several tags or none. Tags help readers find works and describe the volume of research on a topic.</p>
</section>

<section aria-labelledby="authors-and-institutions">
<h2 id="authors-and-institutions">Authors and institutions</h2>
<p>OpenAlex links works to authors and their reported affiliations. We use OpenAlex IDs to group records and show Research Organization Registry identifiers for institutions where available. Collaboration views use shared works to connect authors or institutions.</p>
</section>

<section aria-labelledby="author-profiles">
<h2 id="author-profiles">Global author profiles</h2>
<p><a href="./author">Interactive profiles</a> cover authors with at least three works matching the global search. They distinguish metrics for those works from OpenAlex career metrics. A subset of profiles has a static page at <code>/authors/&lt;id&gt;/</code> for search engines. Explore links to available profiles.</p>
</section>

<section aria-labelledby="quality-and-gold-labels">
<h2 id="quality-and-gold-labels">Quality and gold labels</h2>
<p>Gold labels are judgements people make using a written guide. To evaluate the global search, we draw a random sample from a fixed snapshot, grouping works by language, theme and relevance-score band. We account for each work's chance of selection when analysing the sample.</p>
<p><a href="./quality">Data quality</a> reports the progress of this work and publishes estimates when the analysis is complete. See <a href="./california/quality">California quality</a> for the separate evaluation of California labels.</p>
</section>

<section aria-labelledby="updates-and-hosting">
<h2 id="updates-and-hosting">Updates and hosting</h2>
<p>Scheduled jobs check for new records and refresh the headline counts daily. For California researchers, citation counts and h-index come from OpenAlex once a week, and sooner when a researcher has a new paper in the collection. Regional exports and author-profile files have their own build and publishing steps, so snapshots may have different dates.</p>
<p>GitHub Pages serves the website and smaller data exports. Cloudflare R2 serves larger regional files and global author-profile data. The pages read these published files.</p>
</section>

<section aria-labelledby="limits">
<h2 id="limits">Limits</h2>
<p>OpenAlex can miss works or record incomplete or incorrect affiliations. Its author records can split one person across profiles or combine people. Search terms can miss relevant works, especially when titles or abstracts are unavailable or use other languages.</p>
<p>Evidence maps and citation counts describe research activity. They cannot tell you how strong the findings are or where monitoring took place. <a href="./about#corrections">Tell us about an error</a> if you find one.</p>
</section>
</article>
</div>

<footer class="foot" id="updates">
  <div><img src="./assets/landing/logo_564.webp" width="282" height="247" alt="Plastiverse Live logo: scattered plastic fragments flow into a bright node and a network of research" loading="lazy"></div>
  <div><b>Get updates</b><br><a href="./updates">Updates and alerts</a>.</div>
  <div><b>Plastiverse Live</b><br>Created by <a href="https://scottcoff.in" rel="noreferrer">Scott Coffin</a>.</div>
</footer>
</div>

```js
import {bindSiteMenus} from "./components/site_menu.js";
bindSiteMenus();
```
