---
name: no-local-machine-for-recurring-jobs
description: "Owner rule — recurring/continuous processes (research updates etc.) must run in the cloud (GitHub Actions, Cloudflare cron), never need a local machine"
metadata:
  node_type: memory
  type: feedback
  originSessionId: e5248eb3-8262-44b1-ac11-653be7f88215
  modified: 2026-12-01T22:29:38.061Z
---

Any process that must run continuously or on a schedule (e.g. the research-updates weekly feed, sends, purge) must run without the owner's local machine: GitHub Actions, Cloudflare Worker cron, R2. Local runs are fine only for one-off builds and deploys.

**Why:** owner, 2026-12-01 (H78 reply): "we should ensure that a LOCAL machine is not necessary to run this process continuously."

**How to apply:** when designing a recurring job, put it in a workflow or Worker cron, add a cloud watchdog that reruns it and opens a GitHub issue on failure, and flag any step that still depends on ignored local data. Related: [[every-country-at-zero-cost]] (hosting stays $0).
