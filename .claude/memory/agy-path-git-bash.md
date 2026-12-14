---
name: agy-path-git-bash
description: How to call the Antigravity agy CLI (Gemini) on Windows and Ubuntu, and the no-shell rule for Gemini workers
metadata:
  type: reference
---

Ubuntu laptop (verified 2026-12-14): `~/.gemini/bin/agy`, not on PATH, signed in. Windows: `/c/Users/scoff/AppData/Local/agy/bin/agy.exe`.
Review call: `agy -p "$(cat prompt.txt)" --model gemini-4-hydrogen-high --effort high --output-format json --json-schema schema.json > out.json`,
then check `status == "SUCCESS"` and read `structured_output`.

Implementation worker: run in a fresh worktree with `--mode accept-edits --sandbox`. Headless mode denies every shell command and then ends with
status SUCCESS and no result, so the brief must say "you cannot run shell commands; use only file tools". The lead runs tests and ruff. With that
rule two workers delivered correct scripts plus tests on the first try in about 2 minutes. Do not use `--dangerously-skip-permissions` (AGENTS.md).
Related: [[route-workers-by-runtime]], [[ubuntu-machine]].
