# AMB-PARENT-REGION: design contract

Status: design only; no registry, Worker, migration, build, or deployment changes are authorized by this contract task.

## Recommendation and current state

Use the existing registry `parent` field for the geographic hierarchy: set `california.parent: united-states` and keep `united-states` as the existing Tier B region with `country_codes: [US]`. This is semantically accurate and avoids a second parent concept that could disagree with the map/scope hierarchy. `src/atlas/regions/registry.py:parse_registry` already validates that the referenced slug exists and that only root-tier entries have null parent; it does not infer membership.

The Worker must implement a distinct, explicit *derived ambassador membership* rule. A registry parent link alone must never authorize a request. The US registry entry is currently `planned`; activating the corresponding public scope, generated Worker allowlist, or deployed Worker is a separate release decision. Current state is recorded in `regions/_registry.yml` (California and United States entries).

## Registry parent consumers and build effects

The direct code consumer is `scripts/build_region_routes.py:_registry_parent_map`, which loads each `Region.parent`. `render_regions_json` copies it to each public scope row (`site/data/global/regions.json`); `render_registry_js` copies it into generated `framework/src/components/region_registry.js` (`ATLAS_REGIONS`). Framework scope navigation/shell code consumes that generated parent relation to display/navigate the hierarchy. With California linked to the US, CA will be nested under the US in generated hierarchy data; this changes scope navigation/parent labels and any breadcrumb/parent navigation using `ATLAS_REGIONS`. The US remains a separate country scope.

`render_worker_regions_ts` in the same generator emits only Worker region slugs with bundled `ambassador_institutions.json` files. It does not serialize `parent`; `worker/src/eligibility.ts` uses that generated allowlist for signup eligibility. Therefore the parent edit alone neither creates US Worker membership nor makes US an accepted Worker region. It must not make a planned region live accidentally.

There is no direct `Region.parent` use in region-data aggregation, corpus predicates, scope payload generation, SEO page selection, or aggregate counts. `src/atlas/regions/atlas.py:atlas_regions` selects scopes by tier/status/data files, not parent. `scripts/build_region_routes.py` adds aggregates from its explicit `AGGREGATES` list; their parent links are hard-coded independently. SEO generators select regions/routes and do not roll up parent data. Parent is not a data-inclusion or privacy boundary.

Keep the existing `parent` field rather than adding `ambassador_parent`. The navigation effect is intended for this real geographic hierarchy, and a second field would add schema/generator/UI complexity while still requiring explicit authorization logic. If product owners later want a non-geographic working relationship, model that separately; do not overload `parent` or infer access from it.

## Derived membership and permissions

Derive access at request time from active direct membership plus the registry relationship: an active direct member of a child may act in its one configured parent when that parent is explicitly enabled for ambassador work. For this task, California → United States is the only relationship. Check the child `ambassador_regions` row is `active` on every protected request. Do not follow arbitrary ancestors, siblings, country-code coincidence, claimed institution, account `region`, or submitted region values. Pending-email and suspended accounts receive no derived access.

Prefer read-time derivation: create no parent rows and no schema migration. Materialized parent rows duplicate authority, can survive child revocation, appear as direct membership to legacy code, and can incorrectly qualify a person for region lead/moderation or quorum. `ambassador_regions` remains the source of direct membership; `/me` may return computed effective regions with an explicit `derived_from`/`access_type` marker, but must preserve direct rows as distinguishable.

Allowed for the derived parent, after the endpoint authorizes that exact region:

- Read public US case fixtures, region page data, and group roster data (public reads themselves need no membership check).
- Read the caller's own case answers for the US and submit/update US case answers. A derived answer may be stored under `united-states`, but MUST NOT count as a direct-member quorum vote or affect any eligibility/threshold calculation.
- Submit ordinary knowledge and region-page confirmation/correction items, including allowed group tag/suggestion submissions, recorded against `united-states`; these remain pending for direct authorized moderation.
- Claim/refresh group leases for the US roster. Group-tag uniqueness, quota, and assignment checks remain scoped to the US region and server-validated group country.

