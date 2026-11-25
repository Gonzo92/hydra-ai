# Test report

Host: Raspberry Pi 5 rev 1.1, 8 GB, aarch64, kernel `6.18.60-1-rpi`, headless.

## Phase 1 — deployment (2026-11-24)

| # | Test | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Pi reachable | PASS | ping OK, SSH 22 open, `omarchy / gonzo / aarch64` |
| 2 | ARM64 compatibility | PASS | all images expose `arm64`; `docker info` → `aarch64` |
| 3 | Service startup | PASS | api, db, litellm, mock, web, n8n healthy |
| 4 | Dashboard | PASS | `/` → 200, `/healthz` → `{"status":"ok"}` |
| 5 | API authentication | PASS | no key → 401 on `/v1/*` and `/admin/api/*` |
| 6 | Real free inference | PASS | `pollinations/openai` → `HYDRA_REAL_FREE_OK`, 350 tokens |
| 7 | Automatic fallback | PASS | mock 429 → completed via pollinations (`FALLOVER_OK`) |
| 8 | Rate-limit handling | PASS | 402 parsed, `Retry after 21s` → cooldown |
| 9 | Paid model blocked | PASS | `llm7/gpt-4o-mini` → 503, no outbound call |
| 10 | Unknown model blocked | PASS | `openai/gpt-4o` → 503 |
| 11 | Streaming | PASS | incremental `chat.completion.chunk` frames |
| 12 | Deduplication | PASS | second identical request → `deduplicated: true` |
| 13 | Persistent queue | PASS | `queued` → `done`, attempts 1 |
| 14 | Persistence across restart | PASS | 13 ledger rows survived |
| 15 | Backup + restore | PASS | encrypted dump restored into throwaway DB (6 tables, 13 rows) |
| 16 | Firewall / SSH | PASS | ufw deny-incoming; key-only SSH |
| 17 | Autostart after reboot | PASS | systemd 12 s, all containers `restarts=0`, data intact |

## Phase 2 — provider activation & quota intelligence (2026-11-25)

### Unit tests — `api/tests/test_phase2.py` (12 passed, 0.21 s)

```
12 passed in 0.21s
```

Covered: duration parsing (`1m30s`, `500ms`, epoch, ISO), silent-provider →
`None`, OpenAI-style `x-ratelimit-*` parsing, `Retry-After` only, missing fields
stay `None`, confidence mapping, synthetic exclusion, OpenRouter `:free` rule,
unknown pricing blocked, paid/payment-method blocked, `extra_env_required`.

Run command (note the explicit DNS, see the incident below):

```bash
docker run --rm --dns 1.1.1.1 -v /opt/hydra/api:/src -w /src hydra-api:local \
  sh -c 'pip install -q pytest && python -m pytest -q tests'
```

### Live acceptance — `acceptance-phase2.sh` (17/17 PASS)

| Check | Result |
| --- | --- |
| `/v1/usage` without key → 401 | PASS |
| `/v1/usage` with full API key → 200, `scope=api` | PASS |
| `/v1/usage` with usage key → 200, `scope=usage` | PASS |
| garbage key → 401 | PASS |
| payload has providers / totals / system / policy | PASS |
| no fabricated quota (estimated+unknown expose no limits) | PASS |
| mock absent from `/v1/usage` by default | PASS |
| mock present only with `include_synthetic=1`, flagged | PASS |
| aliases never include synthetic provider | PASS |
| exact `mock/mock-chat` still routable for tests | PASS |
| real inference → `provider=pollinations`, `zero_cost=true`, 3677 ms | PASS |
| TLS `https://…:8443/healthz` → 200 | PASS |
| mobile breakpoint present in CSS | PASS |
| 3 workflows imported | PASS |
| all workflows inactive | PASS |
| existing services healthy | PASS |
| synthetic counters excluded from real totals (`synthetic=10`, real=6 at run time) | PASS |

`SUMMARY: pass=17 fail=0`

### n8n read-only scope

Executed from inside the n8n container with its own key:

```
scope: usage
routable_providers: 1
requests_24h: 7   tokens_24h: 1041
queued: 0 running: 0
providers: 12
PASS  n8n can read /v1/usage with its own scoped key
```

## Incidents found and fixed during Phase 2

1. **`/admin/api/usage` returned 500** — a leftover `ORDER BY ... window` survived
   the reserved-word rename. Fixed to `window_kind`; all admin endpoints now 200.
2. **Container DNS broke** — the host resolv.conf listed a dead `192.168.0.1`
   before `192.168.68.1`; Docker's embedded resolver timed out on it. Fixed by
   pinning DNS on the NetworkManager connection and by setting explicit `dns:` for
   api, mock, litellm and n8n in compose.
3. **nginx returned 502 after an api recreate** — static `proxy_pass http://api:8000`
   cached the old container IP. Replaced with a `resolver` + `upstream … resolve`
   block so nginx re-resolves the container address.
4. **litellm and n8n did not return after `systemctl restart docker`** — clean
   exit (0) is not restarted by `unless-stopped`. They were started again with
   `docker compose up -d` / `--profile automation up -d n8n`.
5. **The self-signed TLS private key was accidentally committed** in `69cf513`
   because `certs/` was not ignored. It was removed from the index, `certs/` was
   added to `.gitignore`, and the certificate was **rotated** (new fingerprint
   `23:5A:BF:D9:…:6F:58`); TLS returned 200 afterwards. The old key still exists
   in this repo's local history only — the repository has no remote and the key
   was live for under half an hour, but this is recorded rather than hidden.

## Not claimed

- Memory limits are not enforced: the kernel exposes cgroup v2 controllers
  `cpuset/cpu/io/pids` only, so `mem_limit` would be discarded.
- Pollinations reported no quota headers, so `quota_snapshot` is empty for it and
  its quota source is `estimated`. Header parsing is proven by unit tests, not by
  a live provider, because no configured provider emits them.
- n8n engine execution of the imported workflows is pending an owner account;
  the exact HTTP call the node makes was verified manually instead.
- Postgres 16 is below n8n 2.x's supported range (warning only at this time).
