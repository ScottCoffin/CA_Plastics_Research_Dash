// Runtime checks for the Evidence map publication table model (EV-TABLE).
// The pure helpers live in framework/src/components/ev_table_model.js.
import assert from "node:assert/strict";
import {
  attachJournalMetrics,
  authorIdsByName,
  authorLine,
  authorLineHtml,
  authorParts,
  citednessText,
  dateLabel,
  escapeHtml,
  NEW_WINDOW_DAYS,
  addedDay,
  addedLabel,
  addedLine,
  countAddedByDay,
  filterRows,
  isNewWork,
  newRows,
  isMatrixTag,
  noAbstractText,
  normaliseRows,
  pageInfo,
  pageRows,
  profileRowsFromWorks,
  resolveWorksRows,
  rowFilters,
  safeHttpUrl,
  safeHttpsUrl,
  sortRows,
  toCsv
} from "../framework/src/components/ev_table_model.js";

const TODAY = new Date("2026-11-12T18:00:00Z");

function work(overrides = {}) {
  return {
    work_id: "W1",
    title: "Microplastics in California rivers",
    year: 2025,
    pub_date: "2025-06-01",
    first_seen: "2026-01-02",
    doi: "https://doi.org/10.1000/abc",
    journal: "Water Research",
    type: "article",
    cited_by_count: 10,
    is_oa: false,
    oa_url: "",
    plastic_related: true,
    ca_led: false,
    domain_tags: ["occurrence_and_monitoring"],
    facet_tags: ["matrix:freshwater"],
    authors: ["Ada Lovelace"],
    author_count: 1,
    has_abstract: true,
    ...overrides
  };
}

// Days before TODAY as a YYYY-MM-DD string (UTC).
function daysBefore(days) {
  const date = new Date(Date.UTC(2026, 10, 12) - days * 86400000);
  return date.toISOString().slice(0, 10);
}

// normaliseRows: malformed, duplicate and unsafe fields.
{
  const rows = normaliseRows({
    schema_version: "1",
    works: [
      work({work_id: "W2", doi: "javascript:alert(1)", oa_url: "mailto:x@example.org", pub_date: "2026-02-30", year: 2026}),
      work({work_id: "W3", pub_date: "", year: "2024", cited_by_count: -4, authors: ["A", "A", " B "], author_count: 1}),
      work({work_id: "W1"}),
      {title: "no id"},
      null
    ]
  });
  assert.deepEqual(rows.map((row) => row.work_id), ["W2", "W3", "W1"]);
  assert.equal(rows[0].doi, "");
  assert.equal(rows[0].oa_url, "");
  assert.equal(rows[0].pub_date, "");
  assert.equal(rows[0].year, 2026);
  assert.equal(rows[1].year, 2024);
  assert.equal(rows[1].cited_by_count, 0);
  assert.deepEqual(rows[1].authors, ["A", "B"]);
  assert.equal(rows[1].author_count, 2);
  assert.equal(rows[2].plastic_related, true);
  assert.deepEqual(normaliseRows(null), []);
  assert.deepEqual(normaliseRows([work()]).map((row) => row.work_id), ["W1"]);
}

// Year is derived from pub_date when the year field is missing.
assert.equal(normaliseRows({works: [work({year: undefined, pub_date: "2023-05-04"})]})[0].year, 2023);

// isNewWork: new means added to the map (first_seen) in the last 14 days, not published in them.
// 14 days back is inclusive, 15 is not; future, invalid and missing first_seen are not new.
{
  const seen = (days) => `${daysBefore(days)}T08:30:00+00:00`;
  assert.equal(NEW_WINDOW_DAYS, 14);
  assert.equal(isNewWork({first_seen: seen(0)}, TODAY), true);
  assert.equal(isNewWork({first_seen: seen(13)}, TODAY), true);
  assert.equal(isNewWork({first_seen: seen(14)}, TODAY), true);
  assert.equal(isNewWork({first_seen: seen(15)}, TODAY), false);
  assert.equal(isNewWork({first_seen: "2026-11-13T00:00:00+00:00"}, TODAY), false);
  assert.equal(isNewWork({first_seen: ""}, TODAY), false);
  assert.equal(isNewWork({}, TODAY), false);
  assert.equal(isNewWork({first_seen: "garbage"}, TODAY), false);
  assert.equal(isNewWork({first_seen: seen(1)}, new Date("invalid")), false);
  assert.equal(isNewWork({first_seen: seen(1)}, TODAY, 0), false);
  // Publication date plays no part: an old paper added today is new, a fresh paper added long ago is not.
  assert.equal(isNewWork({pub_date: "2001-01-01", first_seen: seen(1)}, TODAY), true);
  assert.equal(isNewWork({pub_date: daysBefore(1), first_seen: seen(60)}, TODAY), false);
  assert.equal(addedDay({first_seen: "2026-11-12T23:59:00+00:00"}), Math.floor(Date.UTC(2026, 10, 12) / 86400000));
  assert.equal(addedLabel({first_seen: "2026-11-02T08:30:00+00:00"}), "2 Nov 2026");
  assert.equal(addedLabel({first_seen: "2026-11-21T08:30:00+00:00"}), "21 Nov 2026");
  assert.equal(addedLabel({first_seen: ""}), "");
}

