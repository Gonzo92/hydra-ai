# Provider registry

Source of truth: [`registry/providers.yaml`](registry/providers.yaml).
Only `FREE_VERIFIED` providers with proven zero pricing are ever routable.

| Provider | Status | Verified | Zero-cost guarantee | Credentials | Notes |
| --- | --- | --- | --- | --- | --- |
| mock | FREE_VERIFIED (synthetic) | 2026-11-24 | yes (local) | none | Excluded from routing and from real statistics |
| pollinations | FREE_VERIFIED | 2026-11-25 | yes (anonymous tier) | none | 1 req / 45 s per IP |
| groq | REQUIRES_CONFIGURATION | — | unverified | API key | Free-tier headers must be confirmed |
| openrouter | REQUIRES_CONFIGURATION | — | unverified | API key | Only `:free` model ids are accepted |
| gemini | REQUIRES_CONFIGURATION | — | unverified | API key | Free tier trains on prompts |
| cloudflare | REQUIRES_CONFIGURATION | — | unverified | **token + account id** | Overage billable |
| sambanova | REQUIRES_CONFIGURATION | — | unverified | API key | — |
| nvidia | REQUIRES_CONFIGURATION | — | unverified | API key | Finite credits, may need billing |
| huggingface | REQUIRES_CONFIGURATION | — | unverified | token | Monthly credits only |
| zai | REQUIRES_CONFIGURATION | — | unverified | API key | — |
| cerebras | PAID_BLOCKED | 2026-11-25 | no | — | No permanently renewable free tier (operator directive) |
| mistral | PAID_BLOCKED | 2026-11-25 | no | — | Free mode no longer includes API access (operator directive) |
| cohere | PAID_BLOCKED | 2026-11-25 | no | — | Trial credentials are evaluation-only and expire |
| llm7 | PAID_BLOCKED | 2026-11-24 | no | — | Self-described paid aggregator |

## Policy rules enforced at runtime

1. `status == FREE_VERIFIED`
2. `zero_cost_guaranteed == true`
3. `requires_payment_method == false`
4. model price is explicitly `0 / 0` per 1M tokens
5. `commercial_use != restricted` unless explicitly allowed
6. **`zero_cost_model_suffix`** — OpenRouter models must end in `:free`
7. `extra_env_required` — e.g. Cloudflare needs `CLOUDFLARE_ACCOUNT_ID`
8. provider not in cooldown, enabled in the dashboard, key present
9. synthetic providers are excluded unless explicitly requested or
   `HYDRA_SYNTHETIC_ROUTING=true`

## Verified evidence

**pollinations** — `POST https://text.pollinations.ai/openai/chat/completions`
returned HTTP 200 with `user_tier: "anonymous"`, real `usage` accounting and no
key. The anonymous tier enforces one reply per 45 s per IP; beyond that it returns
HTTP 402 `FREE_LIMIT` with a `Retry after Ns` message that the orchestrator parses
into a precise cooldown. No payment method exists on that tier.

**llm7** — describes itself as "One LLM API. Over 50% lower prices."; keyless
probe returned `model_unavailable`. Paid aggregator, blocked.

## What each pending provider still needs

1. Create the key at the provider (links in the dashboard under API Credentials).
2. Paste it in **API Credentials**; it is encrypted with `HYDRA_SECRET_KEY`.
3. Confirm from official docs that the specific model is priced 0 in and 0 out.
4. Add the model entry with `pricing_input_per_1m: 0.0`,
   `pricing_output_per_1m: 0.0`, its `capabilities`, and (for OpenRouter) the
   `:free` suffix.
5. Set `status: FREE_VERIFIED`, record `verified_at` and the evidence.
6. **Settings → Reload registry**, then send one real request to prove it.

## Rules for future entries

- Never guess limits; leave them empty and write "unverified".
- Never mark a provider verified on the strength of a blog post.
- Do not trial a paid provider "just to see"; it violates the zero-cost policy.
- Re-verify monthly: free tiers change without notice.
