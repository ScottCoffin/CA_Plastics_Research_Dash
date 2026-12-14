# Lessons (newest first; append-only)

## 2026-12-12 — Generated files outside the ingest `git add` list stop the daily data commit

Since `build_region_routes.py` writes live author and institution counts into `framework/src/components/region_registry.js`, every
daily ingest that found new authors left that tracked file unstaged, and `git pull --rebase` exited 128. Runs on 12-08, 12-10 and
12-11 refreshed the data and then lost it. A test in `tests/test_notify_ntfy.py` now derives the script's outputs and requires each
one to be staged. The first fix also named a file that does not exist (`hosting_sizes.json`), which makes `git add` exit 128 too:
replay a workflow's shell step against a local bare remote before trusting it.

## 2026-12-12 — Gates with `framework/node_modules` hide CI failures

A runtime test imported jsdom from `framework/node_modules`. Every local gate copies that folder, CI does not have it, so CI was
red from 627d3c145 while the gate was green. Run the suite once without `node_modules` (`scratch/gate_linux.sh` does), and check
the CI run after each push.

## 2026-12-12 — Copied Windows checkouts keep CRLF files

The folder copy carried 377 tracked files with CRLF. `git status` showed them clean, but shell scripts with a CRLF shebang failed
("required file not found"). Check with `git ls-files --eol | grep w/crlf`, strip the carriage returns, then `git add` the files to
refresh the index (nothing is staged).

## 2026-12-11 — Payload splits need a visual parity check, not only row counts

PERF-1 split `/groups` data into an index plus per-scope files. The lead compared roster rows, section text and axe against live, and shipped; the World choropleth then lost every country fill (the map read `group_ids`/`coverage`, which the index no longer carried), and every country's label said "group count unavailable". Two Luna rounds also needed lead catches (lost small-country markers, empty World roster). When a change moves data a view depends on, compare live vs candidate on the view's computed output: fill-class or computed-style histograms for maps, option counts for filters, row counts for tables, before accepting.

## 2026-12-10 — `git diff -I generated_at` hides real changes in one-line JSON

REGION-CAREER batch 6: `git diff --name-only -I '"generated_at"'` treated `site/data/thailand/index.json` as timestamp-only because the whole minified file is one line containing `generated_at`, so its new career years were reverted (the batch verifier caught it). Detect timestamp-only files by parsing JSON and comparing with `generated_at` removed (`scratch/ts_only.py`), never with a line-based ignore.

## 2026-12-09 — "Sol" dispatches without -m ran Luna

`~/.codex/config.toml` sets `model = "gpt-6-luna"`, but CLAUDE.md and the routing memory called Sol the config default. Every Sol contract or review dispatched without `-m` since then ran on Luna (for example the FUND-GLOBAL slice 4 contract; its log header says `model: gpt-6-luna`). Gemini second reviews covered the outward-facing ones. Name the model: `codex exec -m gpt-6-sol ...` (probe passed 2026-12-09), and check the `model:` line at the top of the log after every dispatch.

## 2026-12-08 — Mocked browser APIs hid live failures (UPD-PICKERS)
- An injectable `fetch` stored on an object and called as `obj.fetcher(url)` throws "Illegal invocation" in browsers; Node mocks never do. Call injected natives unbound (`fetcher.call(globalThis, ...)`) and give the mock a `this` check.
- A ```js fence right after an HTML block (no blank line) renders as literal text in Framework; the page builds and tests that read the source still pass. Grep the built HTML for the fence or the module import.
- Region-shell links are coral (`#observablehq-main a`), so an `<a class="atlas-btn--primary">` there fails contrast; use the secondary button for links.
- Run a live Playwright smoke after every front-end deploy; here it caught 4 bugs that 4,644 tests missed.

## 2026-12-07 — Isolated Framework gates on Windows

- Framework follows the dependency realpath. For a temporary worktree's clean gate, install or physically copy `framework/node_modules` there. A junction to the main checkout can make the project's own modules external to the build.

## 2026-12-03 — OWNER-FIXES-2 rebuild and R2 profiles

- A full 207-region rebuild takes roughly three hours across four local shards. Resume from the recorded `done <slug>` lines and keep the generated batch outputs together so freshness checks compare one consistent snapshot.
- After a machine restart, confirm no Git process owns a stale `.git/index.lock` before removing it. Check Git status as the Windows user when the restricted sandbox reports inaccessible bundle directories as deletions.
- R2 retains previous author objects. A standalone profile must consult the current compact author list before displaying an author from a direct URL.

## 2026-12-02 -- Worker fix rounds, full-suite gates and mocked runners
- A Codex fix-round brief that said "same forbidden list as before" instead of restating it got `.agent/*` edits and a commit attempt. Restate the forbidden list inline in every brief, including fix rounds, and carry back only the owned paths.
- Workers' focused tests passed while the full gate failed twice: a fixture raw page without `fetched_utc` crashed the new parser, and the copied `site/assets/region-data/region_registry.js` went stale after a routes change (rerun `scripts/build_region_profiles.py`). Gate every worker checkpoint with the full suite before pushing.
- `global_dryrun.py` passed every test with a fake runner but its real `subprocess.run` got `check` twice, so the hosted run died in seconds. Every injectable runner needs one test through the real default.
- A worker-written `framework/preview/src/[scope]/evidence.md` held cp1252 `·` bytes beside UTF-8 text: local Windows ruff passed, hosted ruff `format --check` failed with "stream did not contain valid UTF-8". Check new worker files decode as UTF-8 before committing, and never re-decode a mixed file wholesale (it mangles the valid UTF-8): replace only the stray bytes.
- A bash heredoc that wrote four worker briefs failed to parse (quote inside), and the chained launch line still ran with no brief files. Write briefs with the Write tool and launch workers in a separate call after checking the files exist.
- `build_region_batch.py` output is one consistent set: reverting "timestamp-only" files after it (institutions.json) made `build_region_export.py --check` report stale. Keep the batch's files as written, or rerun the batch.
- Security reviews of delete paths converge slowly (Sol found 8, then 9, then 6 items). Fix every High, document accepted residuals in the verification doc, and add cheap guards (plan age, manifest recheck) rather than distributed locks.

## 2026-12-02 -- Front-end worker code needs a mounted-UI check, not only model tests
- Three Codex Luna front-end bugs passed their own runtime tests because no test mounted the table: `detail ? A : B.then(...)` attached `.then` to one branch only (region tables never loaded), `setSort` re-entered itself through a loader that runs synchronously when nothing is pending (Title header overflowed the stack on California too), and query paths other than typing bypassed a lazy loader. Before trusting a worker's UI change, run a Playwright smoke on the assembled site that clicks every changed control on California and on one region (`scripts/smoke_scope_evidence.py`).
- A worker split a string (`"works_" + "index.json"`) to slip past an old guard test. Grep worker diffs for string concatenation around file names and read the guard before relaxing or dodging it.
- A Python edit script fed through a bash heredoc turned an escaped NUL (backslash, zero) inside a bytes literal into a real NUL byte in source ("source code string cannot contain null bytes"). Write such edits with the Write tool or a script file, and check edited files for NUL bytes.

