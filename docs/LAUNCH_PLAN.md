# Plastiverse Live: launch plan and kit

Everything here is free to use. The drafts are ready to edit and post; nothing has been posted. All posts go out from
the owner's own accounts.

Figures were read from the site's data on 2026-12-12. Check them on the day you post (see "Facts to reuse").

## Before the first post

1. Publish a fresh citable release. The Zenodo record (10.5281/zenodo.24124016) still describes the California-only
   atlas of 2026-11-11. Update the title and abstract in `CITATION.cff` and the README so a visitor who follows the DOI
   sees the global site.
2. Check your employer's rules on outside projects and social media, and decide whether the posts need a line such as
   "This is a personal project and does not represent my employer."
3. Open the five links used in the posts on a phone and on a laptop.
4. Wait for the automatic country refresh if you can (roadmap task GLOBAL-CLOUD-REFRESH, slice 4). Country pages still
   show the data fetched on 2026-11-25, while the Explore page shows current totals. Visitors will notice that Explore
   says 143,223 and the World page says 136,074. Until the refresh is on, do not write "updated daily" about anything
   except California.
5. Research updates by email have a cap of 80 readers. Decide whether to raise it or leave "Get updates" out of the
   first posts. The drafts below leave it out.

## Order

| When | Channel | Why |
|---|---|---|
| Day 1 (Tuesday to Thursday morning) | LinkedIn post 1 | Colleagues who know the subject find mistakes first |
| Day 2 to 4 | Fix what people report; ask 5 to 10 colleagues directly for one correction each | Errors are cheaper to fix before wider posts |
| Week 2 | Bluesky and Mastodon thread; SETAC microplastics group; OpenAlex community group | Researchers and open-data people |
| Week 2 | LinkedIn post 2 (country pages) | Reaches people outside California |
| Week 3 | Community groups and ambassadors email; FAIRsharing record; Show HN | Each needs someone available to answer questions |
| Week 4 | LinkedIn post 3 (what we changed after feedback); press note to newsletters | Shows the project responds |

Post when you can answer comments for the next few hours. Do not post to every channel on one day.

## Channels: what is worth doing

