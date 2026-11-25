"""Read-only reporting surface used by /v1/usage and the dashboard."""
from __future__ import annotations

from datetime import datetime, timezone

from . import orchestrator, quota, system
from .config import settings
from .db import db
from .registry import registry


def _availability(provider, state: dict, has_key: bool, routable: bool) -> str:
    if not state.get("enabled", True):
        return "disabled"
    if provider.synthetic and not orchestrator.SYNTHETIC_ROUTING:
        return "synthetic_excluded"
    if orchestrator._in_cooldown(state):
        return "cooldown"
    if provider.needs_key and not has_key:
        return "not_configured"
    if provider.status != "FREE_VERIFIED":
        return "not_verified"
    if routable:
        return "up"
    return "idle"


def _countdown(iso_value: str | None) -> int | None:
    if not iso_value:
        return None
    try:
        target = datetime.fromisoformat(iso_value)
    except ValueError:
        return None
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    return max(0, int((target - datetime.now(timezone.utc)).total_seconds()))


def _model_usage(provider_id: str) -> dict[str, dict]:
    rows = db.fetch_all(
        "SELECT model, count(*) AS requests, coalesce(sum(total_tokens),0) AS tokens "
        "FROM request_log WHERE provider = %s AND synthetic = false "
        "AND ts > now() - interval '24 hours' GROUP BY model",
        (provider_id,),
    )
    return {r["model"]: {"requests": r["requests"], "tokens": int(r["tokens"])} for r in rows}


def _provider_usage(provider_id: str) -> dict:
    row = db.fetch_one(
        "SELECT count(*) AS r24, coalesce(sum(total_tokens),0) AS t24, "
        "count(*) FILTER (WHERE ok = false) AS f24 FROM request_log "
        "WHERE provider = %s AND synthetic = false AND ts > now() - interval '24 hours'",
        (provider_id,),
    ) or {}
    month = db.fetch_one(
        "SELECT count(*) AS r30, coalesce(sum(total_tokens),0) AS t30 FROM request_log "
        "WHERE provider = %s AND synthetic = false AND ts > now() - interval '30 days'",
        (provider_id,),
    ) or {}
    return {
        "day": {"requests": int(row.get("r24") or 0), "tokens": int(row.get("t24") or 0),
                "failures": int(row.get("f24") or 0)},
        "month": {"requests": int(month.get("r30") or 0), "tokens": int(month.get("t30") or 0)},
    }


def _capacity(provider, snap: dict | None) -> dict:
    """Capacity is reported, derived or unknown. Never invented."""
    limits = provider.limits or {}

    if snap and snap.get("requests_limit") and snap.get("requests_reset_at") and snap.get("captured_at"):
        window = (snap["requests_reset_at"] - snap["captured_at"]).total_seconds()
        if window > 0:
            per_day = int(round(snap["requests_limit"] * (86400 / window)))
            return {
                "source": "provider-headers",
                "confidence": "verified",
                "requests_per_window": snap["requests_limit"],
                "window_seconds": int(window),
                "daily_estimate": per_day,
                "monthly_estimate": per_day * 30,
                "basis": "provider-reported limit and reset header",
            }

    if limits.get("daily_requests_estimate"):
        daily = int(limits["daily_requests_estimate"])
        return {
            "source": "derived",
            "confidence": "estimated",
            "requests_per_window": None,
            "window_seconds": None,
            "daily_estimate": daily,
            "monthly_estimate": daily * 30,
            "basis": limits.get("estimate_basis") or "derived from an observed interval",
        }

    return {
        "source": "unknown",
        "confidence": "none",
        "requests_per_window": None,
        "window_seconds": None,
        "daily_estimate": None,
        "monthly_estimate": None,
        "basis": "provider exposes no quota headers and no documented derivation",
    }


