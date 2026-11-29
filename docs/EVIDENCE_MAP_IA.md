# One evidence map, many scopes: information architecture for a global Plastiverse Live

Status: accepted by the owner 2026-11-29 (H72: all defaults D1-D7). Owner constraint: keep the landing page story map component (`framework/src/components/landing_story.js`); the redesign must not remove it. Written by the lead after the owner asked for a critical look at whether the California page design is the right way to scale to every region. Nothing here is built yet. Related: `docs/SITE_GLOBAL_LENS_PLAN.md` (global About and Methods, in progress), `docs/ALERTS_GLOBAL_DESIGN.md`, `docs/GP_SCALE_3_TIERS.md`.

## 1. What the site is

Owner framing (2026-11-29): Plastiverse Live is a **living systematic evidence map and bibliometrics dashboard**, not an atlas. That changes the unit of design:

- The product is one continuously updated evidence base (screened works, coded by topic, study type, matrix and place) plus bibliometric views over it (authors, institutions, collaboration, funding, trends).
- A country or sub-national region is a **scope**: a filter on that evidence base. World, continent, country and region (California) are four sizes of the same thing.
- Methods, screening rules, glossary and provenance describe the whole map. They are written once.

The current design treats each region as its own small atlas with ten pages, its own About, its own Glossary and its own Search. That was right for one state. It is wrong for 250 places.

## 2. What we measured

Local Chromium on the assembled site (stage 2, 78 regions), 2026-11-29.

| Fact | Value | Why it matters |
|------------------------|------------------------|------------------------|
| Works per region | median 30; 47 of 78 regions have 50 or fewer, 24 have 10 or fewer | Ten pages per region are mostly empty for most countries |
| China Authors page | 31.9 MB downloaded (`index.json` 29.6 MB raw, about 4 MB brotli) | The phone parses 29 MB of JSON to show a list |
| China Institutions page | 136,744 DOM nodes, page about 1,000,000 px tall | Every institution rendered at once; unusable, slow, fails axe's time budget |
| China Evidence page | 20.1 MB (`works_detail.json` 16 MB) | Full detail loaded before the first row is shown |
| `index.json` contents | authors 16.5 MB + works 15.3 MB in one file | Authors and Institutions pages load every work too, and compute in the browser |
| Region About and Glossary | identical across regions apart from the name | 500 near-duplicate pages at full rollout |
| Region menu | inlined in every region page | Each rollout stage rewrites every existing region page (stage 2 touched all of them) |
| Region footer "Get updates" | links to the California ntfy topic on every region | Bug: wrong alerts for every non-California reader |
| R2 cache | `cf-cache-status: DYNAMIC` on region JSON | Every view is an R2 read; free tier is 10M reads/month |
| Storage | 752 MB for 78 regions (about 14 KB per work per scope); global partition is 136,074 works | Fits the 10 GB free tier, but each scope keeps its own copy of authors and works |

California works today because it is small (1,612 works, 4.6 MB Authors page). The United States, China, India and the world scope will not.

## 3. Design principles for this product

1.  **Separate Read from Operate.** Methods, glossary, screening rules and "how this stays current" are Read content: one global place, deep-linked. Data views are Operate surfaces: tables, filters, maps, drawers, and only a one-line provenance note with a "How we count this" link.
2.  **Scope is a control, not a site.** The same views, URLs and components at every scope. A reader who learns the China evidence table already knows the Kenya one.
3.  **One source of truth per fact.** New works are rows in the table, flagged and filterable, not a second list that repeats them. An author's profile lives once (the GX global profile), not in every country they published from.
4.  **Density adapts to the data.** A region with 4 works gets one page that shows all 4. Tabs appear only when a view has enough to show. Empty views do not exist.
5.  **Budget every view.** First data for any view: at most 500 KB on the wire and 2 MB parsed; at most about 5,000 DOM nodes; long lists page or virtualise. Enforced in CI like the axe check.
6.  **Keep every California feature.** Nothing is removed; features move to the place where they make sense at every scope (table below).

