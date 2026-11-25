"""Phase 4 inventory: exact model ids, limits headers, Cloudflare permission check."""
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


async def main():
    db.connect()
    db.wait_ready(10, 1)
    registry.load()
    by = {p.id: p for p in registry.providers}
    out = {}

    async with httpx.AsyncClient() as c:
        # Groq: every model id
        g = by["groq"]
        key = orchestrator.stored_key("groq")
        r = await c.get(f"{g.base_url}/models", headers={"Authorization": f"Bearer {key}"}, timeout=25)
        out["groq_models"] = [m.get("id") for m in r.json().get("data", [])]

        # Gemini: every model id
        gm = by["gemini"]
        gkey = orchestrator.stored_key("gemini")
        r = await c.get("https://generativelanguage.googleapis.com/v1beta/models",
                        headers={"x-goog-api-key": gkey}, timeout=30)
        out["gemini_models"] = [m.get("name", "").replace("models/", "") for m in r.json().get("models", [])
                                if "generateContent" in (m.get("supportedGenerationMethods") or [])]

        # Cloudflare: models + account info + permission probe
        account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
        cf_key = orchestrator.stored_key("cloudflare")
        cf = {"account_id": "set" if account else "MISSING"}
        if account and cf_key:
            base = f"https://api.cloudflare.com/client/v4/accounts/{account}"
            for name, url in (
                ("models", f"{base}/ai/models/search?per_page=8"),
                ("account", f"https://api.cloudflare.com/client/v4/accounts/{account}"),
                ("ai_usage", f"{base}/ai/usage"),
            ):
                try:
                    rr = await c.get(url, headers={"Authorization": f"Bearer {cf_key}"}, timeout=25)
                    body = rr.json() if rr.content else {}
                    cf[name] = {
                        "http": rr.status_code,
                        "success": body.get("success"),
                        "errors": body.get("errors"),
                        "result_count": len(body.get("result") or []) if isinstance(body.get("result"), list) else None,
                        "result_head": (body.get("result") if not isinstance(body.get("result"), list) else body["result"][:3]),
                    }
                except Exception as exc:  # noqa: BLE001
                    cf[name] = {"error": f"{type(exc).__name__}: {exc}"[:120]}
        out["cloudflare"] = cf

    print(json.dumps(out, indent=2, default=str)[:6000])


if __name__ == "__main__":
    asyncio.run(main())
