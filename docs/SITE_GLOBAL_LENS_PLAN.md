# Site global lens

Owner request, 29 November 2026. Phase 1 adds site-wide About and Methods and
makes them the destinations for global navigation. The global OpenAlex search is
the common starting point. Country profiles, regional atlases and California's
screened collection are distinct views. Rollout and review status vary by view.

## Public surface audit

Line references identify the sources reviewed at the start of phase 1. Generated
country routes and entity pages are grouped by template because one source owns
each family. The Framework build supplies its default title suffix. Postbuild
supplies descriptions, and assembly adds metadata to the two home pages.

| Public page or family | Evidence and finding | Proposed change |
| --- | --- | --- |
| Home, desktop navigation and mobile footer | `framework/src/index.md:22,62–81,84–88`. About and Methods pointed to California. The regions band promises daily updates, funding, monitoring and policy for each atlas, and its examples all lead to California. The map labels Norway as in preparation. The footer offers a California feed and alert topic without naming the scope. | Slice 1 repoints the links and exposes them in the footer. Slice 2 describes global search first, labels California examples and uses rollout-aware map copy. Label existing alerts as California in slice 2. |
| Home picker and map | `framework/src/components/landing_story.js:1022–1027,1079`. Two-region picker and hard-coded California and Norway treatments predate the registry rollout. | Slice 2 uses registered atlas destinations, with country profiles available through Explore. Keep California's role in the story clearly labelled. |
| Global Framework titles, descriptions and social tags | `framework/observablehq.config.js:180–183`, `framework/scripts/postbuild.mjs:144–178`. Root routes inherit a California title suffix. Home description says “organised region by region, starting with California”. Explore, Groups and Author lack their own descriptions. Global Framework routes lack a consistent social preview. | Slice 1 fixes the root titles and homepage description and adds About and Methods descriptions and Open Graph tags. Slice 5 fills remaining title, description and social metadata from the current route and its editorial scope. |
| Explore desktop and mobile, footer, picker and map | `framework/src/explore.md:22–42,60–75`, `framework/src/components/explore.js:80–81,233–234,346–360`. The nav points to California About. Country atlas links and picker show California and Norway only. Footer advertises California alerts and uses a State disclaimer. | Slice 1 repoints the nav and provides footer access on mobile. Slice 3 derives atlas destinations from the registry and preserves the country profile when an atlas is pending. Slice 3 labels the alert scope and aligns footer credit. |
| Community Groups, desktop and mobile navigation and footer | `framework/src/groups.md:25–58,82–87`. Desktop and mobile reference links point to California. Mobile offers just two atlas shortcuts. Picker repeats the two-region framing and the footer uses California alerts and a State disclaimer. Directory evidence and corrections text already describe the global roster. | Slice 1 repoints the references. Slice 4 aligns the picker and mobile atlas links with rollout. Slice 4 aligns footer credit and alert scope. |
| Ambassadors and contribution terms | `framework/src/ambassadors.md:24–43,56–57,91–105,135–146`, `framework/src/ambassador_terms.md:17–22,28–56,62`. Global navigation points to California About. The introduction says the site grows region by region. A Norway example and some onboarding claims describe region creation rather than the rollout. The contribution terms are already global. | Slice 1 fixes navigation. Slice 4 describes the global atlas and the local verification role, verifies onboarding copy against the implemented rules, and preserves the approved terms. |
| Global Data Quality | `framework/src/quality.md:22–27,32–49`. Global text correctly describes unscreened hits and the labelled sample. It sends readers to California About for label limitations. Footer groups the generic About link with California resources. | Slice 1 links to global Methods and moves About and Methods to the main-site footer. Keep the clearly labelled California quality comparison. Slice 6 reviews the search control and footer. |
| Global interactive Author and global generated Author SEO | `framework/src/author.md:2–10`, `framework/observablehq.config.js:133–176`, `src/atlas/build/global_seo.py:110–179`. Interactive route is noindex with a global title in source. The SEO route already describes global query matches and uses independent Person metadata. Shared author header search can default to California, and static pages lack reference links and social tags. | Slice 1 gives the interactive profile access to global references and normalises its title. Slice 5 adds profile social metadata and links. Slice 6 fixes search scope once its target is settled. |
| Global shell fallback, desktop and mobile search | `framework/observablehq.config.js:38–49,110–176,180–232`, `site/assets/site_search.js:10,400`. Fallback header, sidebar and footer carry California-specific navigation. Explicit regional pages have their own context and route links. Root header search defaults to California when no region is inferred. | Slice 1 fixes fallback references and preserves regional links. Slice 6 updates global fallback/search while retaining region-aware search and menu behaviour. |
| California Overview | `framework/src/california/index.md:2`, `framework/scripts/postbuild.mjs:147`, `site/index.html:6–19`, `src/atlas/build/assemble.py:48–69`. California-specific description is correct. Assembly reuses the classic head, including California Open Graph and Atom metadata. The root also advertises the California Atom feed. | Keep California scope on the California route. Slice 5 checks canonical and Open Graph URLs and names the feed scope. |
| California About, Glossary and Quality | `framework/src/california/about.md:2–7`, `framework/src/california/glossary.md:2–7`, `framework/src/california/quality.md:2–7`, `framework/scripts/postbuild.mjs:157–165`. California's screening, local source terms, labels, releases and corrections are intentionally regional. The About title can be clearer when reached from global Methods. | Preserve the California methods and anchors. Slice 5 can make the California scope explicit in the title and description. |
| California Authors, Network, Institutions and Institution | `framework/src/california/authors.md:2–12`, `framework/src/california/network.md:2–9`, `framework/src/california/institutions.md:2–12`, `framework/src/california/institution.md:2`, `framework/scripts/postbuild.mjs:148–151`. California corpus and brand suffix are appropriate here. | Keep regional scope. Slice 5 checks generated entity snippets and makes institution descriptions region-explicit where needed. |
| California Monitoring, Funding, Evidence map, Topics, Policy and Resources | `framework/src/california/monitoring.md:2`, `framework/src/california/funding.md:2`, `framework/src/california/evidence.md:2`, `framework/src/california/topics.md:2–6`, `framework/src/california/policy.md:2–7`, `framework/src/california/resources.md:2–7`, `framework/scripts/postbuild.mjs:152–156,164`. These describe California records, policies and classifications. | Keep regional scope. Give each regional description its own data provenance where needed. |
| California Search and Styleguide | `framework/src/california/search.md:2–3`, `framework/src/california/styleguide.md:2`, `framework/scripts/postbuild.mjs:169`. Regional Search is noindex. Styleguide metadata describes a California-only design system. | Keep search regional. Slice 5 describes shared Plastiverse Live styles and reviews styleguide indexing. |
| Country About, Authors and Network templates | `framework/region_templates/about.md:2–7,18,26,34,42,50`, `framework/region_templates/authors.md:2–15,69–73,116–126`, `framework/region_templates/network.md:2–13`. The About template describes California as the template and uses a California release citation. Authors still says “California-linked researchers”. Network already states the country scope and screening status. All inherit the California title suffix. | Slice 7 presents the country as a view of the global corpus, uses global reference links alongside local About, updates the inherited citation language and fixes author scope. Slice 5 fixes title suffix and metadata. |
| Country Overview, Institutions and Institution templates | `framework/region_templates/index.md:2`, `framework/region_templates/institutions.md:2–11`, `framework/region_templates/institution.md:2`, `framework/scripts/postbuild.mjs:165–170`. Titles name the region but inherit the California suffix. The overview description says a regional atlas is being built by local collaborators even where bibliography pages already exist. | Slice 5 uses region-specific titles and descriptions that distinguish current coverage and future local additions. |
| Country Topics, Evidence, Glossary and Search templates | `framework/region_templates/topics.md:2–16`, `framework/region_templates/evidence.md:2`, `framework/region_templates/glossary.md:2–16,66,174`, `framework/region_templates/search.md:2–3`. Page labels are local, including glossary terms for California data where useful, but titles inherit the California suffix. Search is noindex. | Slice 5 uses regional metadata. Slice 7 keeps applicable local terms and links to Methods for global definitions. |
| Shared region menus and footers | `framework/observablehq.config.js:123–176`, `framework/region_templates/routes.json:1`. Country menus use their own About. California's footer includes its own cite and updates hashes. | Keep each region's About and California's existing deep links. Slice 6 reviews how to offer global references from region routes under a distinct label. |
| Classic interactive region profiles | `site/california/expert.html:6,297–299,434,694`, equivalent source in `site/norway/expert.html:6,297–299,434,694` and the other generated country copies. Titles and script-generated titles still use CA Plastics Research Atlas on every copy. Relative About links correctly stay inside the region. | Slice 7 changes the source and generator together to name the active atlas. Regenerate the country copies. |
| California static author and institution SEO, page sitemap | `src/atlas/build/seo.py:23,32–50,203–214,241–247,359,417,473`. The entity HTML, title, description, OG and footer deliberately identify the California corpus. Global page entries are listed in the same page sitemap. | Slice 1 registers both routes. Slice 5 verifies canonicals and sitemap scope without relabelling California records as global. |
| Pipeline status, classic index and retired routes | `site/status.html:6`, `site/index.html:6–19`, `site/grants.html:6`, `site/sem.html:6`, `src/atlas/build/assemble.py:32–36,98–115`. Status remains accessible with a California title. Classic index contributes only regional metadata at deploy. Root grant and evidence files are retired during assembly. | Slice 6 checks what Status measures and labels the metrics explicitly. Preserve the legacy source and retirement behaviour. |
| Moderation, development Graph, and compatibility redirects | `framework/src/ambassador_moderation.md:2–8`, `framework/src/dev_graph.md:2–8`, `framework/scripts/postbuild.mjs:182–190`. First two have noindex. The redirect remains a regional compatibility path. | Check scope and indexing in the build. Keep moderation and development out of public discovery and preserve redirect targets. |