// newRows keeps only works added in the window; countAddedByDay counts the same window from per-day counts.
{
  const rows = [
    work({work_id: "N13", first_seen: `${daysBefore(13)}T01:00:00+00:00`}),
    work({work_id: "N14", first_seen: `${daysBefore(14)}T23:00:00+00:00`}),
    work({work_id: "N15", first_seen: `${daysBefore(15)}T01:00:00+00:00`}),
    work({work_id: "NONE", first_seen: ""})
  ];
  assert.deepEqual(newRows(rows, TODAY).map((row) => row.work_id), ["N13", "N14"]);
  const byDay = {[daysBefore(0)]: 2, [daysBefore(14)]: 3, [daysBefore(15)]: 40, "2026-11-13": 9, bad: 5, [daysBefore(3)]: -1};
  assert.equal(countAddedByDay(byDay, TODAY), 5);
  assert.equal(countAddedByDay(null, TODAY), 0);
  assert.equal(countAddedByDay({}, TODAY), 0);
  assert.deepEqual(addedLine(12), {text: "12 works added in the last 14 days.", linked: true, count: 12});
  assert.deepEqual(addedLine(1), {text: "1 work added in the last 14 days.", linked: true, count: 1});
  assert.deepEqual(addedLine(0), {text: "No works added in the last 14 days.", linked: false, count: 0});
}

// "Recently added" sort: newest first_seen first, missing last in both directions; the key is a valid sort key.
{
  const rows = [
    work({work_id: "OLDER", first_seen: "2026-11-01T10:00:00+00:00", title: "b"}),
    work({work_id: "NONE", first_seen: "", title: "a"}),
    work({work_id: "NEWER", first_seen: "2026-11-10T10:00:00+00:00", title: "c"})
  ];
  const ids = (list) => list.map((row) => row.work_id);
  assert.deepEqual(ids(sortRows(rows, "added")), ["NEWER", "OLDER", "NONE"]);
  assert.deepEqual(ids(sortRows(rows, "added", "asc")), ["OLDER", "NEWER", "NONE"]);
}

// sortRows: default newest first, undated rows last (ordered by year), other keys and directions.
{
  const rows = [
    work({work_id: "OLD", pub_date: "2020-03-01", year: 2020, title: "b", journal: "Zeta", cited_by_count: 5}),
    work({work_id: "NODATE25", pub_date: "", year: 2025, title: "a", journal: "", cited_by_count: 50}),
    work({work_id: "NEW", pub_date: "2026-10-01", year: 2026, title: "c", journal: "Alpha", cited_by_count: 1}),
    work({work_id: "NODATE19", pub_date: "", year: 2019, title: "d", journal: "Mid", cited_by_count: 0}),
    work({work_id: "NODATE_NULL", pub_date: "", year: null, title: "e", journal: "Mid", cited_by_count: 2})
  ];
  const ids = (list) => list.map((row) => row.work_id);
  assert.deepEqual(ids(sortRows(rows)), ["NEW", "OLD", "NODATE25", "NODATE19", "NODATE_NULL"]);
  assert.deepEqual(ids(sortRows(rows, "pub_date", "asc")), ["OLD", "NEW", "NODATE19", "NODATE25", "NODATE_NULL"]);
  assert.deepEqual(ids(sortRows(rows, "year", "desc")), ["NEW", "NODATE25", "OLD", "NODATE19", "NODATE_NULL"]);
  assert.deepEqual(ids(sortRows(rows, "cited_by_count")), ["NODATE25", "OLD", "NODATE_NULL", "NEW", "NODATE19"]);
  assert.deepEqual(ids(sortRows(rows, "title", "asc")), ["NODATE25", "OLD", "NEW", "NODATE19", "NODATE_NULL"]);
  // Missing journal sorts last in both directions.
  assert.equal(sortRows(rows, "journal", "asc").at(-1).work_id, "NODATE25");
  assert.equal(sortRows(rows, "journal", "desc").at(-1).work_id, "NODATE25");
  // Unknown keys fall back to pub_date; the input array is not reordered.
  assert.deepEqual(ids(sortRows(rows, "nonsense")), ids(sortRows(rows)));
  assert.equal(rows[0].work_id, "OLD");
}

