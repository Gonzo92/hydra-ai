# Architecture

```
            LAN / Tailscale only
                    │
              ┌─────▼─────┐
              │   nginx   │  :8080  static dashboard + reverse proxy
              └─────┬─────┘
        /admin/api  │  /v1
              ┌─────▼──────────────────────────────┐
              │   HYDRA API (FastAPI)              │
              │   policy → routing → ledger → queue│
              └───┬───────────┬───────────────┬────┘
                  │           │               │
            ┌─────▼────┐ ┌────▼─────┐  ┌──────▼──────┐
            │ Postgres │ │ provider │  │    mock     │
            │ state +  │ │  direct  │  │  provider   │
            │ ledger   │ │  HTTPS   │  │  (tests)    │
            └──────────┘ └──────────┘  └─────────────┘
```

## Request path

1. `nginx` terminates HTTP on the LAN and proxies `/v1/*` without buffering
   (streaming safe) and `/admin/api/*` for the dashboard.
2. `HYDRA API` authenticates the caller (`Authorization: Bearer <HYDRA_API_KEY>`).
3. The model name is resolved: `hydra-<capability>` → capability, or
   `provider/model` → exact model.
4. The **policy engine** filters the registry. A provider is routable only when
   *all* of these hold:
   - `status == FREE_VERIFIED`
   - `zero_cost_guaranteed == true`
   - `requires_payment_method == false`
   - model pricing is explicitly `0 / 0` per 1M tokens (`HYDRA_STRICT_ZERO_COST`)
   - `commercial_use != restricted` (unless `HYDRA_ALLOW_RESTRICTED_TERMS`)
   - not in cooldown, enabled in the dashboard, key present if required
5. Candidates are ordered by error streak, then last observed latency.
6. The request is sent to the best candidate. On 429/5xx/timeout the provider is
   put in cooldown and the next candidate is tried.
7. Every attempt is written to `request_log`; consumption is added to
   `quota_window` marked `source='estimated'` unless the provider returned usage.

If nothing is eligible, a synchronous call returns **HTTP 503** with
`hydra_no_capacity` and the reasons per provider. Asynchronous jobs stay queued
and retry with exponential backoff until capacity returns.

## Why execution is direct (and why LiteLLM is still deployed)

LiteLLM is excellent at provider adapters, but its model list is fixed at process
start. Provider keys entered in the dashboard are stored encrypted in Postgres,
so a LiteLLM-only design would require restarting the proxy on every key change
and would leave the zero-cost policy split across two components.

Therefore:

- `HYDRA_EXECUTION=direct` (default) — the orchestrator calls OpenAI-compatible
  provider endpoints itself, so per-request keys and policy live in one place.
- `HYDRA_EXECUTION=litellm` — routes through LiteLLM, which is deployed with the
  same zero-cost-filtered model set (`scripts/gen_litellm_config.py`).

Both paths only ever see `FREE_VERIFIED` models with proven zero pricing.

## Quota intelligence

Two rules: never invent a number, and always carry provenance.

| Source | Meaning | Confidence |
| --- | --- | --- |
| `provider` | Parsed from upstream headers (`x-ratelimit-*`, `Retry-After`) | high |
| `estimated` | Counted locally in `quota_window`; limits unknown | medium |
| `unknown` | No traffic and no headers | none |

`quota.parse_quota_headers` understands durations (`1m30s`, `500ms`), epoch
seconds and milliseconds, and ISO timestamps. Parsed snapshots are stored in
`quota_snapshot`; failures land in `provider_cooldown_log`. Fields that were not
reported stay `None` and render as "unknown" in the dashboard.

`GET /v1/usage` (scoped, read-only) and `GET /admin/api/quotas` (session) return
the same payload: providers, per-model usage, availability
(`up`/`cooldown`/`not_configured`/`disabled`/`not_verified`), reset countdowns,
system metrics and totals. `requests_24h` excludes synthetic traffic, which is
reported separately as `synthetic_requests_24h`.

## Synthetic isolation

The `mock` provider is flagged `synthetic: true`. It is excluded from alias
routing, from `/v1/models`, from `/v1/usage` and from every statistic. Setting
`HYDRA_SYNTHETIC_ROUTING=true` (tests only) re-enables it; an exact
`mock/<model>` request still works so failure paths can be exercised without
spending real quota. `request_log.synthetic` records which rows are synthetic.

## Data model

| Table | Purpose |
| --- | --- |
| `request_log` | one row per upstream attempt (status, latency, tokens, error) |
| `provider_state` | enabled flag, cooldown, error streak, last success/latency |
| `provider_keys` | Fernet-encrypted provider credentials |
| `quota_window` | rolling consumption, labelled `estimated` vs `provider` |
| `quota_snapshot` | last provider-reported quota per provider (headers) |
| `provider_cooldown_log` | audit trail of every cooldown decision |
| `task_queue` | async jobs, attempts, next retry, dedupe key |
| `app_config` | admin argon2 hash and other persisted settings |

## Honest limitations

- Cooldown granularity is **per provider**, not per model. A 429 from one
  OpenRouter upstream model cools the whole provider; the router then falls back
  to another provider. Per-model cooldown is tracked in `TASKS.md`.

- The host kernel exposes cgroup v2 controllers `cpuset/cpu/io/pids` **without
  `memory`**. Container RAM ceilings are therefore unenforceable; `mem_limit`
  would be silently discarded, so it is not used. `pids` limits, zram swap and
  the System Health page are the mitigation.
- Quota values are local estimates unless a provider reports usage. They are
  never presented as provider truth.
- Provided free tiers change without notice. Every registry entry carries a
  `verified_at` date and must be re-verified on a schedule.
- Streaming failover can only happen before the first byte is sent.
