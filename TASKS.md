## Pending — voice barge-in (Phase 10.5, operator decision 2026-11-27)

Parked on purpose, not forgotten. Do not re-run the same experiments.

Measured on the SM-S952B:

- `AcousticEchoCanceler` and `NoiseSuppressor` are available and engage, but with
  `VOICE_COMMUNICATION` the capture collapses to peak 4-83 of 32767 (~-52 dBFS):
  the microphone is effectively muted, so interruption never fires.
- With `VOICE_RECOGNITION` levels are usable (rms 55-439, peak 114-1301), but a
  local energy VAD fires on ambient noise before the user speaks, so the captured
  window lands on silence and recognition regresses.

Current state: validated 0.1.8 pipeline restored (MediaRecorder per turn,
streaming TTS, deterministic skills), experimental AudioEngine removed, the
automatic-interruption switch disabled and explained in the UI. Manual "Przerwij"
is the supported path.

If resumed, the only promising route is WebRTC APM (AEC3) over a raw
`UNPROCESSED`/`VOICE_RECOGNITION` stream processed locally, with a CPU/battery
benchmark on the device BEFORE claiming it works. Do not enable AEC on the vendor
effect chain again without re-measuring the capture level.

## Done — Phase 5.1

- [x] Multi-user accounts (admin/user) with argon2, no public registration
- [x] Row ownership on conversations, memories, tasks, preferences, usage
- [x] Legacy Phase 5 data adopted by the first admin without loss
- [x] Six memory categories + provenance (explicit/inferred), confidence, supersession
- [x] Deterministic automatic extraction (no inference cost, secret filter)
- [x] Bounded consolidation with duplicate supersession and audit runs
- [x] Temporary conversations excluded from memory
- [x] Per-user daily request cap + per-user usage counter
- [x] Context-used payload and admin users management UI
- [x] 26 multi-user checks + 22 assistant + 23 gateway + 20 unit tests passing

## Done — Phase 8.0 (security) and Phase 8.1 (Android, in progress)

- [x] Onboarding origin classified from the transport peer in nginx
      (`$realip_remote_addr`), forwarded as `X-Hydra-Origin`, overwritten on
      every proxied path so a client cannot forge it
- [x] Code-less onboarding restricted to the household LAN; tailnet always
      requires a pairing code (verified with forged forwarding headers)
- [x] Pairing codes redeemed atomically (`UPDATE ... RETURNING`), no double use
- [x] Onboarding/pairing rate limits actually enforced (were dead code)
- [x] `HYDRA_PROXY_TOKEN` moved out of nginx config into `.env` + template and
      rotated; `.env.example` carries a placeholder only
- [x] `api` image builds with `network: host` so rebuilds do not depend on the
      Docker daemon resolver
- [x] 29 unit/security tests passing (`api/tests`, pytest in `hydra-api:local`)
- [x] Durable project memory: `docs/PROJECT_CONTEXT.md`, `DECISIONS.md`,
      `PROJECT_STATE.md`, `ROADMAP.md`, `HANDOVER.md`
- [x] Phase 8.1 native Android client (`android/`): pairing, streaming chat,
      history, model selection, settings, Railway card
- [x] Debug APK built: `android/app/build/outputs/apk/debug/app-debug.apk` (17.3 MB)
- [x] Client API flow replayed against the live Pi (pairing, bootstrap, SSE,
      revocation) and cleaned up
- [ ] Install the APK on a physical device and record what was verified

## Next

- [ ] Install the APK on a physical device and record what was verified
- [ ] Railway skill go-live once PKP PLK activates the key
- [ ] n8n owner account, then deliberate workflow activation

## Done — Phase 9 (automation engine)

- [x] Railway live: real `/schedules` + `/operations` schema, train number,
      carrier, category, platform, delay, countdown, quota headers
- [x] Morning briefing restored (admin, 06:30, weekdays) with live data
- [x] Admin panel in Android behind a password session: invites, users,
      devices, registration switch
- [x] `GET/DELETE /assistant/api/admin/devices` for cross-profile revocation
- [x] Automations: spec validation, proposals, approval, scheduler, run audit,
      budgets, retries, pause/resume/delete/history
- [x] Closed skill registry (railway, reminder, web watch, news) — no shell,
      no generated code, n8n not required
- [x] Deterministic draft fallback when a model refuses to call the tool
- [x] Android Automations tab + proposal cards in chat; web Automations view
- [x] 66 unit tests, 13/13 live automation checks, 22/22 enrollment regression
- [x] `docs/PUBLIC_ARCHITECTURE.md` and the tailnet probe incident note
- [x] APK 0.1.3 (versionCode 4), same id and signing key
- [ ] Operator confirms 0.1.3 on the physical device

