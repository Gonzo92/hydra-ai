from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException

from . import crypto
from .config import settings
from .db import db
from . import quota
from .config import settings as _settings
from .registry import Candidate, registry

_client: httpx.AsyncClient | None = None
_dedupe: dict[str, tuple[float, dict]] = {}
_dedupe_lock = asyncio.Lock()

EXECUTION = os.getenv("HYDRA_EXECUTION", "direct").strip().lower()
SYNTHETIC_ROUTING = os.getenv("HYDRA_SYNTHETIC_ROUTING", "false").strip().lower() in {"1", "true", "yes", "on"}


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.request_timeout, connect=15.0),
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=8),
        )
    return _client


def now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- state


def provider_state() -> dict[str, dict]:
    rows = db.fetch_all("SELECT * FROM provider_state")
    return {r["provider_id"]: r for r in rows}


def model_state() -> dict[str, dict]:
    rows = db.fetch_all("SELECT * FROM model_state")
    return {f"{r['provider_id']}/{r['model_id']}": r for r in rows}


def _model_in_cooldown(state: dict | None) -> bool:
    if not state or not state.get("cooldown_until"):
        return False
    return state["cooldown_until"] > now()


PRIORITIES = {"background", "normal", "high", "interactive"}

# hydra-paid is the only alias that may select PAID providers. A pinned model id
# ("provider/model") is the other explicit request. hydra-auto never counts.
PAID_ALIAS = "paid"


def is_paid_request(alias: str, only: str | None) -> bool:
    return bool(only) or alias == PAID_ALIAS


def stored_key(provider_id: str) -> str | None:
    row = db.fetch_one("SELECT ciphertext FROM provider_keys WHERE provider_id = %s", (provider_id,))
    if not row:
        return None
    try:
        return crypto.decrypt(row["ciphertext"])
    except Exception:
        return None


def _in_cooldown(state: dict | None) -> bool:
    if not state or not state.get("cooldown_until"):
        return False
    return state["cooldown_until"] > now()


_KEY_CACHE: dict[str, tuple[float, str | None]] = {}


def _cached_key(provider_id: str, ttl: float = 120.0) -> str | None:
    """Decrypting a provider key on every request is wasted CPU."""
    now = time.time()
    hit = _KEY_CACHE.get(provider_id)
    if hit and now - hit[0] < ttl:
        return hit[1]
    value = stored_key(provider_id)
    _KEY_CACHE[provider_id] = (now, value)
    return value


def candidates_for(alias: str, *, state: dict[str, dict] | None = None,
                   only: str | None = None,
                   include_synthetic: bool | None = None,
                   priority: str = "normal",
                   prefer_fast: bool = False) -> tuple[list[Candidate], list[dict]]:
    if registry.loaded_at is None:
        registry.load()
    state = state if state is not None else provider_state()
    mstate = model_state()
    if include_synthetic is None:
        include_synthetic = SYNTHETIC_ROUTING
    if only:
        provider_id = only.split("/", 1)[0]
        target = registry.by_id(provider_id)
        if target is not None and target.synthetic:
            include_synthetic = True
    ok: list[Candidate] = []
    rejected: list[dict] = []
    paid_request = is_paid_request(alias, only)
    if priority == "background" and not only:
        # Background work may only reach paid models when pinned to one model;
        # the hydra-paid alias is not a pin.
        paid_request = False
    for provider in registry.providers:
        st = state.get(provider.id, {})
        enabled = st.get("enabled", True)
        cooldown = _in_cooldown(st)
        key = _cached_key(provider.id) if provider.needs_key else None
        for model in provider.models:
            if only and f"{provider.id}/{model.id}" != only:
                continue
            mkey = f"{provider.id}/{model.id}"
            allowed, reason = registry.eligibility(
                provider, model, db_key=key, enabled=enabled, cooldown=cooldown,
                model_cooldown=_model_in_cooldown(mstate.get(mkey)),
                alias=alias, include_synthetic=include_synthetic, exact=bool(only),
                paid_request=paid_request,
            )
            if allowed:
                ok.append(Candidate(provider=provider, model=model))
            else:
                rejected.append({"provider": provider.id, "model": model.id, "reason": reason})
    latency = {pid: (s.get("last_latency_ms") or 5000) for pid, s in state.items()}
    errors = {pid: (s.get("consecutive_errors") or 0) for pid, s in state.items()}
    mlatency = {k: (v.get("last_latency_ms") or 5000) for k, v in mstate.items()}
    merrors = {k: (v.get("consecutive_errors") or 0) for k, v in mstate.items()}

    for cand in ok:
        mkey = f"{cand.provider.id}/{cand.model.id}"
        if prefer_fast:
            # latency decides first; a per-model quota query per candidate is
            # pure overhead on the short-turn fast path
            cand.headroom = None
        else:
            cand.headroom = quota.counter_utilisation(cand.provider, cand.model).get("headroom")
        cand.mkey = mkey  # type: ignore[attr-defined]

    def score(cand: Candidate):
        mkey = f"{cand.provider.id}/{cand.model.id}"
        headroom = cand.headroom if cand.headroom is not None else 1.0
        if priority == "background":
            # background work prefers models with the most headroom, then latency
            return (merrors.get(mkey, 0), -headroom, mlatency.get(mkey, 5000))
        health = merrors.get(mkey, 0) + errors.get(cand.provider.id, 0)
        quality = cand.model.quality or 50
        latency = mlatency.get(mkey, 5000)
        if prefer_fast:
            # Short conversational turns: latency first (unmeasured models sort
            # last via the 5000 ms default), headroom only as a tie-breaker.
            return (health, latency, -headroom, -quality)
        # interactive/high: quality first, then health, then headroom, then latency
        return (health, -quality, -headroom, latency)

    ok.sort(key=score)
    return ok, rejected


