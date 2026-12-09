from __future__ import annotations

import asyncio
import json
import os
import uuid
from contextlib import asynccontextmanager

import httpx
from datetime import datetime

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from . import admin_ops, assistant, auth, automations, crypto, embeddings, media, orchestrator, reporting, system, tasks
from .config import settings
from .db import db
from .registry import registry


async def _skills_scheduler() -> None:
    import asyncio
    from . import skills
    await asyncio.sleep(90)
    last_run = ''
    while True:
        try:
            stamp = datetime.now(skills.WARSAW).strftime('%Y-%m-%dT%H:%M')
            if stamp != last_run:
                for owner in skills.due_briefing_users():
                    skills.briefing_notification(owner)
                last_run = stamp
        except Exception:
            pass
        await asyncio.sleep(45)


def _prune_counters() -> None:
    try:
        db.execute("DELETE FROM usage_counter WHERE (window_kind = 'minute' AND window_start < now() - interval '2 days') "
                   "OR (window_kind = 'day' AND window_start < now() - interval '62 days')")
    except Exception:
        pass


def _seed_states() -> None:
    for provider in registry.providers:
        db.execute(
            "INSERT INTO provider_state (provider_id) VALUES (%s) ON CONFLICT (provider_id) DO NOTHING",
            (provider.id,),
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect()
    db.wait_ready()
    db.migrate()
    registry.load()
    _seed_states()
    _prune_counters()
    auth.ensure_admin()
    worker = asyncio.create_task(tasks.worker_loop())
    consolidator = asyncio.create_task(assistant.consolidation_loop())
    skills_loop = asyncio.create_task(_skills_scheduler())
    # The first embedding call loads an ONNX model (~20 s on this Pi). Do it in
    # the background at boot so the first user message never pays for it.
    async def _warm_embeddings():
        try:
            await asyncio.to_thread(embeddings.available)
        except Exception:  # noqa: BLE001
            pass
    asyncio.create_task(_warm_embeddings())

    async def _media_retention():
        # Once a day: drop old media that no conversation references any more.
        await asyncio.sleep(600)
        while True:
            try:
                await asyncio.to_thread(media.cleanup_expired)
            except Exception:  # noqa: BLE001
                pass
            await asyncio.sleep(24 * 3600)
    asyncio.create_task(_media_retention())
    automation_loop = asyncio.create_task(automations.scheduler_loop())
    try:
        yield
    finally:
        worker.cancel()
        consolidator.cancel()
        skills_loop.cancel()


app = FastAPI(title="HYDRA Gateway", version="0.2.0", lifespan=lifespan, docs_url=None, redoc_url=None)
app.include_router(assistant.router)
app.include_router(admin_ops.router)
app.include_router(automations.ROUTER)


# --------------------------------------------------------------------------- health


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "version": settings.version}


@app.get("/health")
async def health():
    checks: dict[str, dict] = {}
    try:
        row = db.fetch_one("SELECT current_setting('server_version') AS v")
        checks["database"] = {"ok": True, "version": (row or {}).get("v")}
    except Exception as exc:  # noqa: BLE001
        checks["database"] = {"ok": False, "error": str(exc)[:200]}

    # LiteLLM is only part of this deployment when EXECUTION=litellm. The pocket
    # install runs the gateway directly, so probing a host that does not exist
    # there reported a permanent false failure.
    if orchestrator.EXECUTION == "litellm":
        try:
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"{settings.litellm_url}/health/liveliness")
            checks["litellm"] = {"ok": r.status_code == 200, "status": r.status_code}
        except Exception as exc:  # noqa: BLE001
            checks["litellm"] = {"ok": False, "error": str(exc)[:200]}
    else:
        checks["litellm"] = {"ok": True, "skipped": f"execution={orchestrator.EXECUTION}"}

    candidates, _ = orchestrator.candidates_for("auto")
    checks["gateway"] = {"ok": bool(candidates), "eligible_models": len(candidates)}
    overall = checks["database"]["ok"] and checks["gateway"]["ok"]
    return {"status": "ok" if overall else "degraded", "version": settings.version, "checks": checks}


# --------------------------------------------------------------------------- OpenAI API


@app.get("/v1/models")
async def list_models(request: Request):
    auth.require_api_key(request)
    return orchestrator.available_models()


