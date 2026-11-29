---
name: install-what-is-needed
description: Owner 2026-11-29 - install whatever software/packages the work needs; do not compromise quality to avoid a dependency
metadata:
  node_type: memory
  type: feedback
  originSessionId: 408f87cd-94ef-4243-a3e8-5132bd670a83
  modified: 2026-11-29T17:30:42.406Z
---

Owner (2026-11-29, during the global network/scope-shell work): "use whatever tools necessary to do this work right. install whatever software/packages you need. don't compromise."

**Why:** the global author graph and scope pages were being limited by avoiding new dependencies (e.g. networkx-only layouts gave uniform-circle clusters).

**How to apply:** installing Python/Node packages and build tools is pre-authorized for this repo (still: pin exact versions, record them in pyproject/package.json or a tools README, note them in DECISIONS). This supersedes the CLAUDE.md "do not add dependencies without owner authorization" default for quality-driven tooling. Still never spend paid credits, change secrets or deploy without the usual approvals; hosting stays $0 ([[every-country-at-zero-cost]]).
