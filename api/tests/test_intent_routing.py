"""Intent-routing regressions: greetings must not swallow commands."""
from __future__ import annotations

import os

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")

from app import assistant  # noqa: E402


def test_greeting_is_a_whole_utterance_only():
    assert assistant.GREETING_RE.match("Halo?")
    assert assistant.GREETING_RE.match("Dziękuję.")
    assert assistant.GREETING_RE.match("Cześć!")
    assert assistant.GREETING_RE.match("dzień dobry")


def test_commands_are_never_greetings():
    for text in (
        "Przypomnij mi za 5 minut, żebym sprawdził pranie.",
        "Codziennie o 7:00 sprawdzaj moje pociągi.",
        "Jakie mam przypomnienia?",
        "Anuluj przypomnienie o praniu.",
        "Dziękuję, a teraz przypomnij mi o praniu.",
    ):
        assert not assistant.GREETING_RE.match(text), text


def test_reminder_command_is_detected():
    assert assistant.REMIND_CREATE_RE.match("Przypomnij mi za 5 minut, żebym sprawdził pranie.")
    assert assistant.REMIND_LIST_RE.search("Jakie mam przypomnienia?")
    assert assistant.REMIND_CANCEL_RE.match("Anuluj przypomnienie o praniu.")


def test_normalisation_handles_polish_inflection():
    assert assistant._normalise_words("Praniu") == "praniu"
    assert assistant._normalise_words("sprawdził") == "sprawdzil"
    assert assistant._normalise_words("Zażółć gęślą jaźń") == "zazolc gesla jazn"


def test_time_expression_regexes():
    assert assistant._REL_MINUTES.search("za 5 minut")
    assert assistant._REL_HOURS.search("za 2 godziny")
    assert assistant._AT_TIME.search("jutro o 8:00")
    assert assistant._ABS_DAY.search("jutro o 8:00")
