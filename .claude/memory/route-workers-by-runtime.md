---
name: route-workers-by-runtime
description: "Standing routing rule (2026-11-28): delegate to Codex as much as possible (Luna default, Sol for security/review), Haiku as fallback; Codex runs everything from the C:\\codexws\\atlas worktree; Luna's review record"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 408f87cd-94ef-4243-a3e8-5132bd670a83
  modified: 2026-11-29T00:48:10.611Z
---

**Since 2026-12-14 (owner: "don't orchestrate to Codex models, but DO orchestrate to Gemini"):** send worker tasks and reviews to Gemini through `agy` ([[agy-path-git-bash]]), not to Codex, until the owner says Codex is available again. The Codex routing below applies after that.

**When Codex is out of credits** (hit 2026-11-29, resets Dec 1 2026 17:00 local; owner: "delegate to claude agents - Haiku for most things, Sonnet for tasks that you'd send to Sol"): use Haiku workers whenever possible (owner 2026-11-29: "use Haiku workers whenever possible - reserving Sonnet only for more demanding tasks"): `haiku-developer` (or general-purpose with model haiku) for bounded implementation, wording, tests, fixes, data runs; Sonnet only for genuinely demanding work (novel design/UX, graph layout/visualization algorithms, security, large cross-cutting builds, reviews of big diffs). Claude Code allows 3 concurrent subagents; Sonnet shares a 5-hour usage limit. Claude agents run in the main repo, can read ignored data and the profile, and share the main pytest temp root, so give each a distinct --basetemp. Go back to Codex after the reset.

Route bounded worker tasks to Codex first (owner 2026-11-28: "ensure Codex can run anything needed for our work and delegate to Codex models as much as possible"):
- **Default: Codex `gpt-6-luna`** for Python, JS, Framework, CSS and Worker TypeScript alike (`codex exec --sandbox workspace-write -m gpt-6-luna -C 'C:\codexws\atlas'`). Keep up to 5 workers busy on disjoint files (owner raised the cap from 3 to 5 on 2026-11-28).
- **Codex Sol (name it: `-m gpt-6-sol`; verified 2026-12-09 that `~/.codex/config.toml` defaults to `gpt-6-luna`, so a dispatch without `-m` runs Luna)** for security or data-rights work (Worker auth, sign-up, membership, D1 migrations), cross-cutting design, a Luna job that failed one retry, and pre-deploy reviews of outward-facing changes. Its 2026-11-28 mail review found 2 real pre-existing auth issues and 1 Outlook issue.
- **Haiku (`haiku-developer`)** only as a fallback: when a step needs network (OpenAlex/API fetches; the Codex sandbox is offline) or the ignored local data a worktree lacks.
- **Discovery before a brief** -> an Explore/Haiku scout or a read-only Luna run, not the lead reading files on Opus.
- Small edits, `.agent/*`, gates, commits, pushes and deploys stay with the lead.

**Codex worktree recipe (verified 2026-11-28):** inside the user profile the sandbox user `CodexSandboxOffline` cannot list `C:\Users\scoff`, so esbuild (Framework build) fails; ACL grants did not help and were removed. A git worktree OUTSIDE the profile fixes it: `C:\codexws\atlas` on branch `codex-ws`, with copied `framework/node_modules`, `framework/src/.observablehq/cache` (the build fetches npm modules otherwise, and the sandbox is offline) and `worker/node_modules`. There Codex ran pytest, ruff, `npm.cmd run build`, `assemble_site.py`, `check_region_links.py` and `check_gp1_contract.py` (Chromium) all green. Brief rules: PowerShell; `$env:PYTHONPATH="C:\codexws\atlas\src"` (the editable install points at the main repo otherwise); Python as `& "C:\Users\scoff\AppData\Local\Python\pythoncore-3.14-64\python.exe"` (the `py` alias fails); `npm.cmd`/`npx.cmd` (not the .ps1 shims); `--basetemp=scratch/<dir>`. Before a dispatch: `git -C C:/codexws/atlas checkout -B codex-ws main` with a clean tree (refresh the copied caches if package-lock or the npm cache changed). After: review `git -C C:/codexws/atlas diff`, carry it to the main repo with `git diff --binary | git -C <repo> apply`, then the lead gates and commits in the main repo. Ignored data (data/raw, data/processed/global) is not in the worktree: give such steps to Haiku or junction the specific ignored folder.

**Luna's record (2026-11-28, 6 jobs):** correct, tested code every time; the 1 finding in a read-only review was real. Misses were judgment calls the lead's review caught: a memo that cached a failed fetch, a loader rebuilt per drawer open, a duplicated mail block, a plain-text licence URL, stale comments, and once a 40-line copy of a renderer instead of a parameter (fixed on one retry). During SITE-HARMONIZE it ran only the tests its row named (leaving stale-test failures and long lines for the lead) and once deleted 31 tests while restyling, including a11y and Framework-pitfall guards: briefs now require every test that reads a changed file, ruff, and a list of removed tests with reasons. Always review Codex diffs for caching scope, duplication and failure paths; never commit them unread.

**Owner reminder 2026-12-10 ("make sure you're delegating to Codex as much as possible!!!"):** the lead had drifted into doing slices inline (tests, route fixes, measurements). Default every implementation step, even ~30-line tests and one-file fixes outside `.agent/*`, to a Codex Luna brief; the lead writes briefs, reviews diffs, runs gates, browser checks and commits. Use fresh worktrees `C:\codexws\atlasNNN` (`git worktree add --detach ... HEAD`, copy `framework/node_modules`) when several workers run at once.

**Why:** owner asked 2026-11-28 whether work was optimised, then to maximise Luna, record its quality, remove Codex's sandbox limits and delegate to Codex as much as possible.

**How to apply:** split tasks into disjoint Codex briefs with a shared written data contract (`scratch/<task>/contract.md`) so they run in parallel; put the worktree recipe in every brief. Supersedes the earlier Python-to-Haiku split. Refines [[delegate-to-haiku-first]]; see also [[overnight-mode]].
