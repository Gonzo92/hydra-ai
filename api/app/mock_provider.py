from __future__ import annotations

import asyncio
import json
import os
import time
import uuid

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

PORT = int(os.getenv("MOCK_PORT", "9100"))
app = FastAPI(title="HYDRA Mock Provider", docs_url=None, redoc_url=None)

STATE = {"mode": "ok", "delay": 0.0}


def _now() -> int:
    return int(time.time())


@app.get("/_mock/mode")
async def get_mode():
    return STATE


@app.post("/_mock/mode")
async def set_mode(payload: dict = Body(default={})):
    mode = str(payload.get("mode", "ok"))
    if mode not in {"ok", "429", "500", "slow"}:
        raise HTTPException(status_code=400, detail="mode must be ok|429|500|slow")
    STATE["mode"] = mode
    STATE["delay"] = float(payload.get("delay", 1.5)) if mode == "slow" else 0.0
    return STATE


@app.get("/v1/models")
async def models():
    return {
        "object": "list",
        "data": [
            {"id": "mock-chat", "object": "model", "owned_by": "hydra-mock"},
            {"id": "mock-vision", "object": "model", "owned_by": "hydra-mock"},
        ],
    }


def _guard():
    if STATE["mode"] == "429":
        raise HTTPException(status_code=429, detail="mock rate limit", headers={"Retry-After": "5"})
    if STATE["mode"] == "500":
        raise HTTPException(status_code=500, detail="mock upstream failure")


def _reply(payload: dict) -> str:
    msgs = payload.get("messages") or []
    last = next((m for m in reversed(msgs) if m.get("role") == "user"), None)
    text = ""
    if last:
        content = last.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = " ".join(i.get("text", "") for i in content if isinstance(i, dict))
    return f"[mock:{payload.get('model', 'mock-chat')}] echo: {text[:400]}"


@app.post("/v1/chat/completions")
async def chat(payload: dict = Body(...)):
    _guard()
    if STATE["mode"] == "slow":
        await asyncio.sleep(STATE["delay"])

    model = payload.get("model", "mock-chat")
    content = _reply(payload)
    prompt_tokens = max(1, sum(len(str(m.get("content", ""))) for m in payload.get("messages", [])) // 4)
    completion_tokens = max(1, len(content) // 4)
    cid = f"chatcmpl-mock-{uuid.uuid4().hex[:12]}"

    if not payload.get("stream"):
        return {
            "id": cid,
            "object": "chat.completion",
            "created": _now(),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        }

    async def gen():
        words = content.split(" ")
        for i, word in enumerate(words):
            chunk = {
                "id": cid,
                "object": "chat.completion.chunk",
                "created": _now(),
                "model": model,
                "choices": [{"index": 0, "delta": {"content": word + (" " if i < len(words) - 1 else "")},
                             "finish_reason": None}],
            }
            yield f"data: {json.dumps(chunk)}\n\n".encode()
            await asyncio.sleep(0.01)
        final = {
            "id": cid,
            "object": "chat.completion.chunk",
            "created": _now(),
            "model": model,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        }
        yield f"data: {json.dumps(final)}\n\n".encode()
        yield b"data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "mode": STATE["mode"]}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="warning")