## 2026-11-28 -- Codex workers on this Windows machine
- `codex exec --sandbox workspace-write` (gpt-6-luna) edits files fine but cannot launch `py.exe` ("file cannot be accessed by the system"), so a worker's "tests not run" is expected: the lead runs every Python check. A sandboxed pytest run left `.pytest-tmp-*` folders that even takeown/icacls cannot delete; they are excluded in `.git/info/exclude`. Brief workers to skip pytest and report, not to retry.
- One long single-word name (Thai institution "Mahachulalongkornrajavidyalaya University") overflowed a 390 px card; every new country brings such names, so region smoke tests must cover phone width for the largest country.

## 2026-11-26 — Windows test and browser gates
- If the WindowsApps `py` launcher is inaccessible on this checkout, call `C:/Users/scoff/AppData/Local/Python/pythoncore-3.14-64/python.exe` directly. Use an explicit pytest `--basetemp` outside the worktree.
- Axe and overflow checks passed while the phone checkbox labels wrapped a letter at a time. Check the active form screenshot and label layout as well as the empty and submitted states.
- Check internal component overflow as well as document width. The expanded groups tree clipped its count and status text on phones until row metadata wrapped within each level.

## 2026-11-25 -- Stem collisions in new query terms; gate in a clean worktree
- OpenAlex stemming turns agent nouns into their activity: "recycler" matched every anchored recycling work
  (23,264 vs about 500 for eight sibling terms). When a theme count is far above its siblings, probe each
  term alone before trusting it; add a guard test for the removed term.
- Workers run focused tests only, so a renamed JS argument broke a pinned assertion in an unrelated test
  file (test_vd16). The lead's clean-worktree full suite caught it before the push; never skip that step.
- OpenAlex lowered the free-key rate for >5-operator searches to 2 req/s (2026-11-25); 0.25 s spacing exhausted the
  burst retries after ~470 pages. Read the 429 text: it states the current limit.
- OpenAlex cursor-paged list results omit retracted works: `is_retracted:true` counts 65 for v3.1, none are in the
  136k paged records, yet per-year totals match. Never publish a retraction share from paged data.
- CI runs Python 3.11 with networkx 3.6.1 (lock file); this machine has 3.14 with networkx 3.7. forceatlas2_layout in 3.6 needs numpy start positions (tuples fail with "tuple has no attribute copy"). A local green gate does not cover version-pinned CI: watch the CI run after every push.
- On a fresh machine without Node, about 40 runtime tests fail and look like regressions; check the
  toolchain (CLAUDE.md new-machine list) before debugging.

## 2026-11-15 -- Shared module tracking and semantic component references
- `framework/src/components/shared/` is ignored because four legacy helpers are copied there before
  builds, but `sync_shared.mjs` copies a named list and does not clear the folder. A Framework-only
  module required by the design contract can be force-tracked there without weakening the ignore
  rule; verify the sync list before assuming a build will delete or overwrite it.
- Living styleguides need production semantics, not only representative visuals. Definition-list KPI
  groups must contain only `dt`/`dd`; generic labelled containers need an appropriate role; inline
  component links need a 24 px target box. Independent axe and rendered-box review caught each case.
- Observable Framework page frontmatter `head` replaces the configured global head. A noindex page
  can therefore silently lose local `@font-face` rules and the data favicon even while its CSS and
  axe checks pass. Reuse `frameworkConfig.head` in the idempotent postbuild repair when those exact
  elements are absent, and inspect the built/deployed head rather than only source frontmatter.

## 2026-11-14 -- Design assessment: Framework fonts and audit evidence
- Observable Framework's body text uses `--serif` (Source Serif 4 from Google Fonts). With `globalStylesheets: []` the font never loads and Windows renders Palatino Linotype (macOS: Iowan Old Style); its `--sans-serif` lists `helvetica` before `segoe ui`, and Windows substitutes Arial. Set `--serif` and `--sans-serif` explicitly, and check rendered fonts with DevTools `CSS.getPlatformFontsForNode`, not computed `font-family`.
- "Looks bland" is measurable: first-screen colourfulness (Hasler and Susstrunk M), hard-coded colour counts and rendered fonts turned the owner's complaint into numbers (`docs/design/baseline_2026-11-14.json`). Use the same probe for before/after.
- `~/tools/ux-audit/ux_audit.py` results.json: an entry's `viewport` field is the page's meta viewport, not desktop/mobile; desktop entries are the ones with an `axe` key. A transient DNS error on the first route is recorded as `fatal` for that viewport only.

## 2026-11-14 -- Root switch, "not reactive" reports, worker turn limits
- Framework pages that resolve data as `../data/` only work at a domain root because `..` clamps at `/`; under any path prefix (local preview, a project Pages URL) they escape the site. Resolve from a detected site root and test the assembled layout, not the side-by-side one.
- An owner report that a view "is not reactive" can be a visibility problem: Playwright in Edge and Firefox showed the heatmap did narrow the table 1,000 px below it. Reproduce first, then make the effect visible (selection marks, banner, headline) instead of rewiring.
- Playwright `get_by_label("X")` matches substrings, so a chart titled "... by X" breaks a strict locator; use `exact=True` in task scripts.
- Haiku workers with a page-sized brief hit the 30-turn limit and a transient API outage stopped all three at once; resume each with one continuation that names the remaining acceptance steps, and stop a worker whose files have not changed for an hour. NET-1 (2026-11-15): all three workers again needed one resume with briefs owning 4-11 files; budget one continuation per worker when a brief spans code + tests + generated data.
- A runner test that monkeypatches the function it calls cannot catch a keyword the real function lacks: `publication_date_cap` broke the daily ingest for two days. Test the real call path (or assert the runner's kwargs are in the callee's signature), and check `gh run list --workflow ingest_works.yml` at session entry.
- `table` elements ignore `width: 1px`; an sr-only table must sit inside an sr-only `div` (expert.html already did). Count-sized chips with `white-space: nowrap` overflow at 375 px.

## 2026-11-12 -- Framework header links and template
- Observable Framework 1.13.4 rewrites header/footer hrefs that leave the app root (`../`) to `./`, silently pointing at the current page; it also hardcodes `<html>` without lang and `maximum-scale=1`. Check rendered hrefs in `dist/`, not the config, and fix in `framework/scripts/postbuild.mjs`.
- Text-extraction walkthroughs of a site misread hrefs (`expert.html#author=` came out as `expert.html=`) and loading states; confirm such findings in a real browser before changing code.

