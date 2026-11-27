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
5. **The self-signed TLS private key was accidentally committed** in `1a82fea`
   because `certs/` was not ignored. It was removed from the index, `certs/` was
   added to `.gitignore`, and the certificate was **rotated** (new fingerprint
   `23:5A:BF:D9:…:6F:58`); TLS returned 200 afterwards. The old key still exists
   in this repo's local history only — the repository has no remote and the key
   was live for under half an hour, but this is recorded rather than hidden.

## Phase 3 — live provider activation (2026-11-25)

### Credential + auth probe (no secrets printed)

| Provider | Key | `GET /models` | Models | Result |
| --- | --- | --- | --- | --- |
| groq | stored (len 56) | 200 | 11 | authenticated, **pricing non-zero** |
| openrouter | stored (len 73) | 200 | 434 (11 `:free`) | authenticated |
| gemini | stored (len 53) | 200 | 65 | authenticated |
| cloudflare | stored (len 52) | skipped | — | **`CLOUDFLARE_ACCOUNT_ID` missing** |
| mistral | stored (len 45) | 200 | 51 | authenticated, blocked by policy |
| cohere | stored (len 40) | 200 | 37 | authenticated, trial-only |

### Live smoke tests (one real request per candidate)

| Provider | Model | HTTP | Latency | Verification |
| --- | --- | --- | --- | --- |
| groq | `openai/gpt-oss-120b` | 200 | 383 ms | headers 1000 req / 8000 tok per minute; **list price non-zero** |
| groq | `openai/gpt-oss-20b` | 200 | 472 ms | same |
| groq | `qwen/qwen3.8-27b` | 200 | 154 ms | same |
| openrouter | `nvidia/nemotron-3.5-lightning:free` | 200 | 421 ms | **`usage.cost = 0`**, pricing `0/0` |
| openrouter | `recursive/flint-v1.0:free` | 200 | 859 ms | cost 0 |
| openrouter | `liquid/lfm-3-1.7b:free` | 200 | 609 ms | cost 0 |
| openrouter | `nvidia/nemotron-3.5-super-vl:free` | 200 | — | **vision**: 32×32 PNG, 299 tokens, cost 0 |
| openrouter | `google/gemma-4-31b-it:free` | 429 | — | upstream throttle, correctly cooled down |
| gemini | `gemini-2.5-flash-lite` | 200 | 1056 ms | real usage returned, free tier |
| gemini | `gemini-2.5-flash` | 404 | — | retired for new accounts |
| gemini | `gemini-3.8-flash` | 503 | — | upstream high demand, not used |

### Activated fabric

3 routable providers, 6 models, all six aliases present:

```
hydra-auto           gemini, openrouter, pollinations
hydra-code           openrouter, pollinations
hydra-reasoning      openrouter, pollinations
hydra-fast           gemini, openrouter, pollinations
hydra-long-context   gemini, openrouter
hydra-vision         openrouter
```

Real gateway requests (through nginx, with the API key):

| Model | HTTP | Provider | zero_cost | Latency |
| --- | --- | --- | --- | --- |
| `openrouter/nvidia/nemotron-3.5-lightning:free` | 200 | openrouter | true | 696 ms |
| `gemini/gemini-2.5-flash-lite` | 200 | gemini | true | 678 ms |
| `pollinations/openai` | 200 | pollinations | true | 3149 ms |
| `hydra-auto` (acceptance run 1) | 200 | gemini | true | 565 ms |
| `hydra-auto` (acceptance run 2) | 200 | openrouter | true | 632 ms |

### Capacity

| Provider | Source | Daily | Monthly |
| --- | --- | --- | --- |
| pollinations | derived (86400 / 45 s) | 1,920 | 57,600 |
| openrouter | unknown (no quota headers) | null | null |
| gemini | unknown (docs no longer publish numbers) | null | null |

Aggregate is `1920 / day` from 1 of 3 routable providers; unknown providers are
excluded, never guessed. Models inside one provider are never summed.

### Automated suites

- Unit: **15 passed** (`python -m pytest -q tests`), including capacity
  provenance rules.
- Live acceptance `scripts/acceptance.sh`: **pass=20 fail=0 skip=0**, covering
  auth scope, provenance invariants, synthetic isolation, alias coverage,
  paid-provider blocking (groq/mistral/cohere → 503), real inference, TLS,
  mobile breakpoint, dashboard quota consumption and inactive n8n workflows.

## Phase 4 — maximum free capacity & account-aware routing (2026-11-25)

### Provider verification

| Provider | Auth | Account evidence | Verdict |
| --- | --- | --- | --- |
| groq | 200, 11 models | console: Personal / Default / Free / $0, per-model limits | **activated**, 9 models |
| gemini | 200, 65 models | console: Free tier, billing not set up | **activated**, 3 models |
| openrouter | 200, 434 models (11 `:free`) | catalog price `0/0` + live `cost: 0` | **activated**, 4 models |
| pollinations | no key needed | anonymous tier, 45 s observed | **active**, 1 RPM limiter |
| cloudflare | **401 / 403** (error 10000 / 9109) | account id set, `/ai/usage` 404 | **blocked** |
| mistral | 200, 51 models | free API withdrawn | blocked |
| cohere | 200, 37 models | trial/evaluation only | blocked |

### Live smoke tests through the gateway (all HTTP 200, zero_cost true)

