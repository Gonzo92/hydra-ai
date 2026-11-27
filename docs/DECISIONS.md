# HYDRA — architectural decisions

Short records of decisions that are not obvious from the code. Each entry says
what was decided, why, and what would make us revisit it.

## D1 — One Pi, docker compose, no orchestration layer

Six containers on one host. No Kubernetes, no swarm, no external database.
Revisit only if the Pi cannot keep up; then move Postgres to NVMe before adding
machines.

## D2 — Postgres is the only source of truth

Conversations, memory, tasks, quotas, registry evidence and device credentials
live in PostgreSQL. LiteLLM and n8n are replaceable plumbing, never storage.
Consequence: provider swaps must not lose user data, and backups are PG dumps.

## D3 — Zero-cost is a policy engine, not a hope

Every outbound inference passes a central policy check that combines catalog
price, account plan, billing state, free allowance and verification freshness.
Unknown pricing fails closed. Account plan is tracked separately from catalog
price because a paid catalog model can still be free under a verified plan
(Groq), and a "free" label does not prove zero cost (Cloudflare neurons).

## D4 — Provenance on every number

Quota values are tagged `PROVIDER_REPORTED`, `USER_VERIFIED_CONSOLE`,
`OFFICIAL_DOCUMENTATION`, `LOCALLY_ESTIMATED`, `THEORETICAL` or `UNKNOWN`.
The dashboard shows unknown as unknown, never as 0% or 100%. Shared quotas are
never summed as independent capacity.

## D5 — Aliases, not model names

Clients ask for `hydra-auto`, `hydra-code`, `hydra-reasoning`, `hydra-fast`,
`hydra-long-context`, `hydra-vision`. Routing picks a concrete model per request
from capability, quota, latency and health. Clients therefore survive provider
churn without changes.

## D6 — Deterministic before generative

Anything computable in code is computed in code: countdowns, filtering, dedupe,
formatting, railway departures, briefing assembly. LLM calls are reserved for
language work. This is why the Railway skill and scheduled briefings consume
zero tokens.

## D7 — Device credentials, not fingerprints

Identity is a random token issued at onboarding, hashed at rest, revocable per
device. Fingerprinting, IP binding and username matching were rejected: they
break when a phone changes network and they leak cross-user linkage.

## D8 — The tailnet is not the LAN

Tailscale gives remote access, but a tailnet member is not automatically a
household member. Code-less onboarding is therefore LAN-only; every tailnet
onboarding needs a pairing code. The decision is made from the transport peer
that nginx recorded, never from client-supplied forwarding headers (see D14).

## D9 — Memory corrections supersede

Editing a memory writes a new row and marks the old one `superseded` with a
pointer. History stays auditable and retrieval never silently rewrites facts.

## D10 — No external embeddings

`paraphrase-multilingual-MiniLM-L12-v2` runs locally via FastEmbed/ONNX, stored
as JSONB, scored with cosine similarity plus an FTS fallback. Sending personal
memory to a third-party embedding API was rejected on privacy and cost grounds.

## D11 — Obsidian visual language

Premium monochrome: near-black and graphite surfaces, white and muted grey type,
thin low-contrast borders, generous negative space, no neon, no cyberpunk, no
glowing borders, no template admin look. Applies to the web app and to the
native Android client.

## D12 — Native Android, not a WebView wrapper

PWA installation over the private Tailscale hostname proved unreliable. The
mobile product is a real Kotlin + Jetpack Compose application against the
existing backend. No second backend, no second memory store, no Play Store
requirement.

## D13 — Workflows ship inactive

n8n workflows are imported but disabled. Recurring inference is a deliberate
operator action, because background jobs must not eat the interactive quota.

## D14 — Origin classification by transport peer

The onboarding gate used to derive the client IP from `X-Forwarded-For`, which a
tailnet client can forge; combined with `set_real_ip_from 127.0.0.1` this could
turn a tailnet request into an apparent LAN request. Fixed in `31eba7b`:
nginx classifies the request from `$realip_remote_addr` (the real TCP peer) into
`lan` / `tailnet` / `unknown`, forwards it as `X-Hydra-Origin`, overwrites any
inbound copy of that header, and the API trusts it only together with the proxy
token. Pairing codes are redeemed atomically, and onboarding/pairing rate limits
are enforced (they existed as dead code before).

## D15 — Secrets live in `.env`, templates render them

`HYDRA_PROXY_TOKEN` was hardcoded in the nginx config and committed. It now
lives in `.env`, is injected by the nginx image's envsubst template mechanism,
and has been rotated. Git history is not rewritten (operator decision), so the
old value must be treated as known-public and useless — it is, because the value
alone no longer grants anything.

## D16 — Builds use host networking

Image builds need DNS. The Docker daemon resolver on this host is unreliable, so
`api` builds run with `network: host`. Revisit if the host DNS configuration is
made deterministic.

## D17 — Native delivery without a cloud dependency

**Decision:** the server stays authoritative for automation state; the phone
holds one exact `AlarmManager` alarm for the soonest scheduled run, wakes for a
single sync, pulls only undelivered notifications (`delivered_at IS NULL`),
posts them and marks them delivered. `BOOT_COMPLETED` re-arms the alarm.

**Rejected:**

- **FCM** — an external Google cloud dependency and a mandatory Google account
  path, which the brief forbids without approval.
- **UnifiedPush** — needs a separate distributor app installed and maintained on
  every device; more moving parts than the problem needs.
- **Periodic polling** — explicitly excluded; WorkManager's 15-minute floor is
  also worse for battery than one exact alarm per event.
- **Foreground service** — continuous wake lock for a reminder that fires twice
  a day.

**Consequences:** delivery is reliable while the device is online and the alarm
is exact; under Doze or with no network the alarm still fires but the sync can
be delayed. A reboot while offline schedules nothing until the app opens or the
network returns. These are documented limitations, not hidden behaviour.

## D18 — Exact alarms: private now, restricted for distribution

`USE_EXACT_ALARM` is auto-granted, but Play policy reserves it for apps whose
core function is alarms or timers. This private build keeps it. A distributable
build must declare `SCHEDULE_EXACT_ALARM` and ask the user to grant "Alarms &
reminders", accepting that denial degrades delivery to inexact alarms (Doze can
delay them by minutes). The code already falls back to
`setAndAllowWhileIdle` when exact scheduling is refused.