## 2026-11-14 -- Framework font assets and postbuild ordering
- Framework 1.13.4 has no WOFF2 loader for CSS `url()` assets. Keep self-hosted fonts in
  `site/assets/fonts/`, use page-relative URLs in the configured head, and add the preload only
  after the build. Run idempotence over the complete postbuild transform: independently
  idempotent head injectors can still reorder each other on the second pass.

## 2026-11-15 -- Framework shell accessibility and footer defaults
- Framework 1.13.4 puts a close `<label>` directly inside the sidebar `<ol>` and the template
  checkbox outside a landmark. Once a real header menu button owns the toggle, remove the close
  label and hide the checkbox from AT in the idempotent postbuild transform; this cleared both
  the axe `list` and `region` rows on every route.
- Framework's footer styles assume pager links (`#observablehq-footer nav a` with 1rem padding).
  Custom footer links need an ID-specific reset. Async roots must reserve enough initial height
  to keep the larger footer outside the viewport while their payload mounts.

## 2026-11-12 -- Emails in committed tables; eScholarship rate limit
- The site export redacted emails, but the committed normalized tables (authorships raw_affiliation, works abstract) carried 808 + 4 OpenAlex strings with emails. Redact at the point where any committed table is written, not only at the public export; grep committed Parquet for `@domain.tld` after schema changes.
- eScholarship blocks the HTML site and OAI (bot screen) and blocked the GraphQL API too after ~120 requests at 2 s spacing; use OpenAlex (which indexes eScholarship) to find items, and fetch single items slowly from cache-first scripts. A worker kept paging after a stop message: kill background processes yourself rather than relying on a message.

## 2026-11-11 -- Mis-attached OpenAlex abstracts and stale site files
- OpenAlex served one teaser-style micro-nano plastics abstract (two snippets joined by "...") as the abstract of 10 unrelated PNAS papers (1962-2023, no real abstract; Europe PMC has none either). Verbatim-shared abstracts are also legitimate (preprint versions and `/supp-N` files, book chapters, report series), so flag only when >= 3 works share it with >= 3 distinct DOI roots and >= 3 distinct title families (`atlas.ingest.abstract_qc`); normalization blanks them.
- `export_site` never deleted author files of authors who left the export: 171 stale `site/data/authors/*.json` stayed reachable. Any per-entity output folder must prune files it did not write.

## 2026-11-11 -- AT-3 analytics
- DuckDB parallel float SUM varies in the last bit between runs; set `SET threads = 1` (or round before ranking) wherever reproducible ranks or seeded bootstrap outputs are tested. DuckDB 1.1.1 has no Python 3.14 wheel, so the pipeline uses 2.0.0. When regenerating `requirements/lock.txt`, `uv pip compile --extra ml` drags in torch/CUDA; the existing lock pins the ml extra by hand, so insert single pins instead of recompiling.

## 2026-11-09 -- S7.5 monitoring publication and runtime
- Keep registry catalogue output separate from observations: unknown contributors remain unknown, and an empty public sample view is not a data-gap claim. Private previews must resolve outside the public site tree, including aliases. The focused browser-logic regression runs through pytest and requires Node.js 20+ on PATH; install/version pinning belongs with S10 environment hardening.

## 2026-11-09 -- S7.3 monitoring source rights and QC
- Keep current package-level license metadata, resource-level license fields,
  historical source notes, and fetch outcomes distinct. A public listing or
  successful local read does not resolve reuse rights. Until clarified, keep
  raw/normalized data local and ignored; commit aggregate QC and conflict
  categories only, while retaining row-level diagnostics solely in ignored QC.

## 2026-11-07 -- S6.3 PDF extraction evidence
- Report GROBID transport/technical failures separately from successful processing that found no target sections. In the 30-PDF convenience sample, GROBID had zero technical failures but 21 no-target results; pdfminer recovered six and 15 remained empty, mostly reviews/editorials. Heading and excerpt text checks do not establish visual PDF accuracy or candidate-corpus performance.

## 2026-11-07 -- S6.2 JATS entity handling
- Reject internal DTD subsets with XML-aware parsing; token scanning can be fooled by comment text resembling CDATA delimiters. Preserve external DOCTYPE declarations without resolving them, and test both the parser and cache persistence boundary.

## 2026-11-06 -- S3.4 institution view
- Reuse the S3.1 slim index for institution metrics: filter to
  `plastic_related === true`, derive the latest-five-year window from the
  dataset's latest year, and retain institutions without coordinates in the
  leaderboard rather than silently dropping them.
- A dependency-free grid clusterer is enough for the static MVP. Keep map
  markers keyboard-accessible and route their institution IDs through the
  existing Experts URL-hash state so the drawer/filter behavior stays shared.

## 2026-11-06 -- S3.5 About freshness
- Read refresh time and displayed counts from `build_metadata.json`, not the
  index row counts. Treat the `fixture` sentinel as example data and use an
  explicit unavailable state for absent metadata; the committed fixture is not
  a live refresh.
- For browser regression, cover the About view and the Institutions-to-Experts
  path through the existing hash filter and researcher drawer. Missing
  `/favicon.ico` requests were harmless in this smoke.

## 2026-11-06 - Slim static-site exports
- Keep index rows limited to filter/list fields and load abstracts and other
  detail on author click. A separate metadata file with raw and gzip sizes
  makes the C5 payload budget auditable without browser tooling.
- Build aggregates from the same slim work rows used by the index, and keep
  missing S2.3 labels as null rather than silently reclassifying works.

## 2026-11-06 - Guarded daily works refresh
- A daily-budget HTTP 429 is an expected scheduling outcome, not a reason to
  advance state or fail the whole workflow. Raise a typed rate-limit error,
  preserve the inclusive high-water boundary, and let the next run retry.
- Keep the write guard exact (`ENABLE_DATA_COMMITS == "true"`) and force-add
  only the named generated outputs; raw snapshots and API logs remain ignored.

## 2026-11-06 - Provisional work-label joins and rule ordering
- Join normalized work IDs back to raw OpenAlex records for topic display
  names; retain every normalized work when raw or topic rows are missing and
  reconcile both counts in the QC report.
- Apply exclusions before inclusions, require configured context for qualified
  terms, and keep tier-2 chemicals distinct from core. A nullable confidence
  field avoids implying calibrated probabilities for candidate rules.
- The Trendspotter reuse entry is MIT-licensed, but S2.3 uses an independent
  local facet implementation and copies no external code.

## 2026-11-06 - C3 normalization and California flags
- Keep the owner-reviewed institution registry immutable during works
  normalization. Emit a separate normalized institution table and retain raw
  unresolved links so missing coverage is measurable rather than silently
  dropped.
