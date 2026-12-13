// Post-processes the Framework build (runs automatically after `npm run build`).
// Framework 1.13.4 hardcodes parts of its page template that fail accessibility audits
// (UX-1, docs/EM_spec.md):
//   - <html> has no lang attribute (axe html-has-lang)          -> <html lang="en">
//   - the viewport meta sets maximum-scale=1, blocking zoom      -> removed (axe meta-viewport)
//   - the sidebar toggle is labelled only by title (axe label-title-only) -> adds aria-label
// The header's former "Classic site" link was removed at the H16 switch (app at the root).
// Pages with their own frontmatter head lose the config head, so addGlobalHead restores the
// font faces, favicon and site search (VD-19) there too.
import {copyFileSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync} from "node:fs";
import {dirname, join, relative, sep} from "node:path";
import {fileURLToPath} from "node:url";
import frameworkConfig from "../observablehq.config.js";
import {ATLAS_REGIONS, REGION_ROUTES} from "../src/components/region_registry.js";

const here = dirname(fileURLToPath(import.meta.url));
const dist = join(here, "..", process.env.ATLAS_FW_OUT || "dist");
const siteAssets = join(here, "..", "..", "site", "assets");
const globalData = join(siteAssets, "..", "data", "global");
const REGION_SHELL_ASSETS = ["fonts/SchibstedGrotesk-Variable-latin.woff2", "fonts/MartianMono-Regular-latin.woff2"];
const REGION_SHELL_VIEWS = new Set([
  "index", ...REGION_ROUTES.map(([, route]) => route), "institution", "topics",
  // California's hand-written module/reference pages remain static.
  "monitoring", "funding", "policy", "resources", "quality", "styleguide",
]);
const FONT_PRELOAD =
  '<link rel="preload" href="./assets/fonts/SchibstedGrotesk-Variable-latin.woff2" ' +
  'as="font" type="font/woff2" crossorigin>';
