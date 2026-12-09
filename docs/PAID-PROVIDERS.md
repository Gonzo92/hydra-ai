# Paid providers (explicit opt-in)

HYDRA is **free first, not free only**. Free tiers and local models are the
default. A paid provider is a deliberate choice, and the code only lets it serve
traffic through a narrow, explicit route.

## The switch

| `HYDRA_STRICT_ZERO_COST` | Behaviour |
| --- | --- |
| `true` (default) | Every `PAID` provider is refused with `status_paid`. Nothing else changes. |
| `false` | A `PAID` provider may serve traffic, but only under the rules below. |

Unknown or zero pricing is refused in **both** modes. An empty free pool still
returns `503 hydra_no_capacity`; it never "upgrades" to a paid model.

## Registry entry

A paid provider uses the dedicated status `PAID` (do not reuse `FREE_*`) and
must declare both prices per 1M tokens. A model meant for the `hydra-paid` alias
lists `paid` in its capabilities.

```yaml
providers:
  - id: example-paid
    name: Example Paid API
    status: PAID
    base_url: https://api.example.com/v1
    auth: bearer
    api_key_env: EXAMPLE_API_KEY
    requires_payment_method: true
    commercial_use: allowed
    models:
      - id: example-large
        name: Example Large
        capabilities: [auto, paid, reasoning]
        context: 128000
        pricing_input_per_1m: 0.60
        pricing_output_per_1m: 2.40
```

The key can also be stored from the admin panel. `pricing_input_per_1m` and
`pricing_output_per_1m` must both be greater than zero; `null`, missing or `0`
makes the model unroutable (`paid_pricing_unknown` / `paid_pricing_not_positive`).

## What a paid request needs

All of these, or the model is rejected:

1. `HYDRA_STRICT_ZERO_COST=false`.
2. Provider enabled in the admin panel.
3. API key present (env var or encrypted DB key).
4. Known, positive input and output prices.
5. An explicit request: the exact model id `provider/model`, or the
   `hydra-paid` alias.
6. A background job may use it only when pinned to that exact model id.

An unpinned background job and `hydra-auto` never select a paid model. A paid
model is never used as a fallback for a free request.

## Visibility

- `GET /v1/models` and the admin panel list paid models with
  `pricing_input_per_1m`, `pricing_output_per_1m`, `paid: true` and
  `billing: "paid, charged per token"`.
- `request_log` stores `is_paid` and `cost_usd`. `cost_usd` is an estimate made
  only from **provider-reported** usage and the catalog price, so it is a
  bookkeeping hint, not an invoice.

## Rejection reasons

| Reason | Meaning |
| --- | --- |
| `status_paid` | Strict zero-cost mode is on |
| `paid_requires_explicit_request` | Not pinned and not `hydra-paid` |
| `paid_pricing_unknown` | Input or output price missing |
| `paid_pricing_not_positive` | A price is zero or negative |
| `disabled_in_dashboard` | Provider switched off |
| `missing_api_key` | No key available |
