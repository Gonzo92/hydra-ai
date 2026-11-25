# TASKS

## Done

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

- [ ] **Blocker (operator):** create provider API keys — Groq, OpenRouter, Gemini,
      Cloudflare (token + account id), SambaNova, NVIDIA, Hugging Face, Z.ai.
      Paste them in **API Credentials**, then verify pricing and flip to
      `FREE_VERIFIED` per `PROVIDERS.md`.
- [ ] **Blocker (operator):** set up the n8n owner account, then activate the
      imported workflows deliberately.
- [ ] Verify a provider that actually emits `x-ratelimit-*` headers so
      `quota_snapshot` is populated live (header parser is unit-tested but no
      configured provider reports them yet).
- [ ] Upgrade Postgres 16 → 17 before n8n drops compatibility support.
- [ ] Decide on Pollinations commercial-use terms (`commercial_use: unknown`).
- [ ] Research engine + market scanner workflows, with untrusted-content handling.
- [ ] Optional: join the tailnet for phone/laptop access.
- [ ] Optional: migrate storage from SD to NVMe.
- [ ] Optional: enable `fail2ban` alongside a pinned snapshot policy.
