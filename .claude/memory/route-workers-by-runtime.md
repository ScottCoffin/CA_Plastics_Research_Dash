---
name: route-workers-by-runtime
description: "Standing routing rule: Python work to Haiku, JS/front end to Codex Luna (maximise Luna), discovery to a cheap scout; Codex sandbox recipe (npm.cmd, & python.exe) and Luna's review record"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 408f87cd-94ef-4243-a3e8-5132bd670a83
  modified: 2026-11-28T23:35:06.874Z
---

Route each bounded worker task by what it must run, not by habit:
- **Python code or anything verified with pytest/py scripts** -> `haiku-developer` (it can run `py -3.14`).
- **JS / Framework / CSS / Worker TypeScript verified with node** -> Codex `gpt-6-luna` (`codex exec --sandbox workspace-write -m gpt-6-luna`). Owner 2026-11-28: "ensure you're maximizing Codex Luna workers" — keep up to 3 workers busy, give Luna every JS/TS/CSS slice and read-only reviews of committed diffs.
- **Discovery before a brief** -> an Explore or Haiku scout, not the lead reading files on Opus.
- Small edits, `.agent/*`, gates, builds and commits stay inline with the lead (CLAUDE.md).
- **Escalate to Terra/Sol** only for security or data-rights work (Worker auth, sign-up, membership rules, D1 migrations), cross-cutting design, a Luna job that failed one retry, or a pre-deploy second-opinion review of outward-facing Worker changes. Record the reason first.

**Luna's record (2026-11-28, 5 jobs):** correct, tested code every time, and the 1 finding in a read-only review was real. Misses were small judgment calls that the lead's diff review caught: a memoised fetch that cached a failure (no retry), a loader rebuilt on every drawer open (refetch), a duplicated "What's next" mail block, a plain-text licence URL, stale header comments. So: always review Luna diffs for caching scope, duplication and failure paths; never commit them unread.

**Codex sandbox recipe (elevated mode, user `CodexSandboxOffline`, probed 2026-11-28):** tell briefs to use `npm.cmd`/`npx.cmd` (PowerShell blocks `npm.ps1`), `& "C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m pytest -q -p no:cacheprovider --basetemp=scratch/<dir> <tests>` (the `py` alias fails; a quoted path needs `&` in PowerShell). Works: focused pytest, atlas imports, the full Worker vitest suite (248/248), `tsc`. Framework `npm.cmd run build` failed with esbuild "Cannot read directory ../..: Access is denied" because the sandbox group could not list `C:\Users\scoff`; fix = `MSYS_NO_PATHCONV=1 icacls 'C:\Users\scoff' /grant 'scott\CodexSandboxUsers:(RD)'` (this folder only, not inherited; undo with `/remove`). Unelevated mode (`-c 'windows.sandbox="unelevated"'`) runs `py` and `npm` but vitest fails `spawn EPERM`, so elevated stays the default.

**Why:** owner asked 2026-11-28 whether GP-SCALE-2 slice 1 was optimized (it was not: the lead re-ran Codex's Python checks and traced pipelines on Opus), then asked to maximise Luna, to record Luna's quality, and to remove Codex's sandbox limits.

**How to apply:** split each task into Python (Haiku) and JS (Luna) briefs on disjoint files with a shared written data contract (e.g. `scratch/<task>/contract.md`) so both start in parallel; put the sandbox recipe in every Luna brief. Refines [[delegate-to-haiku-first]]; see also [[overnight-mode]].