| Model | Tokens | Notes |
| --- | --- | --- |
| groq/openai/gpt-oss-120b | 111 | headers captured |
| groq/openai/gpt-oss-20b | 113 | headers captured |
| groq/qwen/qwen3.8-27b | 17 | fastest (154 ms direct) |
| groq/allam-2-7b | 13 | high-RPD budget model |
| groq/openai/gpt-oss-safeguard-20b | — | exact id only; 413 at first (default `max_tokens` vs 2000 TPM), passes with `max_tokens: 8` |
| gemini/gemini-3.5-flash-lite | 5 | new primary volume route |
| openrouter/*:free ×2, pollinations | — | regressions re-verified |

### Quota engine evidence

- `quota_snapshot` now holds **provider-reported** values from Groq headers:
  `requests_limit 7000 / remaining 6999`, `tokens_limit 6000 / remaining 5926`,
  reset timestamp present.
- `usage_counter` rows show per-model minute and day windows with request and
  token counts; reservations roll back on failure and settle to actual usage.
- A **413 on one Groq model no longer cools the provider** — verified by the
  safety-model retry succeeding while other Groq models kept serving.

### Capacity

```
theoretical_daily_requests  = 10540   (user_verified_console per-model sum)
verified_model_tpd_sum      = 1100000
independence_verified       = false
aggregate_daily_requests    = null     (never invented)
stt_audio_seconds_per_day   = 57600
neurons                     = null     (cloudflare blocked)
```

### Automated suites

- Unit: **20 passed** (`pytest`), including account-aware policy, expiry
  fail-closed, safety-model alias exclusion and capacity-honesty assertions.
- Live acceptance `scripts/acceptance.sh`: **pass=23 fail=0 skip=0**.

### Incidents fixed in Phase 4

1. `usage_counter.window` hit the PostgreSQL reserved word; column renamed to
   `window_kind`, including the `ON CONFLICT` target.
2. Model-scoped HTTP errors were cooling the whole provider. Failure
   classification now scopes 400/404/413/422/5xx/timeout to the model and only
   401/402/403/429 to the provider.
3. The safety-model acceptance check failed because the request omitted
   `max_tokens` (Groq defaults exceed the model's 2000 TPM). Fixed the check;
   the gateway behaviour was correct.

## Phase 5 — assistant + Obsidian PWA (2026-11-25)

### Assistant suite — `scripts/test-assistant.sh` (22/22 PASS)

| Area | Evidence |
| --- | --- |
| Auth | `/assistant/api/bootstrap` → 401 without session, 200 with cookie |
| PWA shell | `/app/`, `manifest.webmanifest`, `sw.js`, `icons/icon.svg` → 200 |
| Turn 1 | real inference via gateway: provider `groq`, model `gpt-oss-120b`, 278 tokens |
| Turn 2 | follow-up answered; context preserved |
| Persistence | 4 messages stored, title auto-generated |
| Search / export | conversation found by title; Markdown export starts with `#` |
| Memory | create → search (`Raspberry`) → delete, all verified |
| Tool loop | natural-language "Utwórz zadanie w tle…" → `create_task` executed, task in queue |
| Task lifecycle | pause → `paused`, resume → queued, cancel → `cancelled`, detail has events |
| Limits / workflows | `/assistant/api/limits` 200; 5 workflows listed |

### Screenshots (real renders, Chrome headless)

`screenshots/` contains 390 px captures of every screen (home, chat, history,
tasks, limits, memory, settings), 360/412/430 px captures of home/chat/tasks, and
a 1280 px desktop capture. They were produced with a same-origin iframe harness
(`/app/frame.html?w=…`) because Chrome on Windows clamps window width, which
otherwise crops the right edge.

### Visual corrections applied after inspection

- Bottom tab bar was rendering above content → `order: 2` and explicit
  `overflow-x` hardening.
- Buttons now wrap instead of overflowing at 360 px.

### Regression

- Unit tests: **20 passed**.
- Phase 4 gateway acceptance: **pass=23 fail=0 skip=0**.

### Known gaps (not claimed as done)

- Push notifications are not implemented (no VAPID/service-worker push).
- n8n owner account is still missing, so `run_approved_workflow` refuses by
  design; workflows are listed but not executable from chat.
- Tailscale is prepared but not authenticated — remote access is unverified.
- Research workflow needs a permitted search integration; without it the
  assistant reports the blocker rather than fabricating sources.
- PWA install on Android requires trusting the certificate or Tailscale HTTPS;
  a self-signed warning alone is not sufficient.
- Syntax highlighting uses a plain monospace block, not a highlighter library.

## Not claimed

- Memory limits are not enforced: the kernel exposes cgroup v2 controllers
  `cpuset/cpu/io/pids` only, so `mem_limit` would be discarded.
- Pollinations reported no quota headers, so `quota_snapshot` is empty for it and
  its quota source is `estimated`. OpenRouter and Gemini return no rate-limit
  headers either, so their per-minute/day tokens remain `unknown`. Header parsing
  is proven by unit tests and by Groq's live headers, but Groq is not routable.
- Groq is authenticated but not routable; its advertised prices contradict the
  zero-cost policy. Mistral and Cohere are authenticated and deliberately blocked.
- Cloudflare could not be exercised at all without `CLOUDFLARE_ACCOUNT_ID`.
- Vision is verified for `nemotron-3.5-super-vl:free` only; Gemini is declared
  text-only in the registry because image input was not proven there.
- n8n engine execution of the imported workflows is pending an owner account;
  the exact HTTP call the node makes was verified manually instead.
