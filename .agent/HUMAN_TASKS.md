# Human tasks (owner to-do list)

Persistent list of things only the owner (Scott) can do. The lead agent keeps it
current: it adds a task when work becomes owner-gated, and moves a task to "Done"
when the owner finishes it. Each task says where, what to do, and how to tell the
agent it is finished.

Owner rule (2026-11-11): any human review with more than 10 cases gets a Streamlit
review app (one case per screen, one-click decisions saved at once), not a
spreadsheet to edit by hand. Small reviews (10 or fewer) may stay as a file edit.

All commands run from the repository folder in Git Bash:
`cd ~/CA_Plastics_Research_Dash`

Last updated: 2026-12-02.

---

## Do now

### H80. Review the continent and World scope prototype (EM-SCOPE-3, about 15 minutes)
The agent built a local preview of the next site structure: one page template that serves any scope, shown on five real places: **World**, **Africa** (a continent), **China**, **Kenya** and **Grenada** (3 works, the one-page layout). Nothing on the live site changed. Plan: `docs/EM_SCOPE_3_PHASE3_PLAN.md`.
1. Quick look (no setup): open the folder `scratch/scope-preview/shots/` and view the ten screenshots (`<scope>-1440.png` is a laptop screen, `<scope>-390.png` a phone).
2. Click around (optional): in Git Bash from the repo run `py -3.14 scripts/serve_framework_preview.py --assembled scratch/scope-preview/deploy --port 8777`, then open http://127.0.0.1:8777/CA_Plastics_Research_Dash/world/ and use "Switch scope" to visit the other four. China and Kenya also have an Evidence tab. Press Ctrl+C in Git Bash when done.
3. Reply in one line, for example **"H80: OK"**, or name what to change. Questions with the default the agent will use if you just say OK:
   a. Continent pages count a paper once in every continent its authors' institutions are in (so continents add up to more than World). Default: yes.
   b. World and continents show no "Help build this page" button and no ambassador section (ambassadors stay per country). Default: yes.
   c. The yellow "In preparation with local collaborators" label also shows on World and Africa. Default: drop it for World and continents.
   d. Next step after OK: switch the ~207 country pages to the one template (same URLs, checked page by page), then add Evidence, Authors and Institutions views for continents and World (World needs split data files to stay fast).