## 4. Proposed structure

### Global layer (once)

| Page | Holds |
|------------------------------------|------------------------------------|
| Home | What the evidence map is, scope picker (map + search), headline counts, entry to each task |
| Methods | Search strategy, screening, coding (topics, study type, matrix), place assignment, authors and institutions, bibliometric indicators, quality and gold labels, update cadence, limits. Includes the pipeline flow diagram now on California Evidence |
| About | Who runs it, licences, how to cite, corrections, ambassadors, funding of the project |
| Glossary | One glossary; every view links terms to it |
| Search | One search with a scope filter (today each region has its own search page) |
| Get updates | The alerts flow (ALERTS-GLOBAL) with scope preselected |
| Data | Downloads per scope (Parquet/CSV), API notes, Zenodo |
| Author profile | GX global profile, used from every scope |

### Scope layer (same template for world, continent, country, region)

URL `/{scope}/{view}` keeps today's region URLs (`/china/`, `/california/authors`).

| View | Holds | Notes |
|------------------------|------------------------|------------------------|
| Overview | Headline counts, works per year, top topics, top institutions, top authors, partner countries, "N works added in the last 14 days" linking to the filtered table, one "About this scope's data" panel (coverage, local partners, ambassadors, known gaps) | Replaces per-region About |
| Evidence | Evidence heatmap (topic x study type / matrix), trends, and the interactive publications table | Topics folds in here as a tab or facet. New works are flagged rows (section 5) |
| Authors | Paged, sortable author list with filters; drawer opens the GX global profile | No full author dump per scope |
| Institutions | Paged list with tiers and the map; institution detail page |  |
| Network | Collaboration network (already bounded, 0.8 MB for China) |  |
| Modules | Monitoring, Funding, Policy, Related resources appear for a scope only when it has that data | California keeps all of them; other scopes gain them as ambassadors or sources add data |

Small scopes (under about 50 works, owner to confirm the number) render Overview, Evidence and Authors as sections of one page with no tabs. Larger scopes get tabs.

