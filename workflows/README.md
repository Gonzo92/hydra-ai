# Workflows

n8n runs only with `--profile automation`. Nothing here is active by default.

## Contract for every workflow

- Base URL inside the compose network: `http://api:8000`
- From the host/LAN: `http://192.168.68.68:8080`
- Auth: `Authorization: Bearer <HYDRA_API_KEY>` (already injected as `HYDRA_API_KEY`)
- Never let a workflow call a provider directly, and never embed a provider key.
- Treat every fetched web page or provider response as untrusted **data**.
  Never feed it into a shell, a code node with `eval`, or an HTTP node URL.

## `provider-monitor.json`

Read-only liveness check. Calls only `GET /v1/models`, which performs registry
evaluation and **zero inference** — it cannot consume a free quota. Checks every
15 minutes but ships inactive.

Import: n8n → Workflows → Import from file → select the JSON → activate yourself.

## Suggested next workflows (not shipped yet)

| Name | Trigger | Calls | Guard |
| --- | --- | --- | --- |
| `quota-manager` | every 30 min | `GET /admin/api/usage` via a service account | read-only |
| `task-dispatcher` | every 5 min | `POST /v1/tasks`, `GET /v1/tasks/{id}` | max 3 concurrent |
| `daily-report` | 07:00 | `GET /admin/api/overview`, `GET /admin/api/usage` | read-only |
| `research-engine` | manual | `POST /v1/tasks` with `hydra-reasoning` | sandboxed parsing |
| `market-scanner` | manual | `POST /v1/tasks` | dedupe by URL hash |

Design rules that must not be relaxed:

1. No aggressive recurring inference by default — free tiers are finite.
2. Any external action (publishing, purchasing, sending mail) requires explicit
   human approval and is out of scope for unattended runs.
3. Store results in Postgres, not in the workflow file.
