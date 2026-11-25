# Provider registry — Phase 4

Source of truth: [`registry/providers.yaml`](registry/providers.yaml).

Cost verdict = **catalog price is zero** OR **the account is provably free**
(plan `free`, billing off, overage blocked, verified evidence, not expired).
Catalog prices are never overwritten. Unknown anything → fail closed.

## Provider summary

| Provider | Auth | Account plan | Billing | Overage | Active models | Daily quota | Routing |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **groq** | OK | free (console) | off (console) | blocked | 9 (4 general, 2 STT, 3 safety) | 10,000 req/d general · 1.1M tok/d | **active** |
| **gemini** | OK | free (console) | off (console) | blocked | 3 general | 540 req/d · 500k in-TPM | **active** |
| **openrouter** | OK | not claimed | unknown | unknown | 4 `:free` | unknown | **active** (catalog price 0 proven) |
| **pollinations** | n/a | none | n/a | n/a | 1 | theoretical 1,920/d | **active**, 1 RPM limiter |
| **cloudflare** | **token rejected** | — | — | billable | 0 | — | blocked |
| **mistral** | OK | paid path | — | — | 0 | — | blocked (no free API) |
| **cohere** | OK (trial) | trial | — | — | 0 | — | blocked (evaluation only) |
| cerebras | — | — | — | — | 0 | — | blocked |
| llm7 | — | — | — | — | 0 | — | blocked (paid aggregator) |
| sambanova / nvidia / huggingface / zai | none | — | — | — | 0 | — | no credentials |

## Groq — verified free

Operator-verified in the console: **Personal / Default Project / Free / $0**.
Per-model limits are `user_verified_console` and enforced by the quota engine
(RPM and RPD at reserve time, TPM/TPD accounted as estimated until provider
headers arrive — Groq does send `x-ratelimit-*`, which is now captured).

| Model | RPM | RPD | TPM | TPD | Capabilities |
| --- | --- | --- | --- | --- | --- |
| openai/gpt-oss-120b | 30 | 1000 | 8000 | 200000 | auto, code, reasoning, long-context, json, tools |
| openai/gpt-oss-20b | 30 | 1000 | 8000 | 200000 | auto, code, fast, long-context, json, tools |
| qwen/qwen3.8-27b | 30 | 1000 | 8000 | 200000 | auto, code, fast, long-context, vision, json, tools |
| allam-2-7b | 30 | 7000 | 6000 | 500000 | auto, fast |
| whisper-large-v3 | 20 | 2000 | — | — | stt (7200 s/h, 28800 s/d) |
| whisper-large-v3-turbo | 20 | 2000 | — | — | stt (7200 s/h, 28800 s/d) |
| gpt-oss-safeguard-20b | 3 | 1000 | 2000 | 200000 | safety only |
| llama-prompt-guard-2-22m / -86m | 30 | 14400 | 15000 | 500000 | safety only |

Smoke tests (2026-11-25, through the gateway): gpt-oss-120b 111 tok, gpt-oss-20b
113 tok, qwen 17 tok, allam 13 tok — all HTTP 200, `zero_cost: true`.
Safety models are reachable **only by exact id**, never by alias.

Note: gpt-oss-safeguard has a 2000 TPM ceiling. A request without `max_tokens`
made Groq return **413 request too large** — that is a model-scoped failure and no
longer cools the whole provider (see error classification below).

## Gemini — verified free

Console: **Gemini Project / Free tier / billing not set up**. Limits are
per-model console values; input TPM only (output tokens are not covered by the
published input TPM), reset daily per Google docs (midnight Pacific).

| Model | RPM | Input TPM | RPD | Role |
| --- | --- | --- | --- | --- |
| gemini-3.5-flash-lite | 15 | 250000 | 500 | primary high-volume route |
| gemini-2.5-flash-lite | 10 | 250000 | 20 | low-volume fallback |
| gemini-3.8-flash | 5 | 250000 | 20 | scarce strong model, reserved for hard tasks |

`gemini-3.8-flash` returned 503 (high demand) during smoke and is now in
model-level cooldown; the router falls back to other providers.
`gemini-2.5-flash` is retired for new accounts (404) and is not registered.
`Genie 4` has zero quota and is not registered.

## Cloudflare — blocked with a precise reason

- Account ID `d2c24d4f…` is persisted in `/opt/hydra/.env`.
- The stored token returns **401 / 403** (`error 10000 Authentication error`,
  `error 9109 Invalid access token`) for both the account endpoint and Workers AI
  model search. Permissions or the token itself are wrong.
- `/ai/usage` returns **404**, so there is no account-level usage API to enforce
  a neuron ceiling.
- Free daily neurons are account-wide and overage is **billable**.

Zero-cost operation cannot be enforced → it stays blocked. To unblock: create a
token with *Workers AI: Read* + *Account: Read* for that account, then re-run
`docker compose exec -T api python /app/scripts/phase4_inventory.py`, and only if
usage can be measured should routing be enabled.

## Capacity (honest arithmetic)

| Bucket | Value | Status |
| --- | --- | --- |
| Console per-model request sum | 10,540 / day | user-verified values, **theoretical** sum |
| Console per-model token sum | 1,100,000 / day | theoretical |
| Verified aggregate | **null** | independence never proven (we did not exhaust quotas) |
| Speech-to-text | 57,600 audio-seconds / day | console values (2 Whisper models) |
| Cloudflare neurons | null | blocked |
| Monthly projection | 316,200 req | theoretical = daily × 30 |

The dashboard and `/v1/usage` report `verified_model_rpd_sum` and
`theoretical_daily_requests` separately from `aggregate_daily_requests`, which
stays `null` until sharing is verified. Models inside one provider are never
summed as independent capacity in the "verified" bucket.

## Error classification (new in Phase 4)

| Signal | Scope |
| --- | --- |
| 401 / 402 / 403 | provider cooldown (auth, billing, plan) |
| 429 | provider **and** model cooldown |
| 400 / 404 / 413 / 422 / 5xx / timeout | model cooldown only |

This is why a 413 on one Groq model no longer disables the other eight.

## Runbook

```bash
docker compose exec -T api python /app/scripts/phase4_inventory.py   # ids + permissions
docker compose exec -T api python /app/scripts/probe_providers.py    # auth + model discovery
docker compose exec -T api python /app/scripts/smoke_models.py       # one real request per candidate
bash scripts/acceptance.sh                                           # 23 live checks
```

Scripts print presence/length/status/model ids only — never a credential.
