# Provider registry

Source of truth: [`registry/providers.yaml`](registry/providers.yaml).
Status is enforced at runtime — only `FREE_VERIFIED` with proven zero pricing is
ever routable.

| Provider | Status | Verified | Zero-cost guarantee | Needs key | Commercial use |
| --- | --- | --- | --- | --- | --- |
| mock | FREE_VERIFIED | 2026-11-24 | yes (local) | no | allowed |
| pollinations | FREE_VERIFIED | 2026-11-24 | yes (anonymous tier) | no | unknown |
| llm7 | PAID_BLOCKED | 2026-11-24 | no — paid aggregator | — | — |
| groq | REQUIRES_CONFIGURATION | — | unverified | yes | unknown |
| openrouter | REQUIRES_CONFIGURATION | — | unverified (`:free` only) | yes | unknown |
| gemini | REQUIRES_CONFIGURATION | — | unverified | yes | unknown |
| mistral | REQUIRES_CONFIGURATION | — | unverified | yes | unknown |
| cerebras | REQUIRES_CONFIGURATION | — | unverified | yes | unknown |
| sambanova | REQUIRES_CONFIGURATION | — | unverified | yes | unknown |
| nvidia | REQUIRES_CONFIGURATION | — | unverified, credits finite | yes | unknown |
| huggingface | REQUIRES_CONFIGURATION | — | unverified, included credits | yes | unknown |
| cloudflare | REQUIRES_CONFIGURATION | — | unverified, overage billable | yes | unknown |
| zai | REQUIRES_CONFIGURATION | — | unverified | yes | unknown |

## Evidence behind the two verified entries

**pollinations** — `POST https://text.pollinations.ai/openai/chat/completions`
returned HTTP 200 with `user_tier: "anonymous"`, real `usage` accounting and no
key. The anonymous tier enforces one reply per 45 s per IP; exceeding it returns
HTTP 402 with `FREE_LIMIT` and a `Retry after Ns` message that the orchestrator
parses into a precise cooldown. No payment method exists on this tier, so there
is no path to a charge.

**mock** — our own deterministic container. Never leaves the Pi.

## Evidence against llm7

`llm7.io` describes itself as "One LLM API. Over 50% lower prices." — a paid
aggregator. A keyless probe returned `model_unavailable`. Classified
`PAID_BLOCKED`; it is excluded from LiteLLM config generation and from routing.

## What each remaining provider needs

Add the key in **API Credentials**, then re-verify pricing and limits from the
official documentation **before** flipping the status to `FREE_VERIFIED`:

1. Confirm the free tier still exists and that no payment method is attached.
2. Confirm the specific model's input and output price is exactly 0.
3. Confirm commercial-use terms if you plan commercial work.
4. Record `verified_at` and the evidence in this file.
5. Set `pricing_input_per_1m: 0.0` and `pricing_output_per_1m: 0.0` on the model
   entry, list its `capabilities`, then **Settings → Reload registry**.

Registration links are listed per provider in the dashboard under
**API Credentials**, and mirrored in the `docs:` field of the registry.

## Rules for future entries

- Never guess limits. Leave them empty and say "unverified".
- Never mark a provider `FREE_VERIFIED` on the basis of a blog post; use the
  official documentation plus a successful live request.
- Trialing a paid provider "just to test" is out of scope by design.