// filterRows: text (every term), topic, minimum citations, open access, recent.
{
  const rows = [
    work({work_id: "A", title: "Plastic in soil", authors: ["Grace Hopper"], journal: "Soil Sci", cited_by_count: 3, is_oa: true,
      domain_tags: ["soil_and_agriculture"], facet_tags: []}),
    work({work_id: "B", title: "Air samples", authors: ["Alan Turing"], journal: "Atmos Env", cited_by_count: 40,
      domain_tags: ["air"], facet_tags: ["matrix:air"], first_seen: `${daysBefore(2)}T08:00:00+00:00`}),
    work({work_id: "C", title: "Fish gut", authors: [], journal: "Marine Pollution", cited_by_count: 12, domain_tags: [], facet_tags: ["matrix:marine"], pub_date: daysBefore(20)})
  ];
  const ids = (list) => list.map((row) => row.work_id).sort();
  assert.deepEqual(ids(filterRows(rows, {}, TODAY)), ["A", "B", "C"]);
  assert.deepEqual(ids(filterRows(rows, {q: "  PLASTIC   soil "}, TODAY)), ["A"]);
  assert.deepEqual(ids(filterRows(rows, {q: "hopper atmos"}, TODAY)), []);
  assert.deepEqual(ids(filterRows(rows, {q: "turing"}, TODAY)), ["B"]);
  assert.deepEqual(ids(filterRows(rows, {q: "marine"}, TODAY)), ["C"]);
  // The topic filter was removed: a leftover tag key is ignored, and the heatmap narrows the table instead.
  assert.deepEqual(ids(filterRows(rows, {tag: "air"}, TODAY)), ["A", "B", "C"]);
  assert.deepEqual(ids(filterRows(rows, {minCites: "10"}, TODAY)), ["B", "C"]);
  assert.deepEqual(ids(filterRows(rows, {minCites: ""}, TODAY)), ["A", "B", "C"]);
  assert.deepEqual(ids(filterRows(rows, {minCites: "abc"}, TODAY)), ["A", "B", "C"]);
  assert.deepEqual(ids(filterRows(rows, {oaOnly: true}, TODAY)), ["A"]);
  assert.deepEqual(ids(filterRows(rows, {newOnly: true}, TODAY)), ["B"]);
  assert.deepEqual(ids(filterRows(rows, {oaOnly: true, minCites: 5, newOnly: true}, TODAY)), []);
}

// pageInfo and pageRows: 25 per page by default; page numbers are clamped.
{
  const rows = Array.from({length: 60}, (_, i) => ({i}));
  assert.deepEqual(pageInfo(60, 3), {page: 3, pages: 3, size: 25, total: 60, start: 51, end: 60});
  assert.equal(pageRows(rows, 3).length, 10);
  assert.equal(pageRows(rows, 1)[0].i, 0);
  assert.equal(pageRows(rows, 99)[0].i, 50);
  assert.deepEqual(pageInfo(0, 1), {page: 1, pages: 1, size: 25, total: 0, start: 0, end: 0});
  assert.deepEqual(pageRows([], 1), []);
}

// authorLine: full list when short, "et al." with the full count when long.
{
  assert.equal(authorLine(work({authors: ["A", "B", "C"], author_count: 3})), "A, B, C");
  assert.equal(authorLine(work({authors: ["A", "B", "C"], author_count: 3}), 2), "A, B et al. (3 authors)");
  const names = Array.from({length: 20}, (_, i) => `Author ${i + 1}`);
  assert.equal(
    authorLine(work({authors: names, author_count: 27})),
    "Author 1, Author 2, Author 3, Author 4, Author 5, Author 6 et al. (27 authors)"
  );
  assert.equal(authorLine(work({authors: []})), "");
}

