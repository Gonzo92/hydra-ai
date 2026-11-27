# Public architecture — from private instance to distributable source

HYDRA runs today as one private instance on the owner's Raspberry Pi. The goal is
to publish the same codebase as a self-hosted product without leaking the private
deployment. This document records the boundary and the extension points.

## 1. What must never ship with the source

| Item | Where it lives now | Rule |
| --- | --- | --- |
| `.env` (provider keys, secrets, admin hash) | `/opt/hydra/.env` | gitignored, never in a release archive |
| `secrets/` (Fernet key, backup key, admin password) | `/opt/hydra/secrets` | gitignored |
| `certs/` (TLS material) | `/opt/hydra/certs` | gitignored |
| `data/`, `backups/` | host only | gitignored |
| Personal routes, briefing times, skill configs | PostgreSQL | never in fixtures or docs |
| Tailnet name, LAN IP, SSH key path | docs / examples | examples use placeholders |

The repository already enforces this with `.gitignore`; a release archive must be
built from `git archive`, never from the working directory.

## 2. Configuration surface for another operator

Everything instance-specific is configuration, not code:

| Concern | Mechanism |
| --- | --- |
| Public base URL | `WEB_BIND`, `WEB_PORT`, `WEB_TLS_PORT`; TLS via mounted cert or Tailscale Serve |
| Database | `POSTGRES_*`, `DATABASE_URL` |
| Providers (BYOK) | dashboard → Credentials, encrypted per provider; registry holds pricing/evidence |
| Local models | LiteLLM `model_list` accepts an OpenAI-compatible local endpoint (Ollama/llama.cpp); the orchestrator only needs `/v1/chat/completions` and `/v1/models` |
| Gateway key | `HYDRA_API_KEY` (rotatable, scoped usage key `HYDRA_USAGE_KEY`) |
| Admin identity | `HYDRA_ADMIN_PASSWORD` seeds the first admin; afterwards managed in-app |
| Zero-cost policy | `HYDRA_STRICT_ZERO_COST`, registry evidence; paid providers stay blocked by default |

Nothing in `api/app/*.py` contains a personal hostname, LAN address or token. The
Android client ships with an empty server field.

## 3. Onboarding models

| Mode | Who | Mechanism |
| --- | --- | --- |
| LAN | household | code-less profile creation, gated by the admin switch |
| Invitation | remote | `INV-…` single-use code, always role `user` |
| Pairing | existing profile | 8-character single-use code, attaches a device |
| Admin | operator | password session, never a device credential |

A new deployment starts with one admin (from the env seed) and no other profile.

## 4. Extension points

These are seams, not promises. Each is isolated so a fork can fill it without
touching routing or storage.

| Capability | Where it plugs in | Today |
| --- | --- | --- |
| Voice conversations | Android client + `/assistant/api/conversations/{id}/messages` with an audio attachment | not implemented; STT quotas already tracked (Groq Whisper) |
| Speech recognition | `orchestrator` capability `stt`, provider registry `capabilities.stt` | models registered, endpoint not exposed |
| TTS | new action in the automation skill registry + client playback | not implemented |
| Image generation | new provider capability `image` + `/v1/images` passthrough | not implemented |
| Android widgets | read-only calls to `/bootstrap`, `/automations`, `/briefings` | endpoints ready |
| Native notifications | `notify.py` already stores+pushes; client needs an FCM/UnifiedPush channel | in-app only |
| External integrations | `skills.py` registry (`REGISTRY`) + `automations.SKILLS` | Railway, web watch, news digest, reminders |

Adding a skill means: a callable in the registry, a schema for the LLM, an entry
in `automations.SKILLS` with typed arguments, and a test. No shell, no generated
code, no arbitrary HTTP beyond the SSRF-guarded `web` module.

## 5. Local AI

The gateway is OpenAI-compatible end to end. Pointing `hydra-auto` at a local
model means adding one provider entry whose base URL is `http://host.docker.internal:11434/v1`
(Ollama) and marking it `FREE_VERIFIED` only if it really costs nothing. The
assistant, memory and automations do not care which model answers; embeddings
already run locally.

## 6. Open-source readiness checklist

- [x] No personal hosts, LAN IPs or tokens in tracked files
- [x] Secrets, certs, data and backups ignored by git
- [x] Zero-cost policy is the default, paid providers blocked
- [x] Multi-instance: onboarding, invitations, registration switch
- [x] Deterministic skills and automations with closed registries
- [x] Documented API contract (`/onboarding/status` advertises version + features)
- [ ] Licence, contribution guide, issue templates
- [ ] Migration guide from a private instance to a fresh one
- [ ] Publish — explicitly deferred by the owner
