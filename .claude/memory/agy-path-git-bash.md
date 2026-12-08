---
name: agy-path-git-bash
description: Antigravity agy CLI is not on the Git Bash PATH; call it by full path
metadata:
  type: reference
---

On the owner's Windows machine `agy` lives at `C:\Users\scoff\AppData\Local\agy\bin\agy.exe` (Git Bash:
`/c/Users/scoff/AppData/Local/agy/bin/agy.exe`) and is not on the Git Bash PATH, so a bare `agy` exits 127.
Working call: `$AGY -p "$(cat prompt.txt)" --model gemini-4-hydrogen-medium --effort medium --output-format json
--json-schema schema.json > out.json`, then check `status == "SUCCESS"` and read `structured_output`.
Related: [[route-workers-by-runtime]].
