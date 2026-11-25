# Test report

Environment: Raspberry Pi 5 rev 1.1, 8 GB, aarch64, kernel `6.18.60-1-rpi`,
Omarchy (Arch-based), headless. Date: 2026-11-24.

Evidence below is copied from command output during this deployment.

| # | Test | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Pi reachable | PASS | `ping 192.168.68.68` OK, SSH port 22 open, `AUTOKEY_OK / omarchy / gonzo / aarch64` |
| 2 | ARM64 compatibility | PASS | every image reports `arm64` in its manifest; `docker info` → `arch=aarch64` |
| 3 | Service startup | PASS | `api healthy, db healthy, litellm healthy, mock healthy, web healthy, n8n up` |
| 4 | Dashboard | PASS | `GET /` → `200`; `GET /healthz` → `{"status":"ok"}` |
| 5 | API authentication | PASS | `/v1/chat/completions` without key → `http=401`; `/admin/api/overview` without cookie → `http=401` |
| 6 | Admin login | PASS | `POST /admin/api/login` → `login=200`; overview returns data with cookie |
| 7 | Provider registry | PASS | 13 entries enumerated; only `mock` + `pollinations` routable |
| 8 | **Real free inference** | PASS | model `pollinations/openai` → content `HYDRA_REAL_FREE_OK`, `zero_cost: true`, `usage.total_tokens: 350`, latency 2333 ms |
| 9 | Automatic fallback | PASS | mock forced to 429 → request completed via `pollinations` with `FALLOVER_OK`; ledger shows `mock 429` then `pollinations 200` |
| 10 | Rate-limit handling | PASS | Pollinations `402 FREE_LIMIT` parsed; `Retry after 21s` turned into cooldown; `provider_state.consecutive_errors` incremented |
| 11 | Paid model blocked | PASS | `model: llm7/gpt-4o-mini` → `http=503` `hydra_no_capacity`, zero outbound requests |
| 12 | Unknown model blocked | PASS | `model: openai/gpt-4o` → `http=503`; registry has no such routable entry |
| 13 | Streaming | PASS | `stream:true` returned incremental `chat.completion.chunk` SSE frames |
| 14 | Deduplication | PASS | identical request twice: first `deduplicated:false`, second `deduplicated:true` |
| 15 | Persistent queue | PASS | `POST /v1/tasks` → `202 queued`; after 10 s `GET /v1/tasks/{id}` → `status: done`, `attempts: 1` |
| 16 | Data persistence (restart) | PASS | after `docker compose restart`, `persisted_requests = 13`, `/health` → `ok`, `eligible_models: 2` |
| 17 | Backup + restore | PASS | archive `8.0K`, decrypt OK, `pg_restore` into `hydra_restore_test` → `tables = 6`, `request_rows = 13`, then dropped |
| 18 | Secret protection | PASS | keys encrypted (Fernet); browser receives only `abc...yz` mask; `.env` 0600; `secrets/` 0700 |
| 19 | Firewall | PASS | `ufw` active, default deny incoming, six rules limited to `192.168.68.0/22` and `100.64.0.0/10` |
| 20 | SSH hardening | PASS | password auth disabled, root login disabled, fresh session with key only still works |
| 21 | n8n integration | PASS | `http://192.168.68.68:5678/` → `200`; workflows ship inactive |
| 22 | Resource consumption | PASS | RAM `2690 MB / 7940 MB` used, disk `9.5 GB / 30 GB` (33%), load `0.73`, temp `30.9 °C` at idle |
| 23 | Autostart after reboot | PASS | power-cycled Pi: `systemd` startup 12.053 s, all six containers came back with `restarts=0`, `/health` ok, `request_log` still 13 rows. Caveat: the RTC was stale at boot (Docker recorded `StartedAt` 04:32Z, then NTP corrected the clock to 17:38Z), so Docker's relative "Up 13 hours" display is misleading — see note below. |

## Explicitly not claimed

- Memory limits are **not** enforced: this kernel exposes cgroup v2 controllers
  `cpuset/cpu/io/pids` only. `mem_limit` would be silently discarded, so it is
  absent from the compose file by design. This is a documented limitation, not a
  pass.
- Quota figures are local estimates unless a provider returns `usage`. The
  dashboard labels the source (`estimated` / `provider`) and never invents
  remaining quota.
- Only two providers are verified free. The other eleven are integrated but
  blocked until pricing is confirmed from official documentation.

## Clock skew at boot (observed 2026-11-25)

The Pi''s RTC reported a time roughly 13 hours behind reality after the power cycle.
Containers started while the clock was wrong, so `docker compose ps` shows an inflated
relative uptime until they are recreated. `timedatectl` shows NTP active and the clock
synchronised; this is a cosmetic reporting artifact, not a service failure. To normalise the
display: `docker compose up -d --force-recreate`.

## Notes on methodology

- Failure paths were exercised with the local `mock` provider so that testing
  did not burn free provider quota. The only external calls were two real
  Pollinations requests, spaced beyond its 45 s anonymous limit.
- No test asserted PASS without captured output.
