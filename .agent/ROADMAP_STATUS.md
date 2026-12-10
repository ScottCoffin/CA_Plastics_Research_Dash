# Roadmap status: remaining work and gates

Snapshot 2026-12-10, owner request ("integrate these findings (remaining work time/task gates) into the repo's knowledge
base"). Re-estimate at each session that changes the open-task count by more than about 5, and overwrite this file
(do not stack snapshots). Counts come from `grep -c '^- \[ \]' .agent/TODO.md`.

## Totals (2026-12-10)

- 78 open TODO tasks after this session's changes (72 at session start; added AUTHOR-PROFILE-ONE, EXPLORE-DEEPDIVE, A11Y-DESIGN-2,
  HEADER-SEARCH, LAND-MOBILE-OVERLAP, MANUSCRIPT-NC and PUBLIC-LAUNCH; closed AMB-PARENT-REGION).
- About 44 are owner-gated (`owner:` tags, owner decisions, labelling, reviews) or optional.
- About 15-20 are agent-eligible now: roughly 40-50 checkpoints, about 1-2 weeks of sessions at 6-10 checkpoints a session.
- The gated classifier chain needs about 4-8 more weeks of agent work once its labels exist.

## Gates that block the most work

| Gate (owner action) | Unblocks | Approximate size |
|---|---|---|
| H9 gold set labels (S4) and EM-3 A2 labels | S5.0-S5.7, EM-2, EM-4, EM-8..EM-14, S6.4, SPK-5/6, AT-7/8/9, BQ-6.1..6.4 (with S5.2/S5.4) | about 30 tasks, the classifier and evidence-map chain |
| H39 global gold round (BQ-G4, 160 works) | BQ-G5, BQ-S3, BQ-S7, BQ-S5-APPLY, then BQ-9 close-out | about 6 tasks |
| H87 national award reviews (483) | FUND-GLOBAL slice 4 publish | 1 task slice |
| H28 OPC mapping review | EM-17, then EM-14 | 2 tasks |
| H42 PubMed triage | BQ-S9 follow-up | small |
| H89 Search Console validation (waiting on Google) | SEO-THIN-REGIONS decision | small |
| Local collaborators / confirmed region items | REG-1, NOR-1..5, EM-SCOPE-4 slices 3-4 | 3 tasks |
| Ambassador pilot (CG-15) | CG-16 | 2 tasks |
| Dated: Monday 2026-12-14 | UPD-HUB close (first ntfy push, digest counts, Worker CPU P99) | 1 task |
| Daily OpenAlex credits | REGION-CAREER batches (one per day) | paced, not blocked |

## Agent-eligible work (no owner action needed)

Large: AUTHOR-PROFILE-ONE (contract done, slices L1-L5), EXPLORE-DEEPDIVE (World and continent pages), GLOBAL-CLOUD-REFRESH
slices 3-4 (shadow trial running since H86), GP-2..n global parity umbrella.
Medium: A11Y-DESIGN-2, REGION-CAREER, GX-6 finish, GP-SCALE-6, VD-26, VD-5, UX-13, AMB-AUTH-PREFETCH, HEADER-SEARCH,
LAND-MOBILE-OVERLAP.
Last, after all essential work: S3.7 hero landing refresh, then PUBLIC-LAUNCH and MANUSCRIPT-NC.