Never grant from derived membership: moderation queue/review, approving/rejecting items, lead promotion, region administration, member management, invitations *on behalf of the parent region*, or any moderator/admin role. A derived relationship creates no `region_leads` row and never satisfies direct-member, reviewer, quorum, double-tag eligibility, sampling, or other membership thresholds. Existing account-wide invitation ability is not enlarged by parent membership; if invitation creation is later made region-scoped, require direct membership for that region.

Endpoint/check inventory (current authorization points):

- `worker/src/submissions.ts:isActiveMember`, `handleCaseAnswer`, `handleCaseAnswers`, `handleSubmit`: replace duplicated direct-only check with a policy-aware check for the listed parent-safe actions. Keep `consensusRows` / consensus selection direct-only for quorum (or explicitly filter derived votes).
- `worker/src/groups.ts:isActiveMember`, `handleGroupBatch`: permit derived access only for lease reads/claims in the parent country. `REGION_COUNTRY` must map `united-states` to `US`; the selected region remains bound into every lease/query. Tag submissions also pass through `handleSubmit` and its country/assignment checks.
- `worker/src/auth.ts:handleMe`: expose computed parent workspace access, marked as derived, without inserting a membership row. `currentAmbassador` already rejects inactive/suspended accounts and remains mandatory.
- `worker/src/group_qa.ts:handleReviewQueue`, `handleReview`; `worker/src/moderation.ts:handleQueue`, `handleDecide`, `handlePromoteLead`, `handleSuspend`: remain owner/lead/direct-authority checks; do not use a generic “effective member” helper for these paths.
- `worker/src/invitations.ts:handleCreateInvitation`: no region scope today; parent derivation grants no new ability or quota. Revisit only if invitations gain a region parameter.
- `worker/src/eligibility.ts`: signup eligibility/region claims remain tied to institution allowlists, not parent inference. Do not add the US by making all California institutions eligible for US signup.

## Data, revocation, audit, and limits

No database migration is needed for read-time derivation. Do not backfill `ambassador_regions` with US rows. If implementation later chooses materialization, stop for a new additive-only migration design: preserve all direct rows and their status/timestamps, mark derived provenance in a separate constrained column/table, provide rollback/reconciliation, and ensure every legacy direct-role query excludes derived rows. Never rewrite or delete existing direct memberships as part of this feature.

Revocation is immediate at the next request: deleting or deactivating the CA direct row removes the derived US result; a suspended account is rejected by `currentAmbassador` and its sessions are ended. Do not cache effective membership in the browser, KV, session, or Worker isolate. On revocation, old US leases must no longer be usable; either delete that ambassador's US leases in the same revocation transaction or ensure all lease refresh/tag writes recheck current membership. Keep already-submitted moderation records for audit; revocation must not erase history.

Emit audit records for derived parent writes with actor id, action, target region, source child region, and timestamp (no email, case answer contents, session token, or unnecessary payload). Existing `case.answer`, `submission.create`, and moderation audit patterns in `worker/src/auth.ts:audit` / `worker/src/submissions.ts` are the model. Log denial/revocation outcomes without credentials. Preserve per-account limits: `ANSWER_LIMIT` (600/hour), `SUBMIT_LIMIT` (30/hour), group batch size 25 and existing bounded claim rounds (`worker/src/submissions.ts`; `worker/src/groups.ts`). Do not grant a fresh quota per effective region; test aggregate parent+child traffic against the account cap. Add a bounded rate limit for any new derived-access lookup only if it becomes a distinct endpoint; ordinary policy checks should remain one indexed D1 lookup.

## Front end

`framework/src/components/ambassador_workspace.js:activeRegions` currently lists only active `/me` membership rows, and `mountWorkspace` initializes its region selector from that list. Extend the `/me` response/client model to include effective regions as distinct entries, and render the parent as `United States (through California)` (with accessible text stating the link is through California). Keep the direct California entry unchanged and selected by default. Selecting the parent loads its US case fixture, public region data/items, and US groups; every write sends `region: "united-states"` and the Worker reauthorizes it. Do not imply US direct membership or show moderation/lead controls for this entry. Handle child membership removal by refreshing `/me` and dropping the parent selector immediately.

## Security review and required Vitest coverage