def _upsert_state(provider_id: str, **fields) -> None:
    db.execute(
        "INSERT INTO provider_state (provider_id) VALUES (%s) ON CONFLICT (provider_id) DO NOTHING",
        (provider_id,),
    )
    if not fields:
        return
    assignments = ", ".join(f"{c} = %s" for c in fields) + ", updated_at = now()"
    values = list(fields.values()) + [provider_id]
    db.execute(f"UPDATE provider_state SET {assignments} WHERE provider_id = %s", values)


def mark_success(provider_id: str, latency_ms: int) -> None:
    _upsert_state(
        provider_id,
        consecutive_errors=0,
        cooldown_until=None,
        last_error=None,
        last_ok=now(),
        last_latency_ms=latency_ms,
    )


def mark_failure(provider_id: str, status: int | None, message: str, retry_after: float | None) -> None:
    st = provider_state().get(provider_id, {})
    consecutive = int(st.get("consecutive_errors") or 0) + 1
    if status == 429:
        base = retry_after if retry_after else 60
        cooldown = min(base * (2 ** (consecutive - 1)), 3600)
    elif status and 400 <= status < 500:
        cooldown = 120
    else:
        cooldown = min(30 * (2 ** (consecutive - 1)), 600)
    _upsert_state(
        provider_id,
        consecutive_errors=consecutive,
        cooldown_until=now() + timedelta(seconds=cooldown),
        last_error=f"{status}: {message}"[:500],
    )
    db.execute(
        "INSERT INTO provider_cooldown_log (provider_id, status, reason, cooldown_seconds) "
        "VALUES (%s, %s, %s, %s)",
        (provider_id, status, (message or "")[:300] or None, int(cooldown)),
    )


def mark_model_success(provider_id: str, model_id: str, latency_ms: int) -> None:
    db.execute(
        "INSERT INTO model_state (provider_id, model_id) VALUES (%s, %s) "
        "ON CONFLICT (provider_id, model_id) DO NOTHING",
        (provider_id, model_id),
    )
    db.execute(
        "UPDATE model_state SET consecutive_errors = 0, cooldown_until = NULL, last_error = NULL, "
        "last_ok = now(), last_latency_ms = %s, updated_at = now() "
        "WHERE provider_id = %s AND model_id = %s",
        (latency_ms, provider_id, model_id),
    )


