"""Chat latency benchmark.

Runs on the Pi against the local API. Reports, per request: time to first
token, time to done, chunk count, whether the stream was complete, and any
server-side stage timings the API emits (`{"type":"stage"}` events).

    python scripts/bench_chat.py --n 20 --label baseline
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time

import httpx

BASE = os.environ.get("BENCH_BASE", "http://127.0.0.1:8080")
PROMPTS = [
    "Cześć",
    "Hej, jak leci?",
    "Dzięki!",
    "Co potrafisz?",
    "Podaj jedno krótkie zdanie o pociągach.",
    "Ile to 2+2?",
    "Napisz 'ok' i nic więcej.",
    "Jaka jest dziś data?",
    "Krótko: co to SSE?",
    "Wymień dwa kolory.",
    "Czy umiesz liczyć?",
    "Jedno zdanie o Warszawie.",
    "Powiedz 'gotowe'.",
    "Krótko: czym jest REST?",
    "Podaj przykład liczby parzystej.",
    "Jedno słowo: stolica Polski?",
    "Napisz dwa słowa o kawie.",
    "Krótko: co robi nginx?",
    "Podaj jedno imię.",
    "Zakończ jednym słowem: koniec.",
]


def admin_session(c: httpx.Client, password: str) -> None:
    r = c.post(f"{BASE}/admin/api/login", json={"password": password})
    r.raise_for_status()


def new_conversation(c: httpx.Client, model: str = "hydra-auto") -> str:
    return c.post(f"{BASE}/assistant/api/conversations", json={"model": model}).json()["id"]
    r.raise_for_status()
    return r.json()["id"]


def measure(c: httpx.Client, conv: str, text: str, model: str = "hydra-auto") -> dict:
    started = time.perf_counter()
    first_token = None
    stages: dict[str, float] = {}
    chunks = 0
    text_out = ""
    done = None
    errored = None
    payload = {"content": text, "model": model, "stream": True}
    with c.stream("POST", f"{BASE}/assistant/api/conversations/{conv}/messages", json=payload) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if not body:
                continue
            try:
                ev = json.loads(body)
            except Exception:
                continue
            kind = ev.get("type")
            if kind == "stage":
                stages[ev.get("stage", "?")] = ev.get("ms")
            elif kind == "chunk":
                chunks += 1
                text_out += ev.get("text") or ""
                if first_token is None:
                    first_token = time.perf_counter() - started
            elif kind == "message":
                # deterministic skill replies arrive as one complete message
                chunks += 1
                text_out = ev.get("content") or text_out
                if first_token is None:
                    first_token = time.perf_counter() - started
            elif kind == "done":
                done = ev
            elif kind == "error":
                errored = ev.get("error")
    total = time.perf_counter() - started
    content = (done or {}).get("content")
    complete = bool(done) and content is not None and content.strip() == text_out.strip()
    return {
        "text": text,
        "ttft_ms": round(first_token * 1000) if first_token else None,
        "total_ms": round(total * 1000),
        "chunks": chunks,
        "chars": len(text_out),
        "complete": complete,
        "done": done is not None,
        "error": errored,
        "stages": stages,
        "provider": (done or {}).get("provider"),
        "model": (done or {}).get("model"),
    }


def summarise(label: str, rows: list[dict]) -> None:
    def pct(values: list[float], q: float) -> float:
        if not values:
            return 0.0
        values = sorted(values)
        idx = min(len(values) - 1, max(0, int(round(q * (len(values) - 1)))))
        return values[idx]

    ttft = [r["ttft_ms"] for r in rows if r["ttft_ms"]]
    total = [r["total_ms"] for r in rows]
    chunks = [r["chunks"] for r in rows]
    incomplete = [r for r in rows if not r["complete"]]
    print(f"\n== {label} ({len(rows)} requests) ==")
    print(f"TTFT   p50 {pct(ttft, 0.5):7.0f} ms   p95 {pct(ttft, 0.95):7.0f} ms")
    print(f"TOTAL  p50 {pct(total, 0.5):7.0f} ms   p95 {pct(total, 0.95):7.0f} ms")
    print(f"chunks p50 {pct(chunks, 0.5):7.0f}       chars p50 "
          f"{pct([r['chars'] for r in rows], 0.5):7.0f}")
    print(f"incomplete streams: {len(incomplete)} / {len(rows)}")
    for row in incomplete[:5]:
        print(f"   ! {row['text']!r} -> streamed {row['chars']} chars, done={row['done']}")
    stage_keys = sorted({k for r in rows for k in r["stages"]})
    if stage_keys:
        for key in stage_keys:
            vals = [r["stages"][key] for r in rows if key in r["stages"]]
            print(f"stage {key:10} p50 {pct(vals, 0.5):6.0f} ms  p95 {pct(vals, 0.95):6.0f} ms")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--label", default="run")
    ap.add_argument("--password-file", default="secrets/admin-password.txt")
    ap.add_argument("--model", default="hydra-auto")
    args = ap.parse_args()

    password = os.environ.get("BENCH_PASSWORD") or open(args.password_file).read().strip()
    with httpx.Client(timeout=120) as c:
        admin_session(c, password)
        conv = new_conversation(c, args.model)
        rows = []
        for i in range(args.n):
            text = PROMPTS[i % len(PROMPTS)]
            row = measure(c, conv, text, args.model)
            row["i"] = i
            rows.append(row)
            print(f"{i+1:02d} ttft={row['ttft_ms']} total={row['total_ms']} "
                  f"chunks={row['chunks']} complete={row['complete']} "
                  f"stages={row['stages']}")
        c.delete(f"{BASE}/assistant/api/conversations/{conv}")

    summarise(args.label, rows)
    cold, warm = rows[:1], rows[1:]
    if warm:
        summarise(f"{args.label} / cold vs warm", warm)


if __name__ == "__main__":
    main()
