"""Second smoke round: pick the best free chat models per provider."""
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
    ("openrouter", "recursive/flint-v1.0:free"),
    ("openrouter", "liquid/lfm-3-1.7b:free"),
    ("openrouter", "inclusionai/ling-3.2-flash:free"),
    ("openrouter", "google/gemma-4-26b-a4b-it:free"),
    ("gemini", "gemini-3.8-flash"),
    ("gemini", "gemini-flash-lite-latest"),
]


async def one(client, provider, model):
    key = orchestrator.stored_key(provider.id) or (os.getenv(provider.api_key_env or "", "") or None)
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    body = {"model": model, "messages": [{"role": "user", "content": "Reply with: OK"}], "max_tokens": 12, "temperature": 0}
    t0 = time.perf_counter()
    try:
        r = await client.post(f"{provider.base_url.rstrip('/')}/chat/completions", json=body, headers=headers, timeout=60)
        ms = int((time.perf_counter() - t0) * 1000)
        data = r.json() if r.content else {}
        out = {"provider": provider.id, "model": model, "http": r.status_code, "ms": ms}
        if r.status_code == 200:
            out["returned"] = data.get("model")
            out["cost"] = (data.get("usage") or {}).get("cost")
            out["content"] = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content"))[:40]
            rl = {k: v for k, v in r.headers.items() if "ratelimit" in k.lower() or "retry-after" in k.lower()}
            if rl:
                out["rate"] = rl
        else:
            out["error"] = json.dumps(data)[:160]
        return out
    except Exception as exc:  # noqa: BLE001
        return {"provider": provider.id, "model": model, "http": "error", "error": str(exc)[:120]}


async def main():
    db.connect()
    db.wait_ready(10, 1)
    registry.load()
    by = {p.id: p for p in registry.providers}
    res = []
    async with httpx.AsyncClient() as c:
        for pid, m in CANDIDATES:
            res.append(await one(c, by[pid], m))
            await asyncio.sleep(1.5)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