def mark_model_failure(provider_id: str, model_id: str, status: int | None,
                       message: str, retry_after: float | None) -> None:
    db.execute(
        "INSERT INTO model_state (provider_id, model_id) VALUES (%s, %s) "
        "ON CONFLICT (provider_id, model_id) DO NOTHING",
        (provider_id, model_id),
    )
    row = db.fetch_one(
        "SELECT consecutive_errors FROM model_state WHERE provider_id = %s AND model_id = %s",
        (provider_id, model_id),
    ) or {}
    consecutive = int(row.get("consecutive_errors") or 0) + 1
    if status == 429:
        cooldown = min((retry_after or 45) * (2 ** (consecutive - 1)), 3600)
    elif status and 400 <= status < 500:
        cooldown = 120
    else:
        cooldown = min(30 * (2 ** (consecutive - 1)), 600)
    db.execute(
        "UPDATE model_state SET consecutive_errors = %s, cooldown_until = now() + %s * interval '1 second', "
        "last_error = %s, updated_at = now() WHERE provider_id = %s AND model_id = %s",
        (consecutive, int(cooldown), f"{status}: {message}"[:400], provider_id, model_id),
    )


def _record_failure(provider_id: str, model_id: str, status: int | None,
                    message: str, retry_after: float | None) -> None:
    """Model errors stay model-scoped; only provider-wide signals cool the provider."""
    if status in (401, 403, 402):
        mark_failure(provider_id, status, message, retry_after)
    elif status == 429:
        mark_failure(provider_id, status, message, retry_after)
        mark_model_failure(provider_id, model_id, status, message, retry_after)
    else:
        # 400/404/413/422/5xx/timeouts are model or request specific.
        mark_model_failure(provider_id, model_id, status, message, retry_after)


def capture_quota(provider_id: str, headers) -> None:
    """Persist provider-reported quota headers. Silent providers write nothing."""
    try:
        parsed = quota.parse_quota_headers(headers)
    except Exception:  # noqa: BLE001 - never let header parsing break a request
        return
    if parsed:
        try:
            quota.store_snapshot(provider_id, parsed)
        except Exception:  # noqa: BLE001
            pass


def record_usage(provider_id: str, tokens: int) -> None:
    db.execute(
        "INSERT INTO quota_window (provider_id, window_kind, used_requests, used_tokens, source, updated_at) "
        "VALUES (%s, 'rolling', 1, %s, 'estimated', now()) "
        "ON CONFLICT (provider_id, window_kind) DO UPDATE SET "
        "used_requests = quota_window.used_requests + 1, "
        "used_tokens = quota_window.used_tokens + EXCLUDED.used_tokens, updated_at = now()",
        (provider_id, tokens),
    )


# --------------------------------------------------------------------------- request shaping


def _estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 4))


def _prompt_text(payload: dict) -> str:
    parts = []
    for msg in payload.get("messages", []):
        content = msg.get("content")
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    parts.append(item.get("text", ""))
    return "\n".join(parts)


def resolve_alias(model: str) -> tuple[str, str | None]:
    if model.startswith("hydra-"):
        return model[6:], None
    if "/" in model:
        return "auto", model
    return "auto", None


def _base_url(cand: Candidate) -> str:
    base = cand.provider.base_url.rstrip("/")
    if "{account_id}" in base:
        base = base.replace("{account_id}", os.getenv("CLOUDFLARE_ACCOUNT_ID", ""))
    return base


def _key_for(cand: Candidate) -> str | None:
    if not cand.provider.needs_key:
        return None
    key = stored_key(cand.provider.id)
    if key:
        return key
    if cand.provider.api_key_env:
        return os.getenv(cand.provider.api_key_env) or None
    return None


def _request_spec(cand: Candidate, payload: dict, stream: bool) -> tuple[str, dict, dict]:
    body = {k: v for k, v in payload.items() if k not in {"model", "user"}}
    headers = {"Content-Type": "application/json"}

    if EXECUTION == "litellm":
        body["model"] = cand.litellm_model
        url = f"{settings.litellm_url}/v1/chat/completions"
        headers["Authorization"] = f"Bearer {settings.litellm_master_key}"
    else:
        body["model"] = cand.openai_model
        url = f"{_base_url(cand)}/chat/completions"
        key = _key_for(cand)
        if key:
            header = cand.provider.api_key_header or "Authorization"
            headers[header] = key if header.lower() != "authorization" else f"Bearer {key}"

    if stream:
        body["stream"] = True
        opts = dict(body.get("stream_options") or {})
        opts.setdefault("include_usage", True)
        body["stream_options"] = opts
    else:
        body.pop("stream", None)
        body.pop("stream_options", None)
    return url, headers, body