### H78. Get research updates ready to open (about 20 minutes now, 10 minutes after the test send)
The `/updates` pages, the cleanup job and the entry points are built but switched off. Before anyone can sign up:
Steps 1 and 2 are done (owner 2026-12-01: Resend checked; data notice wording approved).
1. (Done) Now, in the Resend dashboard (Domains > plastiverse.live): confirm open tracking and click tracking are OFF, and that your plan covers about 80 emails a week. Skim the Resend and Cloudflare data processing agreements (links in `docs/ALERTS_GLOBAL_DESIGN.md` section 6). Tell the agent "H78 step 1 done" or what you found.
2. (Done) Read the data notice on the sign-up page (open https://plastiverse.live/updates, select "How we handle your data"). Tell the agent any wording to change.
3. Pilot mode is live (Worker 4b5e507b, 2026-12-01). It only lets in addresses on a private list, and the list is empty, so nobody can sign up yet. Three parts, about 10 minutes. **Do 3a-3c before Monday 7 Dec, 13:00 UTC (05:00 Pacific).** The Monday digest goes only to readers confirmed before that time.
   a. (Done 2026-12-02) Test address on the pilot list (secrets ALERTS_PILOT_KEY and ALERTS_PILOT_ALLOWLIST). Tip: in your own terminals start every wrangler command with `env -u CLOUDFLARE_API_TOKEN -u CLOUDFLARE_ACCOUNT_ID` (a token there blocks wrangler).
   b. (Done 2026-12-02) Resend webhook for bounces and complaints connected (secret RESEND_WEBHOOK_SECRET).
   c. (Sign-up, confirm and manage done 2026-12-02; owner found that Save choices showed no confirmation, fixed the same day: a "Saved at <time>" box now appears. Only the Monday digest check below is left.) **Sign up as the only reader.** Open https://plastiverse.live/updates. Pick a topic and a place that get new papers every week, for example Microplastics x World. Enter your test address, complete the security check and select Send. Within a minute a "Confirm" mail should arrive. Check it:
      - In Gmail: the "from" address is @plastiverse.live. Open the small arrow under the sender: "signed-by" says plastiverse.live (DKIM works).
      - Select the confirm button. The /updates/confirm page opens; select Confirm. Then use the "Manage" link in that mail or on the page to change one setting and save it.
      - Mon 7 Dec after 14:00 UTC (06:00 Pacific): the first digest arrives. Check: Gmail shows "Unsubscribe" next to the sender (one-click headers); in ⋮ > Show original, the plain-text part reads well; links go straight to plastiverse.live or doi.org and not through a tracking domain. Test the Unsubscribe link last.
      Then tell the agent "test send OK" or what is wrong. The agent then reads the real Worker CPU per send from Cloudflare into the verification note.
4. Say "open updates" to open sign-ups to 80 readers (ALERTS-HARDEN, the last pre-opening fixes, is live since 2026-12-02, Worker c41fbc9b). The agent then sets `ALERTS_OPEN = "true"`, shows the site's "Get updates" entry points (`UPDATES_OPEN`), deploys, and runs a live check.
5. California switchover, only after step 4, so the new sign-up works when readers arrive. The agent gives you a short note for your Buttondown readers asking them to sign up again at /updates. You send it from Buttondown, wait two weeks, then close the Buttondown list (export or delete it under Buttondown's own retention).

### H79. Make the private storage box for the weekly global refresh (about 10 minutes)
**One step left (2026-12-02):** the key works: the seed is uploaded (8 files, 511 MB) and restored and verified from R2. The cloud job also needs your Cloudflare account ID, which earlier steps left out:
   e. In Git Bash from the repo: `gh secret set GLOBAL_R2_ACCOUNT_ID` and paste the account ID (the same value as `R2_ACCOUNT_ID` in `.env`; also shown on the Cloudflare dashboard's R2 overview page, right side, "Account ID"). Then tell the agent "H79e done"; it reruns the cloud dry run.

**Done 2026-12-02 (owner): key fix a-d.** Old note: the bucket and token exist, but R2 refuses the key ("SignatureDoesNotMatch"). In `.env`, `GLOBAL_R2_SECRET_ACCESS_KEY` holds the same 32-character value as `GLOBAL_R2_ACCESS_KEY_ID`. The Secret Access Key is a different, 64-character value shown only once when the token is made. Fix (about 5 minutes):
   a. Cloudflare > R2 Object Storage > Manage API tokens > `global-refresh` > Roll (or delete it and create it again with step 2 below). Copy the **Secret Access Key** (64 characters) and the Access Key ID.
   b. In `.env`, set `GLOBAL_R2_SECRET_ACCESS_KEY=<the 64-character secret>` (and `GLOBAL_R2_ACCESS_KEY_ID` if it changed).
   c. In Git Bash: `gh secret set GLOBAL_R2_SECRET_ACCESS_KEY` (paste the 64-character secret), and `gh secret set GLOBAL_R2_ACCESS_KEY_ID` if it changed.
   d. Tell the agent "H79 fixed". The upload then takes about 10 minutes.

You approved the cloud refresh design (GLOBAL-CLOUD-REFRESH). Its first step copies the global data that today only lives on this PC into a private Cloudflare R2 bucket, so GitHub can rebuild the 207 country pages every week without your computer. The agent cannot create R2 buckets or keys (its Cloudflare login has no R2 permission), so:
1. Cloudflare dashboard > R2 Object Storage > Create bucket. Name `plastiverse-global-private`, location Automatic, storage class Standard. After it is made, open its Settings: leave Public access (r2.dev) **disabled** and add **no** custom domain.
2. R2 Object Storage > Manage API tokens (top right) > Create API token. Name `global-refresh`, permission **Object Read & Write**, "Apply to specific buckets only" = `plastiverse-global-private`, TTL forever. Select Create. Keep the page open: it shows the Access Key ID and Secret Access Key once.
3. Add them to the repo's ignored `.env` file (open it in a text editor, add three lines, save):
   `GLOBAL_R2_ACCESS_KEY_ID=...`, `GLOBAL_R2_SECRET_ACCESS_KEY=...`, `GLOBAL_R2_BUCKET=plastiverse-global-private`
4. Add the same three to GitHub. In Git Bash from the repo run each line and paste the value when asked:
   `gh secret set GLOBAL_R2_ACCESS_KEY_ID`, `gh secret set GLOBAL_R2_SECRET_ACCESS_KEY`, `gh secret set GLOBAL_R2_BUCKET`
5. Tell the agent "H79 done". The agent then uploads the one-time seed from this PC (already packed: 511 MB in 8 files, 9 R2 writes), runs the cloud dry run in GitHub Actions and reports the measured minutes, credits and R2 use.

### H31 is done (2026-11-17): the owner revoked the exposed OpenAI key; the new key is only in the ignored `.env`.

### H27 is done (2026-11-17): HTTPS is enforced and http:// redirects to https://.

### H43 is done (2026-11-25): OpenAlex keys added to this machine's `.env`; `gh auth login` done.

### H64. Decide on the LLM tagging pilot (deferred by the owner 2026-11-26: no budget yet; ask again when a budget exists)
You asked what it would cost for an inexpensive LLM with web search to fill in the community groups. Findings: `docs/GROUP_LLM_ENRICHMENT.md` (all 2,673 groups about $60-$130; a 100-group pilot about $10-$25). The pilot can only start once ambassadors have tagged about 100 groups, but the decisions can be made now. Reply in one line, for example **"H64: pilot OK, $50 cap, Gemini paid tier, suggestions only, ambassadors check quotes, gold 100"**, or change any part:
1. Spend cap for the pilot (suggested $50) and the provider to test first (suggested Gemini Flash-Lite on the paid tier, so prompts are not used for Google training).
2. Suggestions only (an ambassador confirms each value; your rule A4-D11 is unchanged) or published machine tags (would amend A4-D11).
3. Who checks the quotes: ambassadors when confirming (suggested), or an automatic check that fetches the cited pages.
4. Gold size: 100 groups for the pilot, about 300 before anything machine-made is published.

### H58. Review the community groups roster (now optional)
You do not need to finish this. Ambassadors will answer the same duplicate and name questions while they tag (AMB-ROSTER-QC). Your 5 decisions so far are kept. If you want to spot-check, run `py -3.14 -m streamlit run scripts/review_group_roster_app.py` and click through as many cases as you like; every click saves at once.

### H39. Label the first global gold round (BQ-G4, 160 works, about 1 minute each)
The global quality numbers stay blank until a person labels a sample. Round 0 is drawn: 160 works,
10 in each of 16 strata. Labels save on every click, so you can stop and resume any time.
1. In Git Bash, from the repo folder, run:
   `py -3.14 -m streamlit run scripts/review_gold_labels_app.py -- --global`
2. Your browser opens the app. For each work, read the title and abstract (search terms are
   highlighted) and click one decision per question. The app moves to the next work.
3. When the progress bar reads "Drawn works labelled 160 of 160", close the browser tab and tell the agent "H39 round 0 done".
   The agent then draws the next round of 25 and says when the precision goal is met (at most 350).

### H28. Review the OPC Solutions track mapping (EM-17, 22 actions, about 15 minutes)
The Policy page now lists the Ocean Protection Council's 22 early actions. Each action links to a
Global Plastic Laws topic. That link is a draft the agent proposed, so the page shows a
"Draft mapping, not yet reviewed" badge until you check every row.
1. Run `py -3.14 -m streamlit run scripts/review_opc_mapping_app.py`.
   A browser tab opens. If it does not, go to http://localhost:8501.
2. Type your initials in the sidebar.
3. For each action, read the summary and the draft topic(s), then click one:
   - **Mapping OK ✓**: the draft topic is the right Global Plastic Laws page for this action.
   - **No topic fits**: no topic page matches; the action shows "No matching topic".
   - Pick topics in the list and click **Save changed topics** to replace the draft.
   Each click saves to `curation/opc_mapping_review.csv` at once.
4. The summaries are the Atlas's own paraphrases of the 2022 Strategy. If one reads wrong to you,
   add a note on that action.
- **Done when:** the sidebar shows 0 pending. Tell the agent "OPC mapping reviewed"; it rebuilds
  the page data and the draft badge disappears.

### H42. Triage 43 PubMed records the Atlas does not have (BQ-S9, about 30 minutes) — owner is working on it (2026-11-25); the agent reminds each session until done
PubMed lists 43 California plastics records that are not in the Atlas. Some are real gaps; others the Atlas
is right to leave out. Your labels decide which.
1. Run `py -3.14 -m streamlit run scripts/review_pubmed_misses_app.py`.
   A browser tab opens. If it does not, go to http://localhost:8501.
2. Type your initials in the sidebar. The buttons stay off until you do.
3. For each record, read the title and abstract (highlighted words are Atlas search terms). Click the class
   that best explains why it is missing. Hover a button to see its definition. Two buttons mean the Atlas
   was right: **Not California-affiliated after all** and **Plastics not central**.
   - **Other (write a note)** needs a note and saves without a class.
   Each click saves to `curation/pubmed_miss_triage_v1.csv` at once and moves on. To change a decision,
   set **Show** to **All** and use **Previous**.
- **Done when:** the sidebar shows 0 pending. Tell the agent "PubMed triage done"; it rebuilds
  `site/data/pubmed_coverage.json` with the false-negative share.

### H2. Review the 277 low-confidence work-relevance decisions
1. Run `py -3.14 -m streamlit run scripts/review_work_relevance_app.py`.
   A browser tab opens. If it does not, go to http://localhost:8501.
2. In the left sidebar, type your initials in **Your initials (required)**.
3. In **Show**, choose **Low confidence pending**.
4. For each work, read the title and abstract. Highlighted words are the search
   terms that admitted the work; open **Highlight legend** for the colour key.
   Then click one of:
   - **Plastic-related ✓**: plastic is a central subject of the work.
   - **Not plastic-related ✗**: plastic is not central (for example "plasticity",
     plastic surgery, or a passing mention).
   - **Unsure (skip)**: leave it for later.
   With **Advance after deciding** ticked, the next work appears automatically.
5. Stop at any time. Every click is saved to `curation/work_relevance.csv` at once.
   The sidebar shows how many are still pending.
- **Done when:** the sidebar shows 0 low-confidence pending. Tell the agent
  "work relevance review done".
- The queue now includes 93 works added on 2026-11-12 (from experts' ORCID records
  and eScholarship), mixed into the same view. One of them, W4394182873, has the title
  "Delete" in OpenAlex; judge it from its abstract.
- Optional: the default **Smart queue (active learning)** view asks about the works
  the model is least sure of. Use it after H2 to label faster.

### H6. Cut a new archived release when you want a citable snapshot (AT-10, optional)
1. On GitHub: repository > **Releases** > **Draft a new release**.
2. Tag: `v` plus today's date, for example `v2026.11.12`. Title: the same.
   Click **Publish release**.
3. Wait about 5 minutes. Zenodo archives the release automatically. Open
   https://zenodo.org/ > your uploads and copy the new version DOI.
4. Tell the agent "release vYYYY.MM.DD, DOI 10.5281/zenodo.NNNNNNN". The agent
   updates `config/release.yml` and the About page.

### H6b. Report the wrong PNAS abstracts to OpenAlex (optional, 5 minutes)
The Atlas already hides these abstracts; this fixes them for everyone.
1. Go to https://openalex.org, click **Help** (or the feedback / "report an issue" link)
   and open a new support request.
2. Paste this text and submit:
   > Wrong abstract on 10 PNAS works: W2127391942, W2013886709, W2150748212,
   > W1975799990, W1971788246, W3108707921, W3108784206, W3124276284, W4200564390,
   > W4389073027 all carry the same abstract ("Micro-nano plastics originating from the
   > prevalent usage of plastics have raised increasingly alarming concerns worldwide...").
   > It is two teaser snippets about nanoplastics joined by "...", apparently scraped
   > from related-article text on the PNAS landing pages. None of these papers is about
   > plastics; please remove the abstract_inverted_index for them.
- **Done when:** submitted. Tell the agent "OpenAlex report sent".

### H20b. Bing Webmaster Tools and Rich Results check (optional, S3.8, 10 minutes)
Google Search Console is done (H20). Two optional extras:
1. Bing: go to https://www.bing.com/webmasters and sign in. Choose **Import from
   Google Search Console**, or add `plastiverse.live` by hand and verify it with the
   same Cloudflare DNS TXT method you used for Google.
2. Under **Sitemaps**, submit `https://plastiverse.live/sitemap.xml`.
3. Rich Results: open https://search.google.com/test/rich-results, enter
   `https://plastiverse.live/experts/A5000014168/`, and check that **Person** is
   detected with no errors.
4. In Google Search Console > Sitemaps, check that `sitemap.xml` reads **Success** (it lists the
   new root pages since the switch; resubmit it if it still shows the old `/app/` pages).
- **Done when:** Bing lists the sitemap and the Rich Results test shows no errors. Tell the
  agent "H20b done", or say which part you skipped.

### H21. Review the collaboration network (S9.4, 10 minutes, after the next deploy)
Open https://plastiverse.live/network. It is now fully interactive: scroll to zoom, drag the
background to pan, drag a dot to move it, type a name in **Find an expert**, click a dot for its
panel, and try **Colour by** and **Re-run layout**. Check three slices: (a) no filters, (b) one
topic (e.g. Occurrence & monitoring), (c) years 2020-2026 with "Now in California only".
Do the clusters and links match the collaborations you know?
- **Done when:** you reply "network OK" or list what looks wrong.

### H22. Screen-reader check (UX-19 follow-up, optional, 20 minutes)
The agent's accessibility pass (`docs/UX_19_ACCESSIBILITY_PASS.md`) covers what tools can check.
A person still needs to listen to the site once.
1. On Windows, press Ctrl+Win+Enter to start Narrator (or use NVDA if installed).
2. Open https://plastiverse.live/experts. Press Tab through the filters and change one; Narrator
   should read each filter's name and then the new result count.
3. Open https://plastiverse.live/evidence, tick one heatmap cell, and check it reads the cell
   (topic, setting, count) and the "Table limited to ..." message.
4. Press Ctrl+Win+Enter again to stop Narrator.
- **Done when:** you reply "screen reader OK" or list what it read wrongly.

### H23. Look at the new institution pages and expert badges (S9.3, 15 minutes, after the next deploy)
1. Open https://plastiverse.live/institutions and click two institution names you know. Check
   the summary numbers, the lead authors, and that clicking a topic narrows the publication list.
2. Open the full profiles of ten experts (S9.3 acceptance), including some with funding, e.g.
   https://plastiverse.live/expert.html#author=A5027952240 . Check the "Active funding" and
   "Data steward" badges, the Funding, Datasets and Co-author institutions sections, and the
   one-sentence topic summary under the name.
3. Answer S9.3-NAMES in `.agent/QUESTIONS.md` (keep matching grants by PI name: yes/no).
- **Done when:** you reply "profiles OK" or list what to change.

### H17. Answer the UX decisions UXD-1..UXD-9 (10 minutes)
Your UX spec (`docs/EM_spec.md`) is now TODO section "UX". Its decisions are rows UXD-1..UXD-9
at the bottom of `.agent/QUESTIONS.md`, each with the default the agent is using.
1. Open `.agent/QUESTIONS.md` and scroll to the UXD rows.
2. For each row, write your answer in the "Owner answer" column, or leave it blank to keep the default.
   Most important: UXD-3 (what counts as "California-connected"), UXD-4 (Experts vs Authors),
   UXD-8 (licence wording; ADR-002 already chose MIT code + CC BY data), UXD-9 (add axe/Lighthouse to CI).
   Also rows UX-LICENCE and UX-GLOSS (agent-drafted page wording to confirm). UXD-1, UXD-2
   and UX-13-H16 are closed by your H16 switch. New: H16-STUBS (old addresses that now
   redirect) and REL-TITLE (title-only relevance patterns; explained in the session report).
3. Optional, same sitting: give a non-GitHub contact address for the About page, and say whether
   the Monitoring "Licences, citations and caveats" box should start open.
4. Save the file.
- **Done when:** saved. Tell the agent "UXD answered".

### H18. Run the moderated usability sessions (UX-20, optional, about 5 x 45 minutes)
Materials are ready in `docs/UX_20_SESSION_PLAN.md`: who to recruit, the facilitator script with the
six tasks, and a note-taking sheet. No recording and no personal data, so no consent form is needed.
1. Recruit five people from the audiences in the plan's table.
2. Run each session from the script and fill one note sheet per person.
3. Save the notes in `scratch/` or send them to the agent.
- **Done when:** five note sheets exist. Tell the agent "UX sessions done".

### H15. Look at the new expert pages (after the next deploy)
Open https://plastiverse.live/experts. The list is now sorted by plastics citations.
1. Click **Full profile** on a few experts you know. Check the primary affiliation, the
   citations-per-year chart (orange = plastics-related), the m-quotient, and that clicking a
   topic tag filters the publication list.
2. Open **More filters**, tick **Early career only**, and set **Sort** to **Rising (citation momentum)**.
   Check whether the names look right to you. (The separate "Find up-and-coming researchers"
   button was removed at your request on 2026-11-17.)
3. Answer RISING-METRIC in `.agent/QUESTIONS.md` ("keep default" or describe the change).
- **Done when:** you reply "expert pages OK" or list what to change.

### H9. Label the gold set (unblocks the whole S5 classifier chain)
The S5 classifiers (and Haiku) are tested against your gold labels. You only need the
**evaluation set: 150 works** (dev + test random sample; 38 done on 2026-11-18, `py -3.14 scripts/report_gold_status.py`). The 350 train
works are not needed (training labels come from the active-learning app) and the 80
leak-check works wait for S5.7.
1. Run `py -3.14 -m streamlit run scripts/review_gold_labels_app.py` (restart it if it is
   already open).
2. Keep **Show** on "Evaluation set: unlabelled".
   About 40 works show "You already judged this ... on <date>": your earlier audit call
   is pre-selected, so check it and click Save and next (for a "not relevant" one that is
   the only click).
3. For each work, read the highlighted title and abstract (authors, journal, year and a
   DOI link to the full paper sit under the title), then set:
   - **plastic_related** (true or false). If **false**, nothing else is needed: go to step 4.
   - If true: the **tier** (core, or chemicals-in-plastics); **ca_sampled** (yes,
     partial, no or unclear: did they sample in California?); **study_type**
     (definitions in `docs/LABELING_GUIDE_A2_ADDENDUM.md` §1.1; if none fits, pick
     "+ Create a new design label" and type one, and it is offered for later works);
     **domain tags** (any that apply);
   - optionally an evidence snippet copied from the text.
4. Click **Save and next**. If you can't decide, click **Needs adjudication**.
   Every click saves immediately.
- **Done when:** the sidebar shows "Evaluation set: labelled 150 of 150". Tell the agent
  "gold evaluation set done". The agent then runs the Claude second rater on 20%, the
  Haiku evaluation and the S5.1 test evaluation.

---

## Later (the agent will say when each is ready)


- **H8. Outreach emails (S9.6).** Now unblocked (H7 done, emails allowed in `data/private/`): approve the email template in
  `docs/OUTREACH.md`, then send the first batch from your own email account. The
  agent never sends email.
- **H10. Leak-test widening decision (S5.7).** Choose whether to widen the
  candidate pool after the agent writes the report.
- **H11. ToMEx DOI list (EM-15).** Run the R script the agent provides
  (`PSSDplusplus::tomex2`) and save its output where the script says.
- **H12. Evidence map reviews (EM-13, EM-14, EM-17, S3.7, S3.8).** Review need
  cells, methods text, policy mapping and the hero page when each is built.
- **H1. CORE API key (renew only when asked).** No pipeline code calls CORE (checked
  2026-11-15), so daily renewal stopped. The agent will ask you to renew the key in `.env`
  when a task actually needs CORE (S6 full text by DOI, or a theses search).
- **H25.** Done 2026-11-25: owner keeps the current California design for now; a redesign later is flagged (VD-SM).
---

## Done

- H77 (2026-12-01): owner re-set `ALERTS_UPLOAD_SECRET` on GitHub and the Worker. Rerun 46650629125 uploaded week 2026-11-23 (5 chunks, 457 works, 255 sources); EU D1 `alert_weeks` shows it `ready`, feed `complete`. Nothing is emailed while updates are closed.
- H76 (2026-12-01): owner created the EU D1 `plastiverse-alerts` (213c9816-470b-456d-a75d-429bba3ff3c7) and set `ALERTS_HASH_KEY` and `ALERTS_UPLOAD_SECRET` (Worker, via the dashboard after the CLI refused) plus the GitHub secret `ALERTS_UPLOAD_SECRET`; the lead bound the database (own migrations folder), applied the alerts migration and kept `/alerts/*` closed with `ALERTS_OPEN = "false"`.
- H69 (2026-11-30): owner approved the revised Get updates design (prototype `.impeccable/sketches/alerts.html`, `docs/ALERTS_GLOBAL_DESIGN.md`) including the recommended defaults for section 10 items 8 (journal screen off by default, optional 1.0 citedness suggestion, unknown values kept) and 9 (abstracts up to 80 words / 1,200 bytes with Read more). ALERTS-GLOBAL build is eligible per section 9.
- H75 (2026-11-29): owner approved the scope-shell prototype with conditions: every scope keeps California's interconnectivity (authors and institutions link to full profiles, work tags clickable), the Authors page keeps the full California design (filters, sorting, tags, drawer), fix the evidence-table year overflow. EM-SCOPE-3 phase 1 started.
- H74 (2026-11-29): owner approved the defaults; items 6-7 applied (story captions now "Region pages zoom in..." and "California and dozens of countries are live; every country is on the way."; ambassador terms say Plastiverse Live / evidence map).
- H71 (2026-11-29): owner approved the California before/after visuals; GP-1 candidate differed only where intended (Institutions paged: 144 articles vs 171, min 136; text lengths), so the committed contract stays and the approved shots are the visual baseline (SITE-HARMONIZE slice 35 done).

- H73 (2026-11-29): owner added the Cloudflare cache rule for `data.plastiverse.live`; the lead verified MISS then HIT, with `Vary: Origin` keeping the CORS header on cached browser responses. Suggested follow-up (optional): Edge TTL "use cache-control header if present" so republished files refresh within the 5-minute/1-hour origin times instead of up to 1 day.

- H72 (2026-11-29): owner accepted every default D1-D7 in `docs/EVIDENCE_MAP_IA.md` (scope model, 50-work one-page threshold, prebuilt shards plus facet bitsets, 14-day new-works window, "evidence map" wording, edge cache rule, hold the five largest countries). Also: keep the landing story map. Recorded as ADR-EVIDENCE-MAP-SCOPES-2026-11-29.

- H68 + H70 (2026-11-29): owner approved; Worker tests 268 passed; the lead deployed Worker 4851cf94-5e97-4cb0-aa56-80ea4858fa7e (scanner-safe sign-in, deep links, stage 1-2 regions). The ambassadors page offers the new countries once stage 2 is live (deployed_regions.json update). Later rollout stages repeat the deploy under this approval.

- H65 (2026-11-28): owner added the R2 token to `.env` (all four keys); the lead verified it with one list call (HTTP 200, bucket readable). GX-3 publishing started.

- H67 (2026-11-28): owner approved; after a Sol review and one Outlook preheader fix, the lead deployed Worker 83954fa0-7eab-4467-923e-92a08ab547f1 with the styled ambassador emails.

- H66 (2026-11-28): owner approved; the lead deployed Worker 1f02591c-ec6c-4973-be88-2b7a0a8dbf06 (13 regions from the registry). The ambassadors page offers all 13 (GP-SCALE-4d).

- H63 (2026-11-26): owner approved; Worker 665d4543-59cb-4fec-acf9-33389990077d deployed (plastics quote 10-50 words), then the form commit was pushed. Routes 401 without a session.

- H62 (2026-11-26): owner said commit; the 5 review-app decisions in curation/group_merges.csv are committed (the published roster already reflected them); roster_qc.json rebuilt (218 -> 213 pairs).

- H61 (2026-11-26): owner answered in docs/GROUP_ENRICHMENT_OPTIONS.md: suggestion-only Wikidata/register lookups are not scraping-based tagging (A4-D11 unchanged); attribution lines approved; no OpenCorporates bulk data or Wikipedia text; paid Candid declined; roster cleanup first. ADR-GRP-ENRICH-2026-11-26.

- H60 (2026-11-26): owner approved; the agent deployed Worker b2e7b4b5-efb8-49a8-8ff2-23897501457d (AMB-ROSTER-QC slice B: `same_as` answers in group tags, exported with per-pair rater tokens; no migration). Routes still 401 without a session.

- H59 (2026-11-26): owner approved; the agent applied D1 migration 0008 (5 tables) and deployed Worker version 5a5f52e9-917e-4a0a-8975-82bd3cc83503 (CG-7b sampling, reviews and export; CG-7c screen live). `/groups/reviews` GET and POST return 401 without a session; the export still refuses without its token.

- H57 (2026-11-26): the authorized AMB-POOL Worker deploy shipped the existing name-correction backend. Version be02af19-ebc2-4425-bc43-17a887aaf563. The two live batch requests returned 401 without a session. Both retired routes returned 404. D1 0007 was sufficient.

- H56 (2026-11-26): owner approved the community groups deploy; the agent applied D1 migration 0007 and deployed Worker version cb95ec35 (group routes live, 401 without a session).
- H55 (2026-11-26): owner approved the group-tagging guide, adding the sector joint_power_authority, allowing one to five activities and removing the conflict-of-interest rule (A4-D25..D27).
- H54 (2026-11-26): owner approved the Worker deploy; the agent deployed version cbc9e050 (GET /me/coauthors live, 401 without a session).
- H53 (2026-11-26): owner recorded BFFP's verbal permission to use all of their data with no conditions (A4-D1).
- H52 (2026-11-26): owner added the DMARC record for plastiverse.live.
- H51 (2026-11-26): owner's real ORCID sign-ups worked end to end (after the trailing-slash fix; an oehha.ca.gov address too).
- H50 (2026-11-25): owner allowed GitHub Actions to create pull requests (ambassador export job); confirmed plastiverse.live is verified in Resend; gave the public Turnstile site key (used by the sign-up page).

- H49 (2026-11-25): owner changed the ORCID redirect URI, set the seven Worker secrets and AMB_EXPORT_TOKEN, gave the owner ORCID iD, and approved creating D1 and deploying; the agent created D1 `plastiverse-ambassadors` (ENAM), applied migrations 0001-0004 and deployed the Worker to api.plastiverse.live (version 6fc9abeb).

- H45 (2026-11-25): owner signed off the ambassador design (19-screen prototype) with the answers in docs/AMBASSADORS_SPEC.md section 12.
- H48 (2026-11-25): owner approved docs/AMBASSADOR_TERMS.md as written.

- H44 (2026-11-25): owner set up Resend (domain verified), a Cloudflare API token (Workers + D1 edit) and account ID, and a Turnstile widget; keys in `.env`. The agent deploys the Worker only after the design is approved (H45).

- H47 (2026-11-25): owner registered the ORCID public API client (keys in `.env`; redirect URI set to https://plastiverse.live/ambassadors/ for now). When the Worker exists, the agent gives the owner the final redirect URI to update in ORCID Developer tools.

- H46 (2026-11-25): owner checked /explore on a phone: one-finger page scroll and two-finger map gestures work.

- H40 (2026-11-25): owner approved all ten taxonomy defaults (D1-D10); the agent applies them in BQ-S5-APPLY.

- H38 (2026-11-22): done. Both boundary cases are recorded as `incidental` (owner, 2026-11-18) in `curation/a3_boundary_cases.csv` with quotes checked against the PDFs (BQ-G7).

- H37 (2026-11-18): owner approved the A3 guide addendum ("BQ-G0 approved"), incl. the P4 target; five labelled CA works are flagged review_optional in `curation/a3_lens_backfill.csv` (no action required).
- H41 (2026-11-18): dropped. NCBI tool/email registration is by email, not a portal, and is not needed while the API key keeps requests under 10/s (owner asked).
- H36 (2026-11-18): A3-Q1..Q15 answered (Q8 adopt review facets with benchmark + caveat, Q11 no Module 5, Q15 split); the owner added the A3 sources they could obtain to Zotero. Optional R-package improvements (A3 §5.11) remain the owner's own choice.
- H34 (2026-11-18): owner checked /explore on a phone ("looks good").
- H35 (2026-11-18): GX decisions answered in the assessment: threshold 3+ works, top-20,000 SEO pages, licensed Wikidata photos shown automatically, OpenAlex author records as they are; R2 token: remind at GX-3.
- H33 (2026-11-18): owner approved the Global data app prototype ("global app OK"); GA-2 builds it.
- H29 (2026-11-17): Buttondown secret added; digest workflow tested by the owner.
- H32 (2026-11-17): sitemap resubmitted after the /california move.
- H30 (2026-11-17): evidence-map cells approved; PLAT-2b is eligible.
- **H26 Land to Sea Microplastics Consortium** (2026-11-16): logo permission confirmed with the
  consortium; NET-1-NAME "Land to Sea Microplastics Consortium", NET-1-SURFACES keep.
- **VD-D9** (2026-11-16): keep the absolute 1.1 s Overview LCP gate; try inlining the Overview
  critical CSS when next touching the page.
- **H24 Visual direction** (2026-11-14): owner accepted VD-D1..VD-D8; Pacific Contour remains
  the binding direction for the VD checkpoints.
- **H16 Framework switch** (2026-11-13): owner said "switch"; the Framework app is the site root
  from the 2026-11-14 deploy, and old addresses redirect.
- **H20 Google Search Console and sitemap** (2026-11-13): owner set up the property and submitted
  `https://plastiverse.live/sitemap.xml`; the index and its three child sitemaps return 200.
  Bing and the Rich Results test are H20b.
- **Questions REL-TIER2, S3.8-AI, S3.8-RENDER, S9.4-DEP** (2026-11-13): answered; applied 2026-11-14.
- **H19 Spring photo credit** (2026-11-13): "Monterey Bay Aquarium", used with permission.
- **H13 MiniSearch / H14 Framework install** (2026-11-12): MiniSearch 7.2.0 vendored and wired;
  Observable Framework 1.13.4 installed in `framework/`.
- **H4 photos** (2026-11-11): 43 approved, 1 rejected; approved photos ship with the next export.
- **H5 questions** (2026-11-12): AT4-SEARCH MiniSearch (see H13), AT11-WINDOW cap at yesterday
  (applied), CA-CARRY-ORCID drop contradicted years (applied), EM5-FRAMEWORK Framework first
  (see H14), OUTREACH-EMAILS emails only in `data/private/` (S9.6 after H8); UNSURE-SEM unsure =
  not plastic-related (applied).
- **H7 profiles** (2026-11-12): reviewed; owner asked for full-page views, primary affiliation,
  citation histogram, sortable/filterable publications, plastics-citation default sort,
  up-and-coming finder and m-quotient (built 2026-11-12; check them in H15).
- **H3 / AT2-REVIEW** (2026-11-12): 46 new top-100 institutions typed in the review app.
  Applied as owner overrides; new types `JPA` (in use), `utility` and
  `intergovernmental-organization` added to the pipeline.
- 2026-11-12: HIST-EMAILS answered (keep history). CORE key: owner renews 2026-11-13 when reissued.
- 2026-11-11: ESCH-CA answered (use eScholarship UC evidence).
- 2026-11-11: PLASTISPHERE-SCOPE answered (soil-community effects and biodegradation-only
  works are not Plastisphere).
- Earlier owner actions are in `.agent/archive/HANDOFF_history.md`.
