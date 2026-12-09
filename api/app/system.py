from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path

from .config import settings

_LOCK = threading.Lock()
_LAST_CPU: tuple[int, int] | None = None

HOST = Path(settings.host_prefix)


def _read(path: str) -> str:
    try:
        return (HOST / path.lstrip("/")).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def cpu_percent() -> float | None:
    global _LAST_CPU
    raw = _read("/proc/stat")
    line = next((ln for ln in raw.splitlines() if ln.startswith("cpu ")), None)
    if not line:
        return None
    parts = [int(x) for x in line.split()[1:]]
    idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
    total = sum(parts)
    with _LOCK:
        prev = _LAST_CPU
        _LAST_CPU = (total, idle)
    if prev is None:
        return None
    d_total = total - prev[0]
    d_idle = idle - prev[1]
    if d_total <= 0:
        return None
    return round(max(0.0, min(100.0, 100.0 * (d_total - d_idle) / d_total)), 1)


def memory() -> dict:
    info: dict[str, int] = {}
    for line in _read("/proc/meminfo").splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        num = value.strip().split()[0] if value.strip() else "0"
        try:
            info[key] = int(num)
        except ValueError:
            continue
    total = info.get("MemTotal", 0)
    available = info.get("MemAvailable", info.get("MemFree", 0))
    used = max(0, total - available)
    return {
        "total_kb": total,
        "used_kb": used,
        "available_kb": available,
        "percent": round(100.0 * used / total, 1) if total else None,
    }


def swap() -> dict:
    info: dict[str, int] = {}
    for line in _read("/proc/meminfo").splitlines():
        if line.startswith("Swap"):
            key, value = line.split(":", 1)
            info[key] = int(value.strip().split()[0])
    total = info.get("SwapTotal", 0)
    free = info.get("SwapFree", 0)
    return {"total_kb": total, "used_kb": max(0, total - free), "percent": round(100.0 * (total - free) / total, 1) if total else None}


def temperature_c() -> float | None:
    candidates = sorted((HOST / "sys/class/thermal").glob("thermal_zone*/temp"))
    for path in candidates:
        try:
            value = float(path.read_text().strip())
        except (OSError, ValueError):
            continue
        return round(value / 1000.0, 1) if value > 1000 else round(value, 1)
    return None


def disk(path: str = "/") -> dict:
    target = HOST if path == "/" else Path(path)
    try:
        usage = shutil.disk_usage(str(target))
    except OSError:
        return {"total_gb": None, "used_gb": None, "free_gb": None, "percent": None}
    return {
        "total_gb": round(usage.total / 1024**3, 1),
        "used_gb": round(usage.used / 1024**3, 1),
        "free_gb": round(usage.free / 1024**3, 1),
        "percent": round(100.0 * usage.used / usage.total, 1) if usage.total else None,
    }


def uptime_seconds() -> int | None:
    raw = _read("/proc/uptime").split()
    try:
        return int(float(raw[0]))
    except (IndexError, ValueError):
        return None


def load_average() -> list[float]:
    raw = _read("/proc/loadavg").split()
    try:
        return [float(raw[0]), float(raw[1]), float(raw[2])]
    except (IndexError, ValueError):
        return []


def cpu_count() -> int:
    return os.cpu_count() or 0


def snapshot() -> dict:
    return {
        "cpu_percent": cpu_percent(),
        "cpu_count": cpu_count(),
        "load": load_average(),
        "memory": memory(),
        "swap": swap(),
        "temperature_c": temperature_c(),
        "disk": disk("/"),
        "uptime_seconds": uptime_seconds(),
    }


def human_uptime(seconds: int | None) -> str | None:
    if seconds is None:
        return None
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


# prime the CPU sampler so the first dashboard read has a delta
time.sleep(0)
cpu_percent()
