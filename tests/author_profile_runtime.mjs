import assert from "node:assert/strict";
import {
  mountAuthorProfile,
  normaliseProfile,
  renderCitationSeries,
  renderDatasets,
  renderFunders,
  renderHeader,
  renderInstitutionTimeline,
  renderCoauthors,
  renderStats,
  renderTopics,
} from "../site/assets/author_profile.js";

const works = [
  {work_id: "W1", year: 2020, domain_tags: ["microplastics", "water_quality"], facet_tags: ["microplastics"]},
  {work_id: "W2", year: 2021, domain_tags: ["microplastics"], facet_tags: ["ocean"]},
  {work_id: "W3", year: 2023, domain_tags: ["water_quality", '<img src="x" onerror="alert(1)">'], authorships: [{author_id: "A9", name: '<svg onload="alert(1)">'}]},
];
const common = {
  author: {
    author_id: "A123",
    name: '<img src=x onerror="alert(1)">',
    work_count: 3,
    cited_by_count: 19,
    h_index: 3,
    first_pub_year: 2020,
    last_pub_year: 2023,
    orcid: "http://orcid.org/0000-0000-0000-0000",
    affiliation_history: [{id: "I1", name: '<b onclick="x">Example University</b>', years: [2019, 2020, 2022, 2023]}],
    funders: ["Funder A", "Funder B", "Funder C", "Funder D <script>alert(1)</script>"],
    datasets: [{doi: "10.1234/example", title: "<script>dataset</script>", url: "javascript:alert(1)"}],
    citations_by_year: [{year: 2020, all: 2}, {year: 2021, all: 4}],
  },
  works,
};

