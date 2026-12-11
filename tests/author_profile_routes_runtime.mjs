import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import {authorProfileHref} from "../framework/src/components/atlas.js";
import {parseAuthorRoute} from "../framework/src/components/global_author.js";
import {authorWorksOptions, loadAuthorProfile as loadSiteAuthorProfile, mountAuthorProfile as mountSiteAuthorProfile, redirectLegacyAuthor, redirectLegacyShell} from "../site/assets/author_page.js";
import {fixHtml} from "../framework/scripts/postbuild.mjs";

globalThis.document = {baseURI: "https://plastiverse.live/author"};
assert.equal(authorProfileHref("A7", "california"), "https://plastiverse.live/author#author=A7&scope=california");
assert.equal(parseAuthorRoute("#author=A7&scope=california&from=2018&sort=newest&unknown=x", "").filters.from, "2018");
assert.equal(parseAuthorRoute("", "?author=A8&scope=norway").scope, "norway");

const source = fs.readFileSync(new URL("../site/california/expert.html", import.meta.url), "utf8");
const script = source.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert.ok(script, "redirect script exists");
function redirect(href) {
  const location = new URL(href);
  let replaced = "";
  const context = {
    URL, URLSearchParams,
    location: {pathname: location.pathname, search: location.search, hash: location.hash, href: location.href, replace: (value) => { replaced = value; }},
    document: {getElementById: (id) => id === "profile-fallback" ? {href: ""} : {textContent: ""}}
  };
  vm.runInNewContext(script, context);
  return replaced;
}
const target = new URL(redirect("https://plastiverse.live/california/expert.html#author=A9&topic=air&from=2019&bad=x"));
assert.equal(target.pathname, "/author");
assert.equal(target.hash, "#author=A9&scope=california&from=2019&topic=air");
assert.equal(redirect("https://plastiverse.live/california/expert.html?id=bad"), "");
const shell = redirectLegacyAuthor({
  hash: "#author=A9&topic=air&from=2019&unknown=x",
  search: "?scope=norway&junk=ignored",
  registry: [{slug: "norway", name: "Norway"}],
  base: "https://plastiverse.live/"
});
const canonical = new URL(shell.target);
assert.equal(canonical.pathname, "/authors/A9/");
assert.equal(canonical.search, "?scope=norway");
assert.equal(canonical.hash, "#from=2019&topic=air");
const invalidScope = new URL(redirectLegacyAuthor({hash: "#author=A9", search: "?scope=not-a-region", registry: [], base: "https://plastiverse.live/"}).target);
assert.equal(invalidScope.pathname, "/authors/A9/");
assert.equal(invalidScope.search, "");
const shellMarkdown = fs.readFileSync(new URL("../framework/src/author.md", import.meta.url), "utf8");
assert.match(shellMarkdown, /content="noindex, nofollow"/);
assert.match(shellMarkdown, /id="author-redirect-link"/);
assert.match(shellMarkdown, /data-author-profile[^>]*hidden/);
assert.match(shellMarkdown, /<p data-author-profile-back hidden><a href=""><\/a><\/p>\s*<div id="author-profile-root"/);
assert.match(shellMarkdown, /author_profile\.css/);
assert.match(shellMarkdown, /components\/ev_table\.css/);
assert.doesNotMatch(shellMarkdown, /data-author-id=/, "the legacy shell id is filled at runtime");
const builtShell = fixHtml('<html><head><meta name="robots" content="noindex, nofollow"></head><body><a id="author-redirect-link"></a></body></html>', "author");
assert.match(builtShell, /<script type="module" src="\.\/assets\/author_page\.js"><\/script>/);