// Matches the preload at any depth (./ for root pages, ../ after nestAssets), so fixHtml is idempotent.
const FONT_PRELOAD_PATTERN = /<link\b(?=[^>]*\bhref=["'](?:\.\.?\/)+assets\/fonts\/SchibstedGrotesk-Variable-latin\.woff2["'])[^>]*>\s*/gi;
const SHARED_FONT_FACE_PATTERN = /@font-face\s*\{(?=[^}]*font-family:\s*["'](?:Schibsted Grotesk|Martian Mono)["'])[^}]*\}\s*/gi;
const SKIP_LINK ='<a class="atlas-skip-link" href="#observablehq-main">Skip to content</a>';
const CONFIG_HEAD = frameworkConfig.head;
const GLOBAL_FONT_STYLE = CONFIG_HEAD.match(/<style\b[\s\S]*?<\/style>/i)?.[0];
// FAVICON-MAIN: the config head's icon links (SVG sun and 32 px PNG) travel together, so a page with
// its own head gets both. FAVICON_LINK (the SVG link) is the presence check in addGlobalHead.
const FAVICON_LINK = /<link\b(?=[^>]*\brel="icon")(?=[^>]*\bhref="data:image\/svg\+xml[;,])[^>]*>/i;
const GLOBAL_FAVICON = [...CONFIG_HEAD.matchAll(/<link\b(?=[^>]*\brel="icon")[^>]*>/gi)]
  .map(match => match[0])
  .join("\n");
// Site search (VD-19) is loaded from the config head too, so pages with their own head get it here.
// Framework cannot resolve a head <link>/<script src> to site/assets, so the head carries an
// @import in a <style> and a small loader script instead.
const GLOBAL_SEARCH_STYLE = CONFIG_HEAD.match(
  /<style>@import url\("\.\/assets\/site_search\.css"\);<\/style>/
)?.[0];
const GLOBAL_SEARCH_SCRIPT = CONFIG_HEAD.match(
  /<script>[^<]*site_search\.js[^<]*<\/script>/
)?.[0];

if (!GLOBAL_FONT_STYLE || !FAVICON_LINK.test(GLOBAL_FAVICON) || !GLOBAL_SEARCH_STYLE || !GLOBAL_SEARCH_SCRIPT) {
  throw new Error(
    "Framework config.head must include the shared font faces, data favicon and site search assets"
  );
}

// `page` is the built file's path below dist without ".html", with "/" separators: "index" for the
// global page, "california/authors" for a California page (PLAT-1).
export function fixHtml(html, page, registry = ATLAS_REGIONS) {
  const [metadataSlug, scopeView] = page.split("/");
  const scope = registry.find(({slug, templated}) => templated && slug === metadataSlug);
  if (scope && scopeView) {
    // Framework HTML-escapes apostrophes in title text as &#x27;; keep its original title markup
    // and suffix while substituting the scope name.
    const titleName = scope.name.replace(/'/g, "&#x27;");
    html = html.replace(/<title>[\s\S]*?<\/title>/, (title) =>
      title.replaceAll("ATLAS-SCOPE-NAME-TOKEN", titleName)
    );
    html = html.replaceAll("ATLAS-SCOPE-NAME-TOKEN", scope.name);
  }
  // Add stable page metadata first; fixTemplate then owns the final head ordering.
  // Framework appends " | <config title>". Top-level pages get the brand suffix once; on every page
  // (scope pages such as "Kenya · Plastiverse Live" too) a title that already names the brand drops it.
  const titled = page.includes("/")
    ? html.replace(/<title>([^<]*Plastiverse Live[^<]*) \| Plastiverse Live<\/title>/, "<title>$1</title>")
    : html.replace(
      /<title>([^<]+) \| (?:CA Plastics Research Atlas|Plastiverse Live)<\/title>/,
      (_, title) => `<title>${title.includes("Plastiverse Live") ? title : title + " | Plastiverse Live"}</title>`
    );
  let fixed = fixShell(fixTemplate(addGlobalHead(addDescription(titled, page))), page);
  if (scope && scope.slug !== "california") {
    fixed = addScopePageMetadata(fixed, scope, scopeView || "index");
  }
  const pageParts = page.split("/");
  const pageScope = registry.find(({slug}) => slug === pageParts[0]);
  const isEmptyScopeView = pageScope?.kind === "country" && (
    (pageScope.works === 0) ||
    ((pageParts[1] === "authors" || pageParts[1] === "network") && pageScope.authors === 0)
  );
  if (isEmptyScopeView && !/<meta\b(?=[^>]*\bname=["']robots["'])[^>]*>/i.test(fixed)) {
    fixed = fixed.replace("</head>", '<meta name="robots" content="noindex">\n</head>');
  }
  const aggregate = scope?.kind === "world" || scope?.kind === "continent";
  const country = scope?.kind === "country" && metadataSlug !== "california";
  const registeredScope = registry.find(({slug}) => slug === metadataSlug);
  const staticCaliforniaPage = registeredScope?.kind === "country" &&
    !registeredScope.templated && REGION_SHELL_VIEWS.has(scopeView) && scopeView !== "quality" &&
    scopeView !== "index"; // the static home gets its canonical from src/atlas/build/assemble.py
  const hasNoindex = /<meta\b(?=[^>]*\bname=["']robots["'])(?=[^>]*\bcontent=["'][^"']*\bnoindex\b)[^>]*>/i.test(fixed);
  if (!page.includes("/") && !hasNoindex) {
    const canonicalPath = page === "index" ? "" : page;
    const canonical = `https://plastiverse.live/${canonicalPath}`;
    if (/<link\b[^>]*\brel=["']canonical["']/i.test(fixed)) {
      fixed = fixed.replace(/<link\b[^>]*\brel=["']canonical["'][^>]*>/i,
        `<link rel="canonical" href="${canonical}">`);
    } else {
      fixed = fixed.replace("</head>", `<link rel="canonical" href="${canonical}">\n</head>`);
    }
  }
  if ((aggregate || country || (staticCaliforniaPage && !hasNoindex)) && scopeView) {
    const canonicalPath = scopeView === "index" ? `${metadataSlug}/` : `${metadataSlug}/${scopeView}`;
    const canonical = `https://plastiverse.live/${canonicalPath}`;
    if (/<link\b[^>]*\brel=["']canonical["']/i.test(fixed)) {
      fixed = fixed.replace(/<link\b[^>]*\brel=["']canonical["'][^>]*>/i,
        `<link rel="canonical" href="${canonical}">`);
    } else {
      fixed = fixed.replace("</head>", `<link rel="canonical" href="${canonical}">\n</head>`);
    }
  }
  // Social metadata follows the final canonical and description. Internal/noindex pages and
  // utility redirects should not advertise a preview.
  const scopeRecord = registry.find(({slug}) => slug === metadataSlug);
  const emptyCountry = scopeRecord?.kind === "country" && (
    scopeRecord.works === 0 ||
    ((scopeView === "authors" || scopeView === "network") && scopeRecord.authors === 0)
  );
  if (!hasNoindex && !emptyCountry &&
      !/<meta\b(?=[^>]*\bhttp-equiv=["']refresh["'])[^>]*>/i.test(fixed)) {
    const canonical = fixed.match(/<link\b(?=[^>]*\brel=["']canonical["'])(?=[^>]*\bhref=["']([^"']+)["'])[^>]*>/i)?.[1];
    const pageTitle = fixed.match(/<title>([\s\S]*?)<\/title>/i)?.[1];
    const description = fixed.match(/<meta\b(?=[^>]*\bname=["']description["'])(?=[^>]*\bcontent="([^"]*)")[^>]*>/i)?.[1];
    if (canonical && pageTitle && description) {
      fixed = setSocialMetadata(fixed, {
        type: page.startsWith("author/") ? "profile" : "website",
        title: pageTitle, description, canonical,
      });
    }
  }
  if (page === "about" && fixed.includes('data-coverage="works"')) {
    fixed = fillAboutCoverage(fixed);
  }
  if (page === "author" && !fixed.includes("author_page.js")) {
    fixed = fixed.replace("</body>", '<script type="module" src="./assets/author_page.js"></script>\n</body>');
  }
  const [scopeSlug, view] = page.split("/");
  const sharedShellPage = page === "author" || (
    REGION_SHELL_VIEWS.has(view) && ATLAS_REGIONS.some(({slug}) => slug === scopeSlug)
  );
  if (sharedShellPage && !fixed.includes("region_shell.css")) {
    fixed = fixed.replace("</head>", '<link rel="stylesheet" href="./assets/region_shell.css">\n</head>');
  }
  const output = nestAssets(fixed, page);
  if (output.includes("ATLAS-SCOPE-NAME-TOKEN")) {
    throw new Error(`Unreplaced scope placeholder in ${page}`);
  }
  return output;
}

const SCOPE_VIEW_LABELS = Object.freeze({
  index: "Overview",
  evidence: "Evidence map",
  authors: "Authors",
  institutions: "Institutions",
  network: "Collaboration network",
  topics: "Topics",
  about: "About",
  search: "Search",
  glossary: "Glossary",
  institution: "Institution",
  funding: "Funding",
  monitoring: "Monitoring",
  policy: "Policy",
  resources: "Resources",
});

// "{where}" becomes "in <scope>" or "worldwide", so every indexable scope page has its own description.
const SCOPE_VIEW_DESCRIPTIONS = Object.freeze({
  index: "Plastics research {where}: an overview of publications, researchers, institutions and topics.",
  evidence: "Evidence map of plastics research {where}: filter studies by topic, year and source.",
  authors: "Find researchers who study plastics {where}, with their publications and topics.",
  institutions: "Institutions that publish plastics research {where}, with their publications and topics.",
  network: "Who works with whom in plastics research {where}: co-authorship between researchers.",
  topics: "How the topics of plastics research {where} change over time.",
  funding: "Who funds plastics research {where}: awards and acknowledged funders.",
  about: "How the evidence on plastics research {where} is collected, screened and updated.",
  glossary: "Plain-language definitions of terms used in the evidence on plastics research {where}.",
  search: "Search publications, researchers and institutions in plastics research {where}.",
});

function escapeAttribute(value) {
  return value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;")
    .replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function decodeAttribute(value) {
  return value.replace(/&(?:amp|quot|#x27|lt|gt);/g, entity => ({
    "&amp;": "&", "&quot;": '"', "&#x27;": "'", "&lt;": "<", "&gt;": ">",
  })[entity]);
}

function setSocialMetadata(html, {type, title, description, canonical}) {
  const tags = [
    ["property", "og:type", type], ["property", "og:site_name", "Plastiverse Live"],
    ["property", "og:title", title], ["property", "og:description", description],
    ["property", "og:url", canonical], ["property", "og:image", "https://plastiverse.live/assets/social_card.jpg"],
    ["property", "og:image:width", "1200"], ["property", "og:image:height", "630"],
    ["property", "og:image:alt", "Plastiverse Live: plastics research evidence map"],
    ["name", "twitter:card", "summary_large_image"],
  ];
  for (const [attribute, key, value] of tags) {
    const re = new RegExp(`<meta\\b(?=[^>]*\\b${attribute}=["\\\x27]${key}["\\\x27])[^>]*>`, "gi");
    const tag = `<meta ${attribute}="${key}" content="${escapeAttribute(decodeAttribute(value))}">`;
    let inserted = false;
    html = html.replace(re, () => {
      if (inserted) return "";
      inserted = true;
      return tag;
    });
    if (!inserted) html = html.replace("</head>", () => `${tag}\n</head>`);
  }
  return html;
}

function addScopePageMetadata(html, scope, view) {
  const label = SCOPE_VIEW_LABELS[view] || "Research";
  const title = view === "index"
    ? `${scope.name} | Plastiverse Live`
    : `${label} · ${scope.name} | Plastiverse Live`;
  const where = scope.kind === "world" ? "worldwide" : `in ${scope.name}`;
  const description = (SCOPE_VIEW_DESCRIPTIONS[view] || `${label} for plastics research {where}.`)
    .replace("{where}", () => where);
  const safeTitle = escapeAttribute(title);
  const safeDescription = escapeAttribute(description);
  let fixed = html.replace(/<title>[\s\S]*?<\/title>/i, `<title>${safeTitle}</title>`);
  if (/<meta\b(?=[^>]*\bname=["']description["'])[^>]*>/i.test(fixed)) {
    fixed = fixed.replace(/<meta\b(?=[^>]*\bname=["']description["'])[^>]*>/i,
      `<meta name="description" content="${safeDescription}">`);
  } else {
    fixed = fixed.replace("</head>", `<meta name="description" content="${safeDescription}">\n</head>`);
  }
  if (/<meta\b(?=[^>]*\bproperty=["']og:title["'])[^>]*>/i.test(fixed)) {
    fixed = fixed.replace(/<meta\b(?=[^>]*\bproperty=["']og:title["'])[^>]*>/i,
      `<meta property="og:title" content="${safeTitle}">`);
  }
  if (/<meta\b(?=[^>]*\bproperty=["']og:description["'])[^>]*>/i.test(fixed)) {
    fixed = fixed.replace(/<meta\b(?=[^>]*\bproperty=["']og:description["'])[^>]*>/i,
      `<meta property="og:description" content="${safeDescription}">`);
  }
  return fixed;
}

// data/ and assets/ stay at the site root, so a page in a subfolder needs ../assets/ where the
// config head (written for a root page) says ./assets/. Framework's own URLs never use ./assets/.
export function nestAssets(html, page) {
  const depth = page.split("/").length - 1;
  if (!depth) return html;
  return html.replace(/(["'(])\.\/assets\//g, `$1${"../".repeat(depth)}assets/`);
}

// Keep site/assets as the only source of truth, but put the shell stylesheet and its local fonts in
// Framework's standalone output. Assembly overlays the same files from site/, so deployed URLs match.
export function copyRegionalShellAssets(output = dist) {
  const assets = join(output, "assets");
  mkdirSync(join(assets, "fonts"), {recursive: true});
  copyFileSync(join(siteAssets, "region_shell.css"), join(assets, "region_shell.css"));
  for (const asset of REGION_SHELL_ASSETS) copyFileSync(join(siteAssets, asset), join(assets, asset));
}

// Framework gives source modules content-hashed names. Publish a stable entrypoint for the shared
// works table so canonical static pages can import the same table after site assembly.
export function copyAuthorTableAssets(output = dist) {
  const components = join(output, "_import", "components");
  const names = readdirSync(components);
  const table = names.find(name => /^ev_table\.[a-f0-9]+\.js$/.test(name));
  const model = names.find(name => /^ev_table_model\.[a-f0-9]+\.js$/.test(name));
  if (!table || !model) throw new Error(`Could not resolve built works table modules in ${components}`);
  const assets = join(output, "assets");
  mkdirSync(assets, {recursive: true});
  writeFileSync(join(assets, "author_works_table.js"),
    `export {mountWorksTable} from "../_import/components/${table}";\n` +
    `export {profileRowsFromWorks} from "../_import/components/${model}";\n`);
  copyFileSync(join(here, "..", "src", "components", "ev_table.css"), join(assets, "author_works_table.css"));
  return {table, model};
}

function addGlobalHead(html) {
  // Framework front matter and generated region pages may carry historical face copies.
  // The config head is the single source of truth for both shared local faces.
  const withoutLocalFaces = html.replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi, style => {
    if (style.includes("PV_SHARED_FONT_FACES")) return style;
    return style
      .replace(SHARED_FONT_FACE_PATTERN, "")
      .replace(/^<style\b[^>]*>\s*<\/style>\s*$/i, "");
  });
  const missing = [];
  if (!/@font-face\b[\s\S]*?font-family:\s*["']Schibsted Grotesk["']/i.test(withoutLocalFaces)) {
    missing.push(GLOBAL_FONT_STYLE);
  }
  if (!FAVICON_LINK.test(withoutLocalFaces)) {
    missing.push(GLOBAL_FAVICON);
  }
  if (!/site_search\.css/.test(withoutLocalFaces)) missing.push(GLOBAL_SEARCH_STYLE);
  if (!/site_search\.js/.test(withoutLocalFaces)) missing.push(GLOBAL_SEARCH_SCRIPT);
  return missing.length ? withoutLocalFaces.replace("</head>", `${missing.join("\n")}\n</head>`) : withoutLocalFaces;
}

function fixShell(html, page) {
  let fixed = html.replace(SKIP_LINK, "");
  fixed = fixed.replace(/<body>\s*/, "<body>");
  fixed = fixed.replace("<body>", "<body>\n" + SKIP_LINK + "\n");
  fixed = fixed.replace(/<label id="observablehq-sidebar-close"[^>]*><\/label>/, "");
  fixed = fixed.replace(
    /<input id="observablehq-sidebar-toggle" type="checkbox" title="([^"]*)" aria-label="([^"]*)">/,
    '<input id="observablehq-sidebar-toggle" type="checkbox" title="$1" aria-label="$2" aria-hidden="true" tabindex="-1">'
  );
  fixed = fixed.replace(
    /(<li class="observablehq-link observablehq-link-active"><a)(?![^>]*\baria-current=)/g,
    '$1 aria-current="page"'
  );
  if (page === "california/index") {
    fixed = fixed.replace(
      /(<li class="observablehq-link observablehq-link-active"><a)(?![^>]*\baria-label=)/,
      '$1 aria-label="Overview"'
    );
  }
  return fixed;
}

function fixTemplate(html) {
  let foundFontPreload = false;
  const withoutDuplicatePreloads = html.replace(FONT_PRELOAD_PATTERN, match => {
    if (foundFontPreload) return "";
    foundFontPreload = true;
    return match;
  });
  let fixed = withoutDuplicatePreloads
    .replace(/<html>/, '<html lang="en">')
    .replace(/(<meta name="viewport" content="[^"]*?),\s*maximum-scale=1/, "$1")
    .replace(/<input id="observablehq-sidebar-toggle" type="checkbox" title="([^"]*)">/,
      '<input id="observablehq-sidebar-toggle" type="checkbox" title="$1" aria-label="$1">')
    // Owner 2026-11-17: page titles are not links. Framework wraps every heading with an id in a
    // self-link; unwrap it on h1 only (section headings keep their anchors for deep links).
    .replace(/(<h1\b[^>]*>)<a class="observablehq-header-anchor" href="#[^"]*">([\s\S]*?)<\/a>(<\/h1>)/g, "$1$2$3");
  // Preserve an existing preload's position. Insert one only when Framework has none.
  if (!foundFontPreload) fixed = fixed.replace("</head>", `${FONT_PRELOAD}\n</head>`);
  return fixed;
}

// Plain-language meta descriptions per built page (SEO audit). Keyed by page path without .html.
export const PAGE_DESCRIPTIONS = {
  index: "Plastiverse Live is a living evidence map of plastics research worldwide, from one global search to country and regional views.",
  about: "What Plastiverse Live covers, where its global plastics research data comes from, and how to cite, reuse or correct it.",
  methods: "How Plastiverse Live searches for plastics research, assigns works to regions, builds author profiles and evaluates coverage.",
  "california/index": "Overview of the California evidence map on Plastiverse Live, an independent guide to research on plastics in California.",
  "california/authors": "Researchers working on plastics in California, with their publications and affiliations.",
  "california/network": "Interactive map of who co-authors plastics research with whom among California authors.",
  "california/institutions": "Universities, agencies and other organisations active in California plastics research.",
  "california/institution": "One institution's plastics research: publications, lead authors, topics and collaborators.",
  "california/monitoring": "Monitoring programmes and observations of plastics in California, with sources, locations and licence details.",
  "california/funding": "Grants and funding programmes that support California plastics research, with totals by source and year.",
  "california/evidence": "California evidence map of plastics research: filter studies by topic, year and source.",
  "california/policy": "Timeline of California and related policies on plastics, with dates and the sources behind each entry.",
  "california/resources": "Related resources on plastics in California, including data portals, reports and the organisations that maintain them.",
  "california/about": "About the California evidence map: what it covers, how the data is sourced, and how to cite it.",
  explore: "Explore plastics research by country, topic and year: publications, authors, institutions and evidence from open data.",
  funding: "Open federal calls and past federal awards for plastics research in the United States, with the source of every entry.",
  groups: "Community groups around the world that work on plastic pollution, on one map, with links to each group.",
  glossary: "Plain-language definitions of the terms used on Plastiverse Live.",
  quality: "How accurate the global plastics search is: a labelled sample will show precision and recall, and no figure is published until it is complete.",
  "california/quality": "How accurate the California evidence map labels are, how the labelled sample is built, and the current status of the checks.",
  "california/topics": "How California plastics research topics change by year, which appear together, and which show a rising share, with each label's accuracy.",
  "california/glossary": "Plain-language definitions of terms used in the California evidence map on Plastiverse Live.",
  ...Object.fromEntries(ATLAS_REGIONS.filter(({templated}) => templated).map(({slug, name}) => [
    `${slug}/index`,
    `${name}: plastics research from the global OpenAlex corpus, with evidence, researcher, institution and topic views for this scope.`,
  ])),
  ambassadors: "Become a local ambassador: check whether your institution can join Plastiverse Live, and see which regions are open.",
  ambassador_terms: "The contribution terms for Plastiverse Live ambassadors: what you agree to, how your name is shown and what happens to your information.",
  "california/styleguide": "Reference for the shared styles, icons, filters, tables, charts and accessible components used throughout Plastiverse Live.",
};

export function addDescription(html, page) {
  const text = PAGE_DESCRIPTIONS[page];
  if (!text || /<meta name="description"/.test(html)) return html;
  const content = text.replace(/&/g, "&amp;").replace(/"/g, "&quot;");
  const title = html.match(/<title>([^<]+)<\/title>/)?.[1];
  const social = ["about", "methods"].includes(page) && title
    ? `<meta property="og:title" content="${title}">
<meta property="og:description" content="${content}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Plastiverse Live">
` : "";
  return html.replace("</head>", `<meta name="description" content="${content}">
${social}</head>`);
}

function fillAboutCoverage(html) {
  const readGlobal = (file) => JSON.parse(readFileSync(join(globalData, file), "utf8"));
  const search = readGlobal("global_counts.json");
  const countries = readGlobal("countries.json");
  const graphs = readGlobal("graphs/graphs_manifest.json");
  const number = new Intl.NumberFormat("en");
  const date = new Intl.DateTimeFormat("en-GB", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC"
  });
  const counts = {
    works: search.totals.works_all,
    countries: countries.countries.length,
    regions: ATLAS_REGIONS.length,
    authors: graphs.author_graph.backbone.authors_seen
  };
  const dated = `Search count: ${date.format(new Date(search.fetched_at))}. Country profiles: ${date.format(new Date(countries.generated_at))}. Author count: ${date.format(new Date(graphs.generated_at))}.`;
  return html.replace(/(data-coverage="(\w+)">)[^<]+/g, (_, marker, key) =>
    marker + (key === "dates" ? dated : number.format(counts[key]))
  );
}

// BQ-R1 (A3-C4): renamed routes keep a redirect stub at the old path (search and hash kept).
export const ROUTE_STUBS = {"california/experts": "authors"};

export function redirectStub(target) {
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Authors</title><meta name="robots" content="noindex">
<link rel="canonical" href="./${target}"><meta http-equiv="refresh" content="0; url=./${target}">
<script>location.replace("./${target}" + location.search + location.hash)</script></head>
<body><p>This page moved to <a href="./${target}">Authors</a>.</p></body></html>
`;
}

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, out);
    else if (name.endsWith(".html")) out.push(path);
  }
  return out;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  copyRegionalShellAssets(dist);
  copyAuthorTableAssets(dist);
  let changed = 0;
  for (const file of walk(dist)) {
    const before = readFileSync(file, "utf8");
    const page = relative(dist, file).split(sep).join("/").replace(/\.html$/, "");
    const after = fixHtml(before, page);
    if (after !== before) {
      writeFileSync(file, after);
      changed += 1;
    }
  }
  for (const [from, to] of Object.entries(ROUTE_STUBS)) writeFileSync(join(dist, `${from}.html`), redirectStub(to));
  console.log(`postbuild: fixed ${changed} HTML files in ${dist}`);
}