// dateLabel: show the known ISO date precision, or a plain note.
assert.equal(dateLabel({pub_date: "2026-11-02", year: 2026}), "2026-11-02");
assert.equal(dateLabel({pub_date: "2024-05", year: 2024}), "2024-05");
assert.equal(dateLabel({pub_date: "", year: 2024}), "2024");
assert.equal(dateLabel({pub_date: "", year: null}), "Date not listed");
assert.equal(dateLabel(normaliseRows([work({pub_date: "2024-05", year: 2024})])[0]), "2024-05");
assert.equal(normaliseRows([work({pub_date: "2024-13", year: 2024})])[0].pub_date, "");

// toCsv: header, quoting of commas and quotes, line breaks, formula guard, no-data case.
{
  const csv = toCsv([
    work({title: 'Say "hi", twice', authors: ["Ada Lovelace", "Grace Hopper"], is_oa: true, oa_url: "https://example.org/a"}),
    work({work_id: "W2", title: "=HYPERLINK(\"x\")", journal: "Line\nbreak", doi: "", domain_tags: [], facet_tags: []})
  ]);
  const lines = csv.split("\r\n");
  assert.equal(lines[0], "work_id,title,authors,journal,publication_date,year,citations,doi,open_access,open_access_url,topics");
  assert.equal(
    lines[1],
    'W1,"Say ""hi"", twice",Ada Lovelace; Grace Hopper,Water Research,2025-06-01,2025,10,https://doi.org/10.1000/abc,yes,https://example.org/a,occurrence_and_monitoring; matrix:freshwater'
  );
  assert.ok(csv.includes("W2,\"'=HYPERLINK(\"\"x\"\")\""));
  assert.ok(csv.includes('"Line\nbreak"'));
  assert.equal(toCsv([]), "work_id,title,authors,journal,publication_date,year,citations,doi,open_access,open_access_url,topics\r\n");
}

// The shared Evidence helper retains its accepted URLs; profile links are HTTPS only.
assert.equal(safeHttpUrl(" https://doi.org/10.1/x "), "https://doi.org/10.1/x");
assert.equal(safeHttpUrl("http://example.org"), "http://example.org/");
assert.equal(safeHttpsUrl("http://example.org"), "");
assert.equal(safeHttpsUrl("javascript:alert(1)"), "");
assert.equal(safeHttpUrl("javascript:alert(1)"), "");
assert.equal(safeHttpUrl("not a url"), "");
assert.equal(safeHttpUrl(null), "");

// The author-file adapter maps bylines and profile fields into the shared table row model.
{
  const rows = profileRowsFromWorks([{work_id: "W90", title: "Polymer uptake", year: 2024,
    publication_date: "2024-03-02", cited_by_count: 17, doi: "https://doi.org/10.1000/p", has_abstract: true,
    bylines: [{author_id: "A1", name: "Ada Lovelace"}, {author_id: "A2", display_name: "Grace Hopper"}],
    domain_tags: ["toxicity"]}, {work_id: "W91", title: "A field survey", year: 2022,
    cited_by_count: 2, doi: "10.1000/q", bylines: [{author_id: "A1", name: "Ada Lovelace"}]}]);
  assert.equal(rows.length, 2);
  assert.equal(rows[0].authors, "Ada Lovelace, Grace Hopper");
  assert.deepEqual(rows[0].authors_list, ["Ada Lovelace", "Grace Hopper"]);
  assert.deepEqual(rows[0].author_ids, [{id: "A1", name: "Ada Lovelace"}, {id: "A2", name: "Grace Hopper"}]);
  assert.equal(rows[0].has_abstract, true);
  assert.equal(rows[1].has_abstract, false);
  assert.equal(rows[0].pub_date, "2024-03-02");
  assert.equal(rows[0].doi, "https://doi.org/10.1000/p");
  assert.equal(rows[1].doi, "https://doi.org/10.1000/q");
  assert.equal(rows[0].profile_row, true);
  assert.deepEqual(filterRows(rows, {q: "grace polymer"}).map((row) => row.work_id), ["W90"]);
  assert.deepEqual(filterRows(rows, {topic: "toxicity"}).map((row) => row.work_id), ["W90"]);
  assert.deepEqual(filterRows(rows, {fromYear: "2023", toYear: "2024"}).map((row) => row.work_id), ["W90"]);
  assert.deepEqual(sortRows(rows, "pub_date", "asc").map((row) => row.work_id), ["W90", "W91"], "undated rows remain last for oldest sort");
  assert.deepEqual(sortRows(rows, "pub_date", "desc").map((row) => row.work_id), ["W90", "W91"]);
  assert.deepEqual(sortRows(rows, "cited_by_count", "desc").map((row) => row.work_id), ["W90", "W91"]);
  assert.deepEqual(sortRows(rows, "title", "asc").map((row) => row.work_id), ["W91", "W90"]);
}

