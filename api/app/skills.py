"""Personal skills: deterministic, cacheable, per-user external data.

No LLM inference is used for retrieval, formatting or scheduling. Every value
carries provenance and a freshness stamp; unknown data stays unknown.
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from .config import settings
from .db import db

WARSAW = ZoneInfo("Europe/Warsaw")

REGISTRY = [
    {"id": "railway", "name": "Railway Live", "status": "credentials_required",
     "description": "PKP PLK departures, delays and platforms.",
     "modules": ["departures", "disruptions"], "needs_credentials": True},
    {"id": "weather", "name": "Weather", "status": "planned", "description": "Local forecast.", "modules": []},
    {"id": "finance", "name": "Finance", "status": "planned", "description": "Rates and watchlists.", "modules": []},
    {"id": "news", "name": "News", "status": "planned", "description": "Topic feeds.", "modules": []},
    {"id": "traffic", "name": "Traffic", "status": "planned", "description": "Road conditions.", "modules": []},
    {"id": "calendar", "name": "Calendar", "status": "planned", "description": "Local calendar.", "modules": []},
    {"id": "system", "name": "System Monitor", "status": "planned", "description": "Host metrics.", "modules": []},
]

DEFAULT_RAILWAY = {
    "routes": [],
    "count": 2,
    "walk_minutes": 8,
    "reminders": False,
    "refresh_minutes": 5,
}

DEFAULT_BRIEFING = {
    "enabled": False,
    "time": "07:00",
    "weekdays": [1, 2, 3, 4, 5],
    "modules": ["railway"],
}


# ------------------------------------------------------------------ storage


def get_config(owner: str, skill: str) -> dict:
    row = db.fetch_one("SELECT config FROM skill_configs WHERE owner_id = %s AND skill = %s", (owner, skill))
    base = dict(DEFAULT_RAILWAY if skill == "railway" else {})
    if row and isinstance(row["config"], dict):
        base.update(row["config"])
    return base


def put_config(owner: str, skill: str, config: dict) -> None:
    db.execute(
        "INSERT INTO skill_configs (owner_id, skill, config, updated_at) VALUES (%s,%s,%s, now()) "
        "ON CONFLICT (owner_id, skill) DO UPDATE SET config = EXCLUDED.config, updated_at = now()",
        (owner, skill, json.dumps(config)),
    )


def get_briefing(owner: str) -> dict:
    row = db.fetch_one("SELECT config FROM skill_configs WHERE owner_id = %s AND skill = 'briefing'", (owner,))
    cfg = dict(DEFAULT_BRIEFING)
    if row and isinstance(row["config"], dict):
        cfg.update(row["config"])
    return cfg


def put_briefing(owner: str, config: dict) -> None:
    put_config(owner, "briefing", config)


# ------------------------------------------------------------------ credentials


def railway_key() -> str | None:
    from . import crypto
    row = db.fetch_one("SELECT ciphertext FROM skill_secrets WHERE name = 'railway_api_key'")
    if row:
        try:
            return crypto.decrypt(row["ciphertext"])
        except Exception:  # noqa: BLE001
            return None
    return os.getenv("PLK_API_KEY") or None


def set_railway_key(key: str) -> None:
    from . import crypto
    db.execute(
        "INSERT INTO skill_secrets (name, ciphertext, updated_at) VALUES ('railway_api_key', %s, now()) "
        "ON CONFLICT (name) DO UPDATE SET ciphertext = EXCLUDED.ciphertext, updated_at = now()",
        (crypto.encrypt(key),),
    )


# ------------------------------------------------------------------ rate limit

_HITS: dict[str, list[float]] = {}
LIMITS = {"hour": (100, 3600), "day": (1000, 86400)}


def _rate_ok() -> tuple[bool, str | None]:
    now = time.time()
    hits = [t for t in _HITS.get("plk", []) if now - t < 86400]
    hour = [t for t in hits if now - t < 3600]
    if len(hour) >= LIMITS["hour"][0]:
        _HITS["plk"] = hits
        return False, "hour"
    if len(hits) >= LIMITS["day"][0]:
        _HITS["plk"] = hits
        return False, "day"
    hour.append(now)
    _HITS["plk"] = hour + [t for t in hits if t not in hour]
    return True, None


def rate_state() -> dict:
    now = time.time()
    hits = [t for t in _HITS.get("plk", []) if now - t < 86400]
    return {"hour_used": sum(1 for t in hits if now - t < 3600), "hour_limit": LIMITS["hour"][0],
            "day_used": len(hits), "day_limit": LIMITS["day"][0]}


# ------------------------------------------------------------------ cache


def cache_get(key: str, max_age: int) -> dict | None:
    row = db.fetch_one(
        "SELECT payload, fetched_at FROM skill_cache WHERE skill = 'railway' AND key = %s", (key,))
    if not row:
        return None
    age = (datetime.now(timezone.utc) - row["fetched_at"]).total_seconds()
    if age > max_age:
        return None
    payload = dict(row["payload"]) if isinstance(row["payload"], dict) else {}
    payload["cache"] = {"hit": True, "age_seconds": int(age)}
    return payload


def cache_put(key: str, payload: dict) -> None:
    db.execute(
        "INSERT INTO skill_cache (skill, key, payload, fetched_at) VALUES ('railway', %s, %s, now()) "
        "ON CONFLICT (skill, key) DO UPDATE SET payload = EXCLUDED.payload, fetched_at = now()",
        (key, json.dumps(payload)),
    )


# ------------------------------------------------------------------ helpers


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=WARSAW)
    text = str(value).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=WARSAW)
    except ValueError:
        return None


def _minutes_until(dt: datetime | None, now: datetime) -> int | None:
    if dt is None:
        return None
    return int((dt - now).total_seconds() // 60)


def _pick_station(stations: list[dict], wanted: str) -> dict | None:
    """Exact normalised match wins, so 'Ursus' never matches 'Ursus Północny'."""
    target = _norm(wanted)
    exact = [s for s in stations if _norm(s.get("name", "")) == target]
    if exact:
        return exact[0]
    tokens = [t for t in target.split() if t]
    ranked = [s for s in stations if all(t in _norm(s.get("name", "")) for t in tokens)]
    return ranked[0] if ranked else None


# ------------------------------------------------------------------ railway client


class SkillError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


BASE = os.getenv("PLK_API_BASE", "https://pdp-api.plk-sa.pl").rstrip("/")


def _auth_error(resp) -> "SkillError":
    """PKP PLK distinguishes a pending key from a wrong one. Never mask that."""
    code, message = "", ""
    try:
        body = resp.json()
        code = str(body.get("errorCode") or "")
        message = str(body.get("messageEn") or body.get("message") or "")
    except Exception:  # noqa: BLE001
        pass
    if code == "PendingActivation":
        return SkillError("credentials_pending_activation",
                          message or "API key is pending activation by PKP PLK.")
    return SkillError("credentials_invalid", message or "PKP PLK rejected the API key.")

def _api_get(path: str, params: dict) -> dict:
    key = railway_key()
    if not key:
        raise SkillError("credentials_required", "PLK API key is not configured.")
    ok, window = _rate_ok()
    if not ok:
        raise SkillError("rate_limited", window or "")
    with httpx.Client(timeout=12, headers={"X-API-Key": key, "Accept": "application/json"}) as c:
        r = c.get(f"{BASE}{path}", params=params)
    if r.status_code == 401:
        raise _auth_error(r)
    if r.status_code == 429:
        raise SkillError("upstream_rate_limited", r.headers.get("retry-after", ""))
    if r.status_code >= 400:
        raise SkillError("upstream_error", f"{r.status_code}")
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        raise SkillError("upstream_invalid_json")


def search_stations(query: str) -> dict:
    data = _api_get("/api/v1/dictionaries/stations", {"search": query, "pageSize": 50})
    items = data.get("stations") or data.get("items") or []
    out = []
    for s in items:
        sid = s.get("id") or s.get("stationId")
        name = s.get("name") or s.get("stationName")
        if sid is not None and name:
            out.append({"id": str(sid), "name": name,
                        "latitude": s.get("latitude"), "longitude": s.get("longitude")})
    return {"query": query, "stations": out, "count": len(out),
            "retrieved_at": datetime.now(timezone.utc).isoformat()}


def _operations(from_id: str, page_size: int = 200) -> tuple[dict, dict]:
    """Real-time executions for one station, including full routes."""
    key = railway_key()
    if not key:
        raise SkillError("credentials_required", "PLK API key is not configured.")
    ok, window = _rate_ok()
    if not ok:
        raise SkillError("rate_limited", window or "")
    with httpx.Client(timeout=20, headers={"X-API-Key": key, "Accept": "application/json"}) as c:
        r = c.get(f"{BASE}/api/v1/operations",
                  params={"stations": str(from_id), "fullRoutes": "true", "withPlanned": "true",
                          "pageSize": page_size})
    limits = {"hourly_remaining": r.headers.get("X-RateLimit-Hourly-Remaining"),
              "daily_remaining": r.headers.get("X-RateLimit-Daily-Remaining")}
    if r.status_code == 401:
        raise _auth_error(r)
    if r.status_code == 429:
        raise SkillError("upstream_rate_limited", r.headers.get("retry-after", ""))
    if r.status_code >= 400:
        raise SkillError("upstream_error", f"{r.status_code}")
    try:
        return r.json(), limits
    except Exception:  # noqa: BLE001
        raise SkillError("upstream_invalid_json")


def _route_stops(train: dict) -> list[dict]:
    for key in ("stations", "route", "stops", "points"):
        value = train.get(key)
        if isinstance(value, list):
            return value
    return []


def _stop_dt(stop: dict, planned_key: str, actual_key: str) -> tuple[datetime | None, datetime | None]:
    planned = _parse_dt(stop.get(planned_key) or stop.get(planned_key[:2]))
    actual = _parse_dt(stop.get(actual_key) or stop.get(actual_key[:2]))
    return planned, actual


def _direct_departures(trains: list[dict], from_id: str, to_id: str, limit: int) -> list[dict]:
    """Keep only trains that stop at `to_id` AFTER `from_id`. No invented values."""
    out: list[dict] = []
    for train in trains:
        stops = _route_stops(train)
        if not stops:
            continue
        idx_from = next((i for i, s in enumerate(stops) if str(s.get("stationId") or s.get("sid")) == str(from_id)), None)
        idx_to = next((i for i, s in enumerate(stops) if str(s.get("stationId") or s.get("sid")) == str(to_id)), None)
        if idx_from is None or idx_to is None or idx_to <= idx_from:
            continue
        dep = stops[idx_from]
        arr = stops[idx_to]
        planned_dep, actual_dep = _stop_dt(dep, "plannedDeparture", "actualDeparture")
        planned_arr, actual_arr = _stop_dt(arr, "plannedArrival", "actualArrival")
        delay = dep.get("departureDelayMinutes")
        if delay is None:
            delay = dep.get("ddm")
        carrier = train.get("carrier") or train.get("carrierCode") or train.get("carrierName")
        out.append({
            "train": train.get("trainNumber") or train.get("number") or train.get("orderId"),
            "carrier": carrier,
            "planned_departure": planned_dep.isoformat() if planned_dep else None,
            "expected_departure": (actual_dep or planned_dep).isoformat() if (actual_dep or planned_dep) else None,
            "planned_arrival": planned_arr.isoformat() if planned_arr else None,
            "expected_arrival": (actual_arr or planned_arr).isoformat() if (actual_arr or planned_arr) else None,
            "delay_minutes": int(delay) if isinstance(delay, (int, float)) else None,
            "cancelled": bool(train.get("cancelled") or train.get("isCancelled")),
            "platform": dep.get("departurePlatform") or dep.get("dpl") or dep.get("departureTrack"),
            "minutes_until": None,
            "realtime": bool(actual_dep),
        })
    return out


def _departure_view(item: dict, now: datetime) -> dict:
    """Fixture view: same shape as live data, nothing invented."""
    planned = _parse_dt(item.get("plannedDeparture"))
    actual = _parse_dt(item.get("actualDeparture"))
    expected = actual or planned
    delay = item.get("delayMinutes")
    if delay is None and actual and planned:
        delay = int((actual - planned).total_seconds() // 60)
    return {
        "train": item.get("trainNumber") or item.get("number"),
        "carrier": item.get("carrier"),
        "planned_departure": planned.isoformat() if planned else None,
        "expected_departure": expected.isoformat() if expected else None,
        "planned_arrival": (_parse_dt(item.get("plannedArrival")).isoformat()
                            if _parse_dt(item.get("plannedArrival")) else None),
        "expected_arrival": (_parse_dt(item.get("actualArrival")).isoformat()
                             if _parse_dt(item.get("actualArrival")) else None),
        "delay_minutes": int(delay) if isinstance(delay, (int, float)) else None,
        "cancelled": bool(item.get("cancelled")),
        "platform": item.get("platform"),
        "minutes_until": _minutes_until(expected, now),
        "realtime": bool(actual),
    }

def departures(from_name: str, to_name: str, count: int = 2, route_label: str | None = None,
               fixture: list | None = None) -> dict:
    now = datetime.now(WARSAW)
    cache_key = f"dep:{_norm(from_name)}:{_norm(to_name)}:{count}"
    cached = cache_get(cache_key, 60)
    if cached:
        return cached

    limits: dict = {}
    if fixture is not None:
        views, source, meta = [_departure_view(i, now) for i in fixture], "fixture", {"verified": False,
                                                                                       "note": "Test fixture, not live data."}
    else:
        try:
            a = search_stations(from_name)
            b = search_stations(to_name)
        except SkillError as exc:
            return _unavailable(exc, cache_key, from_name, to_name, route_label)
        sa = _pick_station(a["stations"], from_name)
        sb = _pick_station(b["stations"], to_name)
        if not sa or not sb:
            return {"available": False, "reason": "station_not_found",
                    "from": from_name, "to": to_name,
                    "sources": [{"type": "plk_pdp", "status": "station_not_found"}],
                    "generated_at": now.isoformat()}
        try:
            raw, limits = _operations(sa["id"], 200)
        except SkillError as exc:
            return _unavailable(exc, cache_key, from_name, to_name, route_label)
        trains = raw.get("trains") or raw.get("operations") or raw.get("data") or []
        views = _direct_departures(trains, sa["id"], sb["id"], count)
        source, meta = "live", {"verified": True,
                                "station_ids": {"from": sa["id"], "to": sb["id"]},
                                "data_version": raw.get("dataVersion") or raw.get("dv"),
                                "rate_limits": limits}

    views = [v for v in views if not v.get("cancelled")]
    for v in views:
        dt = _parse_dt(v.get("expected_departure"))
        v["minutes_until"] = _minutes_until(dt, now)
    views.sort(key=lambda v: (v.get("expected_departure") or "9999"))
    result = {
        "available": True, "skill": "railway",
        "route": route_label or f"{from_name} → {to_name}",
        "from": from_name, "to": to_name, "count": count,
        "departures": views[:count],
        "source": source,
        "sources": [{"type": "plk_pdp", "status": source,
                     "retrieved_at": now.isoformat(), **meta}],
        "generated_at": now.isoformat(), "timezone": "Europe/Warsaw",
        "cache": {"hit": False, "age_seconds": 0}, "rate": rate_state(),
    }
    if source == "live":
        cache_put(cache_key, result)
    return result

def _unavailable(exc: SkillError, cache_key: str, from_name: str, to_name: str, label: str | None) -> dict:
    stale = db.fetch_one("SELECT payload, fetched_at FROM skill_cache WHERE skill='railway' AND key=%s", (cache_key,))
    base = {"available": False, "skill": "railway", "reason": exc.code, "detail": exc.detail,
            "from": from_name, "to": to_name, "route": label or f"{from_name} → {to_name}",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "sources": [{"type": "plk_pdp", "status": exc.code}], "rate": rate_state()}
    if stale:
        base["stale"] = {"fetched_at": stale["fetched_at"].isoformat(),
                         "age_seconds": int((datetime.now(timezone.utc) - stale["fetched_at"]).total_seconds())}
    return base


def briefing_routes(owner: str) -> dict:
    cfg = get_config(owner, "railway")
    routes = cfg.get("routes") or []
    out = []
    for idx, route in enumerate(routes[:4]):
        if not route.get("from") or not route.get("to"):
            continue
        data = departures(route["from"], route["to"], int(cfg.get("count") or 2), route.get("label"))
        out.append({"index": idx, "label": route.get("label") or f"{route['from']} → {route['to']}",
                    "walk_minutes": route.get("walk_minutes", cfg.get("walk_minutes")),
                    "data": data})
    return {"routes": out, "config": cfg, "briefing": get_briefing(owner), "rate": rate_state()}


def due_briefing_users(now: datetime | None = None) -> list[str]:
    """Users whose local briefing minute matches right now (deterministic)."""
    now = (now or datetime.now(WARSAW)).astimezone(WARSAW)
    hhmm = now.strftime("%H:%M")
    weekday = now.isoweekday()
    rows = db.fetch_all("SELECT owner_id, config FROM skill_configs WHERE skill = 'briefing'")
    out = []
    for r in rows:
        cfg = r["config"] if isinstance(r["config"], dict) else {}
        if not cfg.get("enabled"):
            continue
        if cfg.get("time") != hhmm:
            continue
        if weekday not in (cfg.get("weekdays") or [1, 2, 3, 4, 5]):
            continue
        out.append(str(r["owner_id"]))
    return out


def briefing_notification(owner: str) -> dict:
    """Compose a short, real, LLM-free briefing text from cached departures."""
    data = briefing_routes(owner)
    lines = []
    for route in data["routes"][:2]:
        d = route["data"]
        if not d.get("available"):
            lines.append(f"{route['label']}: brak danych ({d.get('reason')})")
            continue
        for dep in d.get("departures", [])[:2]:
            when = (dep.get("expected_departure") or "")[11:16]
            mins = dep.get("minutes_until")
            delay = dep.get("delay_minutes")
            extra = f" +{delay} min" if isinstance(delay, int) and delay > 0 else ""
            lines.append(f"{route['label']}: {when}{extra} ({mins} min)")
    if not lines:
        return {"ok": False, "reason": "no_route_data"}
    from . import notify
    return notify.notify(owner, "task_started", "Poranny briefing", "; ".join(lines)[:300],
                         url="/app/#home", ref=f"briefing-{datetime.now(WARSAW):%Y-%m-%d}")