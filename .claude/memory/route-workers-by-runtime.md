---
name: route-workers-by-runtime
description: Standing routing rule: Python work to Haiku, JS/front end to Codex Luna, discovery to a cheap scout; Codex runs Python only via the full interpreter path
metadata:
  type: feedback
---

Route each bounded worker task by what it must run, not by habit:
- **Python code or anything verified with pytest/py scripts** -> `haiku-developer` (it can run `py -3.14`).
- **JS / Framework / CSS / templates verified with node** -> Codex `gpt-6-luna` (`codex exec --sandbox workspace-write`); node works in its sandbox.
- **Discovery before a brief** (tracing a pipeline, finding hard-coded lists, which tests touch a file) -> an Explore or Haiku scout, not the lead reading files on Opus.
- Small edits, `.agent/*`, gates, builds and commits stay inline with the lead (CLAUDE.md).

**Why:** owner asked 2026-11-28 whether GP-SCALE-2 slice 1 was optimized. It was not: two Codex Luna workers wrote about half the code, but Codex `workspace-write` on this Windows machine cannot launch `py.exe` ("file cannot be accessed by the system"), so the lead re-ran and fixed every Python check, and the lead spent Opus tokens tracing the pipeline before briefing. Owner: "save as a standing rule".

**How to apply:** when splitting a task, put Python parts in a Haiku brief and JS parts in a Codex brief on disjoint files; Codex can run focused pytest through the full interpreter path (not the `py` alias): put `<python.exe path> -m pytest -q -p no:cacheprovider --basetemp=scratch/<dir> <tests>` in its brief (probed 2026-11-28: the sandbox user `CodexSandboxOffline` cannot run the `py` launcher alias, but python.exe, atlas imports and `npx vitest` work, no --add-dir needed). The Python/JS split stays the owner's routing rule. Send a scout first when the brief needs facts the lead does not have. Refines [[delegate-to-haiku-first]] (Haiku stays the default model for spawned agents); see also [[overnight-mode]].
