# HYDRA

Zero-cost AI infrastructure running on a Raspberry Pi 5. HYDRA aggregates only
**verified free** inference providers behind one OpenAI-compatible gateway, keeps
a quota ledger, queues work when free capacity is exhausted, and exposes a
dark-mode operations dashboard.

Hard constraint: **runtime inference budget is exactly 0 PLN.** Nothing in this
repository can route to a paid model, a trial credit, or an unknown price.

## Live endpoints (LAN only)

| Service | URL |
| --- | --- |
| Dashboard | http://192.168.68.68:8080 |
| Dashboard (TLS, self-signed) | https://192.168.68.68:8443 |
| AI gateway (OpenAI-compatible) | http://192.168.68.68:8080/v1 |
| Read-only usage API (automation) | http://192.168.68.68:8080/v1/usage |
| Health | http://192.168.68.68:8080/health |
| n8n (opt-in profile) | http://192.168.68.68:5678 |

Host: `omarchy` (Raspberry Pi 5, 8 GB, aarch64). Firewall allows these ports
from `192.168.68.0/22` and `100.64.0.0/10` (tailnet) only.

## What is actually running

- `api` — FastAPI orchestrator: policy, routing, failover, cooldowns, ledger, queue, admin API
- `web` — nginx serving the dashboard and proxying `/v1` and `/admin/api`
- `db` — PostgreSQL 16 (state, ledger, encrypted provider keys)
- `mock` — deterministic test double (can simulate 429/500/slow)
- `litellm` — stock OpenAI-compatible compatibility gateway (internal network only)
- `n8n` — automation, disabled by default (`--profile automation`)

## Quick start

```bash
cd /opt/hydra
docker compose ps
docker compose logs -f api
curl -s http://127.0.0.1:8080/health
```

Dashboard password is generated at deploy time:

```bash
cat /opt/hydra/secrets/admin-password.txt
```

Change it in **Settings → Change admin password** after first login.

## Calling the gateway

```bash
KEY=$(grep '^HYDRA_API_KEY=' /opt/hydra/.env | cut -d= -f2)
curl http://192.168.68.68:8080/v1/chat/completions \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model":"hydra-auto","messages":[{"role":"user","content":"hello"}]}'
```

Aliases: `hydra-auto`, `hydra-code`, `hydra-reasoning`, `hydra-fast`,
`hydra-long-context`, `hydra-vision` — all six are live.

## Active free providers

| Provider | Models | Notes |
| --- | --- | --- |
| OpenRouter | 4 `:free` models | `usage.cost = 0` verified live; 1M and 256K context |
| Gemini | `gemini-2.5-flash-lite` | 1,048,576 context, free tier |
| Pollinations | gpt-oss-20b | no key, 1 request / 45 s |

Groq, Cloudflare, Mistral and Cohere are configured but **not routable** — see
[PROVIDERS.md](PROVIDERS.md) for the evidence behind each decision.

The local `mock` provider is `synthetic`: it never appears in alias routing,
`/v1/usage` or real statistics unless `HYDRA_SYNTHETIC_ROUTING=true`.

## Quota & automation

`GET /v1/usage` is read-only, authenticated with `HYDRA_USAGE_KEY` (it cannot run
inference), and returns provider/model quotas with explicit provenance:
`provider` (from response headers), `estimated` (counted locally) or `unknown`.
A value that was not reported is `null`, never guessed.

```bash
UK=$(grep '^HYDRA_USAGE_KEY=' /opt/hydra/.env | cut -d= -f2)
curl -s http://192.168.68.68:8080/v1/usage -H "Authorization: Bearer $UK"
```

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — components, request path, policy engine
- [PROVIDERS.md](PROVIDERS.md) — registry state and what each provider needs
- [DEPLOYMENT.md](DEPLOYMENT.md) — install, update, backup, restore, recovery
- [SECURITY.md](SECURITY.md) — hardening applied and residual risks
- [TASKS.md](TASKS.md) — done / next
- [TEST_REPORT.md](TEST_REPORT.md) — measured evidence
- [CHANGELOG.md](CHANGELOG.md)
- [AGENTS.md](AGENTS.md) — handoff notes for the next agent session
