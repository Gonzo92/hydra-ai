"""Read-only view of the pocket host for the assistant's Hub screen.

Everything here is derived from existing sources (``system.snapshot``,
``request_log``, ``task_queue``, ``devices``, the orchestrator registry). No
provider keys, tokens or other users' data ever leave this module: every query
is scoped to the authenticated owner and the payload only carries counters,
timestamps and host metrics.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from . import orchestrator, system
from .config import settings
from .db import db

TODAY_SQL = "ts >= date_trunc('day', now())"


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _num(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), 1)
    except (TypeError, ValueError):
        return None


def _version() -> str:
    """Wersja huba; starsze snapshoty nie maja `settings.version`."""
    return getattr(settings, "version", None) or os.environ.get("HYDRA_VERSION") or "dev"


def _database_health() -> dict:
    try:
        db.fetch_one("SELECT 1 AS ok")
        return {"ok": True, "message": "Baza odpowiada."}
    except Exception as exc:  # noqa: BLE001 - the Hub must survive a dead DB
        return {"ok": False, "message": f"Baza nie odpowiada: {str(exc)[:120]}"}


def _gateway_health() -> dict:
    try:
        candidates, _ = orchestrator.candidates_for("auto")
        return {"ok": bool(candidates), "eligible_models": len(candidates)}
    except Exception:  # noqa: BLE001
        return {"ok": False, "eligible_models": 0}


def _usage(owner: str) -> dict:
    try:
        row = db.fetch_one(
            "SELECT count(*) AS n, "
            "       count(*) FILTER (WHERE NOT ok) AS failed, "
            "       avg(latency_ms) AS latency "
            f"FROM request_log WHERE user_id = %s AND {TODAY_SQL}",
            (owner,),
        ) or {}
    except Exception:  # noqa: BLE001 - older snapshots have no request_log.user_id
        row = db.fetch_one(
            "SELECT count(*) AS n, "
            "       count(*) FILTER (WHERE NOT ok) AS failed, "
            "       avg(latency_ms) AS latency "
            f"FROM request_log WHERE {TODAY_SQL}"
        ) or {}
    return {
        "requests_today": _int(row.get("n")),
        "failures_today": _int(row.get("failed")),
        "avg_latency_ms": _num(row.get("latency")),
    }


def _tasks(owner: str) -> dict:
    try:
        row = db.fetch_one(
            "SELECT count(*) FILTER (WHERE status = 'queued') AS queued, "
            "       count(*) FILTER (WHERE status = 'running') AS running "
            "FROM task_queue WHERE owner_id = %s AND NOT cancelled",
            (owner,),
        ) or {}
    except Exception:  # noqa: BLE001 - older snapshots have no owner_id/cancelled
        row = db.fetch_one(
            "SELECT count(*) FILTER (WHERE status = 'queued') AS queued, "
            "       count(*) FILTER (WHERE status = 'running') AS running "
            "FROM task_queue"
        ) or {}
    return {"queued_tasks": _int(row.get("queued")), "running_tasks": _int(row.get("running"))}


def _devices(owner: str, user: dict) -> dict:
    total = db.fetch_one(
        "SELECT count(*) AS n FROM devices WHERE owner_id = %s AND NOT revoked", (owner,)
    ) or {}
    device_id = user.get("device_id")
    current: dict = {"id": None, "label": None, "last_seen": None}
    if device_id:
        row = db.fetch_one(
            "SELECT id, label, last_seen FROM devices WHERE id = %s AND owner_id = %s",
            (device_id, owner),
        )
        if row:
            current = {
                "id": str(row["id"]),
                "label": row.get("label"),
                "last_seen": _iso(row.get("last_seen")),
            }
    return {"devices_total": _int(total.get("n")), "this_device": current}


def _host_system(snap: dict) -> dict:
    memory = snap.get("memory") or {}
    disk = snap.get("disk") or {}
    return {
        "cpu_percent": snap.get("cpu_percent"),
        "cpu_count": snap.get("cpu_count"),
        "load": snap.get("load") or [],
        "memory_total_kb": memory.get("total_kb"),
        "memory_used_kb": memory.get("used_kb"),
        "memory_percent": memory.get("percent"),
        "disk_total_gb": disk.get("total_gb"),
        "disk_free_gb": disk.get("free_gb"),
        "disk_percent": disk.get("percent"),
        "temperature_c": snap.get("temperature_c"),
    }


def build(user: dict) -> dict:
    """Assemble the Hub payload for one authenticated owner."""
    owner = str(user.get("id") or "")
    database = _database_health()
    payload: dict[str, Any] = {
        "generated_at": _iso(datetime.now(timezone.utc)),
        "version": _version(),
        "uptime_seconds": None,
        "health": {"database": database, "gateway": _gateway_health()},
        "requests_today": 0,
        "failures_today": 0,
        "avg_latency_ms": None,
        "queued_tasks": 0,
        "running_tasks": 0,
        "devices_total": 0,
        "this_device": {"id": None, "label": None, "last_seen": None},
        "system": {},
    }
    if database["ok"]:
        payload.update(_usage(owner))
        payload.update(_tasks(owner))
        payload.update(_devices(owner, user))
    try:
        snap = system.snapshot()
        payload["system"] = _host_system(snap)
        payload["uptime_seconds"] = snap.get("uptime_seconds")
    except Exception:  # noqa: BLE001 - host metrics are optional
        payload["system"] = {}
    return payload