Threats to close: a caller changing `region=united-states` or a request body region (IDOR); a California member receiving US moderation/lead/admin through shared membership helpers; US ID supplied for a non-child ambassador; forged parent/child IDs; region-country mismatch on group IDs; stale `/me` or session membership after child removal/suspension; a derived answer entering consensus/quorum; derived leases remaining writable after revocation; and accidental US signup eligibility via California allowlists. Keep strict `isRegion` checks, parameterized SQL, and bind the requested region to every read/write.

Add/update named cases in existing suites:

- `worker/test/submissions.test.ts`: under `case answers and consensus`, `derived California member may answer US cases but never counts in US quorum`; `parent case answers are private to their submitting ambassador`; under `submissions`, `derived parent member may submit US confirmation and knowledge items`; `parent submissions remain subject to the account rate limit`; `non-child member cannot answer or submit to US`.
- `worker/test/groups.test.ts`: `California member can claim only US country groups through derived membership`; `derived access cannot claim another country or use a forged group id`; `child membership revocation immediately blocks US lease refresh and group tag`; `parent and child traffic share the account group cap`.
- `worker/test/group_qa.test.ts` and `worker/test/moderation.test.ts`: `derived parent member cannot review or moderate`; `derived parent membership cannot promote a lead or satisfy direct-member checks`; `derived votes and memberships do not satisfy sampling or quorum thresholds`.
- `worker/test/signup.test.ts` (or existing session test): `GET /me marks derived US access and keeps it distinct from direct membership`; `pending, removed-child, and suspended accounts have no effective US access`; `US parent access does not make California claims eligible for US signup`.
- `worker/test/invitations.test.ts`: `parent derivation grants no region-scoped invitation authority` if invitations become region-scoped; retain existing account-level invitation behavior otherwise.
- Registry/build acceptance: registry parent validity; generated `regions.json` and `region_registry.js` show California under US; generated Worker allowlist does not accept a planned US region before its approved activation/deploy.

## Implementation slices and release gate

Keep worker slices disjoint, at most three owned files per slice; coordinate interfaces in this contract before dispatch:

1. Membership contract and `/me`: `worker/src/region_membership.ts` (new request-time policy helper), `worker/src/auth.ts`, `worker/test/signup.test.ts` (effective-region response, revocation/suspension).
2. Case and submission authorization: `worker/src/submissions.ts`, `worker/test/submissions.test.ts`; helper import/interface is fixed by slice 1.
3. Group leases/tag access: `worker/src/groups.ts`, `worker/test/groups.test.ts`, `worker/src/group_qa.ts` (direct-only reviewer gates and derived-vote exclusion). Add its QA assertions in the existing group QA suite in a separate follow-up slice if needed to maintain the three-file cap.
4. Role and invitation boundaries: `worker/src/moderation.ts`, `worker/test/moderation.test.ts`, `worker/test/invitations.test.ts` (only if an explicit region-scoped invite rule is introduced).
5. Registry/UI integration is a non-Worker slice: `regions/_registry.yml`, `scripts/build_region_routes.py`, `framework/src/components/ambassador_workspace.js`; keep generated outputs/check fixtures in a separate ≤3-file slice. Add the proposed Vitest cases above in their owning slices; do not bundle disjoint workers' files into one task.

Deploying the Worker, applying any future D1 migration, promoting the US scope to active, and publishing regenerated public pages/data are owner-gated release steps. Prepare and verify the exact generated diff and migration (if any) first; do not deploy, migrate production, or activate a planned region without explicit owner go-ahead. A local/generated registry build is not itself production authorization.

## Owner questions (recommended defaults)

1. Is the US parent workspace intended only for California ambassadors, or should the same generic parent rule apply to every subnational region? **Default:** generic, one explicit `parent` edge at a time; enable only when the parent scope is active and approved for ambassador work.
2. May California ambassadors create country-level knowledge/group submissions and case answers, or only read/confirm? **Default:** permit the listed non-moderator writes; keep them pending and exclude their case answers from quorum.
3. Should parent-derived ambassadors see the parent in `/me` as an effective region? **Default:** yes, explicitly marked `derived_from: california`, with no materialized membership row.
4. Is an additive D1 migration wanted? **Default:** no migration and no backfill; request a separate design only if audit requirements require persisted provenance.
5. Approve US scope activation and production Worker deployment after the implementation and generated diff are reviewed? **Default:** owner approval required; no deploy or production migration before it.