## Done — Phase 8.2 (mobile-first onboarding)

- [x] Connection wizard: URL → TLS/reachability/API check → new profile or pairing
- [x] New profile needs only a display name; id, device credential, isolated
      conversations/memory/preferences/tasks are created automatically
- [x] Invitation codes `INV-XXXX-XXXX` in a separate table, single-use, atomic,
      expiring, rate limited, `CHECK (role='user')` so never admin
- [x] Pairing codes unchanged and still attach devices to an existing profile
- [x] Administrator switch for new-profile registration; closing it blocks both
      code-less LAN enrollment and invitation redemption
- [x] LAN-only code-less enrollment preserved; tailnet + forged headers refused
- [x] No hardcoded server address; actionable error messages for TLS/DNS/429/403
- [x] `scripts/invite.sh` issues invitations from the Pi
- [x] 47 unit tests, 22/22 live enrollment checks, LAN path verified from a real
      LAN client; test profiles and devices cleaned up
- [x] APK 0.1.2 (versionCode 3), same id and signing key
- [ ] Operator confirms onboarding wizard on the physical device

## Done — Phase 8.1.1 (physical-device hotfix)

- [x] Single inset owner (`safeDrawing` at the root, `Scaffold` insets zeroed);
      toolbar no longer under the status bar, no double nav-bar padding
- [x] 48 dp touch targets for back, send, model chip, bottom bar and list actions
- [x] Native back gesture walks chat → Home → exit instead of closing the app
- [x] Model identity taken from routing metadata (`alias → provider · model`),
      prompt forbids self-identification, vendor claims flagged in the UI
- [x] Internal tool rows excluded from history/export/context (12 historical
      rows verified hidden); tool JSON stripped unless the user asked for JSON
- [x] Task UUIDs rewritten as „title”; task cards with status and actions
- [x] Failed tools no longer report success; honest failure line appended
- [x] Contrast, composer height and message spacing refined
- [x] Version 0.1.1 (versionCode 2), same id and signing key
- [x] 40 backend tests pass (29 + 11 sanitizer tests)
- [ ] Operator confirms 0.1.1 on the physical device

      or run a small ONNX model, then benchmark Polish/English retrieval. This is
      the single biggest remaining gap and it needs a maintenance window.
- [ ] LLM-assisted extraction (opt-in per user) once quota headroom is proven.
- [ ] Scheduled consolidation via n8n once the owner account exists.
# TASKS

## Done

- [x] Phase 4: account-aware zero-cost policy (catalog price vs account plan)
- [x] Groq Free plan activated: 4 general + 2 STT + 3 safety models, console limits
- [x] Gemini expanded: 3.5-flash-lite (500 RPD), 2.5-flash-lite, 3.8-flash
- [x] Cloudflare investigated and blocked with a precise reason (token 401/403, no usage API, billable overage)
- [x] Per-model quota engine: counters, atomic reservations, settlement, reserve for background
- [x] Model-level cooldown; provider cooldown only for 401/402/403/429
- [x] Capability routing (json/tools/stt/safety) and workload priorities
- [x] Capacity separation: verified per-model sum, theoretical aggregate, unknown, STT, neurons
- [x] Dashboard model quota matrix + AMOLED mobile control panel with auto-refresh
- [x] n8n inference and research workflows imported, inactive
- [x] 20 unit tests + 23 live acceptance checks passing

- [x] Phase 3: six credentials probed (Groq, OpenRouter, Gemini, Cloudflare, Mistral, Cohere)
- [x] OpenRouter (4 `:free`), Gemini (flash-lite), Pollinations acting as the live free fabric
- [x] All six aliases exposed, including vision via Nemotron Super VL (image test passed)
- [x] Groq blocked as FREE_UNVERIFIED after its own pricing contradicted the free-tier assumption
- [x] Mistral / Cohere kept PAID_BLOCKED with working keys retained
- [x] Capacity intelligence (provider-headers / derived / unknown) + daily/monthly usage
- [x] Dashboard capacity cards, per-provider capacity table, auto-refresh on Usage
- [x] 20-check acceptance suite (0 fail, 0 skip after retry policy) + 15 unit tests
- [x] Phase 2: read-only `/v1/usage` with scoped `HYDRA_USAGE_KEY`
- [x] Quota intelligence with provider/estimated/unknown provenance + confidence
- [x] Quota header parsing (`x-ratelimit-*`, `Retry-After`, duration/epoch/ISO)
- [x] Synthetic mock isolation from routing, `/v1/usage` and statistics
- [x] Provider reclassification (Cerebras/Mistral/Cohere blocked, OpenRouter `:free`, Cloudflare dual credential)
- [x] Pollinations revalidated 2026-11-25
- [x] Three n8n workflows imported and inactive
- [x] TLS on 8443, DNS fix, nginx dynamic upstream
- [x] Mobile layout for 360 px portrait
- [x] 12 unit tests + 17 live acceptance checks passing

