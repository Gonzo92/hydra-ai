# HYDRA — roadmap

Completed phases are recorded because they constrain what comes next. Nothing
here is a promise; it is the current order of work.

## Done

| Phase | Scope | Commit |
| --- | --- | --- |
| 1 | Pi discovery, headless conversion, docker stack, zero-cost policy core, dashboard, backup/restore, host hardening | initial deployment |
| 2 | `/v1/usage`, quota intelligence with provenance, provider reclassification, mobile layout | — |
| 3 | Live activation of six provider credentials, capability aliases, cooldowns, capacity views | — |
| 4 | Account-aware zero-cost policy, per-model quota engine, atomic reservations, workloads/priorities | — |
| 5 | Assistant: conversations, streaming, memory (6 categories), tasks, Obsidian PWA | — |
| 5.1 | Multi-user isolation, argon2 roles, usage caps, memory consolidation | — |
| 5.2 | Local multilingual embeddings + hybrid retrieval | `5f624f5` |
| 5.3 | Desktop sidebar, typography, composer polish, screenshots | `b5610c3` |
| 5.5 | Passwordless device onboarding, pairing codes, revocation, admin-only privileges | `9be2e09` |
| 6 | Web intelligence: search, page extraction, SSRF guards, deep research | — |
| 7 / 7.1 | Skill registry + Railway (PKP PLK) skill, per-user routes, briefings | `7611f56`, `d9f1a49` |
| 7.2 | Tailscale serve (3 paths), static install, power independence, clean-boot checkpoint | `78f9281`, `a20b125`, `c5aebc3` |
| 8.0 | Onboarding origin hardening, atomic pairing codes, enforced rate limits, proxy token out of git | `8416a1d` |

## Now — Phase 8.1: native Android MVP

Kotlin + Jetpack Compose client against the existing backend.

- Server address + secure connection (self-signed LAN cert and tailnet HTTPS).
- Pairing with an existing profile (one-time code) and persistent device auth.
- Token storage backed by Android Keystore.
- Streaming chat, conversation history, new conversation, model selection.
- Settings (memory toggle, language, pairing codes, device list).
- Railway home card + connection status.
- Loading, empty, error and reconnection states.
- Obsidian visual language in Material 3.

Status: **implemented and built** (`android/`, debug APK produced). The API flow
the client uses was replayed against production successfully. Remaining exit
criterion: install and exercise the APK on physical hardware, then record what
was actually observed.

## Next after 8.1

| Phase | Scope |
| --- | --- |
| 8.2 | Voice input via Groq Whisper, TTS playback, share-to-HYDRA intent |
| 8.3 | Push notifications (FCM is out — needs a Google dependency; evaluate UnifiedPush or n8n-driven polling), home-screen widget |
| 9 | Railway skill go-live once PKP PLK activates the key; verify the real response schema before mapping fields |
| 10 | Postgres 16 → 17, SD → NVMe migration, restore drill |
| 11 | Provider re-validation cycle: quotas, free-tier drift, capacity independence |

## Explicitly out of scope

- Paid inference, paid fallback, trial credits in production routing.
- Public internet exposure, Tailscale Funnel, port forwarding.
- Second backend or second memory store for mobile.
- Publishing to Google Play.
- Claiming device-specific AI features that are not verified on the device.
