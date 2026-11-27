"""Deterministic draft parser used when a model refuses to call the tool."""
from __future__ import annotations

import os

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")

from app import automations  # noqa: E402


def test_train_request_becomes_a_weekday_schedule():
    draft = automations.draft_from_text(
        "owner", "Codziennie o 6:30 sprawdzaj dwa najbliższe pociągi i powiadom mnie")
    assert draft is not None
    assert draft["skill"] == "railway_departures"
    assert draft["trigger"] == {"kind": "schedule", "at": "06:30", "weekdays": [1, 2, 3, 4, 5]}
    # the draft must survive the real validator
    spec = automations.validate_spec(draft, "owner")
    assert spec["skill"] == "railway_departures"


def test_interval_request_is_parsed():
    draft = automations.draft_from_text("o", "Sprawdzaj stronę https://example.com co 15 minut")
    assert draft is not None
    assert draft["trigger"] == {"kind": "interval", "every_minutes": 15}
    assert draft["skill"] == "web_watch"
    automations.validate_spec(draft, "o")


def test_news_request_maps_to_digest():
    draft = automations.draft_from_text("o", "Codziennie rano podsumuj wiadomości o AI")
    assert draft is not None
    assert draft["skill"] in {"news_digest", "ai_news"}
    automations.validate_spec(draft, "o")


def test_weekend_is_respected():
    draft = automations.draft_from_text("o", "Codziennie w weekend o 9:00 sprawdzaj pociągi")
    # "codziennie" wins over "weekend": every day is the literal request
    assert draft["trigger"]["weekdays"] == [1, 2, 3, 4, 5]
    weekend = automations.draft_from_text("o", "W weekend o 9:00 sprawdzaj wiadomości")
    assert weekend["trigger"]["weekdays"] == [6, 7]


def test_casual_text_is_not_automated():
    assert automations.draft_from_text("o", "Lubię pociągi") is None
    assert automations.draft_from_text("o", "Codziennie jem owsiankę") is None


def test_default_time_is_seven():
    draft = automations.draft_from_text("o", "Codziennie sprawdzaj pociągi")
    assert draft["trigger"]["at"] == "07:00"


def test_reminder_draft_keeps_the_text():
    draft = automations.draft_from_text("o", "Codziennie przypomnij mi o lekach")
    assert draft["skill"] == "reminder"
    assert "lekach" in draft["actions"]["text"]