- [x] Locate the Pi: `192.168.68.68`, MAC `2C:CF:67:BF:78:BF`, mDNS `omarchy.local`
- [x] Confirm USB-C is power-only (Pi 5) — data path is LAN
- [x] Establish key-only SSH as `gonzo`
- [x] Inventory: Pi 5 rev 1.1, 8 GB RAM, 30 GB SD (22 GB free), kernel 6.18.60-1-rpi
- [x] Headless: `sddm` disabled, default target `multi-user.target`, `fstrim.timer` on
- [x] Docker access for `gonzo` (group), docker enabled at boot
- [x] Stack: Postgres 16, LiteLLM, HYDRA API, nginx + dashboard, mock provider
- [x] Zero-cost policy engine (status + guarantee + payment method + price + cooldown + key)
- [x] Routing, capability aliases, failover, cooldowns, 429/402 recovery, dedupe
- [x] Token ledger with `estimated` vs `provider` provenance
- [x] Persistent async queue with exponential backoff
- [x] Dashboard: Overview, Providers, Models, Usage, Live Requests, Queue, Workflows, Benchmarks, System, Credentials, Settings
- [x] Provider registry with verification dates and evidence
- [x] LLM7 identified as paid and blocked
- [x] UFW LAN/tailnet-only, SSH key-only
- [x] Encrypted backup + verified restore into a throwaway DB
- [x] Documentation set

## Next

- [ ] **Blocker (operator):** n8n owner account + a registered webhook per
      approved workflow; `run_approved_workflow` intentionally refuses until then.
- [ ] **Blocker (operator):** Tailscale login on the Pi (`tailscale up` needs an
      account). Config is prepared; remote access is not verified.
- [ ] **Blocker (operator):** trust the self-signed cert (or use Tailscale HTTPS)
      before testing push notifications and true PWA install on Android.
- [ ] Push notifications (Web Push + VAPID) — not implemented.
- [ ] Research workflow needs a permitted search integration; without it the
      assistant reports the blocker instead of inventing sources.
- [ ] Controlled benchmark suite (still pending from Phase 4).
- [ ] Reissue the Cloudflare token with Workers AI + Account read permissions.
- [ ] Prove quota independence for Groq/Gemini if the quota cost is acceptable.
- [ ] Upgrade Postgres 16 → 17 before n8n drops support.

## Done — Phase 5

- [x] Persistent conversations with streaming, markdown, copy, regenerate, stop
- [x] History: search, pin, rename, archive, delete, export
- [x] Assistant tool loop with validated schemas and bounded steps
- [x] Explicit memory store with FTS, enable/disable, edit, delete
- [x] Task lifecycle: create, pause, resume, cancel, retry, events, priorities, schedule
- [x] Obsidian PWA: home, chat, history, tasks, limits, memory, settings
- [x] PWA manifest, maskable icons, shell-only service worker, offline banner
- [x] Screenshots at 360 / 390 / 412 / 430 px plus desktop, in `screenshots/`
- [x] 22 assistant checks + 20 unit tests + 23 Phase 4 regression checks, all passing

- [ ] **Blocker (operator):** reissue the Cloudflare token with *Workers AI: Read*
      + *Account: Read* for account `d2c24d4f…`; the current one is rejected
      (401/403) and `/ai/usage` 404s, so neuron ceilings cannot be enforced.
- [ ] **Blocker (operator):** set up the n8n owner account, then activate the
      imported workflows deliberately (5 exist, all inactive).
- [ ] Prove quota independence for Groq/Gemini only if you accept the quota cost
      of doing so; until then the verified aggregate stays `null`.
- [ ] Decide on Pollinations commercial-use terms (`commercial_use: unknown`).
- [ ] Upgrade Postgres 16 → 17 before n8n drops compatibility support.
- [ ] Build the controlled benchmark suite (deterministic dataset, manual runs).
- [ ] Optional: join the tailnet; migrate SD → NVMe.

## Final checkpoint

- [x] Independent power, clean boot verified end to end
- [x] Six containers auto-started, LAN + tailnet HTTPS verified, data intact
- [ ] PKP PLK key activation (external, pending)
- [ ] Native Android APK (Kotlin + Compose) — tomorrow's priority