def _retry_after(resp, text: str) -> float | None:
    """Prefer the Retry-After header, fall back to a provider message like 'Retry after 21s'."""
    header = resp.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    match = re.search(r"retry after (\d+)\s*s", text or "", re.IGNORECASE)
    if match:
        return float(match.group(1))
    return None

def _log(request_id: str, alias: str, cand: Candidate | None, status: int | None, ok: bool,
         latency_ms: int, usage: dict | None, stream: bool, client_name: str, error: str | None,
         priority: str | None = None, user_id: str | None = None,
         cost_usd: float | None = None) -> None:
    usage = usage or {}
    db.execute(
        "INSERT INTO request_log (request_id, alias, provider, model, status, ok, latency_ms, "
        "prompt_tokens, completion_tokens, total_tokens, tokens_source, stream, client, error, synthetic, priority, user_id, is_local, is_paid, cost_usd) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            request_id, alias,
            cand.provider.id if cand else None,
            cand.model.id if cand else None,
            status, ok, latency_ms,
            usage.get("prompt_tokens"), usage.get("completion_tokens"), usage.get("total_tokens"),
            "provider" if usage.get("total_tokens") else None,
            stream, client_name, (error or "")[:800] or None,
            bool(cand and cand.provider.synthetic),
            priority,
            user_id,
            bool(cand and cand.provider.is_local),
            bool(cand and cand.provider.is_paid),
            cost_usd,
        ),
    )


def _dedupe_key(payload: dict, alias: str, only: str | None) -> str:
    raw = json.dumps({"alias": alias, "messages": payload.get("messages"), "tools": payload.get("tools")},
                     sort_keys=True, default=str)
    return hashlib.sha256((raw + (only or "")).encode()).hexdigest()


def _error_body(message: str, attempts: list[dict]) -> dict:
    return {"error": {"message": message, "type": "hydra_no_capacity",
                      "code": "no_eligible_model", "attempts": attempts}}


def _usage_or_estimate(data: dict, payload: dict) -> tuple[dict, str]:
    usage = data.get("usage") or {}
    if usage.get("total_tokens"):
        return usage, "provider"
    text = json.dumps(data.get("choices") or [])
    prompt = _estimate_tokens(_prompt_text(payload))
    completion = _estimate_tokens(text)
    return ({"prompt_tokens": prompt, "completion_tokens": completion,
             "total_tokens": prompt + completion}, "estimated")


def _paid_cost(cand: Candidate, usage: dict | None, tokens_source: str | None) -> float | None:
    """Estimated USD charge, only for a paid provider and only with real usage.

    Estimated token counts are not a bill, so they never become a logged cost.
    """
    if not cand.provider.is_paid or tokens_source != "provider":
        return None
    usage = usage or {}
    return cand.model.cost_usd(usage.get("prompt_tokens"), usage.get("completion_tokens"))


# --------------------------------------------------------------------------- sync


