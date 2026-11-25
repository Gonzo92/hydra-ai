"""Provider quota intelligence.

Two hard rules:

1. Never invent a number. Missing header -> ``None``, and the payload says so.
2. Always carry provenance: ``provider`` (reported by the upstream), ``estimated``
   (counted locally) or ``unknown`` (nothing to show).
"""
from __future__ import annotations

from datetime import datetime, timezone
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
