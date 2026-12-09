"""Local multilingual embeddings (fastembed / ONNX). No external APIs.

Loaded lazily on first use. Any failure disables the layer and retrieval falls
back to full-text search — never a hard dependency.
"""
from __future__ import annotations

import math
import os
import threading

_MODEL_NAME = os.getenv("HYDRA_EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
_ENABLED = os.getenv("HYDRA_EMBED_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}

_lock = threading.Lock()
_model = None
_state = {"status": "not_loaded", "error": None, "model": _MODEL_NAME}


def _load():
    global _model
    try:
        from fastembed import TextEmbedding
        _model = TextEmbedding(model_name=_MODEL_NAME)
        _state["status"] = "ready"
    except Exception as exc:  # noqa: BLE001 - missing package or download failure
        _state["status"] = "disabled"
        _state["error"] = f"{type(exc).__name__}: {exc}"[:200]
        _model = None


def status() -> dict:
    return dict(_state, enabled=_ENABLED)


def available() -> bool:
    if not _ENABLED:
        return False
    if _model is None and _state["status"] in {"not_loaded", "error"}:
        with _lock:
            if _model is None:
                _load()
    return _model is not None


def embed(text: str) -> list[float] | None:
    if not text or not available():
        return None
    try:
        vec = next(iter(_model.embed([text[:2000]])))
        return [round(float(x), 6) for x in vec]
    except Exception:  # noqa: BLE001
        return None


def cosine(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