- `ca_led` is a resolved-registry test on the first authorship, while
  `ca_any_author` is true when any authorship has a resolved California
  institution. Affiliation text is useful for an unresolved-CA QC warning but
  is not sufficient evidence for either flag.
- `make qc` can use the committed four-work S2.2 fixture when the ignored live
  raw table is absent, keeping the acceptance path reproducible without API
  calls.

## 2026-11-06 - Resumable OpenAlex works ingestion
- OpenAlex publication-date windows are accepted for the works endpoint, while
  `from_updated_date` returned HTTP 429 Plan upgrade required on the available
  free access level. Use inclusive publication-date rereads by default and
  deduplicate by stable OpenAlex work ID.
- A cursor must be followed separately for every <=100-institution batch and
  year window. Write raw snapshots and the merged Parquet output before
  advancing the high-water mark so an interrupted run can safely repeat its
  boundary.

## 2026-11-06 - Versioned OpenAlex query audit
- OpenAlex accepts the candidate Boolean expression through a fully encoded
  `filter=title_and_abstract.search:` value; the 2026-11-06 run returned
  98,118 works with exclusions and 100,335 without them. Trust response cost
  metadata and headers: six bounded requests used 60 credits and USD 0.0060.
- A generic `microfiber` can still be a biomedical false positive when paired
  with a configured context such as `synthetic`; title/abstract screening is
  therefore useful before owner promotion, but it is not a replacement for a
  later gold set.
- OpenAlex's works identifier filter is `openalex_id`, not `id`; use the
  server's valid-field list when extending recall spot checks.

## 2026-11-05 - GeoNames normalization and local lookup
- GeoNames country dumps are UTF-8, tab-delimited 19-field records; for U.S.
  records the California administrative code is `CA`. Filter both
  `country_code=US` and `admin1_code=CA`, rather than using a loose bounding
  box that can include neighboring-state names.
- Different GeoNames alternate spellings can normalize to the same text. Keep
  one deterministic display spelling per `(geonames_id, normalized_name)` to
  preserve the unique SQLite index and make Windows rebuilds atomic only after
  explicitly closing the SQLite connection.
- Exact matching alone is not safe for common words. Keep the explicit,
  documented blacklist ahead of both source and curated-alias lookup; region
  centroids are gate candidates, not evidence that a study sampled there.

## 2026-11-05 - Land masks and CDFW polygon packaging
- A legal state-boundary polygon is not a land-only mask: the tested Census
  state feature included offshore jurisdiction and swallowed the intended
  `state_waters` result. Use a coastline-following land polygon and test the
  land/water/none precedence with known offshore points.
- CDFW ds3158's hosted ArcGIS feature layer is a line. The official ZIP ships
  `ds3158.gdb` (line) and `ds3158_alt.gdb` with the analysis-ready
  `ds3158_poly` multipolygon. Do not construct a replacement polygon from the
  line when the distributed polygon is available.
- Full-resolution polygon GeoJSON was unnecessarily large because of dense
  coordinates. GeoParquet preserves the geometry compactly; reserve simplified
  GeoJSON for the browser.

## 2026-11-05 - Broad plastic search is not a pollution corpus
- The top-100 institution mix included many hospitals, neuroscience and
  immunology institutes, physics and astronomy units, and technology companies.
  The owner's inference is that literal OpenAlex `search=plastic` is matching
  plasticity, plastic surgery, and plastic deformation; underlying works were
  not checked during this review.
- Keep those counts only as S1.2 review-priority metadata. Before any public
  leaderboard uses them, S1.5 must tighten the versioned query or restrict it
  with validated OpenAlex topics and measure the result.

## 2026-11-05 - Institution coverage and resumable review
- An exact OpenAlex `geo.region:California` seed is necessary but not a
  sufficient coverage assertion. Compare against explicit official UC/CSU
  lists and supplement missing required records by bounded institution search.
- The shared anonymous OpenAlex budget can be exhausted by other users on the
  network. Validate the local key before a production pull; the builder accepts
  both `OPENALEX_API_KEY` and the owner's local `OPEN_ALEX_API_KEY` alias.
- Use the checksum-verified ROR dump for bulk joining. Resume interrupted
  Zenodo downloads with HTTP ranges rather than restarting a large transfer.
- A generated human-review CSV is state, not disposable output. Preserve owner
  columns by stable OpenAlex ID on rebuild and keep S1.2 unchecked until all
  100 rows contain both an owner type and review date.

## 2026-11-05 — OpenAlex and ROR live contracts
- OpenAlex's exact institution-region value is `California`, not `CA`.
  `institutions.id` and `authorships.institutions.id` matched the same works,
  but the shorter documented spelling is canonical for new code.
- OpenAlex rejects a 101-value institution OR filter even when its URL is far
  below the separate 8,190-byte GET limit; keep ID batches at 100 or fewer.
- Anonymous OpenAlex calls can initialize a cursor but need an API key to
  follow it. Basic paging is sufficient only for bounded result sets under the
  10,000-result ceiling.
- ROR v2 schema 2.1 uses `country_code=US` and
  `country_subdivision_code=CA`; do not expect the combined code `US-CA`.
- ROR emits no billing credits. Log its request count with zero cost so a run's
  cross-source accounting remains complete.

## 2026-11-05 — GitHub Pages live acceptance
- Changing the repository to public removed the plan restriction, but Pages
  still had to be created explicitly with `build_type=workflow` before the
  deployment could pass `configure-pages`.
- The Pages API reports the account custom-domain URL
  `https://scottcoff.in/CA_Plastics_Research_Dash/`; verify that URL's status
  and expected page content, not only the Actions conclusion.
- Manual run `42092058401` built and deployed the site successfully.

## 2026-11-05 — GitHub Actions and Pages scaffold
- GitHub Pages creation returned HTTP 422 because the current plan does not
  support Pages for this private repository. Resolving that requires an owner
  decision under G-7: change visibility after the license decision, upgrade the
  plan, or choose alternate hosting.
- GitHub documents the 60-day scheduled-workflow inactivity disablement for
  public repositories. Scheduled workflows run only from the default branch and
  may be delayed or dropped, so S0.2 uses off-peak minutes plus a watchdog.
- The Job_Scraper reference is AGPL-3.0 while this repository's license remains
  pending. Reuse its documented concepts, not its workflow code.
- Validate workflow syntax locally with `actionlint`; live execution still
  requires the files to be present on the default branch.

## 2026-11-05 — Bootstrap environment
- GNU Make is not on PATH, but Rtools provides
  `C:\rtools45\usr\bin\make.exe`; direct Python equivalents also work.
- Do not rely on an ambient `PYTHONPATH` in acceptance checks. Pytest now gets
  `src` from `pyproject.toml`, so a clean `make test` imports the package.
- `gh` 2.89.0 is installed, so S0.2 can inspect and trigger GitHub Actions after
  repository authentication and permissions are confirmed.