// The Evidence table can reuse its already-normalized in-memory rows without a second fetch;
// other callers retain the default fetch/normalize/plastic-filter path.
{
  const initialRows = normaliseRows({
    works: [
      work({work_id: "OLD", title: "Older California river study", pub_date: "2025-01-01"}),
      work({work_id: "NEW", title: "Newer California estuary study", pub_date: "2026-10-01"})
    ]
  }).filter((row) => row.plastic_related === true);
  const originalOrder = initialRows.map((row) => row.work_id);
  let suppliedLoaderCalls = 0;
  const reusedRows = await resolveWorksRows(initialRows, async () => {
    suppliedLoaderCalls += 1;
    return {};
  });

  assert.equal(suppliedLoaderCalls, 0, "supplied rows should skip the works_detail.json loader");
  assert.notEqual(reusedRows, initialRows, "supplied row arrays should be snapshotted");
  assert.deepEqual(reusedRows.map((row) => row.work_id), originalOrder);
  assert.deepEqual(initialRows.map((row) => row.work_id), originalOrder, "resolution must preserve caller order");

  const fetchCalls = [];
  const fallbackRows = await resolveWorksRows(undefined, async (path) => {
    fetchCalls.push(path);
    return {
      works: [
        work({work_id: "FETCHED"}),
        work({work_id: "EXCLUDED", plastic_related: false})
      ]
    };
  });
  assert.deepEqual(fetchCalls, ["works_detail.json"], "omitting rows should use the default payload path");
  assert.deepEqual(fallbackRows.map((row) => row.work_id), ["FETCHED"], "the default path keeps plastic-only filtering");
  assert.equal(fallbackRows[0].title, work().title, "the fallback path normalizes table rows");

  await assert.rejects(resolveWorksRows({}), /initialRows must be an array/);
}

// escapeHtml neutralises markup characters.
assert.equal(escapeHtml(`<a href="x">&'`), "&lt;a href=&quot;x&quot;&gt;&amp;&#39;");
assert.equal(escapeHtml(null), "");

// VD-34: 2-yr mean citedness. Values come from journal_metrics.json by journal name; a missing name,
// a null value or a missing payload gives null, and null sorts last whichever way the column is sorted.
{
  const payload = {journals: [{name: "Water Research", two_yr_mean_citedness: 9.25}, {name: "Nature", two_yr_mean_citedness: null}]};
  const rows = attachJournalMetrics(
    [
      work({work_id: "A", journal: "Water Research"}),
      work({work_id: "B", journal: "Nature"}),
      work({work_id: "C", journal: "No such journal"}),
      work({work_id: "D", journal: "constructor"}),
      work({work_id: "E", journal: "Water Research", title: "Second"})
    ],
    payload
  );
  assert.deepEqual(rows.map((row) => row.two_yr_mean_citedness), [9.25, null, null, null, 9.25]);
  assert.deepEqual(attachJournalMetrics([work()], null)[0].two_yr_mean_citedness, null);
  assert.deepEqual(attachJournalMetrics([work()], {journals: [{name: "Water Research", two_yr_mean_citedness: "9"}]})[0].two_yr_mean_citedness, null);
  assert.deepEqual(attachJournalMetrics([work({journal: "Water Research"})], {journals: [{name: "Water Research", two_yr_mean_citedness: -2}]})[0].two_yr_mean_citedness, null);
  assert.equal(attachJournalMetrics([work()], null)[0].journal, "Water Research", "the row keeps its other fields");

  const ids = (list) => list.map((row) => row.work_id);
  const withValues = [
    work({work_id: "LOW", two_yr_mean_citedness: 1.5}),
    work({work_id: "NONE", two_yr_mean_citedness: null}),
    work({work_id: "HIGH", two_yr_mean_citedness: 12.0}),
    work({work_id: "MID", two_yr_mean_citedness: 4.0})
  ];
  assert.deepEqual(ids(sortRows(withValues, "two_yr_mean_citedness")), ["HIGH", "MID", "LOW", "NONE"]);
  assert.deepEqual(ids(sortRows(withValues, "two_yr_mean_citedness", "asc")), ["LOW", "MID", "HIGH", "NONE"]);
  assert.equal(sortRows(withValues, "two_yr_mean_citedness").at(-1).work_id, "NONE", "nulls last, both directions");
  assert.equal(sortRows(withValues, "two_yr_mean_citedness", "asc").at(-1).work_id, "NONE", "nulls last, both directions");

  assert.equal(citednessText(4.25), "4.3");
  assert.equal(citednessText(0), "0.0");
  assert.equal(citednessText(56.68), "56.7");
  assert.equal(citednessText(null), "");
  assert.equal(citednessText(undefined), "");
  assert.equal(citednessText(Number.NaN), "");
}