function legacyShellFixture(href) {
  const current = new URL(href);
  const root = {dataset: {}, hidden: true};
  const link = {href: ""};
  const message = {textContent: "Opening the canonical author profile…"};
  const redirectBox = {hidden: false};
  const location = {
    href: current.href, hash: current.hash, search: current.search,
    replace(value) { this.replaced = value; }
  };
  return {
    root, link, message, redirectBox,
    location,
    documentImpl: {querySelector(selector) {
      return selector === "#author-redirect-link" ? link
        : selector === "#author-redirect-message" ? message
          : selector === ".author-redirect" ? redirectBox
          : selector === "[data-author-profile]" ? root : null;
    }}
  };
}
const regionRegistry = [{slug: "california", name: "California"}];
{
  const fixture = legacyShellFixture("https://plastiverse.live/author#author=A9&scope=california&from=2019");
  const calls = [];
  const result = await redirectLegacyShell({
    location: fixture.location,
    documentImpl: fixture.documentImpl,
    loadRegistry: async () => regionRegistry,
    fetchImpl: async (url, options) => { calls.push({url, options}); return {status: 200}; },
    mount: async () => { throw new Error("canonical page should redirect"); }
  });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "https://plastiverse.live/authors/A9/");
  assert.deepEqual(calls[0].options, {method: "HEAD", cache: "no-cache"});
  assert.equal(fixture.location.replaced, result.target);
  assert.match(result.target, /scope=california/);
  assert.match(result.target, /#from=2019/);
}
{
  const fixture = legacyShellFixture("https://plastiverse.live/author#author=A9");
  const methods = [];
  const result = await redirectLegacyShell({
    location: fixture.location,
    documentImpl: fixture.documentImpl,
    loadRegistry: async () => [],
    fetchImpl: async (_url, options) => {
      methods.push(options.method);
      return {status: options.method === "HEAD" ? 405 : 200};
    },
    mount: async () => { throw new Error("accepted GET should redirect"); }
  });
  assert.deepEqual(methods, ["HEAD", "GET"]);
  assert.equal(fixture.location.replaced, result.target);
}
for (const [label, fetchImpl] of [
  ["404", async () => ({status: 404})],
  ["network error", async () => { throw new Error("offline"); }],
]) {
  const fixture = legacyShellFixture("https://plastiverse.live/author?scope=california#author=A10");
  let mounted;
  await redirectLegacyShell({
    location: fixture.location,
    documentImpl: fixture.documentImpl,
    loadRegistry: async () => regionRegistry,
    fetchImpl,
    mount: async (root, options) => {
      mounted = {root, options};
      root.hidden = false;
      return {id: options.id};
    }
  });
  assert.equal(fixture.location.replaced, undefined, `${label} keeps the legacy shell in place`);
  assert.equal(mounted.root, fixture.root);
  assert.equal(mounted.options.id, "A10");
  assert.equal(mounted.options.scope, "california");
  assert.equal(fixture.root.dataset.authorId, "A10");
  assert.equal(fixture.message.textContent, "Author profile loaded.");
  assert.equal(fixture.redirectBox.hidden, true, "successful hydration hides the status box and its h1");
}
{
  const fixture = legacyShellFixture("https://plastiverse.live/author#author=bad");
  let fetched = false;
  let mounted = false;
  const result = await redirectLegacyShell({
    location: fixture.location,
    documentImpl: fixture.documentImpl,
    loadRegistry: async () => regionRegistry,
    fetchImpl: async () => { fetched = true; return {status: 200}; },
    mount: async () => { mounted = true; }
  });
  assert.equal(result.id, "");
  assert.equal(fetched, false);
  assert.equal(mounted, false);
  assert.equal(fixture.link.href, "https://plastiverse.live/explore");
  assert.match(fixture.message.textContent, /invalid/);
}
{
  const fixture = legacyShellFixture("https://plastiverse.live/author?scope=not-a-region#author=A11");
  let mountedScope = "unset";
  await redirectLegacyShell({
    location: fixture.location,
    documentImpl: fixture.documentImpl,
    loadRegistry: async () => regionRegistry,
    fetchImpl: async () => ({status: 404}),
    mount: async (_root, options) => { mountedScope = options.scope; return null; }
  });
  assert.equal(mountedScope, "", "unknown scope is dropped for in-place hydration");
  assert.match(fixture.message.textContent, /could not be loaded/);
  assert.equal(fixture.redirectBox.hidden, false, "failed hydration keeps the Explore status box visible");
}

