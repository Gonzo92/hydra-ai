"""Unit tests for the assistant output sanitiser (no database, no network)."""
from __future__ import annotations

import os

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)

from app import sanitize  # noqa: E402

TOOL_BLOB = '{"name": "create_task", "arguments": {"objective": "sprawdz poczte"}}'
RESULT_BLOB = '{"ok": true, "result": {"task_id": "abc", "status": "queued"}}'


def test_plain_prose_is_untouched():
    text = "Dwa najbliższe pociągi to 7:42 i 8:05."
    assert sanitize.strip_tool_payloads(text) == text
    assert sanitize.is_tool_payload(text) is False


def test_fenced_tool_call_is_removed():
    text = "Sprawdzam.\n\n```json\n" + TOOL_BLOB + "\n```\n\nGotowe."
    cleaned = sanitize.strip_tool_payloads(text)
    assert "arguments" not in cleaned
    assert "Sprawdzam." in cleaned and "Gotowe." in cleaned


def test_bare_tool_result_is_removed_entirely():
    assert sanitize.strip_tool_payloads(RESULT_BLOB) == ""


def test_legitimate_json_survives_when_user_asked_for_it():
    user = "zwróć dane jako JSON"
    assert sanitize.user_requested_json(user) is True
    # the caller keeps the raw content; the helper only reports the intent
    payload = '{"city": "Warszawa", "temp": 4}'
    assert sanitize.is_tool_payload(payload) is False
    assert sanitize.strip_tool_payloads(payload) == payload


def test_identity_claim_detection():
    assert sanitize.detect_identity_claim("Jestem GPT-4 i mogę pomóc.") is True
    assert sanitize.detect_identity_claim("I am Claude, an AI assistant.") is True
    assert sanitize.detect_identity_claim("Jadę pociągiem o 7:42.") is False
    assert sanitize.detect_identity_claim("Model odpowiedział poprawnie.") is False


def test_task_uuid_becomes_title():
    task_id = "8f14e45f-ceea-467f-a1b2-0d5c2a5f0f11"
    text = f"Utworzono zadanie {task_id}."
    out, changed = sanitize.scrub_task_ids(text, [{"id": task_id, "title": "Sprawdź pocztę"}])
    assert changed is True
    assert task_id not in out
    assert "Sprawdź pocztę" in out


def test_unrelated_uuid_is_preserved_by_default():
    text = "Identyfikator zgłoszenia: 8f14e45f-ceea-467f-a1b2-0d5c2a5f0f11"
    assert sanitize.scrub_uncreated_uuids(text, []) == text


def test_failed_create_replaces_success_claim():
    content = "Gotowe, utworzyłem zadanie i będę monitorować cenę."
    out = sanitize.finalize_tool_text(
        content, [], [{"tool": "create_task", "error": "quota_exhausted"}]
    )
    assert "Gotowe" not in out
    assert "Nie udało się" in out
    assert "quota_exhausted" in out


def test_failed_tool_is_appended_not_swallowed():
    content = "Oto dzisiejsze wiadomości."
    out = sanitize.finalize_tool_text(
        content, [], [{"tool": "web_search", "error": {"error": "no_sources"}}]
    )
    assert out.startswith("Oto dzisiejsze wiadomości.")
    assert "Nie udało się" in out
    assert "no_sources" in out


def test_created_task_without_model_text_gets_deterministic_summary():
    out = sanitize.finalize_tool_text(
        "", [{"id": "x", "title": "Monitoruj cenę", "status": "queued"}], []
    )
    assert out == "Utworzono zadanie: „Monitoruj cenę”."


def test_empty_text_and_no_tools_stays_empty():
    assert sanitize.finalize_tool_text("", [], []) == ""