## Execution order and file ownership

Slice 1 lands first. Then slices 2–6 can proceed as five parallel assignments.
They have disjoint edit sets within that wave. Each owner starts from the
completed slice 1. Slice 7 follows the wave so its route generation starts from
the final shared shell and metadata. Update tests owned by the relevant slice
when the public contract changes. Run the region-route, assembly, GP-1, link
and accessibility gates again on the integrated output.

| Slice | Exact source and test ownership | Verification |
| --- | --- | --- |
| **1. Global references and routing** | `docs/SITE_GLOBAL_LENS_PLAN.md`; `framework/src/{about,methods,index,explore,groups,ambassadors,ambassador_terms,quality}.md`; `framework/src/components/global_reference.css`; `framework/observablehq.config.js`; `framework/scripts/postbuild.mjs`; `scripts/{check_a11y,check_at5,check_region_links}.py`; `src/atlas/build/seo.py`; `tests/{test_check_region_links,test_ga2_explore,test_get_updates_panel,test_seo_s3_8,test_ux25_mobile_meta}.py`. | Route generation check, Framework build and postbuild, assembly, GP-1, static links, axe on About, Methods and Explore, related pytest and design tokens, Ruff, 1440 px and 390 px Chromium captures. |
| **2. Global home copy and region entry** | `framework/src/index.md`, `framework/src/components/landing_story.js`, `framework/src/components/landing_story.css`, `tests/test_plat2_landing.py`. | Registered and pending destination smoke checks, landing interaction check, axe on home, desktop and mobile captures. |
| **3. Explore country navigation** | `framework/src/explore.md`, `framework/src/components/explore.js`, `framework/src/components/explore.css`, `tests/{test_ga2_explore,test_explore_zoom}.py`. | World, country, registered atlas and pending atlas flows, no overflow, link verification and axe on Explore. |
| **4. Groups and ambassador wording and findability** | `framework/src/{groups,ambassadors,ambassador_terms}.md`, `framework/src/components/groups_scope_map.css`, `tests/{test_groups_page,test_ambassadors_page,test_ambassador_signup}.py`. | Mobile and desktop links, registered atlas and pending atlas interactions, signup and terms regression, axe on Groups and Ambassadors. |
| **5. Titles and social metadata** | `framework/scripts/postbuild.mjs`, `src/atlas/build/{assemble,seo,global_seo}.py`, `tests/{test_ux25_mobile_meta,test_seo_s3_8,test_global_seo,test_gp1_contract}.py`. | Inspect titles, descriptions, OG and canonical URLs in assembled HTML. Build entity pages offline from fixtures and verify sitemap entries and noindex directives. |
| **6. Shared shell, search and update scope** | `framework/observablehq.config.js`, `framework/src/quality.md`, `site/assets/site_search.js`, `site/status.html`, `tests/{test_framework_shell,test_vd3_shell,test_search_index,test_quality_pages,test_get_updates_panel}.py`. | Preserve California and country search, smoke-test global destinations, distinguish California alerts, check keyboard and mobile navigation, run GP-1 and axe. Coordinate footer wording with slices 2–4 through the scope decision below. |
| **7. Regional template and profile clean-up** | `framework/region_templates/{about,authors,glossary}.md`, `site/california/expert.html`, `scripts/build_region_routes.py`, generated `framework/src/<templated slug>/{about,authors,glossary}.md` and `site/<templated slug>/expert.html`, `tests/{test_region_routes,test_region_page,test_vd11_classic_pages}.py`. The exact slug set is the set returned by `atlas.regions.atlas.templated_slugs()`. | Regenerate and check routes. Verify links and axe on California and representative Pages- and R2-tier countries. Check anonymous profile rendering and About anchors with GP-1. |

