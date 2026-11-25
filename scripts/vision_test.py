"""Vision capability check with a real 32x32 PNG (raw encoder, no deps)."""
from __future__ import annotations

import asyncio
import base64
import json
import struct
import sys
import zlib

sys.path.insert(0, "/app")
import httpx
from app import orchestrator
from app.db import db


def png(w=32, h=32, rgb=(200, 30, 30)) -> bytes:
    raw = b"".join(b"\x00" + bytes(rgb * w) for _ in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


async def main():
    db.connect()
    db.wait_ready(10, 1)
    key = orchestrator.stored_key("openrouter")
    b64 = base64.b64encode(png()).decode()
    body = {
        "model": "nvidia/nemotron-3.5-super-vl:free",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": "Describe the dominant colour. One word."},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ]}],
        "max_tokens": 16,
    }
    async with httpx.AsyncClient() as c:
        r = await c.post("https://openrouter.ai/api/v1/chat/completions", json=body,
                         headers={"Authorization": f"Bearer {key}"}, timeout=90)
        print("http", r.status_code)
        try:
            d = r.json()
            if r.status_code == 200:
                print("model:", d.get("model"))
                print("content:", str(((d.get("choices") or [{}])[0].get("message") or {}).get("content"))[:120])
                print("cost:", (d.get("usage") or {}).get("cost"), "tokens:", (d.get("usage") or {}).get("total_tokens"))
            else:
                print(json.dumps(d)[:300])
        except Exception:
            print((r.text or "")[:300])


if __name__ == "__main__":
    asyncio.run(main())