// GP-8b: region author links. Names in the region index map link to the profile; others stay plain text.
// California passes an empty map, so its byline is the escaped authorLine text.
{
  const href = (id) => `expert.html#author=${encodeURIComponent(id)}`;
  const index = {authors: [
    {author_id: "A1", name: "Ada Lovelace"},
    {author_id: "A2", name: "Grace Hopper"},
    {author_id: "A3", name: "Twin Name"},
    {author_id: "A4", name: "Twin Name"},
    {author_id: "", name: "No Id"},
    {author_id: "A5", name: "  "}
  ]};
  const idByName = authorIdsByName(index.authors);
  assert.deepEqual([...idByName], [["Ada Lovelace", "A1"], ["Grace Hopper", "A2"]], "shared and blank names are not linked");

  const row = work({authors: ["Ada Lovelace", "Twin Name", "Unlisted <Author>"], author_count: 3});
  assert.equal(
    authorLineHtml(row, idByName, href),
    '<a href="expert.html#author=A1">Ada Lovelace</a>, Twin Name, Unlisted &lt;Author&gt;',
    "region row: only the listed author links"
  );
  assert.equal(authorLineHtml(row, new Map(), href), escapeHtml(authorLine(row)), "reference region: plain text only");
  assert.equal(authorLineHtml(row, null, href), escapeHtml(authorLine(row)));

  const long = work({authors: ["Ada Lovelace", "Grace Hopper"], author_count: 9});
  assert.equal(authorLine(long), "Ada Lovelace, Grace Hopper et al. (9 authors)");
  assert.equal(
    authorLineHtml(long, idByName, href),
    '<a href="expert.html#author=A1">Ada Lovelace</a>, <a href="expert.html#author=A2">Grace Hopper</a> et al. (9 authors)'
  );
  assert.deepEqual(authorParts(long), {names: ["Ada Lovelace", "Grace Hopper"], more: "et al. (9 authors)"});
  assert.deepEqual(authorParts(work({authors: [], author_count: 0})), {names: [], more: ""});
  assert.equal(authorLineHtml(work({authors: []}), idByName, href), "");

  // The abstract note: the region wording differs from the reference wording.
  assert.equal(noAbstractText("norway"), "Abstract not shown for this region yet.");
  assert.equal(noAbstractText("belgium"), "Abstract not shown for this region yet.");
  assert.equal(noAbstractText("california"), "No abstract available");
}

// Clickable row metadata: which filters a row's tags, type and journal set.
{
  assert.equal(isMatrixTag("matrix:freshwater"), true);
  assert.equal(isMatrixTag("occurrence_and_monitoring"), false);
  assert.equal(isMatrixTag(undefined), false);
  const row = work({domain_tags: ["air", "air"], facet_tags: ["matrix:freshwater", "plastisphere"], type: "review"});
  assert.deepEqual(rowFilters(row), [
    {key: "topic", label: "air"},
    {key: "matrix", label: "matrix:freshwater"},
    {key: "topic", label: "plastisphere"},
    {key: "type", label: "review"},
    {key: "journal", label: "Water Research"}
  ], "matrix tags are a matrix filter; other tags are topics; duplicates are dropped");
  assert.deepEqual(rowFilters(work({domain_tags: [], facet_tags: [], type: "", journal: ""})), []);
  assert.deepEqual(rowFilters(null), []);
}