## 2026-11-06 -- S3.3 browser acceptance
- The WSL Playwright wrapper is reliable with an explicit named session and
  `--json`; use Node 20.20.2 plus the installed Chromium browser. A local WSL
  HTTP server is required for fetch-based static payloads.
- Keep deliberate screenshots under ignored `output/playwright/`; do not add
  Playwright session captures or CLI logs to the repository.

## 2026-11-06 -- Continuous roadmap orchestration
- A fresh chat is not the safety boundary; the atomic checkpoint is. Keep each
  task's acceptance, documentation, commit, and push isolated even when one
  Goal-mode run continues across several tasks.
- `.agent/` is the task-level source of truth. Keep `agent_docs/` concise and
  synchronized so Medium or Heavy intake does not replay stale milestones.

## Parallel workers must not run full pytest sessions at the same time
Concurrent pytest processes share the `pytest-of-<user>` basetemp root; one
session's old-directory cleanup can remove another's live `tmp_path`, producing
a one-off failure (seen in `tests/test_fulltext_cache.py` during EM-1, not
reproducible in 5 solo runs). Let workers run focused tests; the lead runs the
full gate once after they finish.

## Do not pipe gate commands through `tail` when chaining with `&&`
`cmd | tail -1 && git commit` takes the exit status of `tail`, so a failing
check still commits (it happened with check_doc_links during SPK-1). Redirect
to a file and test the command's own status, or use `set -o pipefail`.

## Local gates miss CI-only failures; check CI after pushing
CI ran red from e410e03 onward (a link to an ignored screenshot, and a fixture
`.gitkeep` hidden by the `release/` ignore rule) while every local gate passed,
because the ignored files exist locally. Before sealing, run the checks in a
clean `git worktree add --detach <tmp> HEAD`, and confirm the CI run after pushing.

## `build/` in .gitignore hid src/atlas/build from git add and from ruff
An unanchored `build/` matched `src/atlas/build/`, so new modules there were
silently untracked and ruff skipped the directory (11 hidden E501s). Fixed by
anchoring to `/build/`. Never run `scripts/build_export_site.py` as a check:
it rewrites public `site/data/` from the current processed data. Use
`scripts/check_s3_1.py`.

## Wall-clock dates in tests and watch scripts
`test_open_calls_s8_9` broke on 2026-11-10 because the script used the real date
and a fixture deadline passed; scripts that filter by date take `--today`, and
tests pin it. `scripts/check_source_watch_s7_6.py` is the live watch, not an
offline check: it rewrites `docs/SOURCES.md` and the watch JSON. Run only the
pytest file offline. A watch digest must exclude headers servers generate per
request (opc.ca.gov sends `Last-Modified` equal to `Date`).

## Playwright route globs do not cross `/` in query strings
`ctx.route("https://x/page.html*")` missed `page.html?base=https://...`, so the
real (522) origin was fetched and the probe hung for 10 minutes. Match with a
predicate (`lambda url: url.split("?")[0] == prefix`) and use short timeouts
while debugging.

## OpenAlex search stemming breaks exclusions
Adding `microplasticity` to the query's NOT list cut Win Cowger's matched works from
60 to 11, because OpenAlex stems it onto `microplastic`. The `plastic` stem also hits
`plasticity`, which is why "litter AND plastic" pulled in leaf-litter phenotypic
plasticity papers. Measure each exclusion and context pair alone (labelled set plus
a stand-alone global count) before adding it.

## Scratch scripts must not shadow stdlib modules
`scratch/at1/bisect.py` and `types.py` broke `random` and `enum` imports
(circular-import errors). Name scratch scripts after their purpose, never after a
stdlib module.

## Clean-worktree pytest can be very slow on this machine
On 2026-11-11 the clean `git worktree` test run took 1 h 35 min (779 passed), against
about 90 s in the main checkout. The suspect is real-time antivirus scanning freshly
written files. Run that step in the background with a long timeout, and do not push
until it reports.

## Scratch API scripts bypass the budget guard
- 2026-11-11: audit attribution scripts called `_request_json` directly (~700 calls at 10
  credits) and pushed the UTC day to $0.69, past the owner's $0.25 local stop; the guarded
  backfill then refused to run. Estimate credits first (boolean searches cost 10), and
  route exploratory calls through `ingest_live`-style budget checks or a `--max-credits`
  counter.

## Tracked CI state lives under ignored-looking paths
- `data/interim/works_raw.parquet` and the high-water JSON are force-added by CI. Never
  move them locally; copy instead (`git status` shows them as deleted).


## 2026-11-11: verify a live pipeline by its output, not its exit code
- The S2.1 "backfill from 1950" passed tests and CI but would have fetched only 1950 and replaced the table with it (end year defaulted to the start year), and per-year windows multiplied 10-credit calls 77-fold. Before relying on a range pull, count it cheaply (`per_page=1` per batch) and assert the requested window in a test.
- Three overnight sessions reported "all ungated work done" while the Experts tab still served the 4-work fixture. Every downstream stage (S3.6 measurement, S4.2 representative sample, S5 classifiers trained on that gold set) was blocked on that one fault. When several stages are blocked on the same missing input, fix that input first and say so in the handoff; do not treat the stages as separately gated.
- Owner labels in a review CSV are inert until a build step reads them. After any owner labelling round, wire the labels into curation and check the public payload.

## 2026-11-11: shell heredocs corrupt regex escapes here
- Python patches sent through Git Bash heredocs turned `\b` into a backspace (0x08) twice, silently breaking regexes. Write patch scripts with the Write tool, or use lookarounds; scan with `grep -rlP "\x08" --include=*.py`.
- A share metric must use the same population in numerator and denominator: corpus-only plastics citations over career citations put Rochman at 42% (true 98.7%).

## 2026-11-11: frozen artifacts must tolerate corpus growth; refresh only stale enrichments
- A frozen split's check asserted the live corpus hash, so growing the corpus "failed" S4.2. Check frozen files against their manifest; rebuild only when inputs are unchanged.
- An enrichment pass that refreshes every author costs ~1,200 credits/run; gate refreshes by age/version (30 days) so a routine run costs ~40.
- Derived committed files (AT-2 institution types) must be regenerated wherever the corpus is regenerated (ingest workflow), or the next push fails their freshness test.

## 2026-11-11: owner-reviewed files must be write-protected from rebuilds
- A registry rebuild re-ranked the top 100 and rewrote `institution_review_top100.csv`, silently dropping 100 owner reviews on 2026-11-06; checks then passed against the blank file for days. Any generator that writes a file carrying owner annotations must refuse to overwrite reviewed rows; checks should assert the reviewed count (S1.2 now reports 100/100).

