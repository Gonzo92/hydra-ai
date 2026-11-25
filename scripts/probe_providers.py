"""Provider auth + model discovery probe.

Prints only: provider id, whether a key is stored, its length, HTTP status,
model count and a few model ids. Never prints a credential.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

sys.path.insert(0, "/app")

import httpx

from app import crypto, orchestrator
from app.db import db
from app.registry import registry

SAMPLE = 12


async def probe(client: httpx.AsyncClient, provider):
    pid = provider.id
    key = None
    if provider.needs_key:
        key = orchestrator.stored_key(pid)
        if not key and provider.api_key_env:
            key = os.getenv(provider.api_key_env) or None

    row = {
        "provider": pid,
        "key": "stored" if key else ("n/a" if not provider.needs_key else "MISSING"),
        "key_len": len(key) if key else 0,
    }

    if pid == "cloudflare":
        account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
        row["account_id"] = "set" if account else "MISSING"
        if not account:
            row["http"] = "skipped"
            return row

    base = provider.base_url.rstrip("/")
    if "{account_id}" in base:
        base = base.replace("{account_id}", os.getenv("CLOUDFLARE_ACCOUNT_ID", ""))

    headers = {"Accept": "application/json"}
    url = f"{base}/models"
    if pid == "cloudflare":
        url = f"{base}/models"

    if pid == "gemini":
        # Gemini's OpenAI compatibility layer authenticates with a bearer key.
        headers["Authorization"] = f"Bearer {key}"
    elif key:
        headers["Authorization"] = f"Bearer {key}"

    try:
        r = await client.get(url, headers=headers, timeout=25)
        row["http"] = r.status_code
        try:
            payload = r.json()
        except Exception:
            row["body"] = (r.text or "")[:120]
            return row
        items = payload.get("data") or payload.get("models") or payload.get("result") or []
        if isinstance(items, dict):
            items = items.get("models", [])
        ids = []
        for it in items:
            if isinstance(it, str):
                ids.append(it)
            elif isinstance(it, dict):
                ids.append(it.get("id") or it.get("name") or it.get("model") or "?")
        row["models"] = len(ids)
        row["sample"] = ids[:SAMPLE]
        if r.status_code >= 400:
            row["body"] = (r.text or "")[:200]
    except Exception as exc:  # noqa: BLE001
        row["http"] = f"error"
        row["body"] = f"{type(exc).__name__}: {exc}"[:160]
    return row


async def main() -> int:
    db.connect()
    db.wait_ready(attempts=10, delay=1)
    registry.load()
    wanted = {"groq", "openrouter", "gemini", "cloudflare", "mistral", "cohere"}
    async with httpx.AsyncClient() as client:
        rows = []
        for provider in registry.providers:
            if provider.id not in wanted:
                continue
            rows.append(await probe(client, provider))
    print(json.dumps(rows, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
