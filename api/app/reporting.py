"""Read-only reporting surface used by /v1/usage and the dashboard.

Rules: never invent a number, always carry provenance, never sum shared quota as
if it were independent, never combine incompatible units.
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import orchestrator, quota, system
from .config import settings
import os

from .db import db

from .registry import registry, AccountPlan

INTELLIGENCE_WINDOWS = ("minute", "day")


def _availability(provider, state: dict, has_key: bool, routable: bool) -> str:
    if not state.get("enabled", True):
        return "disabled"
    if provider.synthetic and not orchestrator.SYNTHETIC_ROUTING:
        return "synthetic_excluded"
    if orchestrator._in_cooldown(state):
        return "cooldown"
    if provider.needs_key and not has_key:
        return "not_configured"
    if provider.is_local:
        return "up" if routable else "idle"
    if provider.is_paid:
        if settings.strict_zero_cost:
            return "paid_blocked_by_policy"
        return "paid_opt_in" if routable else "paid_not_ready"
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


def _account(provider) -> dict:
    acc: AccountPlan | None = provider.account
    if acc is None:
        return {
            "plan": "n/a",
            "billing_enabled": None,
            "overage": None,
            "evidence": "unknown",
            "verified_at": None,
            "expires_at": None,
            "problem": None if provider.models and all(m.pricing_known_zero for m in provider.models) else "no_account_record",
            "notes": "",
        }
    return {
        "plan": acc.plan,
        "price_usd": acc.price_usd,
        "organization": acc.organization,
        "project": acc.project,
        "billing_enabled": acc.billing_enabled,
        "overage": acc.overage,
        "evidence": acc.evidence,
        "verified_at": acc.verified_at,
        "expires_at": acc.expires_at,
        "problem": acc.problem(),
        "notes": acc.notes,
    }


def _model_view(provider, model, state, db_key, mstates) -> dict:
    allowed, reason = registry.eligibility(
        provider, model, db_key=db_key, enabled=state.get("enabled", True),
        cooldown=orchestrator._in_cooldown(state),
        model_cooldown=orchestrator._model_in_cooldown(mstates.get(f"{provider.id}/{model.id}")),
        paid_request=provider.is_paid, exact=provider.is_paid,
    )
    usage = quota.usage_for(provider.id, model.id)
    limits = dict(model.limits or {})
    remaining = {}
    for window in INTELLIGENCE_WINDOWS:
        lim_r = limits.get("rpd" if window == "day" else "rpm")
        lim_t = limits.get("tpd" if window == "day" else "tpm")
        used = usage["used"].get(window, {"requests": 0, "tokens": 0})
        remaining[window] = {
            "requests_limit": lim_r,
            "requests_remaining": None if lim_r is None else max(0, lim_r - used["requests"]),
            "tokens_limit": lim_t,
            "tokens_remaining": None if lim_t is None else max(0, lim_t - used["tokens"]),
            "requests_used": used["requests"],
            "tokens_used": used["tokens"],
            "reset_at": usage["reset_at"].get(window),
            "reset_in_seconds": _countdown(usage["reset_at"].get(window)),
        }
    return {
        "id": model.id,
        "name": model.name,
        "capabilities": model.capabilities,
        "context": model.context,
        "tools": model.tools,
        "vision": model.vision,
        "stream": model.stream,
        "quality": model.quality,
        "pricing_input_per_1m": model.pricing_input_per_1m,
        "pricing_output_per_1m": model.pricing_output_per_1m,
        "paid": provider.is_paid,
        "billing": "paid, charged per token" if provider.is_paid else "free",
        "requires_explicit_model": provider.is_paid,
        "limits": limits,
        "limits_source": model.limits_source,
        "shared_group": model.shared_group,
        "quota": remaining,
        "routable": allowed,
        "reason": reason,
        "usage_24h": _model_usage(provider.id).get(model.id, {"requests": 0, "tokens": 0}),
        "notes": model.notes,
    }


def _capacity_summary(providers: list[dict]) -> dict:
    console_rpd = 0
    console_tpd = 0
    stt_seconds = 0
    audio_models = 0
    providers_with_console = 0
    independence_verified = False
    unknown_routable: list[str] = []

    for p in providers:
        if p.get("status") in ("LOCAL", "PAID"):
            # Local capacity is the PC's own CPU/GPU, not a provider quota.
            # Paid capacity is not a free-tier allowance and must not be summed
            # into a "free" total.
            continue
        if not p["routable"]:
            continue
        if p["account"].get("evidence") == "user_verified_console":
            providers_with_console += 1
            provider_sum = 0
            for m in p["models"]:
                lim = m["limits"] or {}
                if "stt" in (m.get("capabilities") or []) and lim.get("audio_seconds_per_day"):
                    stt_seconds += int(lim["audio_seconds_per_day"])
                    audio_models += 1
                    continue
                if not m["routable"] or "auto" not in (m.get("capabilities") or []):
                    continue
                if m["limits_source"] == "user_verified_console":
                    provider_sum += int(lim.get("rpd") or 0)
                    console_tpd += int(lim.get("tpd") or 0)
            console_rpd += provider_sum
        if p["quota"]["source"] == "unknown" and not any(
            (m["limits"] or {}).get("rpd") for m in p["models"]
        ):
            unknown_routable.append(p["id"])

    return {
        "verified_model_rpd_sum": console_rpd or None,
        "verified_model_tpd_sum": console_tpd or None,
        "independence_verified": independence_verified,
        "aggregate_daily_requests": None,
        "aggregate_daily_tokens": None,
        "theoretical_daily_requests": console_rpd or None,
        "theoretical_monthly_requests": console_rpd * 30 if console_rpd else None,
        "stt_audio_seconds_per_day": stt_seconds or None,
        "stt_models": audio_models,
        "neurons": None,
        "providers_with_console_limits": providers_with_console,
        "providers_without_known_quota": unknown_routable,
        "note": ("Per-model limits are user-verified for %d providers. Whether those models share one "
                 "pool is NOT verified, so the only aggregate reported is theoretical. Verified "
                 "aggregate stays null instead of being invented." % providers_with_console),
    }


def _usage_totals() -> tuple[dict, dict]:
    """Cloud and local 24h totals. Local rows are marked in request_log, so
    disabling local.yaml later does not move history into cloud totals."""
    totals = db.fetch_one(
        "SELECT count(*) FILTER (WHERE synthetic = false) AS requests_24h, "
        "coalesce(sum(total_tokens) FILTER (WHERE synthetic = false), 0) AS tokens_24h, "
        "count(*) FILTER (WHERE synthetic = true) AS synthetic_requests_24h, "
        "coalesce(sum(total_tokens) FILTER (WHERE synthetic = true), 0) AS synthetic_tokens_24h, "
        "coalesce(sum(cost_usd) FILTER (WHERE is_paid = true), 0) AS paid_cost_usd, "
        "count(*) FILTER (WHERE synthetic = false AND ok = false) AS failures_24h "
        "FROM request_log WHERE ts > now() - interval '24 hours' "
        "AND is_local = false"
    ) or {}
    local_totals = db.fetch_one(
        "SELECT count(*) AS requests_24h, "
        "coalesce(sum(total_tokens), 0) AS tokens_24h, "
        "count(*) FILTER (WHERE ok = false) AS failures_24h "
        "FROM request_log WHERE ts > now() - interval '24 hours' "
        "AND is_local = true AND synthetic = false"
    ) or {}
    return totals, local_totals


def build_usage_payload(include_synthetic: bool = False) -> dict:
    if registry.loaded_at is None:
        registry.load()
    states = orchestrator.provider_state()
    mstates = orchestrator.model_state()

    providers: list[dict] = []
    for provider in registry.providers:
        if provider.synthetic and not include_synthetic:
            continue
        state = states.get(provider.id, {})
        db_key = orchestrator.stored_key(provider.id) if provider.needs_key else None
        has_key = registry.key_available(provider, db_key)

        models = [_model_view(provider, m, state, db_key, mstates) for m in provider.models]
        routable_models = [m["id"] for m in models if m["routable"]]
        reasons = {m["reason"] for m in models if not m["routable"]}

        snap = quota.provider_quota(provider.id)
        providers.append({
            "id": provider.id,
            "name": provider.name,
            "status": provider.status,
            "synthetic": provider.synthetic,
            "paid": provider.is_paid,
            "billing": "paid, charged per token" if provider.is_paid else "free",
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
            "account": _account(provider),
            "quota_relationship": provider.quota_relationship,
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
            "usage": _provider_usage(provider.id),
            "models": models,
            "notes": provider.notes,
        })

    local_ids = [p.id for p in registry.providers if p.is_local]
    totals, local_totals = _usage_totals()
    tasks = db.fetch_one(
        "SELECT count(*) FILTER (WHERE status = 'queued') AS queued, "
        "count(*) FILTER (WHERE status = 'running') AS running FROM task_queue"
    ) or {}

    routable = [p for p in providers if p["routable"]]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "policy": {
            "strict_zero_cost": settings.strict_zero_cost,
            "allow_restricted_terms": settings.allow_restricted_terms,
            "synthetic_routing": orchestrator.SYNTHETIC_ROUTING,
            "execution_mode": orchestrator.EXECUTION,
            "interactive_reserve_pct": int(os.getenv("HYDRA_RESERVE_PCT", "20")),
            "routable_providers": len(routable),
            "routable_models": sum(len(p["routable_models"]) for p in routable),
        },
        "capacity": _capacity_summary([p for p in providers if p["status"] not in ("LOCAL", "PAID")]),
        "totals": {
            "requests_24h": int(totals.get("requests_24h") or 0),
            "tokens_24h": int(totals.get("tokens_24h") or 0),
            "failures_24h": int(totals.get("failures_24h") or 0),
            "synthetic_requests_24h": int(totals.get("synthetic_requests_24h") or 0),
            "synthetic_tokens_24h": int(totals.get("synthetic_tokens_24h") or 0),
            "queued_tasks": int(tasks.get("queued") or 0),
            "running_tasks": int(tasks.get("running") or 0),
            "api_cost_usd": float(totals.get("paid_cost_usd") or 0.0),
            "cost_basis": "estimated from provider-reported usage and catalog price",
        },
        "local": {
            "providers": local_ids,
            "requests_24h": int(local_totals.get("requests_24h") or 0),
            "tokens_24h": int(local_totals.get("tokens_24h") or 0),
            "failures_24h": int(local_totals.get("failures_24h") or 0),
            "cost_basis": "local_own_hardware",
        },
        "providers": providers,
        "system": system.snapshot(),
        "notes": [
            "Quota values are provider-reported, user-verified from the console, derived or unknown - never invented.",
            "Unknown remains null and is displayed as 'unknown', not as 0 or 100%.",
            "Synthetic traffic is counted separately and excluded from real totals.",
            "Local (own-hardware) traffic is excluded from cloud totals and reported under 'local'.",
            "Per-model console limits are not summed into a guaranteed aggregate because quota sharing is unverified.",
            "Paid traffic is marked in request_log and cost_usd is an estimate from provider-reported usage and the catalog price, never a bill.",
        ],
    }
