"""Evidence for capability labels + Gemini context limits + vision smoke test."""
from __future__ import annotations

import asyncio
import json
import os
import sys

sys.path.insert(0, "/app")
import httpx
from app import orchestrator
from app.db import db
from app.registry import registry

FREE = ["nvidia/nemotron-3.5-lightning:free", "recursive/flint-v1.0:free",
        "liquid/lfm-3-1.7b:free", "nvidia/nemotron-3.5-super-vl:free"]

PNG = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")


async def main():
    db.connect()
    db.wait_ready(10, 1)
    registry.load()
    by = {p.id: p for p in registry.providers}
    out = {}

    async with httpx.AsyncClient() as c:
        # 1) OpenRouter descriptions
        orp = by["openrouter"]
        key = orchestrator.stored_key("openrouter")
        r = await c.get("https://openrouter.ai/api/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=30)
        index = {m["id"]: m for m in r.json().get("data", [])}
        out["openrouter"] = {
            mid: {
                "ctx": index[mid].get("context_length"),
                "price": index[mid].get("pricing"),
                "modalities": (index[mid].get("architecture") or {}).get("input_modalities"),
                "tools": "tools" in (index[mid].get("supported_parameters") or []),
                "desc": (index[mid].get("description") or "")[:220],
            }
            for mid in FREE if mid in index
        }

        # 2) Vision smoke test on the VL free model
        try:
            body = {
                "model": "nvidia/nemotron-3.5-super-vl:free",
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": "What colour is this pixel? One word."},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{PNG}"}},
                ]}],
                "max_tokens": 12,
            }
            rr = await c.post("https://openrouter.ai/api/v1/chat/completions", json=body,
                              headers={"Authorization": f"Bearer {key}"}, timeout=60)
            out["vision_test"] = {"http": rr.status_code,
                                  "body": (rr.text or "")[:200]}
        except Exception as exc:  # noqa: BLE001
            out["vision_test"] = {"error": str(exc)[:160]}

        # 3) Gemini native limits
        gk = orchestrator.stored_key("gemini")
        gr = await c.get("https://generativelanguage.googleapis.com/v1beta/models",
                         headers={"x-goog-api-key": gk}, timeout=30)
        models = {m.get("name", "").replace("models/", ""): m for m in gr.json().get("models", [])}
        out["gemini"] = {
            mid: {
                "inputTokenLimit": models.get(mid, {}).get("inputTokenLimit"),
                "outputTokenLimit": models.get(mid, {}).get("outputTokenLimit"),
                "methods": models.get(mid, {}).get("supportedGenerationMethods"),
            }
            for mid in ("gemini-2.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.8-flash")
        }

    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