@app.post("/v1/chat/completions")
async def chat_completions(request: Request, payload: dict = Body(...)):
    auth.require_api_key(request)
    if not isinstance(payload.get("messages"), list) or not payload["messages"]:
        raise HTTPException(status_code=400, detail="messages[] is required")

    model = str(payload.get("model") or "hydra-auto")
    alias, only = orchestrator.resolve_alias(model)
    client_name = request.headers.get("x-hydra-client", "api")
    priority = request.headers.get("x-hydra-priority", "normal").strip().lower()
    if priority not in orchestrator.PRIORITIES:
        priority = "normal"
    request_id = uuid.uuid4().hex

    if payload.get("stream"):
        gen = await orchestrator.stream(payload, alias, client_name, request_id, only=only, priority=priority)
        return StreamingResponse(
            gen,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-HYDRA-Request": request_id},
        )

    result = await orchestrator.complete(payload, alias, client_name, request_id, only=only, priority=priority)
    return JSONResponse(result, headers={"X-HYDRA-Request": request_id})


@app.get("/v1/usage")
async def usage_readonly(request: Request):
    """Read-only quota and availability surface for automation (n8n).

    Accepts HYDRA_USAGE_KEY or the full HYDRA_API_KEY. Never mutates state.
    """
    scope = auth.require_usage_key(request)
    include_synthetic = request.query_params.get("include_synthetic", "").lower() in {"1", "true", "yes"}
    payload = reporting.build_usage_payload(include_synthetic=include_synthetic)
    payload["scope"] = scope
    return payload


@app.get("/admin/api/quotas")
async def admin_quotas(request: Request):
    auth.require_admin(request)
    include_synthetic = request.query_params.get("include_synthetic", "").lower() in {"1", "true", "yes"}
    return reporting.build_usage_payload(include_synthetic=include_synthetic)


@app.post("/v1/tasks")
async def create_task(request: Request, payload: dict = Body(...)):
    auth.require_api_key(request)
    body = payload.get("request") if isinstance(payload.get("request"), dict) else payload
    if not isinstance(body.get("messages"), list):
        raise HTTPException(status_code=400, detail="messages[] is required")
    model = str(body.get("model") or payload.get("model") or "hydra-auto")
    alias, only = orchestrator.resolve_alias(model)
    priority = request.headers.get("x-hydra-priority", "normal").strip().lower()
    if priority not in orchestrator.PRIORITIES:
        priority = "normal"
    body["_priority"] = priority
    if only:
        # A queued task must keep an explicit model pin, otherwise a pinned paid
        # model would silently lose its opt-in when the worker picks it up.
        body["_only"] = only
    created = tasks.enqueue(body, alias, request.headers.get("x-hydra-client", "api"))
    return JSONResponse(created, status_code=202 if not created.get("deduplicated") else 200)


@app.get("/v1/tasks/{task_id}")
async def read_task(task_id: str, request: Request):
    auth.require_api_key(request)
    try:
        uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid task id")
    task = tasks.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="task not found")
    return task


# --------------------------------------------------------------------------- admin auth


@app.post("/admin/api/login")
async def login(request: Request, response: Response, payload: dict = Body(...)):
    username = str(payload.get("username") or "admin").strip().lower()
    password = str(payload.get("password") or "")
    row = db.fetch_one(
        "SELECT * FROM users WHERE lower(username) = %s AND enabled", (username,)
    )
    if not row or not auth.verify_password(password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="invalid credentials")
    auth.issue_session(response, row, secure=request.headers.get("x-forwarded-proto", "") == "https")
    return {"ok": True, "user": row["username"], "role": row["role"]}


@app.post("/admin/api/logout")
async def logout(response: Response):
    auth.clear_session(response)
    return {"ok": True}


@app.get("/admin/api/session")
async def session(request: Request):
    user = auth.current_user(request)
    return {
        "authenticated": bool(user),
        "user": user["username"] if user else None,
        "role": user["role"] if user else None,
        "display_name": user.get("display_name") if user else None,
    }