async def complete(payload: dict, alias: str, client_name: str, request_id: str,
                   only: str | None = None, priority: str = "normal",
                   user_id: str | None = None,
                   prefer_fast: bool = False) -> dict:
    dkey = _dedupe_key(payload, alias, only)
    async with _dedupe_lock:
        hit = _dedupe.get(dkey)
        if hit and time.monotonic() - hit[0] < settings.dedupe_window:
            cached = json.loads(json.dumps(hit[1]))
            cached.setdefault("hydra", {})["deduplicated"] = True
            return cached

    candidates, rejected = candidates_for(alias, only=only, priority=priority,
                                          prefer_fast=prefer_fast)
    if not candidates:
        raise HTTPException(status_code=503,
                            detail=_error_body("no eligible zero-cost model for this capability", rejected[:20]))

    estimate = _estimate_tokens(_prompt_text(payload)) + int(payload.get("max_tokens") or 256)
    attempts: list[dict] = []
    for cand in candidates:
        url, headers, body = _request_spec(cand, payload, stream=False)
        for attempt in range(1, settings.max_attempts_per_candidate + 1):
            try:
                plans = quota.reserve(cand.provider, cand.model, estimate, priority)
            except quota.QuotaExceeded as exc:
                attempts.append({"provider": cand.provider.id, "model": cand.model.id,
                                 "quota": exc.reason, "window": exc.window})
                break
            except Exception as exc:  # noqa: BLE001 - quota engine must never crash a request
                attempts.append({"provider": cand.provider.id, "model": cand.model.id,
                                 "quota": f"engine_error: {type(exc).__name__}"})
                break

            t0 = time.perf_counter()
            try:
                resp = await client().post(url, json=body, headers=headers)
            except httpx.TimeoutException:
                quota.release(plans)
                _record_failure(cand.provider.id, cand.model.id, None, "timeout", None)
                attempts.append({"provider": cand.provider.id, "model": cand.model.id, "error": "timeout"})
                continue
            except httpx.HTTPError as exc:
                quota.release(plans)
                _record_failure(cand.provider.id, cand.model.id, None, str(exc), None)
                attempts.append({"provider": cand.provider.id, "model": cand.model.id, "error": str(exc)[:200]})
                continue

            elapsed = int((time.perf_counter() - t0) * 1000)
            capture_quota(cand.provider.id, resp.headers)
            if resp.status_code == 200:
                data = resp.json()
                usage, tokens_source = _usage_or_estimate(data, payload)
                actual = int(usage.get("total_tokens") or 0)
                quota.settle(plans, estimate, actual)
                mark_success(cand.provider.id, elapsed)
                mark_model_success(cand.provider.id, cand.model.id, elapsed)
                record_usage(cand.provider.id, actual)
                cost_usd = _paid_cost(cand, usage, tokens_source)
                _log(request_id, alias, cand, 200, True, elapsed, usage, False, client_name, None, priority, user_id,
                     cost_usd)
                data["hydra"] = {
                    "alias": f"hydra-{alias}",
                    "provider": cand.provider.id,
                    "model": cand.model.id,
                    "tokens_source": tokens_source,
                    "latency_ms": elapsed,
                    "priority": priority,
                    "zero_cost": not cand.provider.is_paid,
                    "paid": cand.provider.is_paid,
                    "billing": "paid, charged per token" if cand.provider.is_paid else "free",
                    "cost_usd": cost_usd,
                }
                async with _dedupe_lock:
                    _dedupe[dkey] = (time.monotonic(), data)
                return data

            quota.release(plans)
            message = (resp.text or "")[:400]
            retry_after = _retry_after(resp, message)
            _record_failure(cand.provider.id, cand.model.id, resp.status_code, message, retry_after)
            _log(request_id, alias, cand, resp.status_code, False, elapsed, None, False,
                 client_name, message, priority, user_id)
            attempts.append({"provider": cand.provider.id, "model": cand.model.id,
                             "status": resp.status_code, "error": message[:160]})
            if resp.status_code == 429:
                break
            if attempt < settings.max_attempts_per_candidate:
                await asyncio.sleep(min(2 ** attempt, 8))

    raise HTTPException(status_code=503,
                        detail=_error_body("all eligible zero-cost providers failed", attempts))


# --------------------------------------------------------------------------- stream


