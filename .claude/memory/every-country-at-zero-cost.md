---
name: every-country-at-zero-cost
description: "Owner 2026-11-28 - build region features for EVERY country on the world map, ultra-small ones included, with every feature, at $0 hosting"
metadata:
  node_type: memory
  type: project
  originSessionId: 84ecfc98-0da8-4020-acd9-7a6c3eac21e0
  modified: 2026-11-28T14:46:42.725Z
---

On 2026-11-28 the owner said region work (Norway, Belgium, ...) must be written so it extends to every region on the world map, and: "I want the ultra-small countries represented! They're important!" Hosting must stay at $0 (asked whether R2 keeps it at $0).

**Why:** the Atlas is meant to be global; small countries are easy to drop and the owner explicitly does not want that.
**How to apply:** never hard-code region lists. Region pages come from `framework/region_templates/` via `scripts/build_region_routes.py` (ADR-GP-SCALE-2026-11-28). Never give a country fewer features because it is small; show small numbers with an honest note instead. Size tiers decide only where files live (Pages or R2). Before any R2 publishing, count writes against a ceiling and wait for the owner's billing alert (H65). Related: [[owner-priorities-2026-11-25]], [[delegate-to-haiku-first]].