@app.post("/admin/api/password")
async def change_password(request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    current = str(payload.get("current") or "")
    new = str(payload.get("new") or "")
    if len(new) < 10:
        raise HTTPException(status_code=400, detail="new password must be at least 10 characters")
    stored = auth.admin_hash()
    if not stored or not auth.verify_password(current, stored):
        raise HTTPException(status_code=401, detail="current password is incorrect")
    auth.set_admin_password(new)
    return {"ok": True}


# --------------------------------------------------------------------------- admin data


@app.get("/admin/api/overview")
async def overview(request: Request):
    auth.require_admin(request)
    states = orchestrator.provider_state()
    candidates, _ = orchestrator.candidates_for("auto", state=states)

    providers_meta = []
    for p in registry.providers:
        st = states.get(p.id, {})
        providers_meta.append({
            "id": p.id,
            "name": p.name,
            "status": p.status,
            "paid": p.is_paid,
            "enabled": st.get("enabled", True),
            "cooldown_until": st["cooldown_until"].isoformat() if st.get("cooldown_until") else None,
            "last_ok": st["last_ok"].isoformat() if st.get("last_ok") else None,
            "last_error": st.get("last_error"),
            "last_latency_ms": st.get("last_latency_ms"),
            "consecutive_errors": st.get("consecutive_errors", 0),
        })

    today = db.fetch_one(
        "SELECT count(*) AS requests, coalesce(sum(total_tokens),0) AS tokens, "
        "avg(latency_ms)::int AS avg_latency, "
        "count(*) FILTER (WHERE ok = false) AS failures, "
        "coalesce(sum(cost_usd),0) AS cost_usd "
        "FROM request_log WHERE ts >= date_trunc('day', now()) AND synthetic = false"
    ) or {}
    queued = db.fetch_one("SELECT count(*) AS n FROM task_queue WHERE status = 'queued'") or {"n": 0}
    running = db.fetch_one("SELECT count(*) AS n FROM task_queue WHERE status = 'running'") or {"n": 0}

    return {
        "active_providers": sum(
            1 for p in providers_meta
            if p["status"] in ("FREE_VERIFIED", "LOCAL") and p["enabled"]
        ),
        "paid_providers": sum(
            1 for p in providers_meta if p["paid"] and p["enabled"]
        ),
        "providers": providers_meta,
        "eligible_models": len(candidates),
        "requests_today": today.get("requests", 0),
        "tokens_today": int(today.get("tokens") or 0),
        "avg_latency_ms": today.get("avg_latency") or 0,
        "failures_today": today.get("failures", 0),
        "api_cost_usd": float(today.get("cost_usd") or 0.0),
        "cost_basis": ("cloud: verified zero pricing; local: own hardware; "
                       "paid: estimated from provider-reported usage and catalog price"),
        "queued_tasks": queued["n"],
        "running_tasks": running["n"],
        "system": {**system.snapshot(), "uptime_text": system.human_uptime(system.uptime_seconds())},
        "execution_mode": orchestrator.EXECUTION,
    }


@app.get("/admin/api/providers")
async def providers(request: Request):
    auth.require_admin(request)
    states = orchestrator.provider_state()
    out = []
    for p in registry.providers:
        st = states.get(p.id, {})
        candidates, rejected = orchestrator.candidates_for("auto", state=states)
        mine = [c for c in candidates if c.provider.id == p.id]
        out.append({
            "id": p.id,
            "name": p.name,
            "status": p.status,
            "paid": p.is_paid,
            "billing": "paid, charged per token" if p.is_paid else "free",
            "base_url": p.base_url,
            "auth": p.auth,
            "needs_key": p.needs_key,
            "has_key": bool(orchestrator.stored_key(p.id)) or bool(os.getenv(p.api_key_env or "", "")),
            "docs": p.docs,
            "verified_at": p.verified_at,
            "zero_cost_guaranteed": p.zero_cost_guaranteed,
            "requires_payment_method": p.requires_payment_method,
            "commercial_use": p.commercial_use,
            "limits": p.limits,
            "notes": p.notes,
            "models": [
                {
                    "id": m.id,
                    "name": m.name,
                    "capabilities": m.capabilities,
                    "context": m.context,
                    "tools": m.tools,
                    "vision": m.vision,
                    "pricing_input_per_1m": m.pricing_input_per_1m,
                    "pricing_output_per_1m": m.pricing_output_per_1m,
                    "paid": p.is_paid,
                    "billing": "paid, charged per token" if p.is_paid else "free",
                }
                for m in p.models
            ],
            "routable_models": [c.model.id for c in mine],
            "enabled": st.get("enabled", True),
            "cooldown_until": st["cooldown_until"].isoformat() if st.get("cooldown_until") else None,
            "last_ok": st["last_ok"].isoformat() if st.get("last_ok") else None,
            "last_error": st.get("last_error"),
            "last_latency_ms": st.get("last_latency_ms"),
            "consecutive_errors": st.get("consecutive_errors", 0),
        })
    return {"providers": out}


@app.patch("/admin/api/providers/{provider_id}")
async def update_provider(provider_id: str, request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    if registry.by_id(provider_id) is None:
        raise HTTPException(status_code=404, detail="unknown provider")
    if "enabled" not in payload:
        raise HTTPException(status_code=400, detail="enabled field required")
    enabled = bool(payload["enabled"])
    db.execute(
        "INSERT INTO provider_state (provider_id, enabled) VALUES (%s, %s) "
        "ON CONFLICT (provider_id) DO UPDATE SET enabled = EXCLUDED.enabled, updated_at = now()",
        (provider_id, enabled),
    )
    if enabled:
        db.execute("UPDATE provider_state SET cooldown_until = NULL WHERE provider_id = %s", (provider_id,))
    return {"ok": True, "enabled": enabled}


@app.put("/admin/api/providers/{provider_id}/key")
async def set_provider_key(provider_id: str, request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    provider = registry.by_id(provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="unknown provider")
    if not provider.needs_key:
        raise HTTPException(status_code=400, detail="this provider does not use an API key")
    if not crypto.available():
        raise HTTPException(status_code=500, detail="HYDRA_SECRET_KEY is not configured")
    key = str(payload.get("key") or "").strip()
    if len(key) < 8:
        raise HTTPException(status_code=400, detail="key looks too short")
    db.execute(
        "INSERT INTO provider_keys (provider_id, ciphertext) VALUES (%s, %s) "
        "ON CONFLICT (provider_id) DO UPDATE SET ciphertext = EXCLUDED.ciphertext, updated_at = now()",
        (provider_id, crypto.encrypt(key)),
    )
    return {"ok": True, "stored": True, "masked": key[:3] + "..." + key[-2:]}


@app.delete("/admin/api/providers/{provider_id}/key")
async def delete_provider_key(provider_id: str, request: Request):
    auth.require_admin(request)
    db.execute("DELETE FROM provider_keys WHERE provider_id = %s", (provider_id,))
    return {"ok": True}


@app.post("/admin/api/providers/{provider_id}/probe")
async def probe_provider(provider_id: str, request: Request):
    """Check reachability without spending inference quota (no completion call)."""
    auth.require_admin(request)
    provider = registry.by_id(provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="unknown provider")
    url = provider.base_url.rstrip("/")
    if "{account_id}" in url:
        url = url.replace("{account_id}", os.getenv("CLOUDFLARE_ACCOUNT_ID", ""))
    headers = {}
    key = orchestrator.stored_key(provider.id) or (os.getenv(provider.api_key_env or "", "") or None)
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"{url}/models", headers=headers)
        return {"ok": r.status_code < 500, "status": r.status_code, "checked": "GET /models"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:200], "checked": "GET /models"}


@app.get("/admin/api/models")
async def models(request: Request):
    auth.require_admin(request)
    states = orchestrator.provider_state()
    out = []
    for p in registry.providers:
        for m in p.models:
            allowed, reason = registry.eligibility(
                p, m, db_key=orchestrator.stored_key(p.id) if p.needs_key else None,
                enabled=states.get(p.id, {}).get("enabled", True),
                cooldown=orchestrator._in_cooldown(states.get(p.id)),
                paid_request=p.is_paid, exact=p.is_paid,
            )
            out.append({
                "id": f"{p.id}/{m.id}",
                "provider": p.id,
                "provider_status": p.status,
                "paid": p.is_paid,
                "billing": "paid, charged per token" if p.is_paid else "free",
                "requires_explicit_model": p.is_paid,
                "capabilities": m.capabilities,
                "context": m.context,
                "tools": m.tools,
                "stream": m.stream,
                "vision": m.vision,
                "pricing_input_per_1m": m.pricing_input_per_1m,
                "pricing_output_per_1m": m.pricing_output_per_1m,
                "routable": allowed,
                "reason": reason,
            })
    aliases = ["hydra-auto", "hydra-code", "hydra-reasoning",
               "hydra-fast", "hydra-long-context", "hydra-vision"]
    if not settings.strict_zero_cost:
        aliases.append("hydra-paid")
    return {"models": out, "aliases": aliases}


@app.get("/admin/api/usage")
async def usage(request: Request):
    auth.require_admin(request)
    per_provider = db.fetch_all(
        "SELECT provider, count(*) AS requests, coalesce(sum(total_tokens),0) AS tokens, "
        "avg(latency_ms)::int AS avg_latency, count(*) FILTER (WHERE ok=false) AS failures "
        "FROM request_log WHERE ts > now() - interval '24 hours' AND synthetic = false GROUP BY provider ORDER BY requests DESC"
    )
    hourly = db.fetch_all(
        "SELECT date_trunc('hour', ts) AS hour, count(*) AS requests, coalesce(sum(total_tokens),0) AS tokens "
        "FROM request_log WHERE ts > now() - interval '24 hours' AND synthetic = false GROUP BY 1 ORDER BY 1"
    )
    quota = db.fetch_all("SELECT * FROM quota_window ORDER BY provider_id, window_kind")
    for row in hourly:
        row["hour"] = row["hour"].isoformat()
    for row in quota:
        row["updated_at"] = row["updated_at"].isoformat() if row.get("updated_at") else None
        row["reset_at"] = row["reset_at"].isoformat() if row.get("reset_at") else None
    return {
        "per_provider": per_provider,
        "hourly": hourly,
        "quota": quota,
        "quota_note": "Values are local estimates. Provider-reported quotas are shown only when a provider exposes them.",
    }


@app.get("/admin/api/requests")
async def recent_requests(request: Request, limit: int = 50):
    auth.require_admin(request)
    limit = max(1, min(limit, 200))
    rows = db.fetch_all(
        "SELECT id, ts, alias, provider, model, status, ok, latency_ms, total_tokens, tokens_source, "
        "stream, client, error, synthetic, is_paid, cost_usd FROM request_log ORDER BY ts DESC LIMIT %s",
        (limit,),
    )
    for r in rows:
        r["ts"] = r["ts"].isoformat()
    return {"requests": rows}


@app.get("/admin/api/queue")
async def queue(request: Request, limit: int = 50):
    auth.require_admin(request)
    limit = max(1, min(limit, 200))
    rows = db.fetch_all(
        "SELECT id, status, alias, attempts, created_at, updated_at, next_attempt_at, error "
        "FROM task_queue ORDER BY created_at DESC LIMIT %s",
        (limit,),
    )
    for r in rows:
        for field in ("created_at", "updated_at", "next_attempt_at"):
            if r.get(field):
                r[field] = r[field].isoformat()
        r["id"] = str(r["id"])
    counts = db.fetch_all("SELECT status, count(*) AS n FROM task_queue GROUP BY status")
    return {"tasks": rows, "counts": {c["status"]: c["n"] for c in counts}}


@app.get("/admin/api/system")
async def system_health(request: Request):
    auth.require_admin(request)
    snap = system.snapshot()
    snap["uptime_text"] = system.human_uptime(system.uptime_seconds())
    return snap


@app.get("/admin/api/settings")
async def get_settings(request: Request):
    auth.require_admin(request)
    return {
        "execution_mode": orchestrator.EXECUTION,
        "strict_zero_cost": settings.strict_zero_cost,
        "allow_restricted_terms": settings.allow_restricted_terms,
        "dedupe_window_seconds": settings.dedupe_window,
        "request_timeout_seconds": settings.request_timeout,
        "registry_path": str(settings.registry_path),
        "registry_loaded_at": registry.loaded_at.isoformat() if registry.loaded_at else None,
        "provider_count": len(registry.providers),
        "aliases": ["hydra-auto", "hydra-code", "hydra-reasoning", "hydra-fast",
                    "hydra-long-context", "hydra-vision", "hydra-paid"],
        "encryption_available": crypto.available(),
    }


@app.post("/admin/api/registry/reload")
async def reload_registry(request: Request):
    auth.require_admin(request)
    registry.load()
    _seed_states()
    _prune_counters()
    auth.ensure_admin()
    return {"ok": True, "providers": len(registry.providers)}


@app.get("/admin/api/benchmarks")
async def benchmarks(request: Request):
    auth.require_admin(request)
    rows = db.fetch_all(
        "SELECT provider, model, count(*) AS samples, avg(latency_ms)::int AS avg_latency, "
        "count(*) FILTER (WHERE ok) AS successes FROM request_log "
        "WHERE ts > now() - interval '7 days' AND synthetic = false GROUP BY provider, model ORDER BY avg_latency NULLS LAST"
    )
    return {"results": rows, "note": "Derived from real request history, not synthetic benchmarks."}