## 2026-11-12 AT-5 Framework ports
- Haiku workers porting a whole classic tab (300-600 lines) hit the 30-turn limit every time; one "continue, be economical" message finished each. Budget a resume per large port, or split by file.
- Observable Framework: a top-level `const view` in a page shadows the builtin `view()` and breaks interpolation (`Cannot read properties of undefined`). Framework's default head links Google Fonts; set `globalStylesheets: []`.
- The Bash safety parser rejects heredocs containing `${...}` in some shells ("could not be checked for dangerous rm"); write such files with the Write tool or a Python generator.
- Headless Edge `--dump-dom --virtual-time-budget` is a reliable Windows browser smoke when the WSL Playwright browser is missing; one render in ~6 can stop early, so rerun before calling a page broken.
- Never chain `git push` after the clean-worktree pytest with `;`: a failing worktree run (EM-6 tests needing gitignored `release/`) still pushed. Gate the push on the pytest exit code. Tests must not depend on gitignored folders (`release/`, `data/`); skip when absent.

## 2026-11-12 UX remediation batch
- Python `Path.write_text` on Windows turns every `\n` into `\r\n`; text read with `read_text`
  already carries `\r\n` from the autocrlf checkout, so a round trip writes `\r\r\n` and git stores
  CRs in LF files. Edit repo files as bytes (strip `\r`, write `\n`) or with `newline=""`; check
  `git show HEAD:<file> | grep -c $'\r'` after scripted edits.
- `cmd && tail -1 log && git commit` commits even when the command failed, because `tail` exits 0.
  Capture the exit code (`cmd > log; rc=$?`) and gate the commit on it.
- Haiku workers sometimes park on a background preview server ("waiting on background work") and
  never report; one short "stop waiting and report" message ends it. Killing processes can be
  denied to a worker: do not relay that kill; leave it for the owner.
- Worker-written public copy tends to cite repo paths ("docs/...", "src/...") and "TODO-OWNER" on the
  page; `check_public_text.py` now rejects TODO-OWNER and "pending owner review", but read new
  public pages before sealing.

## 2026-11-17: favicon data URIs and Pages source
- Framework re-escapes every `%` inside a head `href` (`%3D` became `%253D`, `%23` became `%2523`). Any percent-encoded SVG data URI breaks: `#` colours become invalid (black fills) and `url(#id)` clips fail, so the favicon drew a black square (the original four-square icon too). Use base64 data URIs, and verify icons by pixel colour in a browser, not just that the image loads (`scratch/shots/fav_pixels.py` pattern).
- If Pages `build_type` is `legacy`, GitHub's own "pages build and deployment" job races the Actions deploy on every push and can publish README.md as the homepage. Keep `build_type=workflow`; a run named "pages build and deployment" (event dynamic) next to ours is the symptom.
- OpenAlex `from_updated_date` (and the "daily sync" family) needs a Member+ or Partner plan: from 2026-11-16 free keys get HTTP 403 "Plan upgrade required", with no credit headers, so the cost guard raised OpenAlexUsageMetadataError and the daily ingest failed twice. Incremental runs now use `from_publication_date` = high-water mark minus 30 days (also catches works indexed after their publication date). `_request_json` prints a redacted rejection reason for non-429 errors; read it before guessing at keys or IP blocks.

