# Region pages (REG-1): Norway and Belgium

Owner request 2026-11-25: collaborators in Norway and Belgium want to help, so both get a region page now, in the
global Plastiverse Live theme, built from the global corpus. Anything local that a local expert has not confirmed
is shown as a clearly marked placeholder. One shared component renders every region; the front end never branches
on the region (docs/PLATFORM_ARCHITECTURE.md section 4).

## Files

| File | Written by | Purpose |
|---|---|---|
| `regions/_registry.yml` | hand | entries `norway` (NO) and `belgium` (BE): tier A, status `planned`, predicate `country_codes`, `site_data_dir` |
| `regions/<slug>/region.yml` | hand, then local experts | display name, languages, local search terms, and the placeholder sections below; each item has a `status` |
| `site/data/<slug>/region.json` | `scripts/build_region_pages.py [--check]` | the page payload (schema below) |
| `framework/src/<slug>/index.md` | hand (thin) | mounts the shared component with the slug |
| `framework/src/components/region_page.{js,css}` | hand | the shared region page |

## `region.json` (schema `region-v1`)

```
schema_version  "region-v1"
generated_at, slug, name, iso, status ("in_preparation"), screening_status ("unscreened_query_hit")
what_this_is_and_is_not  {is, is_not}      plain language; says the figures are unscreened query hits
stats            {works_total, first_year, last_complete_year, works_with_pmid}
works_by_year    [{year, count, partial}]  same series as countries.json for the ISO code
top_topics       [{id, name, count}]       10
top_institutions [{id, name, ror, type, works}]   15, from authorships with that country
top_researchers  [{id, name, works}]       15, by works with an authorship in the country (public OpenAlex names;
                                           owner green-lit global author names 2026-11-25); no emails or contacts
partner_countries [{iso, name, works}]     10 countries most often co-authoring
sections         [{id, title, status, summary, items: [{item_id, name, url, kind, status, note}], needs}]
                 from region.yml; status is "placeholder" | "draft" | "confirmed"; `needs` says what a local
                 expert should confirm. `item_id` is `<slug>:<section id>:<index>`, the 0-based position of the
                 item in its region.yml section, counted before `not_relevant` items are left out, so ids never
                 shift (ambassador submissions use them; see docs/AMBASSADORS_SPEC.md)
ambassadors      {status: "recruiting", url: "/ambassadors"}
```

Section ids, in page order: `funding`, `monitoring`, `policy`, `research_networks`, `local_terms`, `geography`.

## Placeholder rule

Every candidate source starts as `status: to_confirm` and renders with a visible "To be confirmed by a local
expert" badge and a link to the ambassadors page. Nothing local is presented as verified until a collaborator
changes its status in `region.yml` (AMB-1 designs how confirmations flow back).

## Adding a region (GP-SCALE-1, 2026-11-28)

Region Atlas pages are not written by hand. `framework/region_templates/*.md` holds one page set with the
placeholders `{{name}}`, `{{slug}}`, `{{name_url}}` and `{{regions_menu}}`; `routes.json` there is the menu order.
To add a country:

1. Add its entry to `regions/_registry.yml` (with `site_data_dir: site/data/<slug>` and a `country_codes` predicate).
2. Build everything with one command: `py -3.14 scripts/build_region_batch.py --region <slug>` (repeat `--region`
   for several; `--report <file>` writes sizes; `--check` validates). It runs the export, `region.json`, topics,
   search, network and ambassador data per region, then profiles, routes and groups once. A country needs no
   `regions/<slug>/region.yml`: without one its six local sections start empty and invite a local collaborator, and
   a country with no works gets a zero page (GP-SCALE-2). Pages show small-number and no-works notes from
   `components/region_notes.js`.
3. The batch already ran `py -3.14 scripts/build_region_routes.py`. It writes `framework/src/<slug>/*.md` and
   `framework/src/components/region_registry.js` (the region list for atlas.js, the Framework config and postbuild).
   CI runs it with `--check`. Python code reads the same list through `atlas.regions.atlas.atlas_regions()`.

A region joins the Atlas only once `<site_data_dir>/index.json` exists. Names may hold letters, spaces, hyphens,
apostrophes, periods and parentheses (write "and", not "&"). Edit a template, never a generated page.
