---
name: owner-priorities-2026-11-25
description: Owner direction (updated 2026-11-28) - California design is no longer frozen; harmonize one style across the whole site as it scales to every region; global author names approved
metadata:
  node_type: memory
  type: project
  originSessionId: 408f87cd-94ef-4243-a3e8-5132bd670a83
  modified: 2026-11-29T01:02:06.479Z
---

On 2026-11-25 the owner set priorities: Norway and Belgium region pages (REG-1, built), then the local ambassadors component (AMB-1, built and live), global author names approved (QUESTIONS GLOBAL-AUTHORS), H40 taxonomy defaults approved (BQ-S5-APPLY).

**Changed 2026-11-28:** the owner unfroze California: "Fine to change California - we should depart from the bespoke Atlas style design and harmonize styling throughout the entire site. We are now scaling to every region!" So California pages may change; the goal is ONE design system (the Plastiverse Live shell and `--pv-*` tokens) across the landing page, global views, region pages and California. GP-1 still guards California's functions, data and URLs; record a new GP-1 baseline (`check_gp1_contract.py --record`) only for intended visual changes. Same day the owner answered UXD-4..9: "Authors" everywhere, UXD-5/6/7 defaults, non-commercial open licence wording, CI accessibility audits approved (UX-17).

**Why:** the site now serves every country; a separate California look splits the product and doubles design work.
**How to apply:** prefer shared components and tokens over California-specific styling; when touching a California page, move it toward the shared design rather than preserving the old Atlas look. Related: [[every-country-at-zero-cost]], [[owner-standing-reminders]], [[route-workers-by-runtime]].