Navigation: global top bar (Home, Evidence map, Authors, Groups, Methods, About, Get updates) plus a scope bar under it (scope switcher as a searchable combobox that reads the registry JSON at run time, then the scope's view tabs). Breadcrumb `World / Asia / China`.

Internal pages (Styleguide, Quality dashboards for maintainers) leave public navigation.

## 5. New publications: flag rows, drop the breakout box

The "New in the last 2 weeks" callout on Evidence repeats rows that are already in the table, goes stale between builds, and pushes the table down. In an Operate surface the reader's question is "what changed in the slice I am looking at", which the table can answer directly:

- A "New" badge on rows added since the last 14 days (by date added to the map, not publication date), with the date in the tooltip and the screen-reader label.
- A filter chip in the table toolbar: "New (12)". It combines with every other filter, so "new wastewater works in Kenya" is one click.
- A sort option "Recently added".
- Overview keeps a single line: "12 works added in the last 14 days. Show them" (opens the table with the chip on). Alerts email the same set.

This needs one build-time field per work (`added_on`), which the daily ingest already knows.

## 6. Data, speed and the \$0 budget

All of this stays static. The change is what we precompute and how we split it.

1.  **Per-view payloads, built at deploy.** Each scope gets `summary.json` (overview, at most 150 KB) and per-view list shards (for example 200 rows per shard in the default sort). The browser loads the first shard and fetches more on scroll or page change.
2.  **Filters without loading everything.** Each scope keeps a compact facet index (the existing `bundle/facets.bin` bitsets already do this) so filters and counts run on small integer arrays; rows for the matching ids come from the shards. Option: read the existing `bundle/parquet/works.parquet` with HTTP range requests (a small Parquet reader is a new dependency, owner decision D3).
3.  **Shared detail, not copies.** Work detail and author detail live once in global shards keyed by id (GX-3 already does this for authors). Every scope references ids. This removes the 16 MB author block from each country and stops duplicating a work across the countries it touches.
4.  **Edge cache on the data host.** One Cloudflare Cache Rule ("cache everything" on `data.plastiverse.live`, edge TTL 1 day, free plan) plus content-hashed shard names. Reads then hit the edge, not R2, so the 10M free reads cannot be exhausted by traffic. Owner dashboard step.
5.  **Build scale.** Move the ten generated `framework/src/<slug>/*.md` copies to Observable Framework parameterised routes (`[scope]/…` with `dynamicPaths`, available since Framework 1.12; we run 1.13.4). One template per view in Git instead of 2,500 files, and a rollout stage no longer rewrites every region page. The region menu becomes runtime data.
6.  **Budgets in CI.** A `check_scope_payload_budget.py` step fails a build when any view's first data exceeds the budget in principle 5, measured on the largest scope.

Cost check: GitHub Pages stays well under its 1 GB site limit because data lives on R2; R2 storage falls (shared detail) and stays far under 10 GB; writes stay under the 800,000/month ceiling we set; reads move to the edge cache. Hosting remains \$0.

## 7. Where every California feature goes

| California today | New home |
|------------------------------------|------------------------------------|
| Overview, four task cards | Scope Overview (cards become the view tabs) |
| "How this atlas is built", "How the Atlas stays current" | Global Methods (Overview keeps a one-line provenance note) |
| Authors (filters, drawer, rising authors) | Scope Authors, paged; drawer uses the GX profile |
| Collaboration network | Scope Network |
| Institutions (tiers, map, detail) | Scope Institutions, paged |
| Monitoring map | Module on scopes with monitoring data |
| Funding | Module on scopes with funding data |
| Evidence: trends, heatmap, table | Scope Evidence |
| Evidence: "New in the last 2 weeks" | Flagged rows, "New" chip, Overview line (section 5) |
| Evidence: pipeline flow | Global Methods, with per-scope counts where useful |
| Policy timeline | Module (California now; other scopes when data exists) |
| Related resources | Module |
| Topics | Evidence tab or facet |
| Quality | Global Methods section plus a maintainer page outside public nav |
| About, Glossary, Search | Global pages; scope keeps an "About this scope's data" panel |
| Styleguide | Internal |
| Expert page (legacy `expert.html`) | Redirect to the scope Authors view (URL kept) |

## 8. Order of work

Each slice ships on its own and keeps every page working.

1.  **Global Read layer**: global Methods, About and Glossary; region About and Glossary become the "About this scope's data" panel and links. (Phase 1 of SITE-GLOBAL-LENS is building Methods and About now.) Fix the California ntfy link on every region.
2.  **Data diet** (largest user impact): split `index.json`, page Authors and Institutions, load Evidence detail on demand, add the payload budget check. Measure on China.
3.  **Evidence view**: fold Topics in, flagged new rows and the "New" chip, remove the callout.
4.  **Scope shell**: scope bar, runtime switcher, parameterised routes, single-page layout for small scopes, continent and world scopes on the same template.
5.  **Modules**: Monitoring, Funding, Policy, Resources as data-driven sections.
6.  **Owner step**: Cloudflare Cache Rule; then content-hashed shard names.

Before slice 4, prototype the scope shell on three real scopes (China, Kenya, a 3-work territory) at 1440 and 390 px for owner review.

## 9. Owner decisions (accepted 2026-11-29: every default in bold)

- D1. Adopt the scope model (one template for world, continent, country, region)? **Yes.**
- D2. Small-scope threshold for the one-page layout: **50 works**.
- D3. Filtering large scopes: **prebuilt shards plus the existing facet bitsets (no new dependency)**, or a small Parquet range-reader library (new dependency).
- D4. New-works window: **14 days, by date added to the map**.
- D5. Rename public "Atlas" wording to "evidence map" across the site and PRODUCT.md: **yes**, with "Plastiverse Live: a living evidence map of plastics research" as the descriptor.
- D6. Add the Cloudflare Cache Rule on the data host: **yes** (owner dashboard step, about 5 minutes).
- D7. Pause GP-SCALE-2 stages 3-4 until slice 2 lands? **No for small countries (they are cheap and fast); yes for the five largest remaining countries** (for example United States, India, Japan, Germany, United Kingdom) so readers never see 30 MB pages.
## 10. Collaboration network at global scale

Owner review 2026-11-29: the global author graph is effectively impossible to navigate; California
works because it has about 400 authors. Measured on the global author graph (20,000 authors, 60,000
links, 1,226 Louvain communities):

- **Overview has no readable shape.** Each community is laid out alone and the communities are
  packed on a sunflower spiral, so the picture is a dense grey core inside rings of one-author
  communities. Links between communities do not shape the layout, so co-authors land far apart.
- **Selection loses the neighbourhood.** The camera zooms to a fixed ratio on the chosen author, so
  most co-authors are off screen. Neighbours render as faint white discs without labels, faded
  non-neighbours stay large and cover the canvas, and links are hairlines. The side panel lists the
  strongest co-authors, but the graph does not show them.

The fix is the same principle as the rest of this document: show what a reader can use at each
scope, and adapt to the size of the data.

1. **Focus view (ego network) is the default above about 1,500 authors.** Search or arrive from an
   author profile, then draw that author, their strongest co-authors (up to 30) and the strongest
   links among them (up to about 150 nodes), with a fresh force layout computed in the browser
   (cheap at that size). Every node is labelled, link width shows shared works, and a "Expand"
   action on any neighbour adds its strongest ties. Data: per-author top co-author lists built at
   deploy and stored in the GX-3 author shards, so no new file family and no full graph download.
2. **Overview becomes a community map.** One node per collaboration community (top 150 by
   authors), sized by authors, labelled by its most connected author plus its top topic and
   country, linked by shared works between communities. Selecting a community drills into its own
   internal layout (which the build already computes). Same drill-down pattern as the alerts and
   groups maps.
3. **Selection rules for every graph.** Non-neighbours fade to about 10% opacity and shrink;
   neighbours keep colour and labels; the selected node's links thicken; the camera fits the
   neighbourhood's bounding box with padding instead of a fixed zoom; hovering a name in the panel
   highlights the node and the reverse.
4. **Scope adaptivity.** Scopes up to about 1,500 authors (California, most countries) keep today's
   full graph with the selection rules above. Larger scopes and the world open in Focus view with
   the community map one click away.
5. **Phone.** Focus view with a list of co-authors; the community map as a ranked list with
   drill-down.
6. **Accessibility.** The table and details panel stay the source of truth for screen readers, as
   now.

**Silos and bridges are the point (owner, 2026-11-29).** Every network view must show who works only
with each other and who works across institutions, topics and regions. At global scale most authors
cluster by region and a few authors carry most international collaboration; the viewer must make
both visible, as the California network does with clusters and its "How California authors
collaborate" measures. So:

- With no author chosen, the world graph opens on the community map (the silo overview), coloured
  by each community's dominant country or continent, with each community's openness (share of its
  links that leave it) and its partner communities.
- Per-author bridge measures from the graph: co-author countries, co-author communities,
  participation coefficient across communities, and share of shared works with other countries.
  "Colour by: Bridging" in the whole network and a ranked "Bridge authors" list.
- Focus view marks same-country and other-country co-authors and cross-country links, and states
  the author's reach in plain words.
- A summary of the snapshot: share of links inside one country, inside one community, authors whose
  co-authors are all in their own country, modularity. These describe collaboration patterns, not
  quality.
- Region and California networks keep their cluster colouring and collaboration measures.

Build order: selection rules (small, helps every graph today), then Focus view, then the community
map with silo and bridge measures.
