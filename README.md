<div align="center">

<img src="docs/img/logo.svg" alt="HYDRA logo: one hub with four provider connections" width="104" />

# HYDRA

**A self-hosted AI hub on hardware you already own.**

Free AI for everyday tasks, running on hardware you already own. Free tiers first (Groq, Google AI Studio, OpenRouter `:free`, Pollinations), your own local model if you have a spare computer, and a paid API only if you choose one. Not tied to one vendor: any OpenAI-compatible provider works. Your phone can be the remote, or the hub itself.

[![Status](https://img.shields.io/badge/status-developer%20preview-orange)](#status)
[![Website](https://img.shields.io/badge/website-live-2ea44f)](https://gonzo92.github.io/hydra-ai/)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](api/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](api/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%7C%2018-4169E1?logo=postgresql&logoColor=white)](docker-compose.yml)
[![Kotlin](https://img.shields.io/badge/Kotlin-Jetpack%20Compose-7F52FF?logo=kotlin&logoColor=white)](android/)
[![Platforms](https://img.shields.io/badge/host-Linux%20%7C%20Android-2ea44f)](#architecture)
[![Pricing](https://img.shields.io/badge/pricing-free%20first-2ea44f)](#free-first-not-free-only)
[![Card](https://img.shields.io/badge/credit%20card-not%20required-2ea44f)](#free-ai-for-everyday-things)
[![Providers](https://img.shields.io/badge/providers-Groq%20%7C%20Google%20%7C%20OpenRouter%20%7C%20local%20%7C%20paid%20opt--in-8957e5)](#free-first-not-free-only)

<img src="docs/img/hosts-and-providers.svg" alt="Any host, any provider: a Raspberry Pi, an Android phone and a laptop run the same HYDRA gateway, which talks to free cloud providers, paid APIs you add yourself, or your own local model" width="900" />

<img src="docs/img/hub.png" alt="HYDRA command center on Android" width="280" />

</div>

---

## What is HYDRA?

HYDRA turns a small always-on computer into a private AI assistant. It runs the
server, the database and a model gateway on a Raspberry Pi, a home server, a
laptop, or an Android phone through Termux.

**Your phone can be either end.** Installed with Termux it is a full host, the
same backend as the Pi, with the database, the gateway and the admin panel
running on the phone itself. Installed as the Android app it is the remote.
Both roles can live on one phone: the hub in Termux, the client app on top,
and your phone is then a complete, pocket-sized AI hub.

| Hardware you have | What it can run |
| --- | --- |
| Raspberry Pi, mini PC, laptop, desktop | Host (Docker Compose) |
| Android phone | Host (Termux, no root) **and** remote (Android app) |
| Tablet or any browser | Remote (PWA) |

It is not a thin wrapper around one vendor. HYDRA keeps a registry of model
providers, verifies which ones are genuinely free, and routes each request to
the best healthy one. Point it at a local model on your own hardware and that
machine joins the same list, with no key and no quota. Add a paid API with your
own key when you want more headroom: it is opt-in, and HYDRA never upgrades to
it on its own. Every key stays on your hardware. No cloud account for the core,
no surprise per-token bill, no vendor lock-in.

## Free AI for everyday things

HYDRA is for the person who wants a capable assistant without another
subscription. Rewrite an email, summarise a long article, translate a
paragraph, plan a weekend, set a reminder, ask for a morning brief: the kind of
small daily jobs where a paid plan is hard to justify.

- **No card, no trial clock.** The default route only uses providers whose free
  tier is really free. Nothing expires after 14 days and nothing bills you when
  a limit is reached.
- **Free keys you probably already qualify for.** Groq, Google AI Studio,
  OpenRouter's `:free` models and Pollinations all have free tiers; the admin
  panel holds the keys, encrypted on your host.
- **Or no cloud at all.** A small local model (Ollama, LM Studio, llama.cpp) on
  the same machine or another PC in your network costs only electricity.
- **One chat for everything.** The PWA and the Android app use the same host, so
  the same conversation is there on your phone, tablet and laptop.

If you later want a bigger model for a hard task, you can add a paid API with
your own key. It stays opt-in and is never used behind your back.

## Why it exists

- **Your hardware, your data.** Conversations, keys and usage live in your own
  PostgreSQL, not in someone else's dashboard.
- **Free first, not free only.** The default policy routes only to free tiers
  and never falls back to a paid model behind your back. Paid APIs stay an
  explicit opt-in, local models cost only electricity.
- **One endpoint for everything.** Any OpenAI-compatible client (OpenCode, a
  script, n8n, the bundled app) talks to `POST /v1/chat/completions`.
- **Portable host.** The same backend runs in Docker on Linux (a Pi, a laptop or a
  PC) and in Termux on Android. Only the startup layer differs, not the code.

## Who it is for

- Anyone who wants free AI for simple daily tasks and does not want to pay per
  token or subscribe.
- People with a spare Raspberry Pi, mini PC, old laptop or old flagship phone
  that can stay on at home.
- Privacy-minded users who would rather keep conversations on their own disk.
- Developers who want one local gateway in front of several providers, free or
  paid.

## Features

| Area | What you get |
| --- | --- |
| **Everyday use** | Email drafts, summaries, translation, trip planning, reminders, morning brief, quick research |
| **Gateway** | One `/v1` endpoint that speaks the OpenAI API (the protocol most clients already use), streaming, model aliases (`hydra-auto`, `hydra-code`, `hydra-reasoning`, `hydra-fast`, `hydra-long-context`, `hydra-vision`, plus `hydra-paid` when explicitly enabled) |
| **Routing** | Health checks, per-provider cooldowns, error-streak ordering, automatic failover between free providers |
| **Free first** | By default only `FREE_VERIFIED` providers with proven zero pricing; unknown plan or overage fails closed |
| **Paid APIs** | Opt-in with `HYDRA_STRICT_ZERO_COST=false`: your own key, known per-token price, explicit model pin or `hydra-paid`; never `hydra-auto`, never a fallback, never an unpinned background job |
| **Local models** | Optional Ollama, LM Studio or llama.cpp endpoint on your own hardware or LAN; no key, no quota |
| **Assistant** | Conversations, Markdown, history, background tasks, memory, skills, automations |
| **From the chat** | Schedules, reminders, page watch, news digests, background research, approved n8n workflows |
| **Voice & media** | Speech-to-text, voice replies, image upload, push notifications |
| **Multi-user** | Invite codes, paired devices, per-user profiles, roles |
| **Command center** | Live host snapshot in the app: services, queue, usage, latency, phone battery and storage |
| **Admin panel** | Providers, models, quotas, requests, queue, system health, settings, enrollment, devices |
| **PWA + Android** | Installable web app and a native Kotlin/Compose client |
| **Languages** | English by default, Polish optional in Settings |

## How it fits together

<p align="center">
  <img src="docs/img/architecture.svg" alt="A phone and a laptop are the clients; the host can be a Raspberry Pi, a mini PC, a phone or a laptop; it talks to free providers on the internet, and keys stay in your network" width="900" />
</p>

## What you can build from the chat

<p align="center">
  <img src="docs/img/from-chat.svg" alt="You describe a schedule in chat; HYDRA proposes an automation; you approve it; the host runs it and reports the result in chat" width="900" />
</p>

Say what you want in plain language and HYDRA turns it into a proposal: a
reminder, a page watch, a news digest, a recurring task. The proposal is
validated, shown with its schedule, and runs only after you approve it. Runs
continue on the host while your phone is off, and every run is logged.

The same chat can start a background research task or list and run an approved
n8n workflow. Nothing executes generated code or shell commands; scheduled jobs
call a fixed list of skills.

## What happens to one prompt

<p align="center">
  <img src="docs/img/request-flow.svg" alt="Six steps from a message to a streamed answer, with an explicit no-capacity branch" width="900" />
</p>

## Three hosts, two install paths

<p align="center">
  <img src="docs/img/deployment.svg" alt="Docker Compose on a Raspberry Pi, laptop or PC, and Termux with PRoot and runit on an Android phone, run the same backend" width="900" />
</p>

The request path in short: `nginx` terminates TLS and proxies `/assistant/api/*`,
`/admin/api/*` and `/v1/*` to the FastAPI orchestrator. The orchestrator
authenticates the caller, resolves the model alias, filters the registry by the
free-first policy, tries candidates in order and records every attempt.

Full details: [ARCHITECTURE.md](ARCHITECTURE.md).

## Tech stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.12, FastAPI, Uvicorn, psycopg 3, httpx |
| Data | PostgreSQL 16 (Linux host) or 18 (Pocket), SQL schema in `api/app/schema.sql` |
| Gateway | Direct provider calls by default; LiteLLM as an optional compatibility path |
| Frontend | Vanilla HTML/CSS/JS PWA, no build step |
| Admin | Static dashboard served by nginx |
| Android | Kotlin, Jetpack Compose, OkHttp, Material 3, minSdk 26 |
| Pocket host | Termux, proot-distro (Debian 12), runit, nginx, PostgreSQL |
| Edge | nginx, self-signed TLS or certificate pinning, Tailscale optional |
| Orchestration | Docker Compose (Linux), shell + runit (Android) |
| Automation | n8n, opt-in profile |

## Repository layout

```text
hydra/
├── api/            FastAPI gateway, assistant, admin API, schema, tests
├── android/        Kotlin/Compose client (net.hydra.assistant)
├── dashboard/      Static admin panel
├── webapp/         Installable PWA for chat and onboarding
├── nginx/          TLS front end and location rules
├── registry/       Provider and model definitions (YAML)
├── pocket/         Android/Termux host: installer, services, nginx
├── scripts/        Deploy, backup, restore, probes, benchmarks
└── docs/           Architecture, install guides and diagrams
```

## Quick start

### 1. Linux host (Raspberry Pi, laptop or PC)

Requirements: Raspberry Pi 5 (8 GB recommended) or any x86/arm64 Linux,
64-bit OS, Docker with Compose v2, about 14 GB free.

```bash
git clone https://github.com/Gonzo92/hydra-ai.git hydra
cd hydra
sudo -v && bash scripts/deploy.sh     # generates .env, secrets, TLS, starts stack
cat secrets/admin-password.txt        # first admin login
curl -k https://127.0.0.1:8443/healthz
```

Open `https://<host>:8443/app/` for the assistant and
`https://<host>:8443/` for the admin panel.

### 2. Android host (Termux)

Requirements: Android 12+, Termux, Termux:Boot, Termux:API, about 3 GB free,
no root.

```bash
pkg update && pkg install proot-distro postgresql openssh
git clone https://github.com/Gonzo92/hydra-ai.git ~/hydra && cd ~/hydra
bash pocket/install.sh
bash pocket/start.sh
curl -k https://127.0.0.1:8443/healthz
```

Autostart is handled by `~/.termux/boot/hydra.sh`.

### 3. Android client

Requirements: Android 8.0+ (API 26), arm64 phone.

```bash
cd android
./gradlew assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

In the app: enter the host address (for example
`https://100.x.y.z:8443` over Tailscale), then pair with an invite code from
the admin panel. For a self-signed certificate, pin its SHA-256 fingerprint or,
for local testing only, disable verification.

Full instructions, upgrades and troubleshooting: [INSTALL.md](INSTALL.md).

## Configuration

Copy `.env.example` to `.env` (the deploy script does it for you). The important
switches:

| Variable | Default | Meaning |
| --- | --- | --- |
| `HYDRA_STRICT_ZERO_COST` | `true` | Keep the default free-only route; unknown pricing and every `PAID` provider are refused. Set `false` to allow an explicit paid opt-in (pinned model or `hydra-paid`). |
| `HYDRA_ALLOW_RESTRICTED_TERMS` | `false` | Keep providers whose terms restrict commercial use out |
| `HYDRA_EXECUTION` | `direct` | `direct` calls providers; `litellm` routes through LiteLLM |
| `HYDRA_SYNTHETIC_ROUTING` | `false` | Let the mock provider join real routing (tests only) |
| `WEB_PORT` / `WEB_TLS_PORT` | `8080` / `8443` | HTTP and HTTPS ports |
| `HYDRA_DEDUPE_WINDOW` | `30` | Duplicate request window in seconds |

Provider keys are entered in the admin panel and stored encrypted in
PostgreSQL. They are never written to the repository. A local model is enabled
separately in `registry/local.yaml` (base URL, model name), not in `.env`.

## Calling the gateway

```bash
KEY=$(grep '^HYDRA_API_KEY=' .env | cut -d= -f2)

curl -s https://<host>:8443/v1/chat/completions \
  -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "hydra-auto",
    "messages": [{"role": "user", "content": "Explain SSH in one sentence."}]
  }'
```

Read-only quota data lives at `GET /v1/usage` and needs `HYDRA_USAGE_KEY`; it
cannot run inference.

## Free first, not free only

Out of the box, a provider can serve traffic only when **all** of these are
true:

- status is `FREE_VERIFIED`;
- `zero_cost_guaranteed` is true;
- the account needs no payment method;
- model pricing is explicitly `0 / 0`;
- the provider is not in cooldown and has a key if one is required.

<p align="center">
  <img src="docs/img/zero-cost-gate.svg" alt="The default gate: four checks, free providers pass, paid and trial ones stay out, and nothing falls back to a paid model" width="900" />
</p>

If nothing qualifies, a synchronous request returns `503 hydra_no_capacity`
with the reason per provider. Background jobs stay queued and retry with
backoff. A "free" label alone is never enough, and catalog prices are never
rewritten to make a model look free. That is the default a fresh install runs,
and it is why HYDRA cannot burn your credit card by accident.

**The project is not closed to paid models.** A paid API with your own key is an
explicit opt-in. Set `HYDRA_STRICT_ZERO_COST=false`, register the provider with
status `PAID` and known input/output prices per 1M tokens, then pin its model
(`provider/model`) or call the `hydra-paid` alias. A paid model never joins
`hydra-auto`, is never used as a fallback when free capacity runs out, and is
never chosen by an unpinned background job. Unknown or zero pricing is still
refused, and an empty free pool still returns `503 hydra_no_capacity` instead of
silently charging you. The admin panel shows the price per 1M tokens and a
"paid, charged per token" marker; `request_log.cost_usd` keeps an estimate
whenever the provider reports usage. See [docs/PAID-PROVIDERS.md](docs/PAID-PROVIDERS.md).

A local model is the other exception, and it is not a cloud provider: it is
opt-in in `registry/local.yaml`, has no price and no quota, and costs only
electricity. When that machine is off, HYDRA reports it as unavailable and
falls back to the free cloud providers.

## Security notes

- Bind the host to your LAN and/or Tailscale only. The default firewall
  assumption is a private network, not the public internet.
- The shipped TLS certificate is self-signed. Use certificate pinning in the
  Android client, or put a proper certificate with a matching SAN in front.
- Admin access is password based (argon2) and separate from device credentials.
- Provider keys are encrypted at rest with `HYDRA_SECRET_KEY`. Back that key up
  separately; losing it means re-entering every provider key.
- See [SECURITY.md](SECURITY.md) for the threat model and residual risks.

## Status

**Developer preview.** The core is working end to end: two hosts, a real
Android client, streaming chat, admin panel, multi-user pairing and a verified
zero-cost routing policy. It is not yet a hardened public product.

| Area | State |
| --- | --- |
| Linux host (Docker Compose) | Working |
| Android/Termux host | Working |
| Android client | Working, English + Polish |
| Admin panel | Working core; device and invite pages are next |
| TLS | Self-signed; pinning supported, CA-signed cert recommended |
| Automated test suite | Present for API and Android units; live E2E run manually |

See [docs/ROADMAP.md](docs/ROADMAP.md) for what comes next.

## Documentation

- [INSTALL.md](INSTALL.md): host and client installation, upgrades, recovery
- [ARCHITECTURE.md](ARCHITECTURE.md): components, routing, data model
- [SECURITY.md](SECURITY.md): hardening and residual risks
- [CONTRIBUTING.md](CONTRIBUTING.md): how to run tests and send changes
- [CHANGELOG.md](CHANGELOG.md): release notes
- [brand/](brand/): logo files, promo graphics and the short brand guide
- Website: https://gonzo92.github.io/hydra-ai/

## Contributing

Issues and pull requests are welcome. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) first. Never commit `.env`, provider keys,
database dumps or backups.

## Keywords

free AI, free AI assistant, free ChatGPT alternative, ChatGPT alternative
without subscription, no credit card AI, self-hosted AI, AI gateway, free LLM
API, OpenAI-compatible API, Ollama, LM Studio, llama.cpp, local LLM, Groq,
OpenRouter, Raspberry Pi, Termux, Android AI, home lab, privacy, Kotlin,
FastAPI, PostgreSQL, Docker.

## License

MIT. See [LICENSE](LICENSE).
