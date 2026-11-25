# CHANGELOG

## 2026-11-25 — Phase 2: provider activation & quota intelligence

- Added a dedicated read-only `GET /v1/usage` with a scoped `HYDRA_USAGE_KEY`
  (cannot run inference) and an admin mirror at `GET /admin/api/quotas`.
- Added quota intelligence: provider/model totals, reset countdowns,
  availability, and explicit `provider` / `estimated` / `unknown` provenance with
  a confidence label. Missing values are never filled in.
- Added real quota-header parsing (`x-ratelimit-*`, `Retry-After`, duration, ISO
  and epoch reset formats) persisted to `quota_snapshot`, plus a
  `provider_cooldown_log` audit trail.
- Reclassified providers: Cerebras, Mistral and Cohere moved to `PAID_BLOCKED`
  per operator directive; Cohere added. Cloudflare now requires both a token and
  an account id. OpenRouter is restricted to `:free` model ids by policy.
- Marked the mock provider `synthetic`: excluded from alias routing, from
  `/v1/usage` and from real statistics behind `HYDRA_SYNTHETIC_ROUTING=false`.
  `request_log.synthetic` records provenance and the historical mock rows were
  backfilled.
- Revalidated Pollinations on 2026-11-25 (200, anonymous tier, 45 s spacing).
- Rewrote the nginx proxy to resolve the api container dynamically and added
  a self-signed TLS listener on 8443 (SAN: 192.168.68.68, omarchy.local).
- Responsive mobile layout for 360 px portrait (Galaxy S8): scrollable nav,
  single-column cards, horizontal table scroll, hidden low-value columns.
- Shipped, imported and left **inactive** three n8n workflows: provider monitor,
  quota manager and daily report; all read from `/v1/usage` only.
- Added 12 unit tests and a 17-check live acceptance script (all passing).

### Fixed in Phase 2

- `/admin/api/usage` 500 caused by a leftover reserved-word `ORDER BY ... window`.
- Container DNS failure from a dead `192.168.0.1` nameserver (host pinning plus
  explicit compose `dns:` entries).
- nginx 502 after api recreation (static upstream IP).
- litellm/n8n not restarting after a docker daemon restart.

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
