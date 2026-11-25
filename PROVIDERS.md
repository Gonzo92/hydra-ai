# Provider registry — Phase 3

Source of truth: [`registry/providers.yaml`](registry/providers.yaml).
Only `FREE_VERIFIED` + `zero_cost_guaranteed` + pricing `0/0` is ever routable.

| Provider | Status | Evidence (2026-11-25) | Routable |
| --- | --- | --- | --- |
| **openrouter** | FREE_VERIFIED | 4 `:free` models verified live, `usage.cost = 0`, `/models` pricing `0/0` | 4 models |
| **gemini** | FREE_VERIFIED | flash-lite HTTP 200 with real usage; free tier per Google docs | 1 model |
| **pollinations** | FREE_VERIFIED | HTTP 200, `user_tier=anonymous`, no key/card, 45 s spacing | 1 model |
| **groq** | FREE_UNVERIFIED | key works; headers show 1000 req / 8000 tok per minute, but `/models` advertises **non-zero prices** | blocked |
| **cloudflare** | REQUIRES_CONFIGURATION | token stored, **`CLOUDFLARE_ACCOUNT_ID` missing** | blocked |
| **mistral** | PAID_BLOCKED | key authenticates (51 models) but free API access was withdrawn | blocked |
| **cohere** | PAID_BLOCKED | key authenticates (37 models) but trial credentials are evaluation-only | blocked |
| **cerebras** | PAID_BLOCKED | no renewable free tier | blocked |
| **llm7** | PAID_BLOCKED | paid aggregator | blocked |
| sambanova / nvidia / huggingface / zai | REQUIRES_CONFIGURATION | no key configured | blocked |
| mock | FREE_VERIFIED (synthetic) | local test double | excluded |

## Active models

| Model id | Provider | Context | Tools | Vision | Capabilities |
| --- | --- | --- | --- | --- | --- |
| `nvidia/nemotron-3.5-lightning:free` | openrouter | 1,000,000 | yes | no | auto, reasoning, fast, long-context |
| `nvidia/nemotron-3.5-super-vl:free` | openrouter | 1,000,000 | yes | **yes** | auto, vision, long-context |
| `recursive/flint-v1.0:free` | openrouter | 262,144 | yes | no | auto, code, long-context |
| `liquid/lfm-3-1.7b:free` | openrouter | 262,144 | yes | no | auto, fast, long-context |
| `gemini-2.5-flash-lite` | gemini | 1,048,576 | yes | no | auto, fast, long-context |
| `openai` (gpt-oss-20b) | pollinations | — | yes | no | auto, code, reasoning, fast |

Aliases: all six exist — `hydra-auto`, `hydra-code`, `hydra-reasoning`,
`hydra-fast`, `hydra-long-context`, `hydra-vision` (vision only from OpenRouter VL).

## Why Groq is not routable

This is the trap the project exists to avoid. A working key is **not** proof of
free inference:

- `GET /models` on Groq returns `pricing.prompt = 0.00000015` and
  `pricing.completion = 0.0000006` for `gpt-oss-120b`, i.e. $0.15 / $0.60 per 1M.
- Live responses carry `x-ratelimit-limit-requests: 1000` and
  `x-ratelimit-limit-tokens: 8000`, which look like free-tier limits.
- The API exposes no plan or billing status, so free-tier membership cannot be
  proven from outside the console.

Therefore Groq is `FREE_UNVERIFIED`: the integration is complete and its models
are listed with their real list prices (which keeps them non-routable by
construction). To activate it, confirm in the Groq console that the account has
no billing and is on the free tier, then change `status` to `FREE_VERIFIED` and
set the prices to `0.0` — only if that is truly the case.

## Why Mistral and Cohere stay blocked

Both keys authenticate and enumerate dozens of models. Authentication says
nothing about billing. Per the operator's Phase 2 directive Mistral no longer
includes API access in its free mode, and Cohere trial keys are evaluation-only.
Routing either would violate the zero-cost policy, so both remain `PAID_BLOCKED`
with the working credentials still stored (no data lost).

## Cloudflare: what is missing

The API token is stored and was verified as present. Model discovery cannot even
be attempted because the base URL needs the account id:

```
https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1
```

Set `CLOUDFLARE_ACCOUNT_ID` in `/opt/hydra/.env` (from the Cloudflare dashboard
URL or `wrangler whoami`) and restart the api. Even then, routing stays blocked
because the free daily "neurons" allowance is account-wide and overage is
billable.

## Quota reality

| Provider | Source | Confidence |
| --- | --- | --- |
| pollinations | derived: 86400 / 45 s = **1920 req/day** | estimated |
| openrouter | no quota headers returned | unknown |
| gemini | Google no longer publishes per-model numbers (AI Studio only) | unknown |

Groq does return headers, but it is not routable, so those numbers are deliberately
not used for capacity. The dashboard never sums models inside one provider, and
excludes unknown providers from the aggregate instead of guessing.

## Runbook: activate a key that already authenticates

```bash
cd /opt/hydra
docker compose exec -T api python /app/scripts/probe_providers.py    # auth + model discovery
docker compose exec -T api python /app/scripts/inventory_models.py   # candidate list
docker compose exec -T api python /app/scripts/smoke_models.py       # one real request per candidate
```

Then edit `registry/providers.yaml`: set `status: FREE_VERIFIED`, record
`verified_at`, add the model with `pricing_*_per_1m: 0.0`, then restart the api
(or POST `/admin/api/registry/reload` with a dashboard session).

Scripts never print credentials — only presence, length, HTTP status and models.
