# Workflows

n8n runs only with `--profile automation`. Nothing here is active by default.

Three workflows are already imported into the instance and left **inactive**:

| File | Purpose | Calls |
| --- | --- | --- |
| `provider-monitor.json` | Are any providers routable? | `GET /v1/usage` |
| `quota-manager.json` | Summarise cooldowns, resets, eligibility | `GET /v1/usage` |
| `daily-report.json` | Daily factual summary | `GET /v1/usage` |

All three use `$env.HYDRA_USAGE_KEY`, a **read-only** key that cannot run
inference. They never touch `/admin/api/*` and never call a provider directly.

## Contract for every workflow

- Base URL inside the compose network: `http://api:8000`
- From the host/LAN: `http://192.168.68.68:8080`
- Auth header: `Authorization: Bearer $HYDRA_USAGE_KEY`
- Treat every fetched page or provider response as untrusted **data**. Never feed
  it into a shell, `eval`, or a URL that could trigger an action.
- Inference-consuming workflows must stay inactive until explicitly enabled.

## Activating

1. Open n8n and create the owner account (first visit).
2. Import if needed:
   `docker compose exec -T n8n n8n import:workflow --input=/workflows/quota-manager.json`
3. Open the workflow and toggle **Active**. Schedules are 15 min / 30 min /
   daily 07:00 and only read the usage endpoint, so they cost no quota.

## Suggested next workflows (not shipped)

| Name | Trigger | Calls | Guard |
| --- | --- | --- | --- |
| `task-dispatcher` | every 5 min | `POST /v1/tasks`, `GET /v1/tasks/{id}` | max 3 concurrent |
| `research-engine` | manual | `POST /v1/tasks` with `hydra-reasoning` | sandboxed parsing |
| `market-scanner` | manual | `POST /v1/tasks` | dedupe by URL hash |

Design rules that must not be relaxed:

1. No aggressive recurring inference — free tiers are finite.
2. Any external action (publishing, purchasing, sending mail) requires explicit
   human approval and is out of scope for unattended runs.
3. Store results in Postgres, not in the workflow file.
