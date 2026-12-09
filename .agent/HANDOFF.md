# Handoff — 2026-12-09 (late) — National funding live, parent-region access ready

## In progress

- REGION-CAREER batch 6 (after the 00:00 UTC credit reset): mexico, pakistan, thailand (Pages), iran, turkiye, poland, about 4,160 credits. 184 of 208 regions complete. Due counts: `py -3.14 scratch/dec08_career_due.py scratch/career_due_<date>.json`.

## Done this session (2026-12-09)

- FUND-GLOBAL:
  - Slice 4E: weekly national awards job, with a review hold.
  - Slice 4F: older rows carry forward, and a backfill dispatch was added.
  - Slice 5a: awards section on `/funding`.
  - Live runs:
    - Incremental run 48416067090: 130 rows.
    - Backfill run 48418382150: 721 published, 367 held, 483 queued for owner review (H87, issue #24).
  - The local national tables cover every pending row.
- GLOBAL-CLOUD-REFRESH:
  - Cold recovery 48405772864: build and checks green in 95 min. `publish_plan` needs the H86 R2 secrets.
  - The real Codex Sol review of slice 3 found 2 high and 4 medium findings, all fixed (ab926bb8a).
- AMB-PARENT-REGION:
  - Contract: `docs/AMB_PARENT_REGION_CONTRACT.md`.
  - Worker slices by Codex Sol (457 Vitest) and the workspace chip by Luna, in 7b1105714.
  - Not deployed: owner H88.
- SEO: page titles name the brand once on all pages (6928453f9, live).
- LESSON: `~/.codex/config.toml` defaults to `gpt-6-luna`. Name Sol with `-m gpt-6-sol`, and check the `model:` line in each log.

## State of the repo

- Codex worktrees: `C:\codexws\atlas69`, `atlas72` and `atlas75` hold sandbox leftovers that cannot be deleted. Use a fresh `git worktree add --detach` per dispatch.
- The owner's local edits to `AGENTS.md` and `CLAUDE.md` stay out of commits. CLAUDE.md still calls Sol the config default; leave that to the owner.

## Next task

1. REGION-CAREER batch 6 (see In progress). Check `/rate-limit` first and leave about half the day for CI.
2. After H86: the slice 3 live shadow trial. Plan, then baseline, then replay with 0 PUTs. Then FUND-GLOBAL 5b (United States funding module on R2, with a weekly refresh).
3. After H88: deploy the Worker (`env -u CLOUDFLARE_API_TOKEN -u CLOUDFLARE_ACCOUNT_ID npx wrangler deploy` from `worker/`). Then run a live smoke with a California test member. If the owner says "H88 nav", also set the registry parent `california -> united-states` and rebuild the routes.
4. After H87: commit the owner's decisions in `curation/grant_relevance.csv`. The next weekly run publishes them.

## Gotchas

- In heredocs, Python string escapes (`\n`, `\u00b7`) get mangled. Write the edit script with the Write tool, or use Edit.
- The safety check blocks a heredoc containing `$${` or backticks; write the script to a file instead.
- The full gate's `test_scope_preview` fails only with an out-of-tree `--basetemp` (known).

## Needs owner input

- H86 (R2 Actions secrets), H87 (483 award reviews), H88 (parent-region deploy), H39, H28, H42, optional H58. Optional: delete the Buttondown list and the `BUTTONDOWN_API_KEY` secret.
