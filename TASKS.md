# TASKS

## Done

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

- [x] Reboot test — PASS on 2026-11-25: systemd 12 s, all containers auto-started, data intact (RTC skew noted in TEST_REPORT)
- [ ] Add verified free providers: Groq, Cerebras, Gemini, Mistral, OpenRouter `:free`, SambaNova, Cloudflare
- [ ] Decide on commercial-use policy for Pollinations (unknown terms)
- [ ] Import and activate n8n workflows (stub ships; activation is an operator decision) (provider monitor, quota manager, dispatcher, daily report)
- [ ] Research engine + market scanner workflows, with untrusted-content handling
- [ ] Optional: join the tailnet for phone/laptop access
- [ ] Optional: migrate storage from SD to NVMe
- [ ] Optional: enable `fail2ban` and unattended security updates with a fixed snapshot policy
