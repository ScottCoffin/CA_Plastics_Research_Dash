---
title: Author profile · Plastiverse Live
head: '<meta name="robots" content="noindex, nofollow">'
sidebar: false
toc: false
pager: false
---

<link rel="stylesheet" href="./components/shared/author_profile.css">
<link rel="stylesheet" href="./components/ev_table.css">

<div class="author-redirect" role="status">
  <h1>Author profile</h1>
  <p id="author-redirect-message" aria-live="polite">Opening the canonical author profile…</p>
  <p><a id="author-redirect-link" href="./explore">Continue to Explore</a></p>
</div>
<p data-author-profile-back hidden><a href=""></a></p>
<div id="author-profile-root" data-author-profile data-works-table="./assets/author_works_table.js" hidden></div>
<div data-updates-entry="author" hidden></div>

```js
import {fillUpdatesSlot, updatesBlockHtml} from "./components/updates_entry.js";
const rawId = new URLSearchParams(location.hash.replace(/^#/, "")).get("author") ||
  new URLSearchParams(location.search).get("author") || new URLSearchParams(location.search).get("id") || "";
const authorId = /^A\d+$/.test(rawId.trim()) ? rawId.trim() : "";
fillUpdatesSlot(document.querySelector('[data-updates-entry="author"]'), authorId
  ? updatesBlockHtml("Get new work from this author by email.", "Follow this author", {authors: [authorId]}, {className: "ga-updates", linkClass: "atlas-btn"})
  : "");
```
