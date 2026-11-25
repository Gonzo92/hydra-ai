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