## 2026-11-18: GA-1 prototype captures
- Playwright `page.goto` to the same document with only a new `#hash` is a same-document navigation: open popovers, inputs and scroll state carry into the next "state" screenshot. Go to `about:blank` first (or call the app's own navigation) when capturing separate states.
- A pixel raster's cell centres miss small countries (the Netherlands, Belgium at about 5.4 map units per cell): assign each such country the land cell nearest its interior point, or it vanishes from a per-country map. Natural Earth 110m France includes French Guiana and the US includes Alaska and Hawaii, so frame zooms on the main body, not the full bbox.
- OpenAlex `trend_global.json` carries future-dated works (a 2027 year in Nov 2026): cap "year to date" at the current calendar year or the last-five-years share is wrong.

## 2026-11-18: GA-2 Framework port of a single-file prototype
- A ```js fence placed directly after closing HTML (no blank line) stays inside the Markdown HTML block: Framework renders it as text and the module never runs, with no console error. Keep a blank line before every fence (`tests/test_ga2_explore.py` checks it).
- Framework's default sheet and `style.css` restyle component markup: tables get a 1rem top margin and 14.4 px / 1.2 text, and `#observablehq-main li a, td a, p a` are underlined. Scope overrides as `#observablehq-main .gx ...` so they outrank those rules.
- `scripts/serve_framework_preview.py --assembled` serves under `/CA_Plastics_Research_Dash/`; a bare `/explore` is 404.
- Framework's default sheet defines `.tip`, `.warning` and `.caution` callouts (green border, a bold "Tip" label from `::before`, 640 px cap). Never reuse those class names for component markup inside a Framework page (GA-3 renamed the map tooltip to `maptip`).

## 2026-11-18: plan-file tests and chained pushes
- A scaffold test that edits a TODO line by the prefix `- [ ] **<task>**` fails as soon as that task is checked off (BQ-G1 broke `test_check_a3_scaffold.py`). Match task lines open or done.
- Never chain `git push` after a gate command with `&&` on an unrelated step: read the gate output first. A clean-worktree failure reached `main` once this way (fixed in the next commit).

## 2026-11-22: Windows text writes and tracked ignored data
- `Path.write_text` on Windows writes CRLF. In lead edit scripts use `write_bytes(text.encode("utf-8"))` (or `newline=""`), or Git warns and a later touch rewrites the whole file.
- Committed normalized tables sit under an ignore rule: stage them with `git add -f` (the daily ingest does the same). After a normalize schema change, rebuild them with `scripts/normalize_openalex.py`, compare with the HEAD tables via DuckDB `EXCEPT` on the old columns, and revert `docs/normalization_qc.md` if only its timestamp and path changed.
- Give pytest its own `--basetemp` when another session runs tests at the same time; the shared temp root causes spurious failures.
- After a gate fails inside an `&&` chain, nothing after it ran: check `git diff --cached --stat` before every commit (a BQ-S9 commit once carried one file).
- Hash committed text files with CRLF folded to LF (Windows working copies are CRLF, CI checkouts LF), or a stored hash fails in CI.
- Editing `curation/overrides_works.csv` makes `config/institution_types.csv` and `docs/AT_2_VERIFICATION.md` stale: rerun `scripts/build_institution_types.py` in the same checkpoint.
- Keep pytest `--basetemp` outside the repo (for example `$(cygpath -w "$TEMP")/atlas_pt`): a temp folder inside the repo makes `test_release_at10` find git and fail.

## 2026-11-25: ambassador Worker deploy and live checks
- Cloudflare answers 403 (browser check) to Python's default `Python-urllib` User-Agent before the Worker runs; every script calling api.plastiverse.live must send a named User-Agent. A 403 where the Worker would say 401 means Cloudflare, not the token.
- Worker tests read deploy vars from `wrangler.toml` through the test env; never hard-code a placeholder value there (OWNER_ORCID tests broke when the real iD was set).
- base64url: the last character of a 32-byte MAC carries 2 unused bits, so tamper tests must change an earlier character.
- Ids that are list positions (region.yml items) must never be deleted: mark them (`not_relevant`) so later ids keep pointing at the same item.
- CI has no streamlit: Streamlit AppTest smoke tests use `pytest.importorskip("streamlit")`.
- GitHub Pages serves Framework pages at `/name` only; `/name/` is a 404. Every redirect or link the Worker builds (WORKSPACE_URL, invite, reminder links) must omit the trailing slash.

## 2026-11-26: BFFP member data and the groups roster
- BFFP's member endpoint answers only requests made by BFFP's own pages (403 "Origin not allowed" otherwise). Never fake the Origin header; the owner chose one headless view of the public About page, keeping the response the page itself loads (`roster.page_fetcher`).
- Source "organisation" names can be email addresses (including phone-to-SMS gateways); treat them as personal identifiers and drop them at read time. The `--check` email scan caught it before anything was published.
- A4-D24 also binds code comments, TODO notes and commit messages: write admitted counts only, never how many entries were dropped.
- Python's `Path.write_text` on Windows writes CRLF; write `.agent` and docs edits with `write_bytes(s.encode())` (or `newline="\n"`) so diffs stay small.

## 2026-11-26: ambassador group form and browser checks
- A Playwright walk that checks only geometry passed 104/104 while the Main activities grid was unusable: each checkbox had stretched to the full chip width, with the label one letter wide. Always open the screenshots, and tell workers to look at theirs too.
- Ambassador CSS cascade: `.am .g-fields input` and `.am .signup .field input` (width 100%, min-height 44px) beat chip checkbox rules of equal or lower specificity. Exclude checkbox and radio from text-input rules, and give chip inputs `label.<class> input[type]`.
- check_a4_scaffold rejects new `CG-` task IDs that the BFFP spec does not list. Name owner-requested group tasks `GRP-...`.

## Never pipe a gate check through tail inside an && chain (2026-11-26)
`check | tail -1 && git commit` commits even when the check fails, because the pipeline's exit code is tail's. Run gate checks unpiped (or with `set -o pipefail`) before any commit or push in the same command. It let a failing A4 scaffold reach main once (fixed in 8fd9b757).

## d3.treemap only lays out a root node; Plot axis wrapping needs axis marks (2026-11-26)
`d3.treemap()(node)` on a non-root node gives NaN coordinates (padding is indexed by depth), so zoomed or nested treemaps must lay out a fresh `d3.hierarchy(node.data)`. In Observable Plot, `lineWidth` (label wrapping) is an option of `Plot.axisX`/`axisY` marks, not of the x/y scale, where it is silently ignored. Both passed node tests with stubs and only showed in a real browser with fixture data: check chart views in Chromium with a populated fixture, not just the live (empty) data.

## Tests run on Linux CI: never call the py launcher (2026-11-26)
A new test shelled out to `py -3.14`, which passed every Windows gate and failed hosted CI (`FileNotFoundError: 'py'`). Tests use `sys.executable` and `shutil.which("node")`; say so in every worker brief that adds tests.

## Owner editors rewrite markdown in place (2026-12-02)
The owner's editor (visual markdown mode) re-saved `.agent/TODO.md` and `docs/GLOBAL_CLOUD_REFRESH_DESIGN.md` with escaped `$ ~ < >`, rewrapped lines and table dashes, sometimes adding real answers. Before committing a dirty owner file, compare words with escapes stripped (`scratch/wordcmp.py`-style) to separate reformat from content; commit owner content, and stage agent edits onto the HEAD blob (`git hash-object -w` + `git update-index --cacheinfo`) when the reformat should stay uncommitted.

## Digest recovery follows the publication week (2026-12-07)

An uploaded digest week is immutable. A rerun can return HTTP 409 when that week is already ready. Check the upload receipt's `week_start` and aggregate D1 feed and delivery counts before retrying. Failed attempts for the preceding week should never consume the current week's recovery cooldown.

## Isolated gate: keep pytest's default temp root (2026-12-08)

The "stall at 80%" in the career gate was only the slow tail (ambassador Worker suite 104 s, fixture rebuild 79 s, privacy scan 44 s; the full suite takes about 10.5 minutes isolated). Do not pass `--basetemp` to the isolated full suite: `test_release_at10` needs a temp root outside any Git tree, and `test_scope_preview` needs one either outside the repo or under that worktree's own `scratch/`. A main-repo `scratch/` temp root fails both. In the main worktree, `test_ambassador_data::test_check_never_uses_the_network` and `test_bq24_denominators::test_check_mode...` compare committed files with ignored local inputs. They fail after a daily CI data commit because the local inputs are older than the ones CI used, and they skip in a clean tree.

## Coupled parallel workers need a written contract first (2026-12-08)

The slice 2 fetch and selection workers ran in parallel against a one-page contract (`docs/GLOBAL_CLOUD_REFRESH_S2_CONTRACT.md`) that had concrete JSON examples. Both workers' outputs matched on the first integration test. Feedback still found three contract gaps: a circular hash, a query change that looked the same as missing prior state, and unreconciled credit reservations. It also found a cold-runner gap: the "before" membership did not exist on a fresh runner. Ask workers to report contract gaps, add an end-to-end test of the producer early (it caught a batch-key collision), and run the full suite on the combined diff. The combined gate caught a shared-helper regression that neither worker's focused tests covered.

## Run the full suite on a stack that deletes paths (2026-12-08)
EM-SCOPE-3 slice 3 deleted 2,080 generated region files. Codex's focused tests all passed, but 7 full-suite tests still
read the deleted per-country folders (ambassador builder, AT-5, search glossary, atlas.regions, doc links). When a change
removes or moves files, `grep` for readers of the old path and run the full suite on the stacked commits before release.

## Browser-smoke a reader slice on a real build before sealing (2026-12-08)
EM-SCOPE-3 slice 6 readers passed every Node harness test, yet the first flag-on build with real data showed 9 defects:
a missing DOM id, author links, title search wiring, sort, dates, per-page shard fetches (~6 MB), a wrong data path,
390 px overflow and an SEO false positive. Node harnesses have no DOM and use tiny fixtures. Before sealing a reader
change: build the site with the change switched on, serve real payloads locally (`?regiondata=` for R2-tier scopes),
and run the smoke scripts plus a page-error/overflow probe at 1440 and 390 px.

## 2026-12-08: "No email" in pilot mode is usually a silent gate
Sign-up answers the same for everyone. Before suspecting the Worker, check in D1 (counts only):
- the `addr:` (2 a day) and `ip:` (5 an hour) windows;
- whether the address is the active subscriber (compare inside SQL, never print it);
- whether a token was issued and claimed.

Non-pilot addresses are dropped with no row. Browser autofill can submit a different address than the owner thinks.

## 2026-12-09: A registry or `[scope]` page change has two hidden followers
- `build_region_profiles.py` copies `framework/src/components/region_registry.js` to `site/assets/region-data/region_registry.js`. Any change to the generated registry (counts, a new field) needs `py -3.14 scripts/build_region_profiles.py`; `tests/test_region_profiles.py` fails in CI otherwise.
- `scripts/check_at5.py` keeps its own allowlist of `framework/src/[scope]/*.md` routes (`SCOPE_ROUTES`). A new `[scope]` page fails the deploy's Framework step until it is listed.
- Run the full gate in a clean worktree even for a "small" registry or route slice: both slipped past focused tests on 2026-12-09.
- The deploy's "Verify activated aggregate routes" step is not part of pytest. For a `postbuild.mjs` or route change, extract it (`scratch/deploy_verify.py` from `.github/workflows/build_deploy.yml`) and run it after a local `npm run build` + `assemble_site.py` + `build_seo_pages.py` with `ATLAS_AGGREGATE_ROUTES=1` (6831e7fac broke it: noindex aggregate search pages lost their canonical).

## 2026-12-09: A one-pass raw scan for many regions is not faster than parallel per-region scans
- Tried twice (Codex Luna) for the ambassador corpus: one gzip pass over the global raw pages feeding every
  country collector. Output was byte-identical, but 10 regions took 466 s against 321 s for the old per-region
  scans. Decompression and `findall` are a small share of a region's cost; the per-line, per-region work (needle,
  place-name check, place regex, JSON, `affiliation_acronyms`) still scales with the number of regions, and a
  pure-Python per-character matcher (Aho-Corasick) over 50 KB lines is far slower than C-level `in` scans.
