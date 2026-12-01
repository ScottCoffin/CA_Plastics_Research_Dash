# GitHub Actions configuration

## Secrets

- `OPENALEX_API_KEY`
- `ALERTS_UPLOAD_SECRET` (weekly research-update upload; the same value is the Worker secret of that name)

## Worker secrets (Cloudflare, `plastiverse-ambassadors`)

Research updates add `ALERTS_HASH_KEY` and `ALERTS_UPLOAD_SECRET`. Values never go in the repo.

## Variables

- `ENABLE_DATA_COMMITS`
- `OPENALEX_MAX_CREDITS` (optional per-run budget ceiling)
- `OPENALEX_MAX_COST_USD` (optional per-run dollar ceiling)

See [SECURITY.md](SECURITY.md) for the rotation runbook and incident steps.
