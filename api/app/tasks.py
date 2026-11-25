from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from . import orchestrator
from .config import settings
from .db import db

MAX_ATTEMPTS = 8


def dedupe_key(payload: dict, alias: str) -> str:
    raw = json.dumps({"alias": alias, "messages": payload.get("messages"), "tools": payload.get("tools")},
                     sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def enqueue(payload: dict, alias: str, client_name: str) -> dict:
    key = dedupe_key(payload, alias)
    existing = db.fetch_one(
        "SELECT * FROM task_queue WHERE dedupe_key = %s AND status IN ('queued','running') "
        "AND created_at > now() - interval '10 minutes' ORDER BY created_at DESC LIMIT 1",
        (key,),
    )
    if existing:
        return {"id": str(existing["id"]), "status": existing["status"], "deduplicated": True}
    task_id = uuid.uuid4()
    db.execute(
        "INSERT INTO task_queue (id, status, alias, payload, dedupe_key, client) "
        "VALUES (%s, 'queued', %s, %s, %s, %s)",
        (task_id, alias, json.dumps(payload), key, client_name),
    )
    return {"id": str(task_id), "status": "queued", "deduplicated": False}


def get_task(task_id: str) -> dict | None:
    row = db.fetch_one("SELECT * FROM task_queue WHERE id = %s", (task_id,))
    if not row:
        return None
    return {
        "id": str(row["id"]),
        "status": row["status"],
        "alias": row["alias"],
        "attempts": row["attempts"],
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
        "result": row["result"],
        "error": row["error"],
    }


def _claim() -> dict | None:
    return db.fetch_one(
        """
        UPDATE task_queue
           SET status = 'running', updated_at = now(), attempts = attempts + 1
         WHERE id = (
               SELECT id FROM task_queue
                WHERE status = 'queued'
                  AND NOT paused AND NOT cancelled
                  AND (schedule_at IS NULL OR schedule_at <= now())
                  AND (next_attempt_at IS NULL OR next_attempt_at <= now())
                ORDER BY created_at
                  FOR UPDATE SKIP LOCKED
                LIMIT 1)
        RETURNING *
        """
    )


def _requeue(task: dict, message: str) -> None:
    attempts = int(task["attempts"])
    if attempts >= int(task.get("max_attempts") or MAX_ATTEMPTS):
        db.execute(
            "UPDATE task_queue SET status='failed', error=%s, updated_at=now() WHERE id=%s",
            (message[:800], task["id"]),
        )
        _notify_owner(task, "task_failed", "Zadanie nie powiodlo sie", (task.get("title") or "Zadanie")[:120])
        return
    delay = min(60 * (2 ** (attempts - 1)), 3600)
    rollback = datetime.now(timezone.utc) + timedelta(seconds=delay)
    db.execute(
        "UPDATE task_queue SET status='queued', error=%s, next_attempt_at=%s, updated_at=now() WHERE id=%s",
        (message[:800], rollback, task["id"]),
    )


async def process(task: dict) -> None:
    payload = task["payload"] if isinstance(task["payload"], dict) else json.loads(task["payload"])
    payload = dict(payload)
    priority = payload.pop("_priority", "normal")
    alias = task["alias"] or "auto"
    try:
        result = await orchestrator.complete(payload, alias, task.get("client") or "queue", str(task["id"]), priority=priority)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {"error": str(exc.detail)}
        message = json.dumps(detail)[:800]
        if exc.status_code == 503:
            _requeue(task, message)
        else:
            db.execute(
                "UPDATE task_queue SET status='failed', error=%s, updated_at=now() WHERE id=%s",
                (message, task["id"]),
            )
        return
    except Exception as exc:  # noqa: BLE001
        _requeue(task, f"{type(exc).__name__}: {exc}")
        return

    db.execute(
        "UPDATE task_queue SET status='done', result=%s, error=NULL, updated_at=now() WHERE id=%s",
        (json.dumps(result), task["id"]),
    )
    _notify_owner(task, "task_completed", "Zadanie zakonczone",
                  (task.get("title") or "Zadanie")[:120])


async def worker_loop() -> None:
    await asyncio.sleep(3)
    while True:
        try:
            task = _claim()
            if task is None:
                await asyncio.sleep(5)
                continue
            await process(task)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            await asyncio.sleep(5)

def _notify_owner(task: dict, kind: str, title: str, body: str) -> None:
    """Best-effort, no inference. Never breaks the worker."""
    owner = task.get("owner_id")
    if not owner:
        return
    try:
        from . import notify
        notify.notify(str(owner), kind, title, body,
                      url=f"/app/#tasks/{task['id']}", ref=str(task["id"]))
    except Exception:  # noqa: BLE001
        pass