- Faster region builds come from side tables in the partition (as `work_raw_fields.parquet` and
  `authorships.parquet` did for region export and pages), not from merging raw scans. Profile one real region
  before briefing a speed change, and time old and new on the same real regions before accepting it.

## 2026-12-10: Live CSS experiments need a CSP bypass; the shared header needs width checks per page

- The live site's CSP blocks `page.add_style_tag`, so an injected candidate rule silently does nothing. Open
  the page in `browser.new_context(bypass_csp=True)` before measuring a CSS fix against production.
- The `.gx` header differs per page (a bordered Regions button on explore/groups/funding/updates, a plain
  link on the reference pages), so a width that fits on one page can overflow on another. Sweep every page
  with this header from 360 to 1440 px (`scratch/nav_local_check.py`) after any header change.

## 2026-12-11: Link only to pages that exist
The hydration brief told workers to link authors to `/authors/<id>/`, but static pages exist only for the 43,259 GX-5 authors, so co-author links 404ed live. When a URL family is partial, link to the route that always resolves (the `/author#author=` shell redirects when the static page exists) and check one linked ID without a page in the browser pass.

## 2026-12-12: A build that succeeds without an optional input can erase live data
The cloud seed still held the 2026-12-02 author caches, and every build phase and check passed. Publishing that build would have emptied career years and citation charts on about 200 country pages. Mark an input optional only if its absence is harmless, and compare a candidate with the live data (`scripts/check_region_regression.py`) before any release.

## 2026-12-12: Run workflow commands through the real argument parser
A 3.5-hour run lost its replay step to a missing required option, although tests had checked the workflow text. A test now extracts each command and parses it with the script's own parser.

## 2026-12-12: Add up every OpenAlex consumer before a large fetch
A 5,200-credit fetch, a 760-credit backfill and two ingest runs (about 2,000 each) used the whole daily grant by 04:40 UTC. Count a manual ingest run as a full consumer.

## 2026-12-12: Rehearse workflow steps from the repo root with the workflow's own arguments
Packaging failed on `--candidate-root .`, and the pull request step would have refused its own unpacked folder. Unit tests used absolute temporary paths and saw neither. Run each late step of a long workflow locally, with its exact arguments and folder layout, before spending hours on a hosted run.

## 2026-12-12: Check which copy of an input a restore really reads
Uploading a fresh seed did not help delta builds: each stored revision names the seed it was born with, and its children inherit that name. The stale author caches would have returned on the first weekly run. After changing a stored input, restore it through the exact command of the consumer and compare checksums.

## 2026-12-12: Before untracking a file, run every check on a clean checkout with the private inputs present
The clean-checkout gate passed after the region exports left Git, because `build_region_pages.py --check` skips its freshness test without the private data. The cloud build has that data, so 200 unchanged regions looked stale after 77 minutes. Copy the private inputs into a clean worktree and run the release checks there.

## 2026-12-13: After a release, look at the numbers on the page, not only at status codes
The first full release passed every gate, every page answered 200 and no console error appeared, but the menus still showed the old World and continent totals: the release rebuilt the data and never refreshed the registry that the menus read. Compare one visible number per kind of page with the build log. Also price a run before starting it: two attempts stopped after 70 to 100 minutes on a write cap and on a storage sum that counted replaced files twice.

## 2026-12-13: A page can be wrong without any error
The heatmap of World and every continent showed zeros in all cells, and no test, gate or live check noticed: the reader used an empty name list, the builder wrote empty matrix tags, and a hidden `catch` swallowed a stack overflow that only occurs with more than about 100,000 works. Tests for aggregates must compare a total on the page with the same total from another file, include an input of real size, and a `catch` must log the error.

## 2026-12-13: A push must depend on the test result
A commit was pushed with a failing test because the test command was piped through `grep`, which succeeds when it finds the word "passed". Use `set -e -o pipefail` before any command chain that ends in `git push`.

## 2026-12-14: Weekday and relative-date syntax differs between tools; test it with a fixed date
Two schedules were wrong for days without any error. GNU `date -d '4 hours 40 minutes ago'` applies "ago" to the minutes only and adds the 4 hours; write one signed unit (`-280 minutes`). Cloudflare cron counts weekdays from 1 = Sunday, GitHub and Unix cron from 1 = Monday; write day names in `wrangler.toml` (`tests/test_worker_crons.py` enforces it). A test that only repeats the text of the command cannot find such a fault.

## 2026-12-14: Measure Git growth on a repacked copy
`git cat-file --batch-check='%(objectsize:disk)'` on a working clone counts badly packed fetches: the same daily commit measured 13.9 MB as fetched and 6.8 MB after `git repack -adf`. The growth plan and an owner question rested on the higher numbers. Use `scripts/git_growth_report.py` on a repacked bare copy before deciding about storage.
