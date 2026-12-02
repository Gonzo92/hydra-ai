"""Tests for the Hub payload (GET /assistant/api/host).

Pure unit tests: the database, host metrics and registry are stubbed, so these
run without Postgres, network or a GPU.

    python -m pytest -q tests/test_host_view.py
"""
from __future__ import annotations

import json
import os
import re

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")

from app import host_view  # noqa: E402

USER = {"id": "11111111-1111-1111-1111-111111111111", "username": "admin", "role": "admin"}
DEVICE_ID = "22222222-2222-2222-2222-222222222222"


class FakeDB:
    def __init__(self):
        self.queries: list[tuple[str, tuple]] = []

    def fetch_one(self, query: str, params=()):
        self.queries.append((query, tuple(params)))
        if "SELECT 1 AS ok" in query:
            return {"ok": 1}
        if "FROM request_log" in query:
            return {"n": 7, "failed": 2, "latency": 412.66}
        if "FROM task_queue" in query:
            return {"queued": 3, "running": 1}
        if "count(*) AS n FROM devices" in query:
            return {"n": 4}
        if "SELECT id, label, last_seen FROM devices" in query:
            return {"id": DEVICE_ID, "label": "S24 Ultra", "last_seen": None}
        raise AssertionError(f"unexpected query: {query}")


class BrokenDB(FakeDB):
    def fetch_one(self, query: str, params=()):
        raise RuntimeError("connection refused")


class FakeSystem:
    @staticmethod
    def snapshot():
        return {
            "cpu_percent": 12.5,
            "cpu_count": 8,
            "load": [0.4, 0.3, 0.2],
            "memory": {"total_kb": 8000000, "used_kb": 3000000, "percent": 37.5},
            "disk": {"total_gb": 128.0, "free_gb": 60.0, "percent": 53.1},
            "temperature_c": 38.2,
            "uptime_seconds": 90061,
        }


class FakeOrchestrator:
    @staticmethod
    def candidates_for(alias):
        assert alias == "auto"
        return [{"model": "m1"}, {"model": "m2"}], {"reason": "ok"}


def _install(monkeypatch, db=None, snap=True, gateway=True):
    monkeypatch.setattr(host_view, "db", db or FakeDB())
    if snap:
        monkeypatch.setattr(host_view, "system", FakeSystem)
    if gateway:
        monkeypatch.setattr(host_view, "orchestrator", FakeOrchestrator)


def test_payload_has_all_five_blocks(monkeypatch):
    _install(monkeypatch)
    payload = host_view.build({**USER, "device_id": DEVICE_ID})

    assert payload["version"]
    assert payload["uptime_seconds"] == 90061
    assert payload["health"]["database"]["ok"] is True
    assert payload["health"]["gateway"] == {"ok": True, "eligible_models": 2}
    assert payload["requests_today"] == 7
    assert payload["failures_today"] == 2
    assert payload["avg_latency_ms"] == 412.7
    assert payload["queued_tasks"] == 3
    assert payload["running_tasks"] == 1
    assert payload["devices_total"] == 4
    assert payload["this_device"]["id"] == DEVICE_ID
    assert payload["this_device"]["label"] == "S24 Ultra"
    assert payload["system"]["cpu_percent"] == 12.5
    assert payload["system"]["memory_percent"] == 37.5
    assert payload["system"]["disk_free_gb"] == 60.0
    assert payload["system"]["temperature_c"] == 38.2
    assert payload["generated_at"].endswith("Z")


def test_queries_are_scoped_to_the_owner(monkeypatch):
    db = FakeDB()
    _install(monkeypatch, db=db)
    host_view.build({**USER, "device_id": DEVICE_ID})

    owner_queries = [q for q, _ in db.queries if "owner" in q or "user_id" in q]
    assert owner_queries, "every data query must be scoped"
    for query, params in db.queries:
        if "request_log" in query or "task_queue" in query or "devices" in query:
            assert USER["id"] in params, f"owner missing from params: {query}"


def test_payload_carries_no_secrets(monkeypatch):
    _install(monkeypatch)
    blob = json.dumps(host_view.build({**USER, "device_id": DEVICE_ID})).lower()
    for forbidden in ("api_key", "apikey", "token", "password", "secret", "authorization"):
        assert forbidden not in blob, f"payload leaked {forbidden}"
    assert re.search(r"sk-[a-z0-9]{8,}", blob) is None


def test_database_down_still_answers_and_says_so(monkeypatch):
    _install(monkeypatch, db=BrokenDB())
    payload = host_view.build(USER)

    assert payload["health"]["database"]["ok"] is False
    assert "Baza nie odpowiada" in payload["health"]["database"]["message"]
    assert payload["requests_today"] == 0
    assert payload["devices_total"] == 0
    # Host metrics are independent of the database.
    assert payload["system"]["cpu_percent"] == 12.5


def test_without_device_credentials_there_is_no_device_id(monkeypatch):
    _install(monkeypatch)
    payload = host_view.build(USER)
    assert payload["this_device"] == {"id": None, "label": None, "last_seen": None}


def test_route_is_read_only_and_uses_device_auth():
    """The endpoint must exist, be a GET and require the device user."""
    path = os.path.join(os.path.dirname(__file__), "..", "app", "assistant.py")
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    block = source[source.index('@router.get("/host")'):]
    block = block[: block.index("\n@router.")]
    assert "auth.require_user(request)" in block
    assert "host_view.build(" in block
    assert ".execute(" not in block and "db.execute" not in block
    assert "@router.post" not in block and "@router.put" not in block

def test_admin_boundary_rejects_device_credentials():
    """A device cookie must never open the admin API (AC4)."""
    from starlette.requests import Request
    from fastapi import HTTPException
    from app import auth

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/admin/api/overview",
        "headers": [(b"cookie", b"hydra_device=22222222-2222-2222-2222-222222222222.token")],
    }
    try:
        auth.require_admin(Request(scope))
    except HTTPException as exc:
        assert exc.status_code == 401
    else:
        raise AssertionError("device credential must not pass require_admin")


def test_requests_today_matches_bootstrap_source():
    """AC5: the Hub counter uses the same source as /bootstrap."""
    root = os.path.join(os.path.dirname(__file__), "..", "app")
    with open(os.path.join(root, "assistant.py"), encoding="utf-8") as fh:
        assistant = fh.read()
    with open(os.path.join(root, "host_view.py"), encoding="utf-8") as fh:
        host = fh.read()
    for source in (assistant, host):
        assert "FROM request_log WHERE user_id = %s" in source
        assert "date_trunc('day', now())" in source