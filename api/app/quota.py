"""Provider quota intelligence.

Two hard rules:

1. Never invent a number. Missing header -> ``None``, and the payload says so.
2. Always carry provenance: ``provider`` (reported by the upstream), ``estimated``
   (counted locally) or ``unknown`` (nothing to show).
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from .db import db
from .registry import reset_to_datetime

# Header families seen in the wild. All are read case-insensitively.
REQUEST_LIMIT = ("x-ratelimit-limit-requests", "ratelimit-limit")
REQUEST_REMAINING = ("x-ratelimit-remaining-requests", "ratelimit-remaining")
REQUEST_RESET = ("x-ratelimit-reset-requests", "ratelimit-reset")
TOKEN_LIMIT = ("x-ratelimit-limit-tokens",)
TOKEN_REMAINING = ("x-ratelimit-remaining-tokens",)
TOKEN_RESET = ("x-ratelimit-reset-tokens",)
RETRY_AFTER = ("retry-after",)


def _lower(headers: Mapping[str, str]) -> dict[str, str]:
    return {str(k).lower(): str(v) for k, v in headers.items()}


def _first(headers: dict[str, str], names: tuple[str, ...]) -> str | None:
    for name in names:
        if name in headers and headers[name] not in ("", "None"):
            return headers[name]
    return None


def _int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def parse_quota_headers(headers: Mapping[str, str], now: datetime | None = None) -> dict[str, Any] | None:
    """Extract provider-reported quota. Returns None when the provider is silent."""
    now = now or datetime.now(timezone.utc)
    h = _lower(headers)

    requests_limit = _int(_first(h, REQUEST_LIMIT))
    requests_remaining = _int(_first(h, REQUEST_REMAINING))
    requests_reset_raw = _first(h, REQUEST_RESET)
    tokens_limit = _int(_first(h, TOKEN_LIMIT))
    tokens_remaining = _int(_first(h, TOKEN_REMAINING))
    tokens_reset_raw = _first(h, TOKEN_RESET)
    retry_after = _float(_first(h, RETRY_AFTER))

    interesting = {
        k: v[:120]
        for k, v in h.items()
        if any(token in k for token in ("ratelimit", "retry-after", "quota", "remaining"))
    }

    if not interesting and requests_limit is None and tokens_limit is None and retry_after is None:
        return None

    return {
        "source": "provider",
        "captured_at": now.isoformat(),
        "requests_limit": requests_limit,
        "requests_remaining": requests_remaining,
        "requests_reset_at": (reset_to_datetime(requests_reset_raw, now).isoformat()
                              if reset_to_datetime(requests_reset_raw, now) else None),
        "tokens_limit": tokens_limit,
        "tokens_remaining": tokens_remaining,
        "tokens_reset_at": (reset_to_datetime(tokens_reset_raw, now).isoformat()
                            if reset_to_datetime(tokens_reset_raw, now) else None),
        "retry_after_seconds": retry_after,
        "raw": interesting or None,
    }


def store_snapshot(provider_id: str, parsed: dict[str, Any]) -> None:
    import json

    db.execute(
        "INSERT INTO quota_snapshot (provider_id, captured_at, source, requests_limit, "
        "requests_remaining, requests_reset_at, tokens_limit, tokens_remaining, tokens_reset_at, "
        "retry_after_seconds, raw) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (provider_id) DO UPDATE SET captured_at = EXCLUDED.captured_at, "
        "source = EXCLUDED.source, requests_limit = EXCLUDED.requests_limit, "
        "requests_remaining = EXCLUDED.requests_remaining, "
        "requests_reset_at = EXCLUDED.requests_reset_at, tokens_limit = EXCLUDED.tokens_limit, "
        "tokens_remaining = EXCLUDED.tokens_remaining, tokens_reset_at = EXCLUDED.tokens_reset_at, "
        "retry_after_seconds = EXCLUDED.retry_after_seconds, raw = EXCLUDED.raw",
        (
            provider_id,
            parsed.get("captured_at"),
            parsed.get("source", "provider"),
            parsed.get("requests_limit"),
            parsed.get("requests_remaining"),
            parsed.get("requests_reset_at"),
            parsed.get("tokens_limit"),
            parsed.get("tokens_remaining"),
            parsed.get("tokens_reset_at"),
            parsed.get("retry_after_seconds"),
            json.dumps(parsed.get("raw")) if parsed.get("raw") else None,
        ),
    )


def snapshot_for(provider_id: str) -> dict[str, Any] | None:
    return db.fetch_one("SELECT * FROM quota_snapshot WHERE provider_id = %s", (provider_id,))


def confidence(source: str) -> str:
    return {"provider": "high", "estimated": "medium", "unknown": "none"}.get(source, "none")


def local_ledger(provider_id: str) -> dict[str, Any]:
    row = db.fetch_one(
        "SELECT used_requests, used_tokens, source, updated_at FROM quota_window "
        "WHERE provider_id = %s AND window_kind = 'rolling'",
        (provider_id,),
    )
    if not row:
        return {"source": "unknown", "requests_used": None, "tokens_used": None, "observed_at": None}
    return {
        "source": row.get("source") or "estimated",
        "requests_used": int(row.get("used_requests") or 0),
        "tokens_used": int(row.get("used_tokens") or 0),
        "observed_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
    }


def provider_quota(provider_id: str) -> dict[str, Any]:
    """Merge provider-reported snapshot with the local ledger, honestly labelled."""
    snap = snapshot_for(provider_id)
    local = local_ledger(provider_id)

    if snap:
        source = "provider"
        return {
            "source": source,
            "confidence": confidence(source),
            "requests_limit": snap.get("requests_limit"),
            "requests_remaining": snap.get("requests_remaining"),
            "requests_reset_at": snap["requests_reset_at"].isoformat() if snap.get("requests_reset_at") else None,
            "tokens_limit": snap.get("tokens_limit"),
            "tokens_remaining": snap.get("tokens_remaining"),
            "tokens_reset_at": snap["tokens_reset_at"].isoformat() if snap.get("tokens_reset_at") else None,
            "retry_after_seconds": snap.get("retry_after_seconds"),
            "observed_at": snap["captured_at"].isoformat() if snap.get("captured_at") else None,
            "locally_estimated": local,
            "note": "Values reported by the provider in response headers.",
        }

    if local["source"] == "estimated":
        return {
            "source": "estimated",
            "confidence": confidence("estimated"),
            "requests_limit": None,
            "requests_remaining": None,
            "requests_reset_at": None,
            "tokens_limit": None,
            "tokens_remaining": None,
            "tokens_reset_at": None,
            "retry_after_seconds": None,
            "observed_at": local["observed_at"],
            "locally_estimated": local,
            "note": "Provider exposes no quota headers. Consumption is counted locally; limits are unknown, not guessed.",
        }

    return {
        "source": "unknown",
        "confidence": "none",
        "requests_limit": None,
        "requests_remaining": None,
        "requests_reset_at": None,
        "tokens_limit": None,
        "tokens_remaining": None,
        "tokens_reset_at": None,
        "retry_after_seconds": None,
        "observed_at": None,
        "locally_estimated": local,
        "note": "No traffic observed yet and no provider-reported quota available.",
    }

# =========================================================================
# Phase 4: per-model quota engine with atomic reservations
# =========================================================================

COUNTER_WINDOWS = ("minute", "day", "month")
_RESERVE_PCT = int(os.getenv("HYDRA_RESERVE_PCT", "20"))


class QuotaExceeded(Exception):
    def __init__(self, scope: str, key: str, window: str, reason: str) -> None:
        super().__init__(f"{scope}:{key}:{window}:{reason}")
        self.scope = scope
        self.key = key
        self.window = window
        self.reason = reason


def window_start(kind: str, now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    if kind == "minute":
        return now.replace(second=0, microsecond=0)
    if kind == "day":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if kind == "month":
        return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    raise ValueError(f"unknown window {kind}")


def window_reset(kind: str, now: datetime | None = None) -> datetime:
    start = window_start(kind, now)
    if kind == "minute":
        return start + timedelta(minutes=1)
    if kind == "day":
        return start + timedelta(days=1)
    return (start.replace(day=28) + timedelta(days=4)).replace(day=1)


def _plans(provider, model, tokens_estimate: int) -> list[dict]:
    """Build the counter set a request must satisfy. Never invents limits."""
    plans: list[dict] = []
    mid = f"{provider.id}/{model.id}"
    lim = model.limits or {}

    if lim.get("rpm"):
        plans.append({"scope": "model", "key": mid, "window": "minute", "limit_requests": lim["rpm"]})
    if lim.get("rpd"):
        plans.append({"scope": "model", "key": mid, "window": "day", "limit_requests": lim["rpd"]})
    if lim.get("tpm"):
        plans.append({"scope": "model", "key": mid, "window": "minute", "limit_tokens": lim["tpm"]})
    if lim.get("tpd"):
        plans.append({"scope": "model", "key": mid, "window": "day", "limit_tokens": lim["tpd"]})

    shared = model.shared_group or (provider.limits or {}).get("shared_group")
    if shared:
        s = (provider.limits or {}).get("shared_limits") or {}
        if s.get("rpm"):
            plans.append({"scope": "group", "key": shared, "window": "minute", "limit_requests": s["rpm"]})
        if s.get("rpd"):
            plans.append({"scope": "group", "key": shared, "window": "day", "limit_requests": s["rpd"]})

    plim = provider.limits or {}
    if plim.get("rpm"):
        plans.append({"scope": "provider", "key": provider.id, "window": "minute", "limit_requests": plim["rpm"]})
    if plim.get("rpd"):
        plans.append({"scope": "provider", "key": provider.id, "window": "day", "limit_requests": plim["rpd"]})

    for plan in plans:
        plan["tokens"] = tokens_estimate if "limit_tokens" in plan else 0
    return plans


def _current(c, plan: dict, start: datetime) -> dict:
    c.execute(
        "INSERT INTO usage_counter (scope, key, window_kind, window_start) VALUES (%s,%s,%s,%s) "
        "ON CONFLICT (scope, key, window_kind, window_start) DO NOTHING",
        (plan["scope"], plan["key"], plan["window"], start),
    )
    return c.execute(
        "SELECT requests, tokens FROM usage_counter WHERE scope=%s AND key=%s AND window_kind=%s "
        "AND window_start=%s FOR UPDATE",
        (plan["scope"], plan["key"], plan["window"], start),
    ).fetchone()


def reserve(provider, model, tokens_estimate: int, priority: str = "normal") -> list[dict]:
    """Atomically reserve a request against every applicable counter.

    Raises QuotaExceeded before dispatch; callers must release on failure.
    """
    plans = _plans(provider, model, tokens_estimate)
    if not plans:
        return []
    background = priority == "background"
    with db.conn() as conn:
        with conn.transaction():
            for plan in plans:
                start = window_start(plan["window"])
                row = _current(conn, plan, start)
                used_r = int(row["requests"])
                used_t = int(row["tokens"])
                limit_r = plan.get("limit_requests")
                limit_t = plan.get("limit_tokens")
                if limit_r:
                    ceiling = limit_r
                    if background and _RESERVE_PCT > 0:
                        ceiling = max(1, int(limit_r * (1 - _RESERVE_PCT / 100)))
                    if used_r + 1 > ceiling:
                        raise QuotaExceeded(plan["scope"], plan["key"], plan["window"],
                                            "background_reserve" if background else "requests_exhausted")
                if limit_t and used_t + tokens_estimate > limit_t:
                    raise QuotaExceeded(plan["scope"], plan["key"], plan["window"], "tokens_exhausted")
                conn.execute(
                    "UPDATE usage_counter SET requests = requests + 1, tokens = tokens + %s, "
                    "updated_at = now() WHERE scope=%s AND key=%s AND window_kind=%s AND window_start=%s",
                    (plan["tokens"], plan["scope"], plan["key"], plan["window"], start),
                )
    return plans


def release(plans: list[dict]) -> None:
    if not plans:
        return
    with db.conn() as conn:
        with conn.transaction():
            for plan in plans:
                conn.execute(
                    "UPDATE usage_counter SET requests = greatest(0, requests - 1), "
                    "tokens = greatest(0, tokens - %s), updated_at = now() "
                    "WHERE scope=%s AND key=%s AND window_kind=%s AND window_start=%s",
                    (plan["tokens"], plan["scope"], plan["key"], plan["window"], window_start(plan["window"])),
                )


def settle(plans: list[dict], estimated_tokens: int, actual_tokens: int) -> None:
    """Adjust token counters from the estimate to the real usage."""
    delta = int(actual_tokens) - int(estimated_tokens)
    if not plans or delta == 0:
        return
    with db.conn() as conn:
        with conn.transaction():
            for plan in plans:
                if not plan["tokens"]:
                    continue
                conn.execute(
                    "UPDATE usage_counter SET tokens = greatest(0, tokens + %s), updated_at = now() "
                    "WHERE scope=%s AND key=%s AND window_kind=%s AND window_start=%s",
                    (delta, plan["scope"], plan["key"], plan["window"], window_start(plan["window"])),
                )


def usage_for(provider_id: str, model_id: str) -> dict:
    """Current consumption plus the closest known ceiling, from counters only."""
    mid = f"{provider_id}/{model_id}"
    rows = db.fetch_all(
        "SELECT scope, window_kind, requests, tokens, window_start FROM usage_counter "
        "WHERE key = %s OR key = %s", (mid, provider_id),
    )
    out = {"model": mid, "counters": [], "reset_at": {}, "used": {}, "limits": {}}
    for r in rows:
        entry = {
            "scope": r["scope"],
            "window": r["window_kind"],
            "requests": int(r["requests"]),
            "tokens": int(r["tokens"]),
            "window_start": r["window_start"].isoformat(),
        }
        out["counters"].append(entry)
        if r["scope"] == "model":
            out["used"][r["window_kind"]] = {"requests": int(r["requests"]), "tokens": int(r["tokens"])}
            out["reset_at"][r["window_kind"]] = window_reset(r["window_kind"], r["window_start"]).isoformat()
    return out


def counter_utilisation(provider, model) -> dict:
    """How close this model is to its limits; used for routing and display."""
    plans = _plans(provider, model, 0)
    if not plans:
        return {"known": False, "min_ratio": None}
    worst = None
    with db.conn() as conn:
        for plan in plans:
            row = _current(conn, plan, window_start(plan["window"]))
            if plan.get("limit_requests"):
                ratio = int(row["requests"]) / plan["limit_requests"]
                worst = ratio if worst is None else max(worst, ratio)
            if plan.get("limit_tokens"):
                ratio = int(row["tokens"]) / plan["limit_tokens"]
                worst = ratio if worst is None else max(worst, ratio)
    return {"known": True, "min_ratio": worst, "headroom": None if worst is None else max(0.0, 1 - worst)}