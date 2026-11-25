"""Compact model inventory per provider. No secrets are read or printed."""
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

PATTERNS = {
    "groq": ("llama", "gpt-oss", "qwen", "kimi", "mixtral", "gemma", "deepseek"),
    "openrouter": (":free",),
    "gemini": ("2.5-flash", "flash-lite", "flash-latest"),
    "mistral": ("small", "medium", "ministral", "codestral"),
    "cohere": ("command",),
}


async def main() -> int:
    db.connect()
    db.wait_ready(10, 1)
    registry.load()
    out = {}
    async with httpx.AsyncClient() as client:
        for p in registry.providers:
            if p.id not in PATTERNS:
                continue
            key = orchestrator.stored_key(p.id) or (os.getenv(p.api_key_env or "", "") or None)
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            try:
                r = await client.get(f"{p.base_url.rstrip('/')}/models", headers=headers, timeout=25)
                payload = r.json()
                items = payload.get("data") or payload.get("models") or []
                ids = [i if isinstance(i, str) else (i.get("id") or i.get("name")) for i in items]
                ids = [i for i in ids if i]
                matched = [i for i in ids if any(pat in i for pat in PATTERNS[p.id])]
                out[p.id] = {"http": r.status_code, "total": len(ids), "matched": matched[:40]}
            except Exception as exc:  # noqa: BLE001
                out[p.id] = {"http": "error", "error": f"{type(exc).__name__}: {exc}"[:120]}
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
