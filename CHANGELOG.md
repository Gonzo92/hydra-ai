# CHANGELOG

## 2026-11-25

- Verified automatic startup after a real power cycle: systemd reached
  `multi-user.target` in 3.9 s, every container returned with `restarts=0`,
  `/health` was `ok` and the request ledger still held 13 rows.
- Documented the RTC/NTP clock-skew artifact that makes Docker print an inflated
  container uptime right after boot.
- Added a nightly encrypted backup timer (systemd) and disabled n8n template and
  telemetry fetches to stop DNS noise in its logs.
- Fixed `/admin/api/usage` returning 500: a leftover `ORDER BY ... window`
  survived the reserved-word rename and now uses `window_kind`. All eleven admin
  endpoints returned 200 in the post-reboot smoke test.

## 2026-11-24 — initial deployment

- Discovered the Pi at 192.168.68.68 (`omarchy.local`, Pi 5 rev 1.1, 8 GB).
- Established key-only SSH as `gonzo`; confirmed Pi 5 USB-C is power-only.
- Converted the machine to headless: `sddm` disabled, `multi-user.target`,
  `fstrim.timer` enabled, Docker group granted, Docker enabled at boot.
- Deployed the stack: PostgreSQL 16, HYDRA API (FastAPI), nginx + dashboard,
  mock provider, LiteLLM, and n8n behind an opt-in profile.
- Implemented the zero-cost policy engine, capability aliases, latency-ordered
  routing, failover, cooldowns, 429/402 recovery with `Retry after` parsing,
  response dedupe, token ledger and a persistent async queue.
- Built the dashboard with eleven operational views, argon2 session auth and
  masked provider credentials encrypted with Fernet.
- Verified provider evidence: Pollinations free anonymous tier works with no key;
  LLM7 is a paid aggregator and was blocked.
- Hardened the host: UFW LAN/tailnet only, SSH key-only, root login disabled.
- Added encrypted backup and verified a real restore into a throwaway database.
- Documented architecture, providers, deployment, security, tasks and tests.

### Fixed during the deployment

- `window` is a reserved word in PostgreSQL — quota column renamed to `window_kind`.
- PowerShell-written files carried a UTF-8 BOM that broke SQL and Python parsing —
  BOM stripped and the migration reader made BOM-tolerant.
- `docker compose pull` tried to fetch the locally built API image — pull list
  narrowed to registry images.
- Kernel exposes no memory cgroup controller, so `mem_limit` was removed rather
  than leaving silently-ignored limits in the compose file.