// Profile-mode topic controls, row tags, Clear all and controller setTopic share one selection.
{
  const {execFileSync} = await import("node:child_process");
  const {JSDOM} = await import("../framework/node_modules/jsdom/lib/api.js");
  execFileSync(process.execPath, ["framework/scripts/sync_shared.mjs"], {cwd: process.cwd()});
  const dom = new JSDOM("<!doctype html><html><head></head><body><div id='table'></div></body></html>", {url: "https://plastiverse.live/authors/A1/"});
  globalThis.window = dom.window;
  globalThis.document = dom.window.document;
  globalThis.location = dom.window.location;
  globalThis.history = dom.window.history;
  globalThis.CSS = {escape: (value) => String(value).replace(/[^a-zA-Z0-9_-]/g, "\\$&")};
  const {mountWorksTable} = await import("../framework/src/components/ev_table.js");
  const {authorWorksOptions} = await import("../site/assets/author_page.js");
  const table = document.querySelector("#table");
  const changes = [];
  const rows = profileRowsFromWorks([
    {work_id: "W101", title: "Air study", year: 2024, domain_tags: ["air", "common"]},
    {work_id: "W102", title: "Water study", year: 2023, domain_tags: ["common"]},
  ]);
  const controller = mountWorksTable(table, {initialRows: rows, profileMode: true, hint: "", onFilter: (change) => changes.push(change)});
  await controller.ready;
  const topicButtons = () => [...table.querySelectorAll("[data-role='topic-filters'] button[data-filter-key='topic']")];
  const topicButton = (key) => topicButtons().find((button) => button.dataset.filterLabel === key);
  assert.deepEqual(topicButtons().map((button) => button.dataset.filterLabel), ["common", "air"]);
  assert.equal(topicButton("common").getAttribute("aria-pressed"), "false");
  topicButton("air").click();
  assert.equal(table.querySelectorAll("tbody tr.ev-profile-work").length, 1);
  assert.equal(table.querySelector("tbody tr.ev-profile-work").textContent.includes("Air study"), true);
  assert.equal(topicButton("air").getAttribute("aria-pressed"), "true");
  assert.deepEqual(changes.at(-1), {key: "topic", label: "air"});
  table.querySelector(".ev-profile-row-topics button[data-filter-label='common']").click();
  assert.equal(table.querySelectorAll("tbody tr.ev-profile-work").length, 2);
  assert.equal(topicButton("common").getAttribute("aria-pressed"), "true");
  controller.setTopic("air");
  assert.equal(table.querySelectorAll("tbody tr.ev-profile-work").length, 1);
  assert.equal(topicButton("air").getAttribute("aria-pressed"), "true");
  table.querySelector("[data-role='clear']").click();
  assert.equal(table.querySelectorAll("tbody tr.ev-profile-work").length, 2);
  assert.equal(topicButton("air").getAttribute("aria-pressed"), "false");
  assert.equal(changes.at(-1).key, "clear");

  const linkedTable = document.createElement("div");
  document.body.append(linkedTable);
  const authorWork = {work_id: "W-AUTHORS", title: "Linked names", authors: ["Tatiana Recabarren", "Mariett Torres"], author_ids: ["A101", "A102"]};
  const authorRows = profileRowsFromWorks([authorWork]);
  const authorOptions = authorWorksOptions([authorWork], {scope: "norway"}, {}, {registry: []});
  const linkedController = mountWorksTable(linkedTable, {
    ...authorOptions, initialRows: authorRows, profileMode: true, hint: "",
  });
  await linkedController.ready;
  assert.deepEqual([...linkedTable.querySelectorAll(".ev-profile-authors a")].map((link) => [link.textContent, link.getAttribute("href")]), [
    ["Tatiana Recabarren", "https://plastiverse.live/author#author=A101&scope=norway"],
    ["Mariett Torres", "https://plastiverse.live/author#author=A102&scope=norway"],
  ], "author_page options preserve linked contributor names and shell hrefs");
  dom.window.close();
  delete globalThis.window;
  delete globalThis.document;
  delete globalThis.location;
  delete globalThis.history;
  delete globalThis.CSS;
}

console.log("framework_ev_table_runtime: all checks passed");
