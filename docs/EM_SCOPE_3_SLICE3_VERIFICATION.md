# EM-SCOPE-3 slice 3 verification: country route parity

Plan: [EM_SCOPE_3_PHASE3_PLAN.md](EM_SCOPE_3_PHASE3_PLAN.md), section 1 and slice row 3. Released on 2026-12-08 in
`fbf5851a0`. SITE-GLOBAL-LENS slice 7 followed in `4e0a624d0`.

## What changed

- Ten shared pages in `framework/src/[scope]/*.md` replace 2,080 generated country Markdown files and
  `framework/region_templates/`. `observablehq.config.js` enumerates `dynamicPaths` from the templated registry regions.
  California keeps its static pages.
- Each page reads `observable.params.scope` and validates it against the registry. Postbuild replaces a
  Markdown-safe scope-name token in titles and copy, and fails when a token survives.
- `regionFileUrl(scope, file)` rejects scopes outside the registry. `scripts/build_region_routes.py` no longer writes
  Markdown, but keeps its registry, hosting-receipt and Worker eligibility outputs and `--check`.
- These readers of the old per-country folders now use the `[scope]` inventory: the ambassador region builder, the
  AT-5 guardrails, the search-index glossary lookup, `atlas.regions.atlas` and the doc-link check. The committed
  ambassador JSON is byte-identical.

## Evidence

- Parity: the lead built clean before and after trees from two fresh worktrees. Both have 2,113 HTML files, and no
  route was added or removed. Every page has the same `<title>`, meta description and markup, apart from script
  cells, module preload order and comments. Build time was 323 s before and 339 s after.
- Two regressions were caught and fixed before release. The first version dropped the " | Plastiverse Live" title
  suffix. Markdown also rendered the `__…__` token as bold text on Topics pages.
- The first full suite on the stack failed 7 tests that read the deleted folders. All are fixed.
- Region links: 2,290 pages and 162,117 links, with 0 problems before and after. The GP-1 California contract
  passed, links and browser. Evidence smoke passed locally for Kenya and Iceland. China cannot run locally because
  R2 CORS refuses `127.0.0.1`, both before and after the change.
- Codex Sol pre-deploy review: no blocking findings.
- Isolated full gate on the slice 3 + 7 stack: links, four scaffolds, ruff, compileall, `git diff --check` and
  4,581 tests passed.
- Live, after Pages run 48008576997 (`scratch/dec08_scope_live.py`, at 1440 and 390 px):
  - Routes: `/kenya/`, `/kenya/authors`, `/brazil/`, `/brazil/institutions`, `/norway/topics`, `/grenada/`,
    `/china/evidence`, `/costa-rica/network` and `/iceland/about`, 18 checks in all, each returned HTTP 200.
  - Titles end in "| Plastiverse Live" and the scope name is shown.
  - No token or California search example remains, and there were no request or page errors and no horizontal
    overflow.
  - Live Evidence smoke passed for China (11,516 works on the hash query) and Kenya (80).
  - Region profiles are titled "… · Author profile · Plastiverse Live".
