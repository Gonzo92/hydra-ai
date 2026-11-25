"""Live smoke test + quota header capture. Prints no credentials."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time

sys.path.insert(0, "/app")
import httpx
from app import orchestrator
from app.db import db
from app.registry import registry

CANDIDATES = [
    ("groq", "openai/gpt-oss-20b"),
    ("groq", "openai/gpt-oss-120b"),
    ("groq", "qwen/qwen3.8-27b"),
    ("openrouter", "google/gemma-4-31b-it:free"),
    ("openrouter", "nvidia/nemotron-3.5-lightning:free"),
    ("gemini", "gemini-2.5-flash"),
    ("gemini", "gemini-2.5-flash-lite"),
]

RL_KEYS = ("x-ratelimit", "retry-after", "ratelimit")


def interesting(headers) -> dict:
    return {k: v for k, v in headers.items() if any(t in k.lower() for t in RL_KEYS)}


async def call(client, provider, model):
    key = orchestrator.stored_key(provider.id) or (os.getenv(provider.api_key_env or "", "") or None)
    url = f"{provider.base_url.rstrip('/')}/chat/completions"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with the single word: OK"}],
        "max_tokens": 16,
        "temperature": 0,
    }
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    t0 = time.perf_counter()
    try:
        r = await client.post(url, json=body, headers=headers, timeout=60)
        elapsed = int((time.perf_counter() - t0) * 1000)
        out = {
            "provider": provider.id,
            "requested": model,
            "http": r.status_code,
            "latency_ms": elapsed,
        }
        try:
            data = r.json()
        except Exception:
            out["body"] = (r.text or "")[:200]
            return out
        if r.status_code == 200:
            choice = (data.get("choices") or [{}])[0]
            out["model_returned"] = data.get("model")
            out["content"] = str((choice.get("message") or {}).get("content"))[:60]
            out["usage"] = data.get("usage")
        else:
            out["error"] = json.dumps(data)[:220]
        rl = interesting(r.headers)
        if rl:
            out["rate_headers"] = rl
        return out
    except Exception as exc:  # noqa: BLE001
        return {"provider": provider.id, "requested": model, "http": "error",
                "error": f"{type(exc).__name__}: {exc}"[:160]}


async def main() -> int:
    db.connect()
    db.wait_ready(10, 1)
    registry.load()
    by_id = {p.id: p for p in registry.providers}
    results = []
    async with httpx.AsyncClient() as client:
        for pid, model in CANDIDATES:
            provider = by_id.get(pid)
            if not provider:
                continue
            results.append(await call(client, provider, model))
            await asyncio.sleep(1.5)
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