// Photo hydration is per-page and only fills a missing author/profile photo.
for (const scenario of ["gx3-hit", "fallback-hit", "both-miss", "gx3-error"]) {
  const calls = [];
  const record = {author: {author_id: "A990", name: "Thin Author", thin: true}, works: []};
  const baseUrl = `https://data.plastiverse.live/${scenario}/`;
  const fetchImpl = async (url) => {
    const address = String(url);
    calls.push(address);
    if (address.includes("/author_photos.json")) return {ok: true, status: 200, json: async () => ({authors: {
      A900: {thumb_url: "https://img.test/a.jpg", source_url: "https://commons.test/a", credit: "A <B>", license: "CC BY", license_url: "https://license.test"}
    }})};
    if (address.startsWith(baseUrl)) {
      if (scenario === "gx3-error" && !address.includes("/fallback/")) throw new Error("offline");
      if (scenario === "gx3-hit" && !address.includes("/fallback/")) return {ok: true, status: 200, json: async () => ({schema: "gx3-author-shard-v1", authors: {A990: record}})};
      if (scenario === "fallback-hit" && address.includes("/fallback/")) return {ok: true, status: 200, json: async () => ({schema: "gx3-author-shard-v1", authors: {A990: record}})};
      return {ok: false, status: 404};
    }
    throw new Error(`unexpected URL ${address}`);
  };
  const result = await loadSiteAuthorProfile("A990", "", {baseUrl, fetchImpl});
  const shardCalls = calls.filter((url) => url.startsWith(baseUrl));
  if (scenario === "gx3-hit") {
    assert.equal(result.status, "found");
    assert.equal(shardCalls.length, 1, "GX-3 hit never fetches fallback");
  } else if (scenario === "fallback-hit") {
    assert.equal(result.status, "found");
    assert.equal(result.thin, true);
    assert.equal(shardCalls.length, 2);
    assert.match(shardCalls[1], /\/fallback\/authors\//);
  } else if (scenario === "both-miss") {
    assert.equal(result.status, "not-found");
    assert.equal(shardCalls.length, 2);
  } else {
    assert.equal(result.status, "error");
    assert.equal(shardCalls.length, 1, "GX-3 network error does not fetch fallback");
  }
}

{
  const calls = [];
  const record = {author: {author_id: "A900", name: "Photo Author"}, works: []};
  const fetchImpl = async (url) => {
    calls.push(String(url));
    if (String(url).includes("/gx3-test/")) return {ok: true, status: 200, json: async () => ({schema: "gx3-author-shard-v1", authors: {A900: record}})};
    if (String(url).endsWith("/author_photos.json")) return {ok: true, status: 200, json: async () => ({authors: {A900: {thumb_url: "https://img.test/a.jpg", source_url: "https://commons.test/a", credit: "A <B>", license: "CC BY", license_url: "https://license.test"}}})};
    throw new Error(`unexpected URL ${url}`);
  };
  const result = await loadSiteAuthorProfile("A900", "", {baseUrl: "https://data.plastiverse.live/gx3-test/", fetchImpl});
  assert.deepEqual(result.raw.author.photo, {
    thumb_url: "https://img.test/a.jpg", source_url: "https://commons.test/a", credit: "A <B>", license: "CC BY", license_url: "https://license.test"
  });
}

// The shared site mount carries the recognized hash state into table options and scopes author links.
{
  const priorLocation = globalThis.location;
  globalThis.location = {href: "https://plastiverse.live/authors/A901/?scope=norway#topic=marine&from=2018&sort=newest", hash: "#topic=marine&from=2018&sort=newest"};
  const tableRoot = {};
  const inserted = [];
  const backLink = {href: "", textContent: ""};
  const back = {hidden: true, querySelector: () => backLink};
  const root = {
    dataset: {}, hidden: true, parentElement: {querySelector: (selector) => selector === "[data-author-profile-back]" ? back : null},
    querySelector: (selector) => selector === ".author-profile__works" ? tableRoot : null,
    querySelectorAll: () => [],
    insertAdjacentHTML: (...args) => inserted.push(args)
  };
  const priorDocument = globalThis.document;
  globalThis.document = {querySelector: () => null, getElementById: () => null};
  let options;
  await mountSiteAuthorProfile(root, {
    id: "A901", scope: "norway", registry: [{slug: "norway", hostingTier: "r2"}],
    load: async () => ({status: "found", source: {kind: "region", scope: "norway"}, raw: {author: {author_id: "A901", name: "Scoped"}, works: [{work_id: "W1", title: "One", abstract: "Existing"}, {work_id: "W2", title: "Two"}]}}),
    mountWorks: async (_container, works, model, received) => { options = {...received, works, model}; }
  });
  assert.equal(options.topic, "marine");
  assert.equal(back.hidden, false);
  assert.equal(backLink.textContent, "← Back to norway authors");
  assert.equal(backLink.href, "https://plastiverse.live/norway/authors#author=A901");
  assert.deepEqual(options.filters, {topic: "marine", from: "2018", sort: "newest"});
  assert.equal(options.authorHref("A902"), "https://plastiverse.live/author#author=A902&scope=norway");
  assert.equal(authorWorksOptions([], {}, {}).authorHref("A903"), "https://plastiverse.live/author#author=A903");
  globalThis.location = {href: "https://plastiverse.live/CA_Plastics_Research_Dash/authors/A901/?scope=norway"};
  assert.equal(authorWorksOptions([], {scope: "norway"}, {}).authorHref("A904"), "https://plastiverse.live/CA_Plastics_Research_Dash/author#author=A904&scope=norway");
  globalThis.location = priorLocation;
  // Direct helper injection verifies the region loader path and merge independently.
  const abstractCalls = [];
  const scopedOptions = authorWorksOptions([{work_id: "W1", abstract: "Existing"}, {work_id: "W2"}], {scope: "norway"}, {}, {
    registry: [{slug: "norway", hostingTier: "r2"}],
    fetchImpl: async (url) => {
      abstractCalls.push(String(url));
      if (String(url).endsWith("/work_text/abstracts.json")) return {ok: true, status: 200, json: async () => ({abstracts: {W2: "Regional abstract"}})};
      throw new Error(`unexpected URL ${url}`);
    }
  });
  assert.deepEqual((await scopedOptions.abstractLoader()).abstracts, {W1: "Existing", W2: "Regional abstract"});
  assert.deepEqual(abstractCalls, ["https://data.plastiverse.live/regions/norway/work_text/abstracts.json"]);
  const pagesCalls = [];
  const pagesOptions = authorWorksOptions([{work_id: "W3"}], {scope: "california"}, {}, {
    registry: [{slug: "california", hostingTier: "pages"}],
    fetchImpl: async (url) => {
      pagesCalls.push(String(url));
      return {ok: true, status: 200, json: async () => ({abstracts: {W3: "California abstract"}})};
    }
  });
  assert.deepEqual((await pagesOptions.abstractLoader()).abstracts, {W3: "California abstract"});
  assert.deepEqual(pagesCalls, ["https://plastiverse.live/data/california/work_text/abstracts.json"]);
  assert.equal(inserted.length, 1);
  assert.match(inserted[0][1], /updates\?author=A901/);
  assert.match(inserted[0][1], /Follow this author/);
  let duplicateFollow = false;
  globalThis.document = {querySelector: (selector) => selector === "#author-redirect-link" ? {} : null, getElementById: () => null};
  const shellRoot = {...root, insertAdjacentHTML: () => { duplicateFollow = true; }};
  await mountSiteAuthorProfile(shellRoot, {
    id: "A901", load: async () => ({status: "found", raw: {author: {author_id: "A901", name: "Scoped"}, works: []}}),
    mountWorks: async () => null
  });
  assert.equal(duplicateFollow, false, "the /author fallback does not duplicate its existing Follow link");
  globalThis.document = priorDocument;
  globalThis.location = priorLocation;
}
console.log("author profile routes runtime: OK");