| Channel | Verdict | Notes |
|---|---|---|
| LinkedIn | Yes, first | Put the link in the post and attach one screenshot |
| Bluesky, Mastodon | Yes | Use the thread below; add the alt text to each image |
| SETAC microplastics interest group | Yes, if you are a member | The [group site](https://microplastics.setac.org/) lists the steering committee; ask them before posting an announcement |
| OpenAlex community | Yes | The [community group](https://groups.google.com/g/openalex-community) takes general posts. The help centre also keeps a list of [projects using OpenAlex](https://help.openalex.org/hc/en-us/articles/27086501974551-Projects-Using-OpenAlex); ask support@openalex.org how to be added |
| FAIRsharing | Yes | [Any registered user can create a record](https://fairsharing.gitbook.io/fairsharing/record-sections-and-fields/general-information/registry-type). A database must be searchable on a working website, which this is |
| Hacker News "Show HN" | Yes, later | [The rules](https://news.ycombinator.com/showhn.html) ask for something people can try, and the title must start with "Show HN". Do not ask anyone to upvote |
| NOAA Marine Debris Program newsletter | Ask | It has published an [e-newsletter](https://marinedebris-cms.orr.noaa.gov/resources/noaa-marine-debris-program-e-newsletter-archive); check that it is still running, then send the press note |
| ResearchGate | Optional | Add the Zenodo release as a dataset once it is updated |
| re3data | Not now | It requires a [legal entity as operator and a focus on research data](https://link.springer.com/10.1038/s41597-023-02462-y). This is a personal project that indexes publications |
| Google for Nonprofits, Ad Grants | Not eligible as a personal project | [Requires a registered charitable organisation](https://support.google.com/nonprofits/answer/3215869?hl=en). Revisit if a nonprofit adopts the site |

## Facts to reuse

| Claim | Figure | Where to check it |
|---|---|---|
| Publications matched worldwide | 143,223 | `works_all` in `site/data/global/explore.json` |
| Countries and territories with at least one publication | 209 | `countries_with_works` in `site/data/global/global_counts.json` |
| Country and territory pages | 212, plus six continents and World | `site/data/global/regions.json` (without California) |
| Author profiles with three or more works | 43,259 | `docs/GX_6_VERIFICATION.md` |
| Community groups listed | 2,675 | `site/data/global/groups/roster.json` |
| California collection, screened | 1,966 works, 2,719 authors | `site/data/california/build_metadata.json` |

Say these plainly, because people will ask:

- Global counts are search matches that nobody has screened. Some are off topic. Only the California collection has had
  a relevance review.
- A work belongs to a country because an author's institution is there, not because the study took place there.
- Explore shows current totals; country, continent and World pages use the collection of 2026-11-25 (136,074 works).
  California is updated daily.
- OpenAlex sometimes splits one person into two profiles or merges two people. Corrections are welcome.
- A blank or small page means few matches in this search. It does not mean no research exists.
- The community groups list comes from the Break Free From Plastic member map, used with permission.

Avoid "all plastics research", "complete", "verified" and any ranking of countries or people.

## Drafts

### LinkedIn post 1: the launch

> If you want to know who studies plastics in your country, there has been no easy place to look. I built one.
>
> Plastiverse Live is a free, open map of plastics research worldwide. It covers about 143,000 publications, with a page
> for each of 212 countries and territories. You can see which topics are studied, who works on them, which institutions
> they work with, and open the papers themselves.
>
> The data comes from OpenAlex, an open catalogue of research. No login, no cost.
>
> One caution: the global counts are search matches that nobody has screened, so some papers are off topic. California,
> where the project started, has had a relevance review.
>
> Please look up your own country or your own profile and tell me what is wrong. Corrections are the most useful thing
> you can send.
>
> https://plastiverse.live

Image: `launch/explore.png`. Alt text: "World map from Plastiverse Live showing where authors of plastics research are
based."

### LinkedIn post 2: country pages

> Most research maps stop at the countries with the most papers. Plastiverse Live has a page for every country and
> territory where we found plastics research, including some with a single paper.
>
> On a country page you can read the papers, see how topics changed over time, find researchers by topic, and see who
> they work with.
>
> What the page cannot know is local: which agencies fund this work, who monitors beaches and rivers, which laws apply.
> That needs people who live there. If you research plastics and would like to help with your country's page, the
> ambassador form is short.
>
> https://plastiverse.live/ambassadors

Image: `launch/country.png`. Alt text: "Kenya page on Plastiverse Live with counts of works, authors and institutions."

### LinkedIn post 3: after feedback

Write this one from what people actually report. Outline: what people told us, the two or three things we changed, what
we have not fixed yet, and one question you want answered next.

### Bluesky and Mastodon thread

> 1/ Plastiverse Live is a free, open map of plastics research worldwide: about 143,000 publications and a page for each
> of 212 countries and territories. https://plastiverse.live

> 2/ Pick a country to see its topics, authors, institutions and collaborations, then open the papers. Built on
> @OpenAlex data.

> 3/ Global counts are unscreened search matches, so expect some off-topic papers. Found a mistake in your country or
> your profile? Please tell me.

Check OpenAlex's handle on each network before posting.

### Message to the SETAC microplastics group

> Subject: A free map of plastics research, and a request for corrections
>
> Dear steering committee,
>
> I have built Plastiverse Live (https://plastiverse.live), a free site that maps about 143,000 plastics publications by
> country, topic, author and institution, using OpenAlex data. Would it be appropriate to share it with the interest
> group?
>
> I am mainly looking for corrections from people who know the field: missing topics, wrongly merged author profiles, and
> search terms that bring in unrelated work. The global counts are unscreened, and the site says so.
>
> Thank you,
> [name]

### Post to the OpenAlex community group

> Subject: Plastiverse Live, a plastics research atlas built on OpenAlex
>
> Plastiverse Live (https://plastiverse.live) uses OpenAlex works, authors, institutions and topics to map plastics
> research for 212 countries and territories. It is a static site. A scheduled job
> refreshes the California collection every day, and the worldwide refresh is being automated.
>
> Two things others may find useful. Grouping works by country returns at most 200 groups, which silently drops the
> smallest countries, so we request those separately. And author profiles need a correction route, because merged and
> split profiles are the first thing researchers notice.
>
> Code: https://github.com/ScottCoffin/CA_Plastics_Research_Dash (source available, noncommercial licence). Feedback on
> how we use the data is welcome.

### Show HN

> Title: Show HN: Plastiverse Live – a map of plastics research in 212 countries
>
> I wanted to find out who studies plastic pollution in a given place, and there was no simple way to do it. This site
> takes about 143,000 publications from OpenAlex and lets you explore them by country, topic, author and institution.
>
> It is a static site. Larger data files are split into small JSON pieces and loaded when needed, so it
> costs almost nothing to run.
>
> Known limits: worldwide results are unscreened search matches, country means the author's institution rather than the
> study site, and author records are sometimes merged or split upstream. I would like to hear where it breaks.

### Email to community groups

Send only to groups you already have contact with. Do not bulk-mail the directory.

> Subject: Your group on Plastiverse Live
>
> Hello [name],
>
> Plastiverse Live is a free site that connects plastics research with the groups working on the problem. [Group] is in
> its community directory, taken from the Break Free From Plastic member map: https://plastiverse.live/groups
>
> Is your entry correct? If your members need research from your country, its page lists the papers and the people who
> wrote them. I am happy to show you how to search it.
>
> [name]

### Press note

> **Free website maps plastics research in 212 countries and territories**
>
> Plastiverse Live (https://plastiverse.live) brings together about 143,000 publications on plastics and plastic
> pollution. Visitors can see what has been studied in a country, who did the work and how institutions collaborate, and
> can follow links to the original papers.
>
> The site is free and needs no account. It draws on OpenAlex, an open catalogue of research. It began as an atlas of California research, which remains its most detailed section, with funding, monitoring and policy
> pages. It also lists 2,675 community groups from the Break Free From Plastic member map.
>
> Worldwide figures are search matches that have not been individually screened, and a publication is counted for a
> country when one of its authors works at an institution there.
>
> Created by [name, one line of background]. Contact: [address]. Cite as: [updated Zenodo DOI].

## Pictures

Taken from the live site on 2026-12-12 at 1440 by 900 pixels. Retake them if the design changes
(`scripts/build_launch_shots.py`). Do not use pictures that show named researchers.

| File | Shows |
|---|---|
| `launch/landing.png` | Front page |
| `launch/explore.png` | World map |
| `launch/country.png` | Kenya page |
| `launch/evidence.png` | Evidence map for the world |

## Launch-week checks

| Check | Look for |
|---|---|
| GitHub Actions "Workflow watchdog" (daily) | Any failed run |
| Cloudflare Worker dashboard (daily) | Exceeded-CPU errors, or requests near the free daily limit |
| R2 dashboard (twice in the week) | Reads, and storage below 10 GB |
| Email sending quota (daily) | Sign-ups near the 80-reader cap |
| Search Console (end of the week) | New crawl errors |
| GitHub issues and the correction form (daily) | Reply within two days; fix wrong names first |

If a free limit is close, pause new posts. Posts bring a spike of a day or two, so waiting usually solves it.