Use `docs/METHODS.md`, `docs/GLOBAL_PARITY.md`, `docs/GOLD_GLOBAL_FRAME.md`,
`docs/GP_SCALE_3_TIERS.md`, `docs/GX_5_SEO.md` and the harmonisation decision
as the coverage, pipeline and hosting references. The public quality page is
the source for current visible quality status. The public-text scan discovers
both new routes from the built HTML. GP-1 remains the recorded California
contract, including California About.

## Open owner questions

- TODO(owner): Which global author population should headline About? Default:
  show the committed count of distinct authors on query hits with core pollution
  terms, label its scope and use its snapshot date. A whole-corpus author total
  or global profile count should come from a future committed generated summary.
  The profile manifests are currently published to R2.
- TODO(owner): What should the permanent global citation and archive be?
  Default: cite Plastiverse Live as a website with an access date and link to
  California's versioned citation for that collection. The current CFF and
  Zenodo collection use the California title.
- TODO(owner): Which places count as live regional atlases in the public picker?
  Default: distinguish registered atlas routes, automated country and territory
  profiles and local data availability. Derive routes from the registry.
- TODO(owner): Should updates and site search have global services, and when
  should they launch? Default: mark existing feed and ntfy links as California
  and route visitors to Explore for global works. Link to global profiles where
  available. Do not imply an active global digest or alert subscription.
- TODO(owner): What refresh target and response time should the site publish for
  global regional data, author profiles and corrections? Default: publish
  dated snapshots and the verified daily headline refresh, and give the
  existing contact address without a global service deadline. Keep the
  directory's approved removal policy.
