---
name: owner-shell-wrangler-env
description: "owner's own terminals set CLOUDFLARE_API_TOKEN/ACCOUNT_ID, which break wrangler; give owner commands with env -u"
metadata:
  node_type: memory
  type: reference
  originSessionId: 22c40590-d320-4d7e-87fb-67ad26541e6a
  modified: 2026-12-02T04:14:44.518Z
---

The owner's own terminals (UCRT64 and similar; confirmed 2026-12-02: `env | grep -c CLOUDFLARE_` = 2) export
`CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. Wrangler prefers that token over the OAuth login, and the token
has no access to the Worker `plastiverse-ambassadors`, so `wrangler secret put` (and likely deploy/d1) fails with
"No access to the specified resource". The agent's Git Bash has neither variable and uses the owner's OAuth login
(workers_scripts, d1 write; no R2 scope), which works.

**How to apply:** every wrangler command written for the owner to run gets the prefix
`env -u CLOUDFLARE_API_TOKEN -u CLOUDFLARE_ACCOUNT_ID npx wrangler ...` (or tell them to use the agent-equivalent
Git Bash). Put that prefix directly in HUMAN_TASKS steps. If the agent's own shell ever shows those variables, use
the same prefix. R2 buckets and R2 API tokens must be made by the owner in the Cloudflare dashboard (OAuth lacks R2).
Related: [[no-local-machine-for-recurring-jobs]].

**Folder matters too (verified 2026-12-12, wrangler 4.173.1 on Ubuntu):** wrangler also loads `.env` from the folder it runs
in, and the repo root `.env` holds a Cloudflare token. `env -u` alone still fails there with "You are logged in with an
API Token". Run `wrangler login` from `~`, and run Worker commands from `worker/`, both with the `env -u` prefix. Never from the repo root.
