"""Briefing widget snapshot: window filtering and zero PLK calls (no network)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)

from app import skills  # noqa: E402

WARSAW = skills.WARSAW


class FakeDb:
    """Minimal stand-in for app.db: one row per (skill, key)."""

    def __init__(self):
        self.rows: dict[str, tuple[dict, datetime]] = {}

    def execute(self, sql, args):
        import json
        key, payload = args[0], args[1]
        self.rows[key] = (json.loads(payload), datetime.now(WARSAW))

    def fetch_one(self, sql, args=None):
        row = self.rows.get(args[0])
        if not row:
            return None
        payload, fetched = row
        return {"payload": payload, "fetched_at": fetched}


def fixture_routes(day: str) -> list[dict]:
    def dep(hhmm: str, dest: str = "Warszawa Centralna"):
        stamp = f"{day}T{hhmm}:00+01:00"
        return {"train": "KM 1234", "platform": "2", "delay_minutes": 0,
                "expected_departure": stamp, "departures": None}

    return [{
        "index": 0,
        "label": "Otwock → Warszawa",
        "data": {
            "available": True,
            "to": "Warszawa Centralna",
            "route": "Otwock → Warszawa Centralna",
            "departures": [
                dep("06:05"),   # before the window
                dep("06:52"),
                dep("07:10"),
                dep("07:44"),
                dep("08:05"),   # after the window
            ],
        },
    }]


def test_snapshot_keeps_only_the_morning_window(monkeypatch):
    fake = FakeDb()
    monkeypatch.setattr(skills, "db", fake)
    now = datetime(2026, 11, 30, 6, 30, tzinfo=WARSAW)

    snapshot = skills.build_widget_snapshot("u1", fixture_routes("2026-11-30"), now=now)

    assert snapshot["available"] is True
    assert snapshot["window"] == {"start": "06:30", "end": "07:45"}
    assert [t["time"] for t in snapshot["trains"]] == ["06:52", "07:10"]
    assert snapshot["plk_calls"] == 0


def test_snapshot_ignores_other_days(monkeypatch):
    monkeypatch.setattr(skills, "db", FakeDb())
    now = datetime(2026, 11, 30, 6, 30, tzinfo=WARSAW)

    snapshot = skills.build_widget_snapshot("u1", fixture_routes("2026-11-29"), now=now)

    assert snapshot["trains"] == []


def test_read_returns_snapshot_without_calling_departures(monkeypatch):
    fake = FakeDb()
    monkeypatch.setattr(skills, "db", fake)
    now = datetime(2026, 11, 30, 6, 30, tzinfo=WARSAW)
    skills.build_widget_snapshot("u1", fixture_routes("2026-11-30"), now=now)

    def explode(*args, **kwargs):  # any PLK request would land here
        raise AssertionError("widget_snapshot must not call departures")

    monkeypatch.setattr(skills, "departures", explode)
    monkeypatch.setattr(skills, "_station_id", explode)

    read = skills.widget_snapshot("u1")

    assert read["available"] is True
    assert read["plk_calls"] == 0
    assert [t["time"] for t in read["trains"]] == ["06:52", "07:10"]
    assert read["age_seconds"] < 60


def test_read_without_snapshot_is_honest(monkeypatch):
    monkeypatch.setattr(skills, "db", FakeDb())

    read = skills.widget_snapshot("nobody")

    assert read["available"] is False
    assert read["reason"] == "no_snapshot"
    assert read["trains"] == []
    assert read["plk_calls"] == 0


def test_minute_of_day_parses_stamps_and_rejects_junk():
    assert skills._minute_of_day("07:15") == 435
    assert skills._minute_of_day("07:15:00+01:00") == 435
    assert skills._minute_of_day("") is None
    assert skills._minute_of_day("nonsense") is None
