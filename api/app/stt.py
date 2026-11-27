"""Speech-to-text and capability registry.

STT is provider-independent: one abstraction, one HTTP call, audio never touches
disk. Today the only verified free engine is Groq Whisper (the same key the
gateway already holds), but a local engine can be added behind `transcribe()`
without touching the API or the client.

Audio is processed in memory and discarded — no file, no cache, no retention.
"""
from __future__ import annotations

import os
import time

import httpx

from . import orchestrator
from .db import db

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
DEFAULT_MODEL = os.getenv("HYDRA_STT_MODEL", "whisper-large-v3-turbo")
MAX_AUDIO_BYTES = int(os.getenv("HYDRA_STT_MAX_BYTES", str(8 * 1024 * 1024)))
SUPPORTED_LANGS = {"pl", "en"}


class SttError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _groq_key() -> str | None:
    try:
        return orchestrator.stored_key("groq")
    except Exception:  # noqa: BLE001
        return None


def available() -> dict:
    key = _groq_key()
    return {"available": bool(key), "provider": "groq" if key else None,
            "model": DEFAULT_MODEL if key else None,
            "languages": sorted(SUPPORTED_LANGS),
            "retains_audio": False,
            "note": "Audio is sent to Groq for transcription and discarded."}


def transcribe(audio: bytes, mime: str, language: str | None = None) -> dict:
    """Transcribe one recording. Raises SttError with a user-facing code."""
    if not audio:
        raise SttError("empty_audio")
    if len(audio) > MAX_AUDIO_BYTES:
        raise SttError("audio_too_large", str(MAX_AUDIO_BYTES))
    key = _groq_key()
    if not key:
        raise SttError("stt_unavailable", "no verified free speech provider configured")

    # Groq enforces audio-seconds per hour/day and answers 429; the gateway
    # surfaces that instead of inventing a local ceiling.
    lang = (language or "").lower()[:2]
    data = {
        "model": DEFAULT_MODEL,
        "response_format": "json",
        "temperature": "0",
    }
    if lang in SUPPORTED_LANGS:
        data["language"] = lang

    started = time.perf_counter()
    files = {"file": ("speech." + _ext(mime), audio, mime or "audio/webm")}
    try:
        with httpx.Client(timeout=45) as client:
            response = client.post(GROQ_STT_URL,
                                   headers={"Authorization": f"Bearer {key}"},
                                   data=data, files=files)
    except httpx.HTTPError as exc:
        raise SttError("stt_network", str(exc)[:200])

    elapsed = int((time.perf_counter() - started) * 1000)
    if response.status_code == 429:
        raise SttError("rate_limited", response.headers.get("retry-after", ""))
    if response.status_code in (401, 402, 403):
        raise SttError("stt_credentials", str(response.status_code))
    if response.status_code >= 400:
        raise SttError("stt_failed", f"{response.status_code}: {response.text[:160]}")

    try:
        payload = response.json()
    except Exception:  # noqa: BLE001
        raise SttError("stt_invalid_response")
    text = " ".join(str(payload.get("text") or "").split())
    return {"text": text, "provider": "groq", "model": DEFAULT_MODEL,
            "language": payload.get("language") or lang or None,
            "duration_ms": elapsed, "retains_audio": False}


def _ext(mime: str) -> str:
    return {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a",
            "audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav"}.get(
        (mime or "").split(";")[0].strip().lower(), "webm")


# ------------------------------------------------------------------ capabilities

def capabilities() -> dict:
    """What this instance can actually do right now. No guesses."""
    vision_models = []
    try:
        from .registry import registry
        if registry.loaded_at is None:
            registry.load()
        for provider in registry.providers:
            for model in provider.models:
                if getattr(model, "vision", False):
                    vision_models.append(f"{provider.id}/{model.id}")
    except Exception:  # noqa: BLE001
        pass

    stt = available()
    return {
        "vision": {"available": bool(vision_models), "models": vision_models[:8]},
        "stt": stt,
        "tts": {"available": True, "provider": "android-system",
                "note": "Rendered on the device; the server never synthesises speech."},
        "image_generation": {
            "available": False,
            "provider": None,
            "reason": ("No verified zero-cost image provider. The abstraction and "
                       "capability registry are in place; paid generation is blocked "
                       "by the zero-cost policy."),
        },
    }