async def stream(payload: dict, alias: str, client_name: str, request_id: str,
                 only: str | None = None, priority: str = "normal",
                 user_id: str | None = None, prefer_fast: bool = False):
    candidates, rejected = candidates_for(alias, only=only, priority=priority,
                                          prefer_fast=prefer_fast)
    if not candidates:
        raise HTTPException(status_code=503,
                            detail=_error_body("no eligible zero-cost model for this capability", rejected[:20]))

    estimate = _estimate_tokens(_prompt_text(payload)) + int(payload.get("max_tokens") or 256)
    attempts: list[dict] = []
    for cand in candidates:
        url, headers, body = _request_spec(cand, payload, stream=True)
        try:
            plans = quota.reserve(cand.provider, cand.model, estimate, priority)
        except quota.QuotaExceeded as exc:
            attempts.append({"provider": cand.provider.id, "model": cand.model.id,
                             "quota": exc.reason, "window": exc.window})
            continue
        except Exception as exc:  # noqa: BLE001
            attempts.append({"provider": cand.provider.id, "model": cand.model.id,
                             "quota": f"engine_error: {type(exc).__name__}"})
            continue

        t0 = time.perf_counter()
        try:
            ctx = client().stream("POST", url, json=body, headers=headers)
            resp = await ctx.__aenter__()
        except httpx.HTTPError as exc:
            quota.release(plans)
            _record_failure(cand.provider.id, cand.model.id, None, str(exc), None)
            attempts.append({"provider": cand.provider.id, "error": str(exc)[:200]})
            continue

        if resp.status_code != 200:
            text = (await resp.aread()).decode(errors="replace")[:400]
            capture_quota(cand.provider.id, resp.headers)
            await ctx.__aexit__(None, None, None)
            quota.release(plans)
            elapsed = int((time.perf_counter() - t0) * 1000)
            retry_after = _retry_after(resp, text)
            _record_failure(cand.provider.id, cand.model.id, resp.status_code, text, retry_after)
            _log(request_id, alias, cand, resp.status_code, False, elapsed, None, True,
                 client_name, text, priority, user_id)
            attempts.append({"provider": cand.provider.id, "status": resp.status_code, "error": text[:160]})
            continue

        async def gen(response=resp, context=ctx, chosen=cand, start=t0, held=plans):
            usage: dict = {}
            try:
                capture_quota(chosen.provider.id, response.headers)
                # Announce the route that actually serves this stream.
                yield (b'data: ' + json.dumps({
                    "hydra": {"provider": chosen.provider.id, "model": chosen.model.id,
                              "alias": f"hydra-{alias}",
                              "zero_cost": not chosen.provider.is_paid,
                              "paid": chosen.provider.is_paid,
                              "billing": ("paid, charged per token" if chosen.provider.is_paid
                                          else "free")},
                }).encode() + b'\n\n')
                async for chunk in response.aiter_bytes():
                    yield chunk
                    for line in chunk.split(b"\n"):
                        if line.startswith(b"data: ") and b"usage" in line:
                            try:
                                obj = json.loads(line[6:])
                                if obj.get("usage"):
                                    usage = obj["usage"]
                            except Exception:
                                pass
            finally:
                elapsed = int((time.perf_counter() - start) * 1000)
                actual = int(usage.get("total_tokens") or 0)
                try:
                    if actual:
                        quota.settle(held, estimate, actual)
                        record_usage(chosen.provider.id, actual)
                    else:
                        quota.settle(held, estimate, estimate)
                except Exception:  # noqa: BLE001
                    pass
                mark_success(chosen.provider.id, elapsed)
                mark_model_success(chosen.provider.id, chosen.model.id, elapsed)
                cost_usd = _paid_cost(chosen, usage, "provider" if actual else None)
                _log(request_id, alias, chosen, 200, True, elapsed, usage or None, True,
                     client_name, None, priority, user_id, cost_usd)
                try:
                    await context.__aexit__(None, None, None)
                except Exception:
                    pass

        return gen()

# --------------------------------------------------------------------------- catalogue


def available_models() -> dict:
    data: list[dict] = []
    capabilities = ["auto", "code", "reasoning", "fast", "long-context", "vision"]
    if not settings.strict_zero_cost:
        capabilities.append(PAID_ALIAS)
    for cap in capabilities:
        cap_candidates, _ = candidates_for(cap)
        if not cap_candidates:
            continue
        data.append({
            "id": f"hydra-{cap}",
            "object": "model",
            "owned_by": "hydra",
            "capability": cap,
            "providers": sorted({c.provider.id for c in cap_candidates}),
        })
    all_candidates, _ = candidates_for("auto")
    for c in all_candidates:
        data.append({
            "id": c.litellm_model,
            "object": "model",
            "owned_by": c.provider.id,
            "context": c.model.context,
            "tools": c.model.tools,
            "vision": c.model.vision,
        })
    if not settings.strict_zero_cost:
        # Paid models are invisible until the operator opts in. Once visible they
        # carry their price and an unambiguous billing marker.
        paid_candidates, _ = candidates_for(PAID_ALIAS)
        for c in paid_candidates:
            data.append({
                "id": c.litellm_model,
                "object": "model",
                "owned_by": c.provider.id,
                "context": c.model.context,
                "tools": c.model.tools,
                "vision": c.model.vision,
                "pricing_input_per_1m": c.model.pricing_input_per_1m,
                "pricing_output_per_1m": c.model.pricing_output_per_1m,
                "paid": True,
                "billing": "paid, charged per token",
                "alias": "hydra-paid",
            })
    return {"object": "list", "data": data}
