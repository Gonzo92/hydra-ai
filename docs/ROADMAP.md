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
| 5.2 | Local multilingual embeddings + hybrid retrieval | `b7aa223` |
| 5.3 | Desktop sidebar, typography, composer polish, screenshots | `ab64f6a` |
| 5.5 | Passwordless device onboarding, pairing codes, revocation, admin-only privileges | `f4b3589` |
| 6 | Web intelligence: search, page extraction, SSRF guards, deep research | — |
| 7 / 7.1 | Skill registry + Railway (PKP PLK) skill, per-user routes, briefings | `835f756`, `ae619e8` |
| 7.2 | Tailscale serve (3 paths), static install, power independence, clean-boot checkpoint | `d0fc7ec`, `0c5c539`, `2852328` |
| 8.0 | Onboarding origin hardening, atomic pairing codes, enforced rate limits, proxy token out of git | `31eba7b` |
| 8.1 | Native Android client (Kotlin + Compose), insets, model identity, task cards | `63e30f7` |
| 8.2 | Mobile-first onboarding: wizard, invitation codes, registration switch | `79c5552`, `fcf5bc2` |

## Done — Phase 9: automation engine

| Area | Result |
| --- | --- |
| Railway | live with the real schema (schedules + operations), platform/carrier/number, delays, countdowns, quota headers |
| Briefing | restored for the admin at 06:30 on weekdays |
| Admin (Android) | password-unlocked panel: invites, users, devices, registration switch |
| Automations | spec + proposals + approval + scheduler + history, no shell/code execution |
| Clients | Android Automations tab and approval cards; web Automations view |
| Tests | 66 unit, 13/13 live automations, 22/22 enrollment regression |

## Now — Phase 10: hardening and reach

- Operator confirmation of APK 0.1.3 on hardware.
- Postgres 16 → 17 window and SD → NVMe migration, restore drill.
- Native notifications (UnifiedPush or n8n-driven) and Android widget.
- Voice input (Groq Whisper) and TTS behind the existing quota engine.


## Done — Phase 8.2: mobile-first onboarding

Status: **implemented, tested on the API, shipped in 0.1.2/0.1.3**. A phone can
create its own profile or join an existing one without a laptop.

- Connection wizard with an explicit API descriptor and compatibility check.
- New profile: display name only, isolated data, automatic entry.
- Existing profile: pairing code, shared history/memory/tasks.
- Invitation codes (`INV-…`) for remote enrollment, separate from pairing codes,
  single-use, expiring, rate limited, never admin.
- Administrator switch for new-profile registration.

Still unverified: the wizard's look and feel on hardware (operator confirmation
pending), and there is no dashboard UI for issuing invitations yet — the
`scripts/invite.sh` command is the supported path.

## Done — Phase 8.1: native Android MVP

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
| 8.3 | Voice input via Groq Whisper, TTS playback, share-to-HYDRA intent |
| 8.4 | Push notifications (FCM is out — needs a Google dependency; evaluate UnifiedPush or n8n-driven polling), home-screen widget |
| 9 | Railway skill go-live once PKP PLK activates the key; verify the real response schema before mapping fields |
| 10 | Postgres 16 → 17, SD → NVMe migration, restore drill |
| 11 | Provider re-validation cycle: quotas, free-tier drift, capacity independence |

## Explicitly out of scope

- Paid inference, paid fallback, trial credits in production routing.
- Public internet exposure, Tailscale Funnel, port forwarding.
- Second backend or second memory store for mobile.
- Publishing to Google Play.
- Claiming device-specific AI features that are not verified on the device.