def build_usage_payload(include_synthetic: bool = False) -> dict:
    if registry.loaded_at is None:
        registry.load()
    states = orchestrator.provider_state()

    providers: list[dict] = []
    for provider in registry.providers:
        if provider.synthetic and not include_synthetic:
            continue
        state = states.get(provider.id, {})
        db_key = orchestrator.stored_key(provider.id) if provider.needs_key else None
        has_key = registry.key_available(provider, db_key)
        routable_models = []
        reasons: set[str] = set()
        for model in provider.models:
            allowed, reason = registry.eligibility(
                provider, model, db_key=db_key, enabled=state.get("enabled", True),
                cooldown=orchestrator._in_cooldown(state),
                include_synthetic=include_synthetic or provider.synthetic,
            )
            if allowed:
                routable_models.append(model.id)
            else:
                reasons.add(reason)

        snap = quota.provider_quota(provider.id)
        usage = _model_usage(provider.id)
        capacity = _capacity(provider, quota.snapshot_for(provider.id))

        providers.append({
            "id": provider.id,
            "name": provider.name,
            "status": provider.status,
            "synthetic": provider.synthetic,
            "enabled": state.get("enabled", True),
            "availability": _availability(provider, state, has_key, bool(routable_models)),
            "routable": bool(routable_models),
            "routable_models": routable_models,
            "blocked_reasons": sorted(reasons - {"synthetic_excluded"}),
            "has_key": has_key,
            "requires_payment_method": provider.requires_payment_method,
            "commercial_use": provider.commercial_use,
            "verified_at": provider.verified_at,
            "docs": provider.docs,
            "last_ok": state["last_ok"].isoformat() if state.get("last_ok") else None,
            "last_error": state.get("last_error"),
            "last_latency_ms": state.get("last_latency_ms"),
            "consecutive_errors": state.get("consecutive_errors", 0),
            "cooldown_until": state["cooldown_until"].isoformat() if state.get("cooldown_until") else None,
            "cooldown_seconds_left": _countdown(
                state["cooldown_until"].isoformat() if state.get("cooldown_until") else None
            ),
            "quota": {
                **snap,
                "reset_in_seconds": _countdown(snap.get("requests_reset_at") or snap.get("tokens_reset_at")),
            },
            "capacity": capacity,
            "usage": _provider_usage(provider.id),
            "models": [
                {
                    "id": model.id,
                    "name": model.name,
                    "capabilities": model.capabilities,
                    "context": model.context,
                    "tools": model.tools,
                    "vision": model.vision,
                    "pricing_input_per_1m": model.pricing_input_per_1m,
                    "pricing_output_per_1m": model.pricing_output_per_1m,
                    "routable": model.id in routable_models,
                    "usage_24h": usage.get(model.id, {"requests": 0, "tokens": 0}),
                }
                for model in provider.models
            ],
        })

    totals = db.fetch_one(
        "SELECT count(*) FILTER (WHERE synthetic = false) AS requests_24h, "
        "coalesce(sum(total_tokens) FILTER (WHERE synthetic = false), 0) AS tokens_24h, "
        "count(*) FILTER (WHERE synthetic = true) AS synthetic_requests_24h, "
        "coalesce(sum(total_tokens) FILTER (WHERE synthetic = true), 0) AS synthetic_tokens_24h, "
        "count(*) FILTER (WHERE synthetic = false AND ok = false) AS failures_24h "
        "FROM request_log WHERE ts > now() - interval '24 hours'"
    ) or {}
    tasks = db.fetch_one(
        "SELECT count(*) FILTER (WHERE status = 'queued') AS queued, "
        "count(*) FILTER (WHERE status = 'running') AS running FROM task_queue"
    ) or {}

    routable = [p for p in providers if p["routable"]]
    known = [p for p in routable if p["capacity"]["daily_estimate"]]
    agg_daily = sum(p["capacity"]["daily_estimate"] for p in known) if known else None

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "policy": {
            "strict_zero_cost": settings.strict_zero_cost,
            "allow_restricted_terms": settings.allow_restricted_terms,
            "synthetic_routing": orchestrator.SYNTHETIC_ROUTING,
            "execution_mode": orchestrator.EXECUTION,
            "routable_providers": len(routable),
        },
        "capacity": {
            "aggregate_daily_estimate": agg_daily,
            "aggregate_monthly_estimate": agg_daily * 30 if agg_daily is not None else None,
            "providers_with_known_capacity": len(known),
            "routable_providers": len(routable),
            "basis": "Sum of provider-level estimates only. Models inside one provider are never summed as separate capacity, and unknown providers are excluded rather than guessed.",
        },
        "totals": {
            "requests_24h": int(totals.get("requests_24h") or 0),
            "tokens_24h": int(totals.get("tokens_24h") or 0),
            "failures_24h": int(totals.get("failures_24h") or 0),
            "synthetic_requests_24h": int(totals.get("synthetic_requests_24h") or 0),
            "synthetic_tokens_24h": int(totals.get("synthetic_tokens_24h") or 0),
            "queued_tasks": int(tasks.get("queued") or 0),
            "running_tasks": int(tasks.get("running") or 0),
            "api_cost_pln": 0.0,
        },
        "providers": providers,
        "system": system.snapshot(),
        "notes": [
            "Quota values are provider-reported when available, otherwise locally counted, otherwise unknown.",
            "No value is ever inferred to fill a gap.",
            "synthetic_* counters describe local test traffic and are excluded from requests_24h.",
        ],
    }
