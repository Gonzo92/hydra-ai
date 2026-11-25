"""Model metadata: context window and official pricing, straight from providers."""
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

WANT = {
    "groq": ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"],
    "openrouter": [
        "nvidia/nemotron-3.5-lightning:free",
        "recursive/flint-v1.0:free",
        "liquid/lfm-3-1.7b:free",
    ],
    "gemini": ["gemini-2.5-flash-lite", "gemini-flash-lite-latest"],
}


async def main():
    db.connect()
    db.wait_ready(10, 1)
    registry.load()
    by = {p.id: p for p in registry.providers}
    out = {}
    async with httpx.AsyncClient() as client:
        for pid, models in WANT.items():
            p = by[pid]
            key = orchestrator.stored_key(pid) or (os.getenv(p.api_key_env or "", "") or None)
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            r = await client.get(f"{p.base_url.rstrip('/')}/models", headers=headers, timeout=25)
            payload = r.json()
            items = payload.get("data") or payload.get("models") or []
            index = {}
            for it in items:
                if not isinstance(it, dict):
                    continue
                mid = it.get("id") or it.get("name") or ""
                index[mid] = it
            picked = {}
            for m in models:
                candidates = [m, f"models/{m}"] if pid == "gemini" else [m]
                for cand in candidates:
                    if cand in index:
                        picked[m] = index[cand]
                        break
            out[pid] = picked
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
