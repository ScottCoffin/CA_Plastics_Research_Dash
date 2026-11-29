# Scope shell prototype (EM-SCOPE-3, design only)

Open `.impeccable/sketches/scope_shell.html` over a local server from the repo root
(`py -3.14 -m http.server 8765 --bind 127.0.0.1`, then `/.impeccable/sketches/scope_shell.html`).
Files: `scope_shell.html`, `.css`, `.js`, and `scope_shell_data.js` (real numbers from
`site/data/*/region.json`, `index.json` and `works_detail.json`, build of 2026-11-28; generated once,
not wired to the build). Uses the self-hosted `pv-tokens.css` fonts and tokens, no CDNs.

## What it shows
A dark strip at the top switches the prototype between four states: China (24,268 works), Kenya
(266), French Guiana (4 works, 4 authors) and California (modules example). The rest is the shell
as it would ship:
- Global top bar: Home, Evidence map, Authors, Groups, Methods, About, Get updates (Menu button on phones).
- Scope bar: breadcrumb (World / Asia / China) and a searchable combobox of 35 registry scopes
  (arrows, Enter, Escape; scopes not built here say what the real shell would load).
- Large and mid scopes: tabs Overview, Evidence, Authors, Institutions, Network, then Modules
  only when items exist (California: Funding 7, Monitoring 8, Policy 4, Research networks 2).
- Tiny scope (under 50 works): one page, no tabs; overview numbers, all works inline, authors and
  institutions inline, "About this scope's data" at the end.
- Overview: counts, works per year, top topics, institutions, authors, partner countries, the
  "N works added in the last 14 days. Show them" line (opens Evidence with the New chip on) and the
  About panel (coverage, partner placeholder, known gaps computed from the data).
- Data views carry only a one-line "How we count this" link to a /methods anchor.

## Decisions embodied
D1 scope model, D2 threshold 50, D4 14 days, New as flagged rows plus chip, tabs only with data,
network opens in Focus view above 1,500 authors (China 23,573) and as the full graph below (Kenya 217).

## Checks run (Playwright Chromium)
Screenshots at 1440 and 390 for every state in `scratch/scope_shots/`; zero console errors; no
horizontal overflow (scrollWidth equals viewport); tabs and switcher driven by keyboard.

## Open questions for the owner
1. Continents are not in `regions/_registry.yml` (parent is null for all). Add a `continent` field, or derive it from ISO?
2. `added_on` does not exist yet, so the 14-day counts and NEW flags are illustrative and labelled.
3. Mid-size scopes (50 to 1,000 works) get the same five tabs as China. Should Network be hidden for them?
4. Breadcrumb for California: World / North America / California, or via United States?
5. Small scopes with zero authors (Barbados, Bermuda) show an empty authors section. Hide it, as with empty tabs?
6. California here reports 1,972 works from `region.json` and `unscreened_query_hit`, which differs from the 1,612
   quoted in the IA note; which pipeline output is the source of truth for the shell?
7. Not drawn: the Evidence heatmap and trend charts, the author drawer, the community map.
