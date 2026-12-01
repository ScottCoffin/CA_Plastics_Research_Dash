---
title: Author profile · Plastiverse Live
head: '<meta name="robots" content="noindex, nofollow">'
sidebar: false
toc: false
pager: false
---

<link rel="stylesheet" href="./components/experts.css">
<link rel="stylesheet" href="./components/global_author.css">

<div id="global-author" class="ga-main"><div id="global-author-state"><p class="ga-state" role="status">Loading author profile…</p></div></div>
<div data-updates-entry="author" hidden></div>

```js
import {mountGlobalAuthor} from "./components/global_author.js";
mountGlobalAuthor();
import {cleanAuthorId, fillUpdatesSlot, updatesBlockHtml} from "./components/updates_entry.js";
const authorId = cleanAuthorId(new URLSearchParams(location.search).get("author") || new URLSearchParams(location.hash.slice(1)).get("author") || "");
fillUpdatesSlot(document.querySelector('[data-updates-entry="author"]'), authorId ? updatesBlockHtml("Get new work from this author by email.", "Follow this author", {authors: [authorId]}, {className: "ga-updates", linkClass: "atlas-btn"}) : "");
```
