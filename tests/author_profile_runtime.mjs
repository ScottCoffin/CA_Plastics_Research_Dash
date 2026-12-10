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
