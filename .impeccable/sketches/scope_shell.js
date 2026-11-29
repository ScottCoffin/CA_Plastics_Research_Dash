/* Scope shell prototype. Static: data comes from scope_shell_data.js (built from site/data/*). */
(function () {
  'use strict';
  var D = window.SCOPE_DATA;
  var S = D.scopes;
  var ORDER = ['china', 'kenya', 'french-guiana', 'california'];
  var SEG_LABEL = { china: 'China (large)', kenya: 'Kenya (mid)', 'french-guiana': 'French Guiana (tiny)', california: 'California (modules)' };
  // Illustrative: the added_on field does not exist yet (EVIDENCE_MAP_IA section 5).
  var NEW14 = { china: 41, kenya: 3, 'french-guiana': 0, california: 12 };
  var SMALL_LIMIT = 50, FOCUS_LIMIT = 1500;
  var state = { key: 'china', tab: 'overview', newOnly: false };

  var $ = function (id) { return document.getElementById(id); };
  var fmt = function (n) { return Number(n).toLocaleString('en-US'); };
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function plain(s) { return String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
  function isSmall(s) { return s.works < SMALL_LIMIT; }
  function proto(path, label, cls) { return '<a href="#" data-proto="' + esc(path) + '"' + (cls ? ' class="' + cls + '"' : '') + '>' + esc(label) + '</a>'; }

  /* ---------- prototype control ---------- */
  var seg = $('proto-seg');
  ORDER.forEach(function (k) {
    var b = document.createElement('button');
    b.type = 'button'; b.textContent = SEG_LABEL[k]; b.dataset.key = k;
    b.addEventListener('click', function () { setScope(k, true); });
    seg.appendChild(b);
  });

  /* ---------- top menu on phones ---------- */
  $('menubtn').addEventListener('click', function () {
    var open = $('topnav').classList.toggle('open');
    this.setAttribute('aria-expanded', open);
  });

  /* ---------- prototype links ---------- */
  document.addEventListener('click', function (e) {
    var a = e.target.closest('a[data-proto]');
    if (!a) return;
    e.preventDefault();
    $('proto-msg').textContent = 'this link would open ' + a.getAttribute('data-proto') + '.';
  });

  /* ---------- scope + tabs ---------- */
  function tabsFor(s) {
    var t = [['overview', 'Overview'], ['evidence', 'Evidence', s.works], ['authors', 'Authors', s.nauth], ['institutions', 'Institutions', s.ninst], ['network', 'Network']];
    var MODS = ['Monitoring', 'Funding', 'Policy', 'Research networks'];
    var mods = s.sections.filter(function (x) { return x[2] > 0 && MODS.indexOf(x[0]) >= 0; });
    mods.forEach(function (m) { t.push(['mod-' + m[0].toLowerCase(), m[0], m[2], true]); });
    return t;
  }

  function setScope(k, resetTab) {
    state.key = k;
    if (resetTab) { state.tab = 'overview'; state.newOnly = false; }
    $('proto-msg').textContent = '';
    render();
    var input = $('scope-input');
    input.value = S[k].name;
  }

  function render() {
    var s = S[state.key], small = isSmall(s);
    Array.prototype.forEach.call(seg.children, function (b) { b.setAttribute('aria-pressed', b.dataset.key === state.key); });
    document.title = s.name + ' · Evidence map · Plastiverse Live (design prototype)';
    var crumbs = '<li>' + proto('/explore', 'World') + '</li><li>' + proto('/explore/' + s.continent.toLowerCase().replace(/ /g, '-'), s.continent) + '</li><li><span aria-current="page">' + esc(s.name) + '</span></li>';
    $('crumbs').innerHTML = crumbs;
    var tl = $('tablist'), nav = $('onepage-nav');
    if (small) {
      $('tabs-wrap').hidden = true; nav.hidden = false;
      nav.innerHTML = ['overview:Overview', 'works:Works (' + s.works + ')', 'authors:Authors (' + s.nauth + ')', 'about:About this data'].map(function (x) { var p = x.split(':'); return '<a href="#sec-' + p[0] + '">' + esc(p[1]) + '</a>'; }).join('');
      $('view').innerHTML = renderOnePage(s);
    } else {
      $('tabs-wrap').hidden = true; nav.hidden = true; $('tabs-wrap').hidden = false;
      var tabs = tabsFor(s), html = '', sawMod = false;
      if (!tabs.some(function (t) { return t[0] === state.tab; })) state.tab = 'overview';
      tabs.forEach(function (t) {
        if (t[3] && !sawMod) { sawMod = true; html += '<span class="tab-sep" aria-hidden="true"></span><span class="tab-modlabel" aria-hidden="true">Modules</span>'; }
        var sel = t[0] === state.tab;
        html += '<button role="tab" type="button" id="tab-' + t[0] + '" data-tab="' + t[0] + '" aria-selected="' + sel + '" aria-controls="panel" tabindex="' + (sel ? 0 : -1) + '"' + (t[3] ? ' class="mod"' : '') + '>' + esc(t[1]) + (t[2] != null ? '<span class="n">' + fmt(t[2]) + '</span>' : '') + '</button>';
      });
      tl.innerHTML = html;
      $('view').innerHTML = '<div role="tabpanel" id="panel" aria-labelledby="tab-' + state.tab + '" tabindex="-1">' + renderTab(s, state.tab) + '</div>';
      wireView();
    }
    wireCommon();
  }

  $('tablist').addEventListener('click', function (e) {
    var b = e.target.closest('[role="tab"]'); if (!b) return;
    selectTab(b.dataset.tab, false);
  });
  $('tablist').addEventListener('keydown', function (e) {
    var tabs = Array.prototype.slice.call(this.querySelectorAll('[role="tab"]'));
    var i = tabs.indexOf(document.activeElement); if (i < 0) return;
    var n = null;
    if (e.key === 'ArrowRight') n = (i + 1) % tabs.length;
    else if (e.key === 'ArrowLeft') n = (i - 1 + tabs.length) % tabs.length;
    else if (e.key === 'Home') n = 0;
    else if (e.key === 'End') n = tabs.length - 1;
    if (n == null) return;
    e.preventDefault(); selectTab(tabs[n].dataset.tab, true);
  });
  function selectTab(id, focus) {
    state.tab = id; render();
    if (focus) $('tab-' + id).focus();
  }

  function wireView() {
    var show = document.querySelector('[data-show-new]');
    if (show) show.addEventListener('click', function () { state.newOnly = true; selectTab('evidence', false); $('panel').focus(); });
    var chip = document.querySelector('[data-chip-new]');
    if (chip) chip.addEventListener('click', function () { state.newOnly = !state.newOnly; var f = true; render(); var c = document.querySelector('[data-chip-new]'); if (c && f) c.focus(); });
    var q = document.querySelector('[data-filter]');
    if (q) q.addEventListener('input', function () { filterRows(q.value); });
  }
  function wireCommon() {}
  function filterRows(v) {
    v = plain(v);
    var shown = 0;
    document.querySelectorAll('tbody tr[data-text]').forEach(function (tr) { var ok = plain(tr.dataset.text).indexOf(v) >= 0; tr.hidden = !ok; if (ok) shown++; });
    var c = document.getElementById('row-count'); if (c) c.textContent = shown + ' shown';
  }

  /* ---------- shared pieces ---------- */
  function statRow(s) {
    var yrs = s.first + '–' + s.lastcomplete;
    return '<dl class="stats">' +
      '<div class="stat"><dt>Works</dt><dd>' + fmt(s.works) + '</dd></div>' +
      '<div class="stat"><dt>Authors</dt><dd>' + fmt(s.nauth) + '</dd></div>' +
      '<div class="stat"><dt>Institutions</dt><dd>' + fmt(s.ninst) + '</dd></div>' +
      '<div class="stat"><dt>Years covered</dt><dd>' + (s.first === s.lastcomplete ? s.first : yrs) + '<small>' + fmt(s.pmid) + ' works also in PubMed</small></dd></div>' +
      '</dl><p class="prov">' + proto('/methods#counting-works', 'How we count this') + ' (what counts as a work here, and how places are assigned).</p>';
  }
  function newLine(s) {
    var n = NEW14[s.key];
    if (!n) return '<div class="newline"><p><strong>No works added in the last 14 days.</strong></p><span class="tag-ill">illustrative value</span></div>';
    return '<div class="newline"><p><strong>' + n + ' works added in the last 14 days.</strong></p><button class="linkbtn" type="button" data-show-new>Show them</button><span class="tag-ill">illustrative value: added_on not built yet</span></div>';
  }
  function barList(rows, withType) {
    if (!rows.length) return '<p class="placeholder">Nothing here yet.</p>';
    var max = Math.max.apply(null, rows.map(function (r) { return r[1]; })) || 1;
    return '<ol class="bars">' + rows.map(function (r) {
      return '<li><span>' + esc(r[0]) + (withType && r[2] ? ' <small>(' + esc(r[2]) + ')</small>' : '') + '</span><span class="v">' + fmt(r[1]) + '</span><span class="bar" aria-hidden="true"><i style="width:' + Math.max(2, Math.round(r[1] / max * 100)) + '%"></i></span></li>';
    }).join('') + '</ol>';
  }
  function yearChart(s) {
    var by = s.by, W = 640, H = 190, L = 52, B = 24, T = 8, n = by.length;
    var max = Math.max.apply(null, by.map(function (y) { return y[1]; })) || 1;
    var bw = (W - L) / n, peak = by.reduce(function (a, y) { return y[1] > a[1] ? y : a; }, by[0]);
    var out = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Works per year, ' + by[0][0] + ' to ' + by[n - 1][0] + '. Peak: ' + peak[0] + ' with ' + fmt(peak[1]) + ' works.">';
    [0, .5, 1].forEach(function (f) { var y = T + (H - B - T) * (1 - f); out += '<line x1="' + L + '" x2="' + W + '" y1="' + y + '" y2="' + y + '"/><text x="' + (L - 4) + '" y="' + (y + 4) + '" text-anchor="end">' + fmt(Math.round(max * f)) + '</text>'; });
    by.forEach(function (y, i) {
      var h = (H - B - T) * y[1] / max, x = L + i * bw;
      out += '<rect class="b' + (y[2] ? ' partial' : '') + '" x="' + (x + 1) + '" y="' + (H - B - h) + '" width="' + Math.max(1, bw - 2) + '" height="' + h + '"><title>' + y[0] + ': ' + y[1] + (y[2] ? ' (year in progress)' : '') + '</title></rect>';
      var step = n > 20 ? 5 : 2;
      if (y[0] % step === 0 || i === n - 1 && n < 14) out += '<text x="' + (x + bw / 2) + '" y="' + (H - 6) + '" text-anchor="middle">' + (n > 20 ? "'" + String(y[0]).slice(2) : y[0]) + '</text>';
    });
    return out + '</svg><p class="chart-note">Lighter bar: current year, still in progress.</p>';
  }
  function aboutPanel(s) {
    var screening = s.screening === 'unscreened_query_hit' ? 'Relevance screening has not run for this scope yet, so some works may be off topic.' : 'Screened by the shared rules.';
    var empty = s.sections.filter(function (x) { return x[2] === 0; }).map(function (x) { return x[0].toLowerCase(); });
    var have = s.sections.filter(function (x) { return x[2] > 0 && ['Monitoring', 'Funding', 'Policy', 'Research networks'].indexOf(x[0]) >= 0; }).map(function (x) { return x[0].toLowerCase(); });
    return '<section class="card about" aria-labelledby="about-h"><h3 id="about-h">About this scope’s data</h3><dl class="kv">' +
      '<div><dt>Coverage</dt><dd>' + fmt(s.works) + ' works with at least one author affiliated with an institution in ' + esc(s.name) + ', first found through OpenAlex plastics searches. Complete years ' + s.first + '–' + s.lastcomplete + '. ' + proto('/methods#place-assignment', 'How places are assigned') + '.</dd></div>' +
      '<div><dt>Local partners and ambassadors</dt><dd><p class="placeholder">No ambassador or local partner listed yet. ' + proto('/ambassadors?scope=' + s.slug, 'Be the first for ' + s.name) + ' (about a minute).</p></dd></div>' +
      '<div><dt>Known gaps</dt><dd><ul><li>' + esc(screening) + '</li>' +
      (empty.length ? '<li>No local items yet for ' + esc(empty.join(', ')) + '.</li>' : '') +
      (have.length ? '<li>Modules with data: ' + esc(have.join(', ')) + '.</li>' : '') +
      '<li>Names come from OpenAlex; some authors and institutions may be merged or split.</li></ul></dd></div>' +
      '</dl></section>';
  }
  function head(s, small) {
    var kind = small ? 'Small scope: one page' : (s.works >= 1000 ? 'Large scope' : 'Mid-size scope');
    var lede = small
      ? 'All ' + s.works + ' works found for ' + s.name + ' are listed on this page. Tabs would be empty, so there are none.'
      : 'A slice of the evidence map: every view below filters the same screened works to ' + s.name + '.';
    return '<p class="scope-kind">' + esc(kind) + ' · ' + esc(s.continent) + '</p><h1>' + esc(s.name) + '</h1><p class="lede">' + esc(lede) + '</p>';
  }

  /* ---------- tabs ---------- */
  function renderTab(s, tab) {
    if (tab === 'overview') return head(s, false) + statRow(s) + newLine(s) +
      '<div class="grid">' +
      '<section class="card wide" aria-labelledby="h-year"><h3 id="h-year">Works per year</h3><p class="sub">By publication year.</p>' + yearChart(s) + '</section>' +
      '<section class="card" aria-labelledby="h-top"><h3 id="h-top">Top topics</h3><p class="sub">Works per OpenAlex topic.</p>' + barList(s.topics) + '</section>' +
      '<section class="card" aria-labelledby="h-inst"><h3 id="h-inst">Top institutions</h3><p class="sub">Works with an author at the institution.</p>' + barList(s.inst.slice(0, 6), true) + '<p class="sub"><button class="linkbtn" type="button" data-go="institutions">All ' + fmt(s.ninst) + ' institutions</button></p></section>' +
      '<section class="card" aria-labelledby="h-auth"><h3 id="h-auth">Top authors</h3><p class="sub">Works in this scope.</p>' + barList(s.auth.slice(0, 6)) + '<p class="sub"><button class="linkbtn" type="button" data-go="authors">All ' + fmt(s.nauth) + ' authors</button></p></section>' +
      '<section class="card" aria-labelledby="h-par"><h3 id="h-par">Partner countries</h3><p class="sub">Countries whose authors co-wrote these works.</p>' + barList(s.partners.slice(0, 6)) + '</section>' +
      aboutPanel(s).replace('class="card about"', 'class="card about wide"') +
      '</div>';
    if (tab === 'evidence') return evidenceTab(s);
    if (tab === 'authors') return listTab(s, 'Authors', fmt(s.nauth) + ' authors in this scope.', barList(s.auth, false), 'Top ten by works shown. The real view pages the list (50 per page), sorts and filters it, and opens the global author profile in a drawer, so no per-scope author dump is downloaded.');
    if (tab === 'institutions') return listTab(s, 'Institutions', fmt(s.ninst) + ' institutions in this scope.', barList(s.inst, true), 'Top ten by works shown. The real view pages the list with tiers and a map, and links to each institution page.');
    if (tab === 'network') return networkTab(s);
    return moduleTab(s, tab);
  }
  function evidenceTab(s) {
    var n = NEW14[s.key], flagged = n ? [1, 4].slice(0, Math.min(2, n)) : [];
    var rows = s.recent.map(function (w, i) { return { w: w, isNew: flagged.indexOf(i) >= 0 }; });
    var shown = state.newOnly ? rows.filter(function (r) { return r.isNew; }) : rows;
    var tr = shown.map(function (r) {
      var w = r.w, a = (w.a || []).join(', ') + (w.na > 3 ? ' et al.' : '');
      return '<tr data-text="' + esc(w.t + ' ' + a + ' ' + w.j) + '"><td class="title-cell">' + (r.isNew ? '<span class="badge-new" title="Added to the map in the last 14 days">NEW<span class="sr"> (added in the last 14 days)</span></span>' : '') + '<a href="#" data-proto="work detail drawer">' + esc(w.t) + '</a><span class="meta">' + esc(a) + '</span></td><td>' + esc(w.j || 'n/a') + '</td><td class="num">' + w.y + '</td><td class="num">' + fmt(w.c) + '</td></tr>';
    }).join('');
    return '<h2>Evidence</h2><p class="lede">Trends, the topic by study-type heatmap and the publications table for ' + esc(s.name) + '. New works are flagged rows, not a second list.</p>' +
      '<div class="placeholder" style="margin-top:16px">Heatmap (topic by study type) and trend charts sit here in the real view. Not drawn in this prototype.</div>' +
      '<div class="toolbar" role="group" aria-label="Table filters"><input type="search" data-filter placeholder="Search titles, authors, journals" aria-label="Search the works table">' +
      '<button class="chip" type="button" data-chip-new aria-pressed="' + state.newOnly + '">New (' + (n || 0) + ')</button>' +
      '<label class="sr" for="sortsel">Sort</label><select id="sortsel"><option>Most cited</option><option>Recently added</option><option>Newest first</option></select></div>' +
      '<div class="tablebox"><table><caption class="sr">Works in ' + esc(s.name) + '</caption><thead><tr><th scope="col">Work</th><th scope="col">Journal</th><th scope="col" class="num">Year</th><th scope="col" class="num">Cited by</th></tr></thead><tbody>' + (tr || '<tr><td colspan="4">No new works in this slice.</td></tr>') + '</tbody></table></div>' +
      '<p class="chart-note"><span id="row-count">' + shown.length + ' shown</span>. Prototype lists the 8 most cited of ' + fmt(s.works) + ' works; NEW flags on two rows are illustrative. The real table loads the first shard of 200 rows and pages the rest. ' + proto('/methods#counting-works', 'How we count this') + '</p>';
  }
  function listTab(s, title, lead, list, note) {
    return '<h2>' + title + '</h2><p class="lede">' + esc(lead) + '</p><div class="grid"><section class="card full" aria-label="' + title + ' (top ten)">' + list + '</section></div><p class="note">' + esc(note) + '</p><p class="prov">' + proto('/methods#authors-institutions', 'How we count this') + '</p>';
  }
  function networkTab(s) {
    var focus = s.nauth > FOCUS_LIMIT;
    var svg = focus
      ? '<svg class="schematic" viewBox="0 0 420 150" role="img" aria-label="Schematic of a focus view: one author in the middle with labelled co-authors around them"><line x1="210" y1="75" x2="90" y2="35"/><line x1="210" y1="75" x2="330" y2="30"/><line x1="210" y1="75" x2="80" y2="115"/><line x1="210" y1="75" x2="340" y2="118"/><circle cx="210" cy="75" r="16"/><circle cx="90" cy="35" r="9"/><circle cx="330" cy="30" r="9"/><circle cx="80" cy="115" r="9"/><circle cx="340" cy="118" r="9"/><text x="232" y="70">author</text><text x="58" y="20">co-author</text></svg>'
      : '<svg class="schematic" viewBox="0 0 420 150" role="img" aria-label="Schematic of a full collaboration graph with two clusters"><line x1="80" y1="60" x2="120" y2="95"/><line x1="120" y1="95" x2="150" y2="50"/><line x1="80" y1="60" x2="150" y2="50"/><line x1="300" y1="55" x2="340" y2="95"/><line x1="340" y1="95" x2="370" y2="50"/><line x1="300" y1="55" x2="370" y2="50"/><line x1="150" y1="50" x2="300" y2="55"/><circle cx="80" cy="60" r="9"/><circle cx="120" cy="95" r="9"/><circle cx="150" cy="50" r="9"/><circle cx="300" cy="55" r="9"/><circle cx="340" cy="95" r="9"/><circle cx="370" cy="50" r="9"/></svg>';
    return '<h2>Network</h2><p class="lede">' + (focus
      ? fmt(s.nauth) + ' authors is above the ' + fmt(FOCUS_LIMIT) + '-author limit, so the view opens in Focus view: search an author to see them, their strongest co-authors and the links between them. The community map (silos and bridges) is one click away.'
      : fmt(s.nauth) + ' authors is below the ' + fmt(FOCUS_LIMIT) + '-author limit, so the full collaboration graph opens with clusters, as California does today.') + '</p>' +
      '<div class="grid"><section class="card wide" aria-label="Network schematic">' + svg + '<p class="chart-note">Schematic only. See EVIDENCE_MAP_IA section 10 for the focus view, community map and bridge measures.</p></section></div>';
  }
  function moduleTab(s, tab) {
    var m = s.sections.filter(function (x) { return 'mod-' + x[0].toLowerCase() === tab; })[0];
    return '<h2>' + esc(m[0]) + '</h2><p class="lede">' + m[2] + ' items for ' + esc(s.name) + '.</p>' +
      '<p class="note">This tab exists only because ' + esc(s.name) + ' has ' + m[2] + ' ' + esc(m[0].toLowerCase()) + ' items in its data. China and Kenya list none yet, so they show no ' + esc(m[0]) + ' tab. The California page content moves here unchanged.</p>' +
      '<p class="prov">' + proto('/methods#modules', 'How we count this') + '</p>';
  }

  /* ---------- one-page layout ---------- */
  function renderOnePage(s) {
    var works = s.recent.map(function (w) {
      var a = (w.a || []).join(', ') + (w.na > 3 ? ' and ' + (w.na - 3) + ' more' : '');
      return '<li class="work"><h3><a href="#" data-proto="work detail drawer">' + esc(w.t) + '</a></h3><p>' + esc(a) + '</p><p>' + esc(w.j || 'Journal not listed') + ' · ' + w.y + ' · cited by ' + fmt(w.c) + (w.oa ? ' · open access' : '') + '</p></li>';
    }).join('');
    var auth = s.authlist.length ? '<table><caption class="sr">Authors</caption><thead><tr><th scope="col">Author</th><th scope="col" class="num">Cited by (all work)</th><th scope="col" class="num">Active</th></tr></thead><tbody>' + s.authlist.map(function (a) { return '<tr><td><a href="#" data-proto="/authors/global profile">' + esc(a[0]) + '</a></td><td class="num">' + fmt(a[1] || 0) + '</td><td class="num">' + a[2] + (a[3] && a[3] !== a[2] ? '–' + a[3] : '') + '</td></tr>'; }).join('') + '</tbody></table>' : '<p class="placeholder">No author records for this scope yet.</p>';
    return '<section class="section" id="sec-overview" aria-labelledby="h-ov">' + head(s, true).replace('<h1>', '<h1 id="h-ov">') + statRow(s) + newLine(s) +
      '<div class="two"><section class="card" aria-labelledby="h-year"><h3 id="h-year">Works per year</h3>' + yearChart(s) + '</section>' +
      '<div><section class="card" aria-labelledby="h-top"><h3 id="h-top">Topics</h3>' + barList(s.topics) + '</section><section class="card" style="margin-top:20px" aria-labelledby="h-par"><h3 id="h-par">Partner countries</h3>' + barList(s.partners.slice(0, 5)) + '</section></div></div></section>' +
      '<section class="section" id="sec-works" aria-labelledby="h-w"><h2 id="h-w">Works (' + s.works + ')</h2><p class="lede">Every work found for this scope, most cited first.</p><ul class="worklist">' + works + '</ul></section>' +
      '<section class="section" id="sec-authors" aria-labelledby="h-a"><h2 id="h-a">Authors and institutions</h2>' +
      '<div class="two"><div><h3>Authors (' + s.nauth + ')</h3><div class="tablebox">' + auth + '</div></div><div><h3>Institutions (' + s.ninst + ')</h3><section class="card" aria-label="Institutions">' + barList(s.inst, true) + '</section></div></div></section>' +
      '<section class="section" id="sec-about"><div class="grid" style="margin-top:0">' + aboutPanel(s).replace('class="card about"', 'class="card about full"') + '</div></section>';
  }

  /* ---------- delegated in-view navigation ---------- */
  $('view').addEventListener('click', function (e) {
    var b = e.target.closest('[data-go]'); if (!b) return;
    selectTab(b.dataset.go, false); window.scrollTo({ top: 0 });
  });

  /* ---------- scope switcher (combobox) ---------- */
  var input = $('scope-input'), list = $('scope-list'), active = -1, items = [];
  function build(q) {
    q = plain(q || '');
    var pool = D.registry.filter(function (r) { return !q || plain(r[1]).indexOf(q) >= 0 || r[0].indexOf(q) >= 0; });
    var hasData = pool.filter(function (r) { return S[r[0]]; }), rest = pool.filter(function (r) { return !S[r[0]]; });
    items = [];
    var html = '', i = 0;
    function add(r) { html += '<li role="option" id="opt-' + i + '" data-slug="' + r[0] + '" aria-selected="false"><span>' + esc(r[1]) + '</span><small>' + (r[3] != null ? fmt(r[3]) + ' works' : 'tier ' + r[2]) + '</small></li>'; items.push(r); i++; }
    if (hasData.length) { html += '<li class="group" role="presentation">Built in this prototype</li>'; hasData.forEach(add); }
    if (rest.length) { html += '<li class="group" role="presentation">Registry (' + rest.length + ')</li>'; rest.slice(0, 40).forEach(add); }
    if (!pool.length) html = '<li class="empty" role="presentation">No scope matches “' + esc(q) + '”.</li>';
    list.innerHTML = html; active = -1; input.removeAttribute('aria-activedescendant');
  }
  function openList() { build(input.value === S[state.key].name ? '' : input.value); list.hidden = false; input.setAttribute('aria-expanded', 'true'); }
  function closeList() { list.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); input.value = S[state.key].name; }
  function setActive(n) {
    var opts = list.querySelectorAll('[role="option"]'); if (!opts.length) return;
    n = (n + opts.length) % opts.length;
    opts.forEach(function (o, i) { o.setAttribute('aria-selected', i === n); });
    active = n; input.setAttribute('aria-activedescendant', opts[n].id); opts[n].scrollIntoView({ block: 'nearest' });
  }
  function choose(slug) {
    list.hidden = true; input.setAttribute('aria-expanded', 'false');
    if (S[slug]) { setScope(slug, true); }
    else { input.value = S[state.key].name; $('proto-msg').textContent = slug + ' is in the registry but not built here; the real shell would load /' + slug + '/summary.json and keep the same layout.'; }
  }
  input.addEventListener('focus', function () { input.select(); openList(); });
  input.addEventListener('click', function () { if (list.hidden) openList(); });
  input.addEventListener('input', function () { build(input.value); list.hidden = false; input.setAttribute('aria-expanded', 'true'); });
  input.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowDown') { e.preventDefault(); if (list.hidden) openList(); setActive(active + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); if (list.hidden) openList(); setActive(active < 0 ? -1 : active - 1); }
    else if (e.key === 'Enter') { if (!list.hidden && active >= 0) { e.preventDefault(); choose(items[active][0]); } }
    else if (e.key === 'Escape') { if (!list.hidden) { e.preventDefault(); closeList(); } }
  });
  input.addEventListener('blur', function () { setTimeout(function () { if (document.activeElement !== input && !list.hidden) closeList(); }, 120); });
  list.addEventListener('mousedown', function (e) { e.preventDefault(); var li = e.target.closest('[data-slug]'); if (li) choose(li.dataset.slug); });

  S.china.key = 'china'; Object.keys(S).forEach(function (k) { S[k].key = k; });
  var q = /[?&]scope=([a-z-]+)/.exec(location.search);
  setScope(q && S[q[1]] ? q[1] : 'china', true);
})();
