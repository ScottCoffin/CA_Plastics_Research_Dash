# Global research alerts

**Owner review H69 · ALERTS-GLOBAL · 2026-11-29**

Run one weekly OpenAlex search for the most recent complete publication week.
A GitHub Action uses the Atlas's active query and turns the results into a small
weekly file. It uploads the file to the existing Cloudflare Worker, which uses
D1 to match each reader's choices and Resend to send one email when there are
matches. Launch with up to 80 confirmed readers, regardless of country.

The global raw store and partition live on the owner's machine. CI can rebuild
the recent OpenAlex slice with the same query and rules, but it cannot see the
local corpus's ingestion dates, manual additions or unpublished corrections.
The email should describe its source accordingly.

## 1. Reader flow

- On the landing page, make **Get updates** link to one shared `/updates`
  page. Keep the RSS link available. Regional pages open the same form with
  that region selected. On author and institution pages or profile panels,
  **Follow this author** and **Follow this institution** add that selection to
  the form. Readers can review or remove any prefilled choice before signing up.
- On `/groups`, link to **Get research updates** with the current region
  prefilled when there is one. The link opens the same flow for research papers.
  Community groups and changes to their records are outside this release.
- Use **Stay informed with custom research alerts** as the `/updates` heading.
  In the prototype, align the headline and both desktop placement examples
  to the same top grid. Show a compact initial set of topic chips and let
  readers expand the list without clearing any choices.
- Show the saved choices in a sentence above the email field, such as “Get
  papers about wastewater and human exposure from Kenya or Norway, plus papers
  by Amina Example.” Label the submit button **Send confirmation email** and
  give it the same top edge and height as the input. Keep the helper under the
  input and the privacy notice with the form. Then show “Check your inbox and
  confirm your email.” Open the confirmation page from the email and select
  **Confirm updates**. Keep the sample digest collapsed behind **View sample
  email** until the reader opens it.
- Use the same controls for sign-up and settings. Keep them keyboard operable,
  label the topic choices and how they combine, announce search results and
  errors, and keep the selections in place if a request fails. Give zero-work
  countries the same controls and explain that mail starts when papers match.

## 2. What a reader can follow

| Choice | Matching rule | Limit per reader |
| --- | --- | --- |
| Topics in places | In one rule, a work must have **all** selected topics and match **any** selected place. “All topics” also allows works with no topic tags. “Worldwide” includes records without a known affiliation country. | Up to 5 rules, 1–3 topics or “All topics” per rule, and 1–10 places or “Worldwide” per rule. |
| Authors and institutions | Any followed author or institution qualifies independently of the topic and place rules. Use the IDs on the work's authorships, including coauthors and their institutions. | Up to 10 authors and 10 institutions. |

A match on any rule or follow qualifies the work, subject to the optional
journal screens. Include each surviving canonical work ID once, with a short
reason it matched. Places describe researcher affiliations on the paper.
A multinational paper can match several places.

Use the published Atlas topic IDs and labels from [the taxonomy](../config/taxonomy.yml)
and the region rules from [the registry](../regions/_registry.yml). Build the
place catalog from the full global country and territory list, including zero-work
places, with continents and any narrower registered Atlas scopes. A continent
matches affiliations in its member countries. A country matches by its country
code. A narrower region matches using its registry predicate. Country-wide Atlas
entries use the country key when their predicate is equivalent.

Production reuses the map and gestures in [groups_scope_map.js](../framework/src/components/groups_scope_map.js),
with the alerts place catalog and without the group counts. Browse and zoom from
world to continent to country to region, with breadcrumbs and an explicit add
action. The searchable picker offers the same choices by keyboard and on phones,
including places too small to have a usable map outline. Search and browsing
preserve any choices already added. The same choices work on every country page,
independent of where its files live.

Use public profile data for search and stable OpenAlex IDs for saves. Allow a
pasted OpenAlex author or institution link or ID when a profile has yet to be
indexed, with a note that matches depend on the ID appearing in OpenAlex. Map
reviewed aliases to canonical IDs where the Atlas has a mapping.

Both journal screens start off. Readers may search a public journal catalog by
name or ISSN and exclude individual OpenAlex source IDs. Independently, readers
may set a minimum for OpenAlex's `two_yr_mean_citedness`, its open impact-factor
analogue. This is not Clarivate's Journal Impact Factor (JIF). Show `h_index`
as context where available. These are source-level citation measures. A work
with a known, explicitly excluded journal ID is dropped. The threshold drops
a work only when its identified journal has a known value strictly below the
minimum. Values at the minimum, missing values, and unidentified or non-journal
sources pass the threshold. Show this rule next to the control. Each screen
applies to every route into the digest, including follows.

