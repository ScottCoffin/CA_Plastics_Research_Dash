---
name: ubuntu-machine
description: Since 2026-12-11 the project runs on an Ubuntu 24.04 laptop, not the Windows PC; Linux paths and Codex recipe that replace the Windows ones in CLAUDE.md and other memories
metadata:
  type: project
---

The owner moved the project from the Windows PC to an Ubuntu 24.04 laptop on 2026-12-11 and allowed installing anything it needs. `sudo` needs the owner's password, so agents install in user space.

- Python: `~/.venvs/atlas` (3.14, dev + ml extras, streamlit, playwright). `~/.local/bin/py` is a shim, so the documented `py -3.14 ...` commands work. `~/.venvs/atlas311` is 3.11, as in CI.
- Also in `~/.local/bin`: uv, gh, make, ffmpeg, claude. Node 24 comes from nvm. Agent shells may need `export PATH=~/.local/bin:$PATH`.
- Codex: `codex exec --sandbox workspace-write -m gpt-6-luna -C ~/codexws/atlasNNN - < brief.md`. The sandbox works here. Use bash in briefs (no PowerShell, no `.cmd`), Python `/home/raccoon/.venvs/atlas/bin/python` and `PYTHONPATH=<worktree>/src`. Worktrees live in `~/codexws/`; copy `framework/node_modules` in.
- Gate: `scratch/gate_linux.sh <clean worktree>` runs 3.14 and then CI parity (3.11 without node_modules).

**Why:** CLAUDE.md and older memories still describe `C:\codexws`, Rtools and PowerShell.
**How to apply:** on this machine, use these paths in place of the Windows ones. See [[route-workers-by-runtime]] and [[install-what-is-needed]].
