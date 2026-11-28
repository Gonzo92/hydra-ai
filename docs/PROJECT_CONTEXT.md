# HYDRA — project context

HYDRA is a private, multi-user AI assistant and zero-cost model gateway that runs
on the owner's own hardware. It aggregates free inference providers behind one
OpenAI-compatible endpoint and adds a persistent personal assistant on top:
conversations, local memory, background tasks, scheduled briefings and
deterministic "skills" that never spend LLM tokens.

The product is not a demo and not a hosted SaaS. It is a household deployment:
one Raspberry Pi, a handful of devices, no cloud dependency, no paid inference.

## Hardware and host

| Item | Value |
| --- | --- |
| Board | Raspberry Pi 5 rev 1.1, 8 GB RAM, 30 GB SD (btrfs) |
| OS | Arch-based Omarchy, headless (`multi-user.target`) |
| Kernel | 6.18.60-1-rpi |
| Hostname | `omarchy` on the LAN, `hydra` in the tailnet |
| LAN | 192.168.68.68 (Wi-Fi, independent power supply) |
| Tailnet | 100.125.123.116, MagicDNS `hydra.taild490a1.ts.net` |
| SSH | `ssh -i ~/.ssh/id_ed25519_rpi gonzo@192.168.68.68`, key-only |
| Repo on host | `/opt/hydra` (git HEAD `2c33ebe`; deployed code copied from `33e0b46`, provenance in `DEPLOY-STATE.md`; no remote) |

The Pi does not depend on the ASUS laptop for power or networking.

## Services (docker compose)

| Container | Role | Exposure |
| --- | --- | --- |
| `hydra-api` | FastAPI: gateway, assistant, admin API, skills | internal only (`:8000`) |
| `hydra-db` | PostgreSQL 16 | internal only |
| `hydra-litellm` | LiteLLM proxy used for provider plumbing | internal only |
| `hydra-web` | nginx: dashboard + SPA + TLS + reverse proxy | `:8080`, `:8443` |
| `hydra-mock` | Synthetic provider for failure tests | internal only |
| `hydra-n8n` | Automation engine | `:5678` (LAN) |

All containers use `unless-stopped`; Docker is enabled at boot.

## Application surfaces

| Surface | Path | Notes |
| --- | --- | --- |
| Admin dashboard | `/dashboard/` | argon2 session auth, provider/credential management |
| Assistant API | `/assistant/api/*` | session cookie or device cookie |
| OpenAI-compatible gateway | `/v1/*` | `HYDRA_API_KEY` bearer |
| Web app (SPA/PWA) | `/app/` | Obsidian design |
| n8n | `:5678` | workflows imported, inference schedules inactive |

Remote access is Tailscale Serve only, and only three paths are exposed:
`/app`, `/assistant/api`, `/admin/api`. The gateway, `/health` and the dashboard
return 404 over the tailnet. Funnel is off, there is no port forwarding.

## Backend layout (`api/app/`)

| Module | Responsibility |
| --- | --- |
| `main.py` | FastAPI app, lifespan, migrations, admin API mount |
| `registry.py` | provider/model registry, pricing + free-tier evidence |
| `quota.py` | RPM/RPD/TPM/TPD accounting, reservations, cooldowns |
| `orchestrator.py` | alias resolution, capability routing, failover, SSE |
| `assistant.py` | conversations, memory, tools, tasks, onboarding routes |
| `web.py` | search + page extraction with SSRF guards |
| `skills.py` | skill registry, Railway (PKP PLK) skill, briefing config |
| `devices.py` | device credentials, pairing codes, onboarding origin rules |
| `auth.py` | sessions, admin/user roles, argon2 |
| `embeddings.py` | local FastEmbed multilingual MiniLM (384 dims) |
| `reporting.py` | usage/capacity payloads for dashboard and bootstrap |
| `notify.py` | notification records + Web Push subscriptions |
| `tasks.py` | persistent task queue and worker |

## Data model (PostgreSQL)

Everything user-scoped carries `owner_id` and every query filters by it:
conversations, messages, memories, tasks, preferences, usage, notifications,
devices, skill secrets.

Memory categories: episodic, semantic, behavioral, decision, project, procedural.
Corrections supersede the old row (`status='superseded'`, `superseded_by`) and
never overwrite history.

## Identity

- Passwordless profile creation on the household LAN, or anywhere with a
  one-time pairing code.
- Device credential = random 32-byte token, stored as SHA-256 hash, delivered as
  an HttpOnly cookie. No fingerprinting, no IP binding, no username matching.
- Devices are revocable; all devices of one profile share the same data.
- Administrator identity is a separate password session and cannot be obtained
  by pairing.

## Cost policy

Runtime inference budget is 0 PLN. A provider is routable only when it is
`FREE_VERIFIED`: official zero price **and** a successful live request. Account
plan, catalog price and effective cost are tracked separately. Anything with
uncertain pricing fails closed and is not routed.

Current routable fabric: OpenRouter `:free` models, Gemini free tier,
Pollinations (anonymous tier) and Groq Free (console-verified quotas). Mistral,
Cohere, Cloudflare and LLM7 are blocked for cost or eligibility reasons.

## Constraints that must not be broken

1. No paid inference, no paid fallback, no automatic billing.
2. No external embedding service; embeddings stay local.
3. No public exposure: LAN + tailnet only.
4. Secrets never in git, never in API responses, never in logs.
5. Do not fabricate data: no invented quotas, trains, sources or progress.
6. Never reset or delete production data.
7. Preserve the Obsidian visual language in every client.