## 3. Architecture and alternatives

| Option | Recommendation |
| --- | --- |
| One weekly OpenAlex query, all subscribers | **Use this.** CI builds a versioned JSON file and uploads it in bounded chunks through an authenticated Worker endpoint into D1. Indexed work and preference rows support matching in small batches. The Action handles public work data and has a narrowly scoped upload secret. The Worker handles subscriber data and sending. |
| Commit the weekly file | Viable for public bibliographic data and easy to inspect. It needs repository write permissions, accumulates Git history even if old files are deleted, and can add a publication dependency if served through Pages. D1 staging can publish a verified week in one step. |
| Store the weekly file in R2 | A rolling set of private objects would be small, but adds credentials, a binding and an overage path on the shared account. The owner's $1 billing alert signals spend after it occurs. D1 can hold the slim feed within its free limits. |
| Query OpenAlex for each subscription | Reject. One search page per reader already costs roughly 800 credits for 80 readers or 4,800 for 480. Multiple rules and pagination can exhaust the shared daily allowance. It also sends readers' choices to OpenAlex and complicates matching against Atlas topic rules. |
| Buttondown segments | Keep for an existing California list if needed. Segmentation is a paid add-on and each segment gets a shared issue. Unique intersections and follows would require many segments/issues. |
| Resend marketing broadcasts | The free plan supports 1,000 marketing contacts. A broadcast targets a segment, which would require managing a second contact list and generating distinct issues for personalized matches. Use individually addressed sends with the existing Resend Email API, subject to confirming this opt-in use with Resend before live mail. [Broadcasts](https://resend.com/docs/dashboard/broadcasts/introduction), [acceptable use](https://resend.com/legal/acceptable-use) |
| Owner's machine publishes weekly | Useful for comparing the cloud slice with the local corpus and testing regional rules. A weekly production dependency on the machine would miss sends when it is offline. |

Limit each subscriber to 20 distinct journal exclusions and one optional
citedness threshold, shared across their rules and follows. Enforce these limits
on signup and settings saves. Persist the stable source IDs so a journal rename
doesn't undo an exclusion.

## 4. Weekly data and delivery

1. **Sunday 17:17 and 21:17 UTC, then Monday 01:17, 05:17, 09:17 and
   13:17 UTC.** A standard GitHub-hosted runner queries the previous Monday
   through Sunday at its actual UTC start time. Repeated runs are idempotent,
   and skip the OpenAlex build when an earlier successful run already
   published that exact week. Use the [active query](../config/queries.yml),
   its type exclusions and the [global request builder](../src/atlas/ingest/global_raw.py),
   with cursor pages of 100. Apply the Atlas's provisional topic rules to title
   and abstract and reuse its affiliation rules. Carry public California
   institution IDs from a reviewed, reproducible export so CI can apply the
   registry predicate alongside the existing strict affiliation-text rules.
   Check the resulting scope against California fixtures before launch.
   [OpenAlex pagination](https://help.openalex.org/api/paging/)
2. Use one free-only key and preflight authenticated `/rate-limit` for
   remaining allowance and no paid balance. Reuse the guard in
   [budget.yml](../config/budget.yml) and the repository's
   [cost accounting](api_notes/openalex_costs.md). Reserve 10 credits per
   attempted search page. Two to ten pages would use about 20–100 credits
   ($0.002–$0.010 of daily allowance). Start with a cap of ten page attempts
   and no automatic paid fallback. Count retries against the same cap. Stop
   on an exhausted budget, unexpected pricing or incomplete pagination.
   Put the weekly fetch outside the regular ingest window. Check remaining
   allowance before replay and leave the repository's $0.05/500-credit
   buffer per account. [OpenAlex example costs](https://help.openalex.org/access/example-costs/)
3. Send a slim file with a schema version, week, query and taxonomy versions,
   count and checksum. Each work carries ID, title, publication date, topic
   IDs, country and registry-region IDs, author and institution IDs, and its
   primary OpenAlex source ID, source type, and DOI/publisher URL where known.
   Where available, include the first 20 distinct author display names in
   authorship order, with contact emails removed and each name capped at 100 characters.
   Reconstruct abstract text from the OpenAlex work's `abstract_inverted_index`, normalize whitespace and
   carry a plain-text excerpt capped at 80 words and 1,200 UTF-8 bytes, ending
   at a Unicode word boundary. Use a grapheme boundary if a single token alone
   exceeds the byte cap. Store an availability/truncation state. An unavailable
   abstract leaves the work eligible. Keep raw affiliation strings out of the
   handoff.

   Fetch distinct journal source IDs in `/sources` batches of up to 100, as in
   [the journal metrics fetcher](../scripts/fetch_journal_metrics.py). Freeze
   the source ID, name, type, ISSN-L, nullable `summary_stats.2yr_mean_citedness`
   (stored as `two_yr_mean_citedness`) and nullable `summary_stats.h_index` with
   the week. Use journal IDs and ISSN-L from the public source catalog for
   exclusions. Use the work's journal identity, never a title/name-only match
   or metrics from a repository mistaken for a journal. Leave `is_in_doaj` and
   `is_core` out of launch screening pending confirmation in the local API notes.
   A skipped or failed source batch leaves affected metrics unknown, preserves
   explicit exclusions where the journal ID is known, and surfaces missing
   coverage to the owner. Upload bounded, repeatable chunks. Publish the week
   atomically only after validating the works and source snapshot, with an
   explicit zero-work manifest for a valid empty result. Freeze the ready week.
4. **Monday from 14:00 UTC at launch.** A second Worker cron ticks every 15
   minutes. Keep the existing nightly ambassador cron. Each tick processes
   a small batch, starting at no more than five due recipients, using indexed
   D1 lookups. Readers confirmed by Monday 13:00 UTC enter that week's run.
   Use the latest saved rules at matching time and recheck active consent
   and the preference revision before sending. If the revision changed, drop
   a stale payload and recalculate only if no send was attempted. Rank newest
   first with work ID as a stable tie-break after applying the journal screens.
   Lead with the count of unique qualifying works before the display limit
   and a breakdown for each selected topic combination and place. Count a work once
   within each combination and place. For broad subscriptions, show a short ranked
   breakdown of observed topic and affiliation-country pairs when available.
   Show an overlap note when a work counts in more than one place and include
   a count for works that matched only through follows when applicable.
   Show up to 40 works within the message budgets. Each compact entry includes
   the title, available author names and venue, Plastiverse Live tags, and a short
   abstract preview of up to 175 characters when available. For a truncated
   preview, add a **Read more** link to its DOI/publisher landing
   page when known, otherwise to the OpenAlex work record. Link the title to
   the OpenAlex work. Include those links in plain text and offer a link to
   explore more research. Skip mail for zero matches.
   Use the full-width variant of the shared [branded mail shell](../worker/src/templates.ts),
   with plain text and a footer for settings and unsubscribe. Show and focus a
   visible receipt after a reader confirms stopping updates on the site.
5. A unique subscriber/week row, a short claim lease and a Resend idempotency
   key prevent duplicate sends. Freeze the exact payload for retries within
   the provider's 24-hour window, and stop retries on withdrawal or a change
   in preferences. Record provider acceptance, failure or uncertain outcome.
   An unresolved attempt after the retry window goes to owner review. A missing
   or partial feed raises an operational alert and pauses that week's sends.
   Allow a bounded manual replay for the same week before the next window
   opens, using the same send records and daily/monthly quotas. Keep only
   counts, status and dates in operations reports.
   [Resend idempotency](https://resend.com/docs/dashboard/emails/idempotency-keys)

Public copy can say “Get a weekly email when we find papers published last week
that match what you follow.” OpenAlex can add a record after the weekly search.
The first release uses the closed publication week and can miss those late
records. Consider a short, deduplicated lookback after measuring how often that
happens. The free API's date filters for when a record was added or updated
are unavailable. [OpenAlex plans](https://help.openalex.org/access/pricing/)

## 5. D1 schema sketch

Create a dedicated `ALERTS_DB` binding on the existing Worker and apply an
additive migration. Use the current D1 conventions for integer UTC milliseconds,
foreign keys, indexed lookups and atomic batches. Choose EU jurisdiction at
creation for this database. The jurisdiction covers D1 storage and execution.
Worker and mail processing still need the transfer review below.
[Existing migration style](../worker/migrations/0004_notifications.sql),
[D1 data location](https://developers.cloudflare.com/d1/configuration/data-location/)

| Table | Key fields and indexes |
| --- | --- |
| `alert_subscribers` | Opaque ID per enrollment, unique keyed email hash, email, pending/active state, consent version and confirmation time, preference revision, optional delivery weekday. Index state and weekday for scheduling. |
| `alert_rules`, `alert_rule_topics`, `alert_rule_places` | Subscriber FK, rule ID, topic IDs and canonical place keys. Unique rule members. Explicit wildcard choices. Cascade on deletion. |
| `alert_follows` | Subscriber FK, author/institution kind, stable entity ID. Unique by subscriber, kind and ID. |
| `alert_tokens`, `alert_suppressions` | Hashes of random confirmation/recovery tokens with purpose, expiry and consumed time. Suppressions use a keyed address hash with reason and expiry. |
| `alert_weeks`, `alert_upload_chunks` | Week start, build/checksum, expected counts and staged/ready/failed state. A unique build and chunk number makes uploads repeatable. |
| `alert_works`, `alert_work_keys` | Week and work ID, display fields, date, nullable primary source ID/type, abstract excerpt and state (`unavailable`, `complete` or `truncated`), and optional DOI/publisher URL. One row per work and match key. Index `(week, kind, value, work_id)` for topic, place, author and institution lookups. |
| `alert_week_sources` | Primary key `(week, source_id)`. Public source name, type, optional ISSN-L, nullable `two_yr_mean_citedness` and `h_index`. Immutable with the published week. |
| `alert_journal_filters`, `alert_journal_exclusions` | Nullable minimum citedness per subscriber (`NULL` means off). Separate unique `(subscriber_id, source_id)` exclusions, up to 20. Both cascade on withdrawal and use the same preference revision as rules and follows. |
| `alert_deliveries` | Unique subscriber/week, state, claim expiry, preference revision, selected work IDs, provider ID and attempt timestamps. Persist the inputs needed to reproduce the message. Delete them with the subscription. |
| `alert_quota`, `alert_rate_windows` | Atomic counters for mail attempts by UTC day and provider monthly cycle. Expiring counters for signup and recovery by keyed address or short-lived client key. |

## 6. Consent, privacy and abuse

- Use an unchecked consent control for the weekly emails. Store the consent
  copy version and confirmation time. Require a single-use, 48-hour email
  token and a confirmation POST, so link previews cannot opt anyone in.
  Duplicate signup requests give the same response and cannot modify an
  active reader's choices. Changing an address requires fresh consent.
- Give every digest two separate, purpose-bound links. **Manage updates**
  leads to a short-lived settings session after an explicit POST. Let a
  reader request a fresh link by email. **Unsubscribe** opens a simple page
  with a single stop button and no login. Also include HTTPS
  `List-Unsubscribe` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click`
  headers, signed by DKIM. The mailbox's one-click POST stops sends immediately
  and is safe to repeat. GET never changes state. Old digest links can stop the
  same enrollment. A later opt-in gets a new enrollment ID. Revoke pending
  sends and access on withdrawal. Mail already accepted by the provider may
  still arrive. [RFC 8058](https://www.rfc-editor.org/rfc/rfc8058.html)
- Keep addresses and preferences in private D1 and give Resend only what
  it needs to deliver. Keep them out of Git, CI payloads and public exports.
  Scrub addresses, tokens, request bodies and query strings from logs. On
  token and settings pages use `Cache-Control: no-store`,
  `Referrer-Policy: no-referrer` and no third-party resources. Use secure,
  HttpOnly session cookies and protect settings writes against cross-site
  requests. Disable Resend open/click tracking, omit remote email images
  and use direct article links. Check the received message source.
  [Resend tracking controls](https://resend.com/docs/api-reference/domains/update-domain)
- Publish a plain-language notice naming the controller and contact,
  consent purpose, data held, processors, retention and relevant transfers.
  Allow verified access, correction, export and erasure requests, and
  explain withdrawal and complaint rights. Budget a one-month response
  deadline. Review Cloudflare and Resend agreements, subprocessors and
  transfer safeguards before launch. Start with pending signups purged at
  48 hours, delivery metadata at 30 days and work feeds at 28 days.
  Delete address and preferences on withdrawal. For hard bounces and
  complaints retain only a keyed suppression record for up to 90 days where
  justified, with the basis and expiry in the notice. Document provider
  retention and D1 recovery copies, and reapply deletions after any restore.
  [EU rights and consent](https://commission.europa.eu/law/law-topic/data-protection/information-individuals_en),
  [Cloudflare DPA](https://www.cloudflare.com/cloudflare-customer-dpa/),
  [Resend DPA](https://resend.com/legal/dpa)
- Verify Turnstile on the server for signup and recovery, including hostname
  and action. Use a coarse per-client limit (start at five attempts per hour
  per daily keyed IP hash) and a hard D1 limit of two confirmation/recovery
  sends per address per day. Reserve a spot and mail quota atomically before
  accepting a signup. Stop issuing new confirmations if intake starts using
  the reserve needed for account access. Offer an accessible
  support route if the challenge fails. Keep unsubscribe independent of
  Turnstile and mail quota. Verify Resend webhook signatures and suppress
  hard bounces and complaints, and show the owner aggregate failures.
  [Turnstile validation](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/),
  [Resend suppression](https://resend.com/changelog/email-suppression-visibility)

## 7. Cost and ceilings

Provider limits checked **2026-11-28**. Budgets below assume the current
hosting and sending domain, standard runners, and free plans.

| Service | Free allowance and proposed use | Source |
| --- | --- | --- |
| OpenAlex | $1/day of API allowance with a free key. Reserve up to 100 credits for weekly search (10 per attempt) and 10 credits for up to ten journal source-list attempts at one credit each. Count source retries in that cap and skip enrichment when the shared guard has insufficient headroom. | [Pricing](https://help.openalex.org/access/pricing/), [example costs](https://help.openalex.org/access/example-costs/), [local source batching](../scripts/fetch_journal_metrics.py) |
| GitHub Actions and Pages | Standard hosted runners are free in public repositories. One weekly job with a 15-minute timeout uses about 60–75 runner minutes/month at most for regular runs. Pages already hosts the site and has a 1 GB published-site limit. Monitor for skipped scheduled runs. | [Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage), [schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule), [Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) |
| Cloudflare Workers and cron | 100,000 requests/day shared, 10 ms CPU/invocation including cron, 50 subrequests/invocation, five cron triggers per account. One new trigger means at most 96 ticks/day. Prove batch size under free limits before sending. | [Worker limits](https://developers.cloudflare.com/workers/platform/limits/), [Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/) |
| Cloudflare D1 | 5M rows read/day, 100k written/day, 5 GB/account and 500 MB/database, 50 queries per free invocation. Target alerts under 500k reads and 10k writes on a busy day, including index writes and ingest. Use measured usage to set the cap and leave headroom for other Worker traffic. | [D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/), [D1 limits](https://developers.cloudflare.com/d1/platform/limits/) |
| Cloudflare Turnstile | Up to 20 free widgets with unlimited challenges. Use one managed widget for signup and recovery. | [Turnstile Free](https://developers.cloudflare.com/turnstile/plans/) |
| Cloudflare R2 | Standard includes 10 GB-month, 1M Class A and 10M Class B operations/month with free egress. Alerts add zero R2 usage. Country-data hosting still shares its existing $1 billing alert. | [R2 pricing](https://developers.cloudflare.com/r2/pricing/), [usage-based billing](https://developers.cloudflare.com/billing/understand/usage-based-billing/) |
| Resend Email API | 100 recipient emails per UTC day and 3,000 per month on the free plan, shared with existing mail. Reserve 20/day and 600/month for confirmations, recovery, ambassador mail and headroom. Cap digest attempts at 80/day and 2,400/month. Confirm the reserve against account usage. | [Resend quotas](https://resend.com/docs/knowledge-base/account-quotas-and-limits) |
| Buttondown | First 100 active subscribers free for a basic newsletter. The tagging and segmentation add-on is $9/month. | [Buttondown pricing](https://buttondown.com/pricing) |

**Launch ceiling:** 80 confirmed readers with Monday delivery (100 − 20).
**Staggered ceiling:** about 480 with fixed weekday cohorts. Seven days at 80
would allow 560 per week, but 2,400 digest attempts divided by five weekly
sends per reader in a busy month lowers the planning ceiling to 480. Count every
attempt conservatively, including retries, and enforce both limits using the
provider's actual monthly quota cycle. Use a shared mail gate and account usage
checks to give existing sign-in mail priority. Reduce capacity if existing mail,
retries, or measured Worker/D1 usage need more headroom.

The paper previews and summary share one email per matched recipient, so the
recorded Resend free-tier counts stay the same. Check message size instead.
Start with at most 40 displayed works and the preview cap above. Budget at
most 80 KiB of final UTF-8 HTML and 20 KiB of final plain text for a digest,
including the template and links. Measure after escaping, using long titles,
non-ASCII text and the maximum breakdown size in a worst-case fixture. If a
render runs long, shorten excerpts at word boundaries and, if needed, show
fewer works with the same total and an explore link. Keep the summary,
settings and unsubscribe links. Verify the received message for clipping and
check the provider's message-size ceiling before launch. The offline H69
review used the previously recorded recipient limits.

Reserve spots for pending confirmations and release them on expiry. At the cap,
pause signup globally and point readers to the site and its available feeds.
Keep settings and unsubscribe open. Resume when a spot frees up. On an unexpected
quota shortage, defer eligible mail within the week while budget remains, then
record missed sends and surface the aggregate to the owner. Stay on free plans
and keep the cap the same across countries.

## 8. California transition

[MAIL-1](../.agent/TODO.md) already has a [Monday Action](../.github/workflows/weekly_digest.yml)
that builds a single California issue, including abstracts, from region
exports. It uses recent `first_seen` records with a 60-day age guard and
skips sending when `BUTTONDOWN_API_KEY` is absent. The global product uses
publication dates and a shorter, linked list.
[Current selection and format](../src/atlas/build/digest.py)

Verify whether Buttondown has any active California readers before cutover.
If the workflow has never sent to a list, route California's existing email
entry points directly to the California-prefilled form. If a list exists,
keep it on its free terms during a short transition. Send one invitation
through Buttondown from the existing list with the new link. Each reader
opts in to the global service themselves. Give readers who opt in clear
instructions for ending the legacy emails to avoid duplicates during
overlap. When the owner approves closure, turn off the old weekly send and
apply Buttondown retention and deletion. Keep California RSS and public
ntfy links available.

## 9. Build slices and acceptance checks

1. **Weekly feed and parity.** Build the CI fetch and slim file using fixtures
   and a bounded owner-approved OpenAlex dry run. Verify query/date semantics,
   topic intersections, multi-country affiliations, California parity and a
   small or zero-work country. Verify source batching, null metrics and abstract
   recovery, trimming and link fallback. Show complete, empty, exhausted and
   partial runs.
2. **Subscription and privacy.** Apply the additive migration locally. Build
   intake, confirmation, recovery, settings and unsubscribe in the Worker.
   Demonstrate opt-in, duplicate/race handling, expired links, quota
   reservation, suppression, erasure and a scanner GET that changes nothing.
3. **Matching and sending.** Test one issue per reader with multiple matching
   rules, no issue for empty matches, partial uploads, failed sends, concurrent
   cron ticks and both quota periods. Check explicit exclusions, threshold
   boundary values, missing metrics, overlapping summary counts and final
   email size. Measure Workers CPU and D1 usage with a
   full launch cohort. In an owner-only send, inspect DKIM, one-click headers,
   plain text, and absence of tracking. Verify Resend plan fit and privacy terms.
4. **Reader entry points and rollout.** Connect landing, regional, author,
   institution and groups entry points. Walk the flow on mobile and with a
   keyboard, including map drill-down, a zero-work country, journal search,
   an expandable sample email and a profile missing from search.
   Run the owner-only pilot and verify the California cutover path. Open at
   80 only after the checks pass. Revisit weekday cohorts after measuring
   mail headroom and testing the larger load.

## 10. Owner decisions

1. **Accepted.** One global OpenAlex search for the weekly works, with source
   enrichment as described in §4. GitHub Action hands off to private D1.
2. **Accepted.** The previous UTC publication week, with late indexing disclosed.
3. **Accepted with H69 additions.** Five rules, three topics and ten places per
   rule, and ten follows per entity type. Add up to 20 journal exclusions and
   one optional threshold per reader. Place choices cover the full world.
4. **Accepted.** A `/groups` link to research updates with the current region selected.
5. **Accepted.** 80 at launch, with a global signup pause and about 480 only
   after measuring weekday cohorts.
6. **Accepted.** Dedicated EU-jurisdiction D1, with processor and transfer review
   before launch.
7. **Accepted.** Switch California entry points, ask legacy readers to opt in
   again, then close Buttondown.
8. **New, recommended.** Start with no journal exclusions and the threshold
   off. On opt-in, suggest a minimum of 1.0 for OpenAlex two-year mean citedness.
   Keep unknown values eligible unless the journal is explicitly excluded.
9. **Revised after the December 7 pilot.** Display compact paper entries with a short
   preview and keep the **Read more** link. Save the bounded source excerpt for the weekly feed.