for (const kind of ["gx3", "california", "region", "fallback"]) {
  const model = normaliseProfile({kind, scope: "california"}, common);
  assert.equal(model.sourceKind, kind);
  assert.equal(model.name, common.author.name);
  assert.equal(model.works.length, 3);
  assert.equal(model.stats.corpusWorks, 3);
  assert.equal(model.stats.careerCitations, 19);
  assert.equal(model.orcidUrl, "");
  assert.equal(model.topics.find((topic) => topic.key === "microplastics").count, 2);
  assert.deepEqual(model.institutions[0].years, [2019, 2020, 2022, 2023]);
  assert.equal(model.funders.length, 4);
  assert.equal(model.datasets[0].url, "");
  assert.match(renderHeader(model), /&lt;img/);
  assert.doesNotMatch(renderHeader(model), /<img/);
  assert.match(renderStats(model), /Career citations/);
  assert.match(renderTopics(model), /data-topic="microplastics"/);
  assert.match(renderTopics(model), /&lt;img src=&quot;x&quot; onerror=&quot;alert\(1\)&quot;&gt;/);
  assert.doesNotMatch(renderTopics(model), /<img/);
  assert.match(renderTopics(model), /2 \/ 3 works/);
  assert.match(renderInstitutionTimeline(model), /&lt;b onclick=&quot;x&quot;&gt;Example University&lt;\/b&gt;/);
  assert.doesNotMatch(renderInstitutionTimeline(model), /<b onclick/);
  assert.match(renderInstitutionTimeline(model), /2019–2020/);
  assert.match(renderInstitutionTimeline(model), /2022–2023/);
  assert.match(renderFunders(model), /<details/);
  assert.match(renderFunders(model), /Funder A[\s\S]*Funder C/);
  assert.match(renderFunders(model), /<summary>4 funders[\s\S]*Funder C<\/summary>/);
  assert.match(renderFunders(model), /Funder D &lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.match(renderDatasets(model), /&lt;script&gt;dataset&lt;\/script&gt;/);
  assert.doesNotMatch(renderDatasets(model), /javascript:/);
  assert.match(renderCitationSeries(model), /<svg/);
  assert.match(renderCitationSeries(model), /aria-labelledby/);
  assert.match(renderCoauthors(model), /&lt;svg onload=&quot;alert\(1\)&quot;&gt;/);
  assert.doesNotMatch(renderCoauthors(model), /<svg onload/);
}

const ordered = normaliseProfile({kind: "gx3"}, {author: {author_id: "A1"}, works});
assert.deepEqual(ordered.topics.map((topic) => topic.key), ["microplastics", "water_quality", '<img src="x" onerror="alert(1)">', "ocean"]);
assert.match(renderInstitutionTimeline(ordered), /No institution history is recorded/);
assert.match(renderCitationSeries(normaliseProfile({kind: "region"}, {author: {}, works: []})), /Yearly citation history is unavailable/);
assert.doesNotMatch(renderCitationSeries(normaliseProfile({kind: "region"}, {author: {}, works: []})), /<svg/);

// Dataset deduplication: DOI version families and normalized title/year, retaining first position.
{
  const model = normaliseProfile({kind: "gx3"}, {author: {author_id: "A1", datasets: [
    {title: "Versioned", doi: "10.6084/m9.figshare.12345.v1", year: 2020},
    {title: "Between", doi: "10.1234/between", year: 2021},
    {title: "Versioned", doi: "10.6084/m9.figshare.12345.v2", year: 2020},
    {title: "Concept version", doi: "10.6084/m9.figshare.54321.v2", year: 2020},
    {title: "Concept version", doi: "10.6084/m9.figshare.54321", year: 2020},
    {title: "  Repeated   title ", doi: "10.1234/first", url: "http://invalid.example", year: 2022, publisher: "First"},
    {title: " repeated title ", doi: "10.1234/second", year: 2022, publisher: "Second"},
    {title: "Different year", doi: "10.1234/year1", year: 2021},
    {title: "Different year", doi: "10.1234/year2", year: 2022},
    {year: 2022, publisher: "Untitled one"},
    {year: 2022, publisher: "Untitled two"},
  ]}, works: []});
  assert.deepEqual(model.datasets.map(({title}) => title), ["Versioned", "Between", "Concept version", "repeated title", "Different year", "Different year", "Untitled dataset", "Untitled dataset"]);
  assert.equal(model.datasets[0].doi, "10.6084/m9.figshare.12345.v2");
  assert.equal(model.datasets[2].doi, "10.6084/m9.figshare.54321");
  assert.equal(model.datasets[3].doi, "10.1234/second");
  assert.equal(model.datasets[3].publisher, "Second");
  assert.equal(model.datasets[3].url, "https://doi.org/10.1234/second");
  assert.deepEqual(model.datasets.slice(4, 6).map(({year}) => year), [2021, 2022]);
  console.log("author profile dataset deduplication checks passed");
}

const modelWithHttps = normaliseProfile({kind: "gx3"}, {
  author: {author_id: "A1", orcid: "https://orcid.org/0000-0000-0000-0000", profile: {links: [{label: "Home", url: "https://example.org"}, {label: "Bad", url: "http://example.org"}]}},
  works: [],
});
assert.equal(modelWithHttps.links.length, 1);
assert.match(renderHeader(modelWithHttps), /href="https:\/\/openalex.org\/A1"/);
assert.ok(renderHeader(modelWithHttps).includes('href="https://orcid.org/0000-0000-0000-0000"'));
assert.doesNotMatch(renderHeader(modelWithHttps), /http:\/\//);

let topicReceived;
let clickHandler;
const topicButton = {
  dataset: {topic: "microplastics"},
  pressed: "false",
  getAttribute(name) { return name === "aria-pressed" ? this.pressed : null; },
  setAttribute(name, value) { if (name === "aria-pressed") this.pressed = value; },
  addEventListener(_name, handler) { clickHandler = handler; },
};
const fakeRoot = {
  innerHTML: "",
  querySelector: () => ({addEventListener: () => {}}),
  querySelectorAll: () => [topicButton],
};
const mounted = await mountAuthorProfile(fakeRoot, {
  id: "A1",
  scope: "california",
  load: async () => ({source: {kind: "california", scope: "california"}, raw: {author: {author_id: "A1"}, works}}),
  mountWorks: () => ({setTopic: (key) => { topicReceived = key; }}),
});
assert.equal(mounted.id, "A1");
assert.match(fakeRoot.innerHTML, /author-profile__works/);
clickHandler();
assert.equal(topicButton.pressed, "true");
assert.equal(topicReceived, "microplastics");

console.log("author profile runtime checks passed");

// Header photo, bio and researcher links (lead, 2026-12-10): HTTPS only, escaped, both photo shapes.
{
  const header = renderHeader({name: "A", photo: {url: "https://upload.wikimedia.org/x.jpg", licence: "CC BY 4.0", credit: "<b>Jo</b>", source: "https://commons.wikimedia.org/x"}, bio: "<script>x</script>", links: [{label: "Lab", url: "https://lab.example.org"}, {label: "Bad", url: "http://insecure.example.org"}]});
  assert.match(header, /<img src="https:\/\/upload\.wikimedia\.org\/x\.jpg"/);
  assert.match(header, /Photo: &lt;b&gt;Jo&lt;\/b&gt;, CC BY 4\.0/);
  assert.match(header, /&lt;script&gt;x&lt;\/script&gt;/);
  assert.match(header, /href="https:\/\/lab\.example\.org\/"/);
  assert.doesNotMatch(header, /insecure/);
  assert.doesNotMatch(renderHeader({name: "B", photo: {thumb_url: "http://x.org/p.jpg"}}), /<img/);
  assert.match(renderHeader({name: "C", photo: {thumb_url: "https://x.org/p.jpg", license: "CC0", license_url: "https://creativecommons.org/publicdomain/zero/1.0/"}}), /href="https:\/\/creativecommons\.org/);
  console.log("author profile header checks passed");
}

// L5 polish (lead, 2026-12-10): years are not digit-grouped; the timeline lists the most recent affiliation first.
{
  const model = normaliseProfile({kind: "gx3"}, {author: {author_id: "A1", first_pub_year: 2011, last_pub_year: 2026, cited_by_count: 39167,
    affiliation_history: [{id: "I1", name: "Alpha", years: [2011, 2013]}, {id: "I2", name: "Zeta", years: [2016, 2026]}]}, works: []});
  const stats = renderStats(model);
  assert.match(stats, />2011</);
  assert.doesNotMatch(stats, /2,011/);
  assert.match(stats, /39,167/);
  assert.ok(renderInstitutionTimeline(model).indexOf("Zeta") < renderInstitutionTimeline(model).indexOf("Alpha"));
  assert.doesNotMatch(renderHeader(model), /corpus corpus/);
  console.log("author profile polish checks passed");
}

// UX-29 badge on the shared profile (California author files only).
{
  const out = normaliseProfile({kind: "california"}, {author: {author_id: "A1", current_in_ca: false, last_ca_year: 2019}, works: []});
  assert.match(renderHeader(out), /Now outside California<\/span> <span class="author-profile__now-year">· last California affiliation 2019/);
  assert.doesNotMatch(renderHeader(normaliseProfile({kind: "california"}, {author: {author_id: "A1", current_in_ca: true}, works: []})), /Now outside/);
  assert.doesNotMatch(renderHeader(normaliseProfile({kind: "gx3"}, {author: {author_id: "A1", current_in_ca: false}, works: []})), /Now outside/);
  console.log("author profile UX-29 badge checks passed");
}
