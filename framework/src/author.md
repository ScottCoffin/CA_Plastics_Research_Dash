---
title: Author profile · Plastiverse Live
head: '<meta name="robots" content="noindex, nofollow">'
sidebar: false
toc: false
pager: false
---

<link rel="stylesheet" href="./components/shared/author_profile.css">
<link rel="stylesheet" href="./components/ev_table.css">

<div id="global-author" class="ga-main"><div id="global-author-state"><p class="ga-state" role="status">Loading author profile…</p></div></div>
<div data-updates-entry="author" hidden></div>

```js
import {mountGlobalAuthor, parseAuthorRoute} from "./components/global_author.js";
mountGlobalAuthor();
import {fillUpdatesSlot, updatesBlockHtml} from "./components/updates_entry.js";
const authorId = parseAuthorRoute(location.hash, location.search).id;
fillUpdatesSlot(document.querySelector('[data-updates-entry="author"]'), authorId ? updatesBlockHtml("Get new work from this author by email.", "Follow this author", {authors: [authorId]}, {className: "ga-updates", linkClass: "atlas-btn"}) : "");
```
