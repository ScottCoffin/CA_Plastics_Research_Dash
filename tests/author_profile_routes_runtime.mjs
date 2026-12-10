import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import {authorProfileHref} from "../framework/src/components/atlas.js";
import {parseAuthorRoute} from "../framework/src/components/global_author.js";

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
console.log("author profile routes runtime: OK");
