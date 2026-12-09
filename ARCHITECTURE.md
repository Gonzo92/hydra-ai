# Architecture

<p align="center">
  <img src="docs/img/architecture.svg" alt="HYDRA architecture diagram" width="900" />
</p>

## Components

| Component | Role | Runs on |
| --- | --- | --- |
| `nginx` | TLS termination, static files, reverse proxy | host |
| `api` | FastAPI orchestrator: auth, routing, policy, assistant, admin | host (container or PRoot) |
| `db` | PostgreSQL: users, devices, conversations, ledger, quota, keys | host (container or Termux) |
| `litellm` | Optional OpenAI compatibility layer | Linux host only |
| `mock` | Deterministic provider for tests and CI | Linux host only |
| `n8n` | Automation, opt-in | Linux host only |
| `webapp` | Installable PWA: onboarding, chat, settings | served by nginx |
| `dashboard` | Static admin panel | served by nginx |
| Android client | Native client and remote control | phone |

## Request path

```mermaid
sequenceDiagram
    participant C as Client
    participant N as nginx
    participant A as HYDRA API
    participant P as Policy engine
    participant D as PostgreSQL
    participant M as Free provider

    C->>N: POST /v1/chat/completions
    N->>A: proxy (no buffering)
    A->>A: authenticate bearer key
    A->>A: resolve alias (hydra-auto -> capability)
    A->>D: load registry, cooldowns, quota
    A->>P: filter eligible providers
    P-->>A: ordered candidates
    A->>M: HTTPS request
    M-->>A: stream
    A-->>C: SSE stream
    A->>D: log attempt, update quota
```

Rules applied in order:

1. Authenticate the caller. Device credentials work for `/assistant/api/*`,
   bearer keys for `/v1/*`, and an admin session for `/admin/api/*`.
2. Resolve the model name. `hydra-<capability>` maps to a capability;
   `provider/model` selects an exact model.
3. Filter the registry. A provider is routable only if it is `FREE_VERIFIED`,
   guarantees zero cost, needs no payment method, has explicit zero pricing,
   is not in cooldown, and has a key when required. A local model
   (`registry/local.yaml`, status `LOCAL`) is opt-in and skips the free-price
   check; its cost is electricity, and it is unavailable when the machine is off.
   Paid cloud providers are not part of this default filter; they are a separate
   opt-in path (see the roadmap), so a fallback can never land on a bill.
4. Order candidates by error streak, then observed latency.
5. Call the best candidate. On 429, 5xx or timeout, put it in cooldown and try
   the next one.
6. Record the attempt in `request_log` and consumption in `quota_window`.
   Values reported by the provider are marked `provider`; local counts are
   `estimated`; missing values stay `unknown` and are never invented.

If no candidate is eligible, a synchronous request returns `503
hydra_no_capacity`. Background tasks stay queued and retry with exponential
backoff.

## Why providers are called directly

LiteLLM is a good adapter layer, but its model list is fixed at process start.
HYDRA stores provider keys encrypted in PostgreSQL and reloads them without a
restart, so the orchestrator calls OpenAI-compatible endpoints itself by
default. LiteLLM remains available behind `HYDRA_EXECUTION=litellm` for
compatibility; both paths see the same zero-cost filtered model set.

## Data model

The schema lives in `api/app/schema.sql`. The main groups:

- **Identity**: users, profiles, devices, invite codes, sessions.
- **Conversation**: conversations, messages, attachments, memory.
- **Operations**: request log, provider cooldowns, quota windows and snapshots.
- **Automation**: tasks, automations, their runs.
- **Configuration**: providers and models are file-based in `registry/`;
  provider keys and runtime switches are in the database.

## Host variants

```text
Linux host                          Android host (Pocket)
-----------                         ---------------------
docker compose                      Termux
├── nginx                           ├── postgres (Termux binary)
├── api (python:3.12-slim)          ├── runit service "postgres"
├── db (postgres:16-alpine)         └── runit service "hydra"
├── litellm                             └── PRoot Debian 12
├── mock                                    ├── uvicorn (api)
└── n8n (optional)                          └── nginx
```

The application code is identical. The difference is the startup layer:
Compose and health checks on Linux, runit plus a supervisor script on Android.

## Client

The Android client is a thin, opinionated front end:

- stores one host profile and a device credential;
- streams replies over SSE;
- polls `GET /assistant/api/host` for the command center snapshot;
- keeps a local cache so the last known state stays visible when the host is
  offline, clearly marked with its timestamp.

The web client uses the same `/assistant/api/*` endpoints and works as an
installable PWA.

## Design constraints

- **Single source of policy.** Zero-cost filtering happens in one module, not in
  every caller.
- **No hidden fallbacks.** If free capacity is gone, the answer is an explicit
  error, not a paid model.
- **No invented numbers.** Quota and usage expose provenance and `null`.
- **Reversible operations.** Deploy, backup and restore are scripts with
  documented steps.
