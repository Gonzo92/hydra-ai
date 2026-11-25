"""HYDRA Assistant: conversations, memory, tasks and a validated tool registry.

Everything routes through the existing gateway; no provider is ever called
directly from here and no model output is executed as code.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import StreamingResponse

from . import auth, orchestrator, quota, reporting
from .db import db

router = APIRouter(prefix="/assistant/api", tags=["assistant"])

MAX_CONTEXT_MESSAGES = 20
MAX_CONTEXT_CHARS = 12000
MAX_TOOL_STEPS = 4

SYSTEM_PROMPT = (
    "You are HYDRA, a calm and precise personal assistant running on the user's own "
    "hardware. Answer in the user's language. Be concise. Never claim an action was "
    "performed unless a tool result confirms it. Never invent quotas, prices, task "
    "progress or research results. If you lack a capability, say so plainly."
)

TASK_KEYWORDS = re.compile(
    r"\b(zadanie|zadanie w tle|utwórz zadanie|stwórz zadanie|monitoruj|monitorowanie|"
    r"przypomnij|zaplanuj|w tle|task|schedule|monitor|remind)\b",
    re.IGNORECASE,
)


# --------------------------------------------------------------------- helpers


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conv(conv_id: str) -> dict:
    try:
        uuid.UUID(conv_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid conversation id")
    row = db.fetch_one("SELECT * FROM conversations WHERE id = %s", (conv_id,))
    if not row:
        raise HTTPException(status_code=404, detail="conversation not found")
    return row


def _messages(conv_id: str, limit: int = 200) -> list[dict]:
    rows = db.fetch_all(
        "SELECT id, role, content, model, provider, tokens, kind, created_at "
        "FROM messages WHERE conversation_id = %s ORDER BY id ASC LIMIT %s",
        (conv_id, limit),
    )
    for r in rows:
        r["created_at"] = r["created_at"].isoformat()
    return rows


def _add_message(conv_id: str, role: str, content: str, *, model=None, provider=None,
                 tokens=None, kind="message") -> int:
    row = db.fetch_one(
        "INSERT INTO messages (conversation_id, role, content, model, provider, tokens, kind) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (conv_id, role, content, model, provider, tokens, kind),
    )
    db.execute(
        "UPDATE conversations SET updated_at = now(), message_count = message_count + 1 WHERE id = %s",
        (conv_id,),
    )
    return int(row["id"])


def _memories_for(query: str = "", limit: int = 5) -> list[dict]:
    enabled = db.fetch_one("SELECT value FROM preferences WHERE key = 'memory_enabled'")
    if enabled is not None and enabled["value"] in (False, "false", 0, "0"):
        return []
    if query:
        rows = db.fetch_all(
            "SELECT id, label, value FROM memories WHERE enabled AND "
            "to_tsvector('simple', value) @@ plainto_tsquery('simple', %s) "
            "ORDER BY updated_at DESC LIMIT %s",
            (query, limit),
        )
        if rows:
            return rows
    return db.fetch_all(
        "SELECT id, label, value FROM memories WHERE enabled ORDER BY updated_at DESC LIMIT %s",
        (limit,),
    )


def _build_messages(conv: dict, user_text: str) -> list[dict]:
    history = _messages(conv["id"], MAX_CONTEXT_MESSAGES)
    msgs: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    mems = _memories_for(user_text)
    if mems:
        lines = "\n".join(f"- {m['label'] or 'note'}: {m['value']}" for m in mems)
        msgs.append({"role": "system", "content": f"Known user facts (explicit memories):\n{lines}"})
    if conv.get("summary"):
        msgs.append({"role": "system", "content": f"Rolling summary of earlier turns: {conv['summary']}"})
    budget = MAX_CONTEXT_CHARS
    tail: list[dict] = []
    for m in reversed(history):
        if m["role"] not in {"user", "assistant"}:
            continue
        content = m["content"] or ""
        if len(content) > budget:
            break
        budget -= len(content)
        tail.append({"role": m["role"], "content": content})
    msgs.extend(reversed(tail))
    if not tail or tail[0].get("content") != user_text:
        msgs.append({"role": "user", "content": user_text})
    return msgs


def _auto_title(text: str) -> str:
    clean = " ".join((text or "").split())
    return (clean[:60] + "…") if len(clean) > 60 else (clean or "New conversation")


# --------------------------------------------------------------------- tools


def _tool_create_task(args: dict, priority: str = "normal") -> dict:
    objective = str(args.get("objective") or "").strip()
    if len(objective) < 3:
        raise ValueError("objective is required")
    task_id = uuid.uuid4()
    title = str(args.get("title") or _auto_title(objective))
    schedule_at = args.get("schedule_at")
    db.execute(
        "INSERT INTO task_queue (id, status, alias, payload, client, title, priority, schedule_at) "
        "VALUES (%s, 'queued', %s, %s, %s, %s, %s, %s)",
        (
            task_id,
            args.get("alias") or "auto",
            json.dumps({"messages": [{"role": "user", "content": objective}], "max_tokens": 700}),
            "assistant",
            title,
            priority,
            schedule_at,
        ),
    )
    _event(str(task_id), "created", {"objective": objective, "priority": priority})
    return {"task_id": str(task_id), "status": "queued", "title": title}


def _task_view(row: dict) -> dict:
    status = row["status"]
    if row.get("cancelled"):
        status = "cancelled"
    elif row.get("paused"):
        status = "paused"
    elif status == "queued" and row.get("next_attempt_at") and row["next_attempt_at"] > datetime.now(timezone.utc):
        status = "waiting_quota"
    return {
        "id": str(row["id"]),
        "title": row.get("title") or _auto_title((row.get("payload") or {}).get("messages", [{}])[0].get("content", "")),
        "status": status,
        "priority": row.get("priority") or "normal",
        "attempts": row.get("attempts") or 0,
        "tokens_used": int(row.get("tokens_used") or 0),
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
        "next_attempt_at": row["next_attempt_at"].isoformat() if row.get("next_attempt_at") else None,
        "schedule_at": row["schedule_at"].isoformat() if row.get("schedule_at") else None,
        "error": row.get("error"),
        "result": row.get("result"),
    }


def _event(task_id: str, kind: str, detail: dict | None = None) -> None:
    db.execute(
        "INSERT INTO task_events (task_id, kind, detail) VALUES (%s, %s, %s)",
        (task_id, kind, json.dumps(detail or {})),
    )


def _task(task_id: str) -> dict:
    try:
        uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid task id")
    row = db.fetch_one("SELECT * FROM task_queue WHERE id = %s", (task_id,))
    if not row:
        raise HTTPException(status_code=404, detail="task not found")
    return row


def _tool_list_tasks(args: dict, priority: str = "normal") -> dict:
    rows = db.fetch_all("SELECT * FROM task_queue ORDER BY created_at DESC LIMIT %s",
                        (int(args.get("limit") or 20),))
    return {"tasks": [_task_view(r) for r in rows]}


def _tool_task(args: dict, priority: str = "normal") -> dict:
    return _task_view(_task(str(args.get("task_id") or "")))


def _tool_task_action(action: str):
    def run(args: dict, priority: str = "normal") -> dict:
        row = _task(str(args.get("task_id") or ""))
        if action == "cancel":
            db.execute("UPDATE task_queue SET cancelled = true, status = 'failed', "
                       "error = 'cancelled by user', updated_at = now() WHERE id = %s", (row["id"],))
        elif action == "pause":
            db.execute("UPDATE task_queue SET paused = true, updated_at = now() WHERE id = %s", (row["id"],))
        elif action == "resume":
            db.execute("UPDATE task_queue SET paused = false, cancelled = false, status = 'queued', "
                       "next_attempt_at = now(), updated_at = now() WHERE id = %s", (row["id"],))
        elif action == "retry":
            db.execute("UPDATE task_queue SET paused = false, cancelled = false, status = 'queued', "
                       "attempts = 0, error = NULL, next_attempt_at = now(), updated_at = now() WHERE id = %s",
                       (row["id"],))
        _event(str(row["id"]), action, {})
        return _task_view(_task(str(row["id"])))
    return run


def _tool_providers(args: dict, priority: str = "normal") -> dict:
    data = reporting.build_usage_payload()
    return {
        "providers": [
            {
                "id": p["id"], "status": p["status"], "availability": p["availability"],
                "routable": p["routable"], "account": p["account"], "quota": p["quota"],
                "routable_models": p["routable_models"],
            }
            for p in data["providers"]
        ],
        "capacity": data["capacity"],
    }


def _tool_quotas(args: dict, priority: str = "normal") -> dict:
    data = reporting.build_usage_payload()
    out = []
    for p in data["providers"]:
        for m in p["models"]:
            if not m["routable"]:
                continue
            day = (m.get("quota") or {}).get("day") or {}
            out.append({
                "provider": p["id"], "model": m["id"], "limits": m["limits"],
                "limits_source": m["limits_source"],
                "requests_remaining": day.get("requests_remaining"),
                "tokens_remaining": day.get("tokens_remaining"),
                "reset_in_seconds": day.get("reset_in_seconds"),
            })
    return {"models": out, "capacity": data["capacity"]}


def _tool_memory_search(args: dict, priority: str = "normal") -> dict:
    q = str(args.get("query") or "")
    return {"memories": _memories_for(q, int(args.get("limit") or 10))}


def _tool_memory_save(args: dict, priority: str = "normal") -> dict:
    value = str(args.get("value") or "").strip()
    if len(value) < 3:
        raise ValueError("value is required")
    label = str(args.get("label") or "note")[:80]
    row = db.fetch_one(
        "INSERT INTO memories (label, value, kind) VALUES (%s, %s, 'explicit') RETURNING id",
        (label, value),
    )
    return {"memory_id": int(row["id"]), "label": label}


def _tool_workflows(args: dict, priority: str = "normal") -> dict:
    rows = db.fetch_all(
        "SELECT name, active FROM workflow_entity ORDER BY name"
    )
    return {"workflows": [{"name": r["name"], "active": bool(r["active"])} for r in rows]}


def _tool_run_workflow(args: dict, priority: str = "normal") -> dict:
    return {
        "ok": False,
        "reason": "workflow_execution_requires_owner_setup",
        "detail": "n8n has no owner account yet and no webhook URL is registered for approved workflows.",
    }


TOOLS = {
    "create_task": _tool_create_task,
    "list_tasks": _tool_list_tasks,
    "get_task_status": _tool_task,
    "pause_task": _tool_task_action("pause"),
    "resume_task": _tool_task_action("resume"),
    "cancel_task": _tool_task_action("cancel"),
    "retry_task": _tool_task_action("retry"),
    "get_task_results": _tool_task,
    "get_provider_status": _tool_providers,
    "get_available_quotas": _tool_quotas,
    "search_memory": _tool_memory_search,
    "save_explicit_memory": _tool_memory_save,
    "list_workflows": _tool_workflows,
    "run_approved_workflow": _tool_run_workflow,
}

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "create_task",
        "description": "Queue a background task. Use only when the user asks for work that should run without them waiting.",
        "parameters": {"type": "object", "required": ["objective"], "properties": {
            "objective": {"type": "string"},
            "title": {"type": "string"},
            "priority": {"type": "string", "enum": ["background", "normal", "high"]},
        }}}},
    {"type": "function", "function": {
        "name": "list_tasks", "description": "List recent tasks with their real status.",
        "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "maximum": 50}}}}},
    {"type": "function", "function": {
        "name": "get_task_status", "description": "Fetch one task.",
        "parameters": {"type": "object", "required": ["task_id"], "properties": {"task_id": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "get_available_quotas", "description": "Remaining quotas and reset times per model.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "get_provider_status", "description": "Provider availability and account plan.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "search_memory", "description": "Search the user's explicit memories.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "save_explicit_memory", "description": "Store a durable fact the user explicitly wants remembered.",
        "parameters": {"type": "object", "required": ["value"], "properties": {
            "value": {"type": "string"}, "label": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "list_workflows", "description": "List approved automation workflows.",
        "parameters": {"type": "object", "properties": {}}}},
]

DESTRUCTIVE = {"pause_task", "resume_task", "cancel_task", "retry_task", "run_approved_workflow"}


def _execute_tool(name: str, args: dict) -> dict:
    if name not in TOOLS:
        return {"ok": False, "error": "unknown_tool"}
    try:
        result = TOOLS[name](args or {}, str((args or {}).get("priority") or "normal"))
        return {"ok": True, "result": result}
    except HTTPException as exc:
        return {"ok": False, "error": exc.detail}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _wants_tools(text: str) -> bool:
    return text.strip().startswith("/") or bool(TASK_KEYWORDS.search(text or ""))


# --------------------------------------------------------------------- routes


@router.get("/bootstrap")
async def bootstrap(request: Request):
    auth.require_admin(request)
    mem = db.fetch_one("SELECT value FROM preferences WHERE key = 'memory_enabled'")
    convs = db.fetch_all("SELECT count(*) AS n FROM conversations WHERE NOT archived")
    data = reporting.build_usage_payload()
    return {
        "generated_at": _now(),
        "memory_enabled": bool(mem["value"]) if mem else True,
        "conversations": int(convs[0]["n"]) if convs else 0,
        "policy": data["policy"],
        "capacity": data["capacity"],
        "providers": [
            {"id": p["id"], "status": p["status"], "availability": p["availability"],
             "routable": p["routable"], "models": [m["id"] for m in p["models"] if m["routable"]]}
            for p in data["providers"] if p["status"] == "FREE_VERIFIED"
        ],
        "models": sorted({a for p in data["providers"] for a in p["routable_models"]}),
        "aliases": ["hydra-auto", "hydra-code", "hydra-reasoning", "hydra-fast",
                    "hydra-long-context", "hydra-vision"],
        "tools": sorted(TOOLS),
        "server_time": _now(),
    }


@router.get("/conversations")
async def list_conversations(request: Request, q: str = "", archived: bool = False, limit: int = 60):
    auth.require_admin(request)
    limit = max(1, min(limit, 200))
    if q:
        rows = db.fetch_all(
            "SELECT DISTINCT c.* FROM conversations c LEFT JOIN messages m ON m.conversation_id = c.id "
            "WHERE c.archived = %s AND (c.title ILIKE %s OR m.content ILIKE %s) "
            "ORDER BY c.pinned DESC, c.updated_at DESC LIMIT %s",
            (archived, f"%{q}%", f"%{q}%", limit),
        )
    else:
        rows = db.fetch_all(
            "SELECT * FROM conversations WHERE archived = %s "
            "ORDER BY pinned DESC, updated_at DESC LIMIT %s", (archived, limit),
        )
    return {"conversations": [
        {"id": str(r["id"]), "title": r["title"], "updated_at": r["updated_at"].isoformat(),
         "pinned": r["pinned"], "archived": r["archived"], "model": r["model"],
         "message_count": r["message_count"]}
        for r in rows
    ]}


@router.post("/conversations")
async def create_conversation(request: Request, payload: dict = Body(default={})):
    auth.require_admin(request)
    cid = uuid.uuid4()
    model = str(payload.get("model") or "hydra-auto")
    db.execute("INSERT INTO conversations (id, model) VALUES (%s, %s)", (cid, model))
    return {"id": str(cid), "title": "New conversation", "model": model}


@router.get("/conversations/{conv_id}")
async def get_conversation(conv_id: str, request: Request):
    auth.require_admin(request)
    conv = _conv(conv_id)
    conv_out = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in conv.items()}
    conv_out["id"] = str(conv["id"])
    return {"conversation": conv_out, "messages": _messages(conv_id)}


@router.patch("/conversations/{conv_id}")
async def patch_conversation(conv_id: str, request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    _conv(conv_id)
    fields, values = [], []
    if "title" in payload:
        fields.append("title = %s"); values.append(str(payload["title"])[:120])
    if "archived" in payload:
        fields.append("archived = %s"); values.append(bool(payload["archived"]))
    if "pinned" in payload:
        fields.append("pinned = %s"); values.append(bool(payload["pinned"]))
    if "model" in payload:
        fields.append("model = %s"); values.append(str(payload["model"]))
    if not fields:
        raise HTTPException(status_code=400, detail="nothing to update")
    values.append(conv_id)
    db.execute(f"UPDATE conversations SET {', '.join(fields)}, updated_at = now() WHERE id = %s", values)
    return {"ok": True}


@router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str, request: Request):
    auth.require_admin(request)
    _conv(conv_id)
    db.execute("DELETE FROM conversations WHERE id = %s", (conv_id,))
    return {"ok": True}


@router.get("/conversations/{conv_id}/export")
async def export_conversation(conv_id: str, request: Request):
    auth.require_admin(request)
    conv = _conv(conv_id)
    lines = [f"# {conv['title']}", ""]
    for m in _messages(conv_id):
        lines.append(f"**{m['role']}** ({m['created_at']})")
        lines.append(m["content"])
        lines.append("")
    return {"filename": f"hydra-{conv_id[:8]}.md", "markdown": "\n".join(lines)}


@router.post("/conversations/{conv_id}/messages")
async def post_message(conv_id: str, request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    conv = _conv(conv_id)
    text = str(payload.get("content") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="content is required")
    model = str(payload.get("model") or conv["model"] or "hydra-auto")
    stream = bool(payload.get("stream", True))

    if conv["title"] == "New conversation":
        db.execute("UPDATE conversations SET title = %s WHERE id = %s", (_auto_title(text), conv_id))
    if model != conv["model"]:
        db.execute("UPDATE conversations SET model = %s WHERE id = %s", (model, conv_id))

    _add_message(conv_id, "user", text)
    messages = _build_messages(_conv(conv_id), text)
    priority = str(payload.get("priority") or "normal")

    if not stream:
        if _wants_tools(text):
            result = await _tool_loop(conv_id, messages, model)
        else:
            result = await _plain(conv_id, messages, model, priority)
        return result

    async def gen():
        full = []
        final = {}
        try:
            if _wants_tools(text):
                result = await _tool_loop(conv_id, messages, model)
                yield f"data: {json.dumps({'type': 'message', 'content': result['content']})}\n\n".encode()
                yield f"data: {json.dumps({'type': 'done', **{k: result[k] for k in ('provider', 'model', 'tokens', 'message_id')}})}\n\n".encode()
                return
            alias, only = orchestrator.resolve_alias(model)
            chunk_iter = await orchestrator.stream(
                {"model": model, "messages": messages, "max_tokens": int(payload.get("max_tokens") or 900)},
                alias, "assistant", uuid.uuid4().hex, only=only, priority=priority,
            )
            async for raw in chunk_iter:
                for line in raw.split(b"\n"):
                    if not line.startswith(b"data: "):
                        continue
                    body = line[6:]
                    if body.strip() == b"[DONE]":
                        continue
                    try:
                        obj = json.loads(body)
                    except Exception:
                        continue
                    choice = (obj.get("choices") or [{}])[0]
                    delta = (choice.get("delta") or {}).get("content")
                    if delta:
                        full.append(delta)
                        yield f"data: {json.dumps({'type': 'chunk', 'text': delta})}\n\n".encode()
                    if obj.get("hydra"):
                        final = obj["hydra"]
                    if obj.get("usage"):
                        final["tokens"] = obj["usage"].get("total_tokens")
            content = "".join(full).strip()
            if content:
                mid = _add_message(conv_id, "assistant", content, model=final.get("model"),
                                   provider=final.get("provider"), tokens=final.get("tokens"))
            else:
                mid = None
            yield f"data: {json.dumps({'type': 'done', 'provider': final.get('provider'), 'model': final.get('model'), 'tokens': final.get('tokens'), 'message_id': mid, 'tokens_source': final.get('tokens_source')})}\n\n".encode()
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"error": str(exc.detail)}
            yield f"data: {json.dumps({'type': 'error', 'error': detail})}\n\n".encode()
        except Exception as exc:  # noqa: BLE001
            yield f"data: {json.dumps({'type': 'error', 'error': str(exc)[:300]})}\n\n".encode()

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _plain(conv_id: str, messages: list[dict], model: str, priority: str) -> dict:
    alias, only = orchestrator.resolve_alias(model)
    data = await orchestrator.complete(
        {"model": model, "messages": messages, "max_tokens": 900},
        alias, "assistant", uuid.uuid4().hex, only=only, priority=priority,
    )
    content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    h = data.get("hydra") or {}
    mid = _add_message(conv_id, "assistant", content, model=h.get("model"),
                       provider=h.get("provider"), tokens=(data.get("usage") or {}).get("total_tokens"))
    return {"content": content, "provider": h.get("provider"), "model": h.get("model"),
            "tokens": (data.get("usage") or {}).get("total_tokens"), "message_id": mid}


async def _tool_loop(conv_id: str, messages: list[dict], model: str) -> dict:
    """Bounded, validated tool loop. The model never executes anything itself."""
    trace: list[dict] = []
    used: list[str] = []
    provider = model_used = None
    tokens_total = 0
    working = list(messages)

    for _step in range(MAX_TOOL_STEPS):
        alias, only = orchestrator.resolve_alias(model)
        try:
            data = await orchestrator.complete(
                {"model": model, "messages": working, "tools": TOOL_SCHEMAS,
                 "tool_choice": "auto", "max_tokens": 700},
                alias, "assistant", uuid.uuid4().hex, only=only, priority="normal",
            )
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"error": str(exc.detail)}
            content = "Nie udało się wywołać modelu: " + json.dumps(detail)[:300]
            mid = _add_message(conv_id, "assistant", content, kind="assistant")
            return {"content": content, "provider": None, "model": None, "tokens": 0, "message_id": mid}

        h = data.get("hydra") or {}
        provider = h.get("provider") or provider
        model_used = h.get("model") or model_used
        tokens_total += int((data.get("usage") or {}).get("total_tokens") or 0)
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        calls = msg.get("tool_calls") or []

        if not calls:
            content = msg.get("content") or ""
            mid = _add_message(conv_id, "assistant", content, model=model_used,
                               provider=provider, tokens=tokens_total or None)
            if trace:
                _add_message(conv_id, "tool", json.dumps(trace, ensure_ascii=False), kind="tool")
            return {"content": content, "provider": provider, "model": model_used,
                    "tokens": tokens_total, "message_id": mid, "tools": used}

        working.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for call in calls:
            name = (call.get("function") or {}).get("name")
            try:
                args = json.loads((call.get("function") or {}).get("arguments") or "{}")
            except Exception:
                args = {}
            outcome = _execute_tool(name, args)
            used.append(name)
            trace.append({"tool": name, "args": args, "ok": outcome.get("ok"), "result": outcome})
            working.append({
                "role": "tool",
                "tool_call_id": call.get("id"),
                "content": json.dumps(outcome, ensure_ascii=False)[:4000],
            })

    content = "Osiągnięto limit kroków narzędzi. Ostatnie wyniki: " + json.dumps(trace, ensure_ascii=False)[:800]
    mid = _add_message(conv_id, "assistant", content, model=model_used, provider=provider, kind="assistant")
    _add_message(conv_id, "tool", json.dumps(trace, ensure_ascii=False), kind="tool")
    return {"content": content, "provider": provider, "model": model_used,
            "tokens": tokens_total, "message_id": mid, "tools": used}


@router.post("/conversations/{conv_id}/regenerate")
async def regenerate(conv_id: str, request: Request, payload: dict = Body(default={})):
    auth.require_admin(request)
    conv = _conv(conv_id)
    rows = db.fetch_all(
        "SELECT * FROM messages WHERE conversation_id = %s ORDER BY id DESC LIMIT 2", (conv_id,)
    )
    if not rows:
        raise HTTPException(status_code=400, detail="nothing to regenerate")
    last_user = next((r for r in rows if r["role"] == "user"), None)
    if last_user is None:
        raise HTTPException(status_code=400, detail="no user message to regenerate from")
    if rows[0]["role"] == "assistant":
        db.execute("DELETE FROM messages WHERE id = %s", (rows[0]["id"],))
        db.execute("UPDATE conversations SET message_count = greatest(0, message_count - 1) WHERE id = %s", (conv_id,))
    model = str(payload.get("model") or conv["model"])
    messages = _build_messages(_conv(conv_id), last_user["content"])
    messages = messages[:-1] if messages and messages[-1]["content"] == last_user["content"] else messages
    messages.append({"role": "user", "content": last_user["content"]})
    return await _plain(conv_id, messages, model, str(payload.get("priority") or "normal"))


@router.get("/memories")
async def list_memories(request: Request, q: str = ""):
    auth.require_admin(request)
    if q:
        rows = db.fetch_all(
            "SELECT * FROM memories WHERE to_tsvector('simple', value) @@ plainto_tsquery('simple', %s) "
            "ORDER BY updated_at DESC LIMIT 100", (q,))
    else:
        rows = db.fetch_all("SELECT * FROM memories ORDER BY updated_at DESC LIMIT 100")
    for r in rows:
        r["created_at"] = r["created_at"].isoformat()
        r["updated_at"] = r["updated_at"].isoformat()
    return {"memories": rows}


@router.post("/memories")
async def create_memory(request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    value = str(payload.get("value") or "").strip()
    if len(value) < 2:
        raise HTTPException(status_code=400, detail="value is required")
    row = db.fetch_one(
        "INSERT INTO memories (label, value, kind) VALUES (%s, %s, %s) RETURNING id",
        (str(payload.get("label") or "")[:80], value, str(payload.get("kind") or "explicit")),
    )
    return {"id": int(row["id"])}


@router.patch("/memories/{mem_id}")
async def patch_memory(mem_id: int, request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    fields, values = [], []
    for key in ("label", "value", "enabled"):
        if key in payload:
            fields.append(f"{key} = %s")
            values.append(payload[key] if key == "enabled" else str(payload[key]))
    if not fields:
        raise HTTPException(status_code=400, detail="nothing to update")
    values.append(mem_id)
    db.execute(f"UPDATE memories SET {', '.join(fields)}, updated_at = now() WHERE id = %s", values)
    return {"ok": True}


@router.delete("/memories/{mem_id}")
async def delete_memory(mem_id: int, request: Request):
    auth.require_admin(request)
    db.execute("DELETE FROM memories WHERE id = %s", (mem_id,))
    return {"ok": True}


@router.get("/preferences")
async def get_preferences(request: Request):
    auth.require_admin(request)
    rows = db.fetch_all("SELECT key, value FROM preferences")
    return {"preferences": {r["key"]: r["value"] for r in rows}}


@router.put("/preferences")
async def put_preferences(request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    for key, value in payload.items():
        db.execute(
            "INSERT INTO preferences (key, value) VALUES (%s, %s) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
            (str(key)[:64], json.dumps(value)),
        )
    return {"ok": True}


@router.get("/tasks")
async def list_tasks(request: Request, limit: int = 40):
    auth.require_admin(request)
    rows = db.fetch_all("SELECT * FROM task_queue ORDER BY created_at DESC LIMIT %s",
                        (max(1, min(limit, 100)),))
    return {"tasks": [_task_view(r) for r in rows]}


@router.post("/tasks")
async def create_task(request: Request, payload: dict = Body(...)):
    auth.require_admin(request)
    objective = str(payload.get("objective") or "").strip()
    if len(objective) < 3:
        raise HTTPException(status_code=400, detail="objective is required")
    result = _tool_create_task(payload, str(payload.get("priority") or "normal"))
    return result


@router.get("/tasks/{task_id}")
async def task_detail(task_id: str, request: Request):
    auth.require_admin(request)
    row = _task(task_id)
    events = db.fetch_all(
        "SELECT ts, kind, detail FROM task_events WHERE task_id = %s ORDER BY id", (task_id,))
    for e in events:
        e["ts"] = e["ts"].isoformat()
    view = _task_view(row)
    view["events"] = events
    view["payload"] = row.get("payload")
    return view


@router.post("/tasks/{task_id}/{action}")
async def task_action(task_id: str, action: str, request: Request):
    auth.require_admin(request)
    if action not in {"pause", "resume", "cancel", "retry"}:
        raise HTTPException(status_code=400, detail="unsupported action")
    return TOOLS[f"{action}_task"]({"task_id": task_id})


@router.get("/limits")
async def limits(request: Request):
    auth.require_admin(request)
    data = reporting.build_usage_payload()
    return {
        "capacity": data["capacity"],
        "providers": [
            {"id": p["id"], "status": p["status"], "availability": p["availability"],
             "account": p["account"], "quota": p["quota"], "routable": p["routable"],
             "models": [{"id": m["id"], "limits": m["limits"], "limits_source": m["limits_source"],
                         "quota": m["quota"], "routable": m["routable"]} for m in p["models"]]}
            for p in data["providers"]
        ],
        "totals": data["totals"],
        "policy": data["policy"],
        "notes": data["notes"],
    }


@router.get("/workflows")
async def workflows(request: Request):
    auth.require_admin(request)
    return _tool_workflows({})
