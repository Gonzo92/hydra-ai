"""Automation spec validation and scheduling (no database, no network)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")

import pytest  # noqa: E402

from app import automations  # noqa: E402

BASE = {
    "name": "Poranne pociągi",
    "objective": "Sprawdź dwa najbliższe pociągi do pracy",
    "skill": "railway_departures",
    "trigger": {"kind": "schedule", "at": "06:30", "weekdays": [1, 2, 3, 4, 5]},
    "actions": {"count": 2},
}


def test_valid_schedule_spec_is_normalised():
    spec = automations.validate_spec(BASE, "owner")
    assert spec["trigger"] == {"kind": "schedule", "at": "06:30", "weekdays": [1, 2, 3, 4, 5]}
    assert spec["skill"] == "railway_departures"
    assert spec["actions"]["count"] == 2
    assert spec["budget"]["max_llm_tokens"] == 0


def test_skill_aliases_map_to_registry():
    raw = dict(BASE, skill="pociagi")
    assert automations.validate_spec(raw, "o")["skill"] == "railway_departures"


def test_unknown_skill_is_rejected():
    with pytest.raises(automations.SpecError):
        automations.validate_spec(dict(BASE, skill="shell"), "o")


def test_bad_time_and_weekdays_are_rejected():
    with pytest.raises(automations.SpecError):
        automations.validate_spec(dict(BASE, trigger={"kind": "schedule", "at": "25:00"}), "o")
    with pytest.raises(automations.SpecError):
        automations.validate_spec(
            dict(BASE, trigger={"kind": "schedule", "at": "07:00", "weekdays": [0]}), "o")


def test_interval_has_a_floor():
    with pytest.raises(automations.SpecError):
        automations.validate_spec(dict(BASE, trigger={"kind": "interval", "every_minutes": 1}), "o")
    spec = automations.validate_spec(
        dict(BASE, trigger={"kind": "interval", "every_minutes": 15}), "o")
    assert spec["trigger"]["every_minutes"] == 15


def test_once_in_the_past_is_rejected():
    past = (datetime.now(automations.WARSAW) - timedelta(hours=1)).isoformat()
    with pytest.raises(automations.SpecError):
        automations.validate_spec(dict(BASE, trigger={"kind": "once", "once_at": past}), "o")


def test_reminder_requires_text():
    with pytest.raises(automations.SpecError):
        automations.validate_spec(
            dict(BASE, skill="reminder", actions={}, trigger={"kind": "once",
                                                              "once_at": (datetime.now(automations.WARSAW) + timedelta(hours=2)).isoformat()}),
            "o")


def test_web_watch_rejects_internal_hosts():
    raw = dict(BASE, skill="web_watch", actions={"url": "http://127.0.0.1/admin"})
    with pytest.raises(automations.SpecError):
        automations.validate_spec(raw, "o")


def test_count_is_clamped():
    spec = automations.validate_spec(dict(BASE, actions={"count": 99}), "o")
    assert spec["actions"]["count"] == 4


def test_next_run_lands_on_an_allowed_weekday():
    spec = automations.validate_spec(BASE, "o")
    nxt = automations.next_run_at(spec)
    assert nxt is not None
    assert nxt.isoweekday() in (1, 2, 3, 4, 5)
    assert nxt.strftime("%H:%M") == "06:30"
    assert nxt > datetime.now(automations.WARSAW)


def test_describe_trigger_is_human_readable():
    spec = automations.validate_spec(BASE, "o")
    assert "06:30" in automations.describe_trigger(spec)
    assert "pon" in automations.describe_trigger(spec)


def test_no_shell_or_code_skill_exists():
    assert "shell" not in automations.SKILLS
    assert "python" not in automations.SKILLS
    for name in automations.SKILLS:
        assert name.isidentifier()
