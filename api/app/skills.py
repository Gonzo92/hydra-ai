"""Personal skills: deterministic, cacheable, per-user external data.

No LLM inference is used for retrieval, formatting or scheduling. Every value
carries provenance and a freshness stamp; unknown data stays unknown.
"""

import difflib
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


# ------------------------------------------------- briefing widget snapshot


WIDGET_WINDOW = ("06:30", "07:45")
WIDGET_TRAINS = 2


def _minute_of_day(value: str | None) -> int | None:
    """Minutes since midnight for "HH:MM" or the time part of an ISO stamp."""
    if not value or len(value) < 5:
        return None
    try:
        hours, minutes = int(value[:2]), int(value[3:5])
    except ValueError:
        return None
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        return None
    return hours * 60 + minutes


def _widget_key(owner: str) -> str:
    return f"widget:{owner}"


def build_widget_snapshot(owner: str, routes_data: list[dict],
                          now: datetime | None = None) -> dict:
    """Freeze the morning departures the widget shows. Makes no PLK request."""
    now = (now or datetime.now(WARSAW)).astimezone(WARSAW)
    day = now.date().isoformat()
    start, end = (_minute_of_day(w) for w in WIDGET_WINDOW)
    trains: list[dict] = []
    for route in routes_data:
        data = route.get("data") or {}
        if not data.get("available"):
            continue
        for dep in data.get("departures") or []:
            stamp = str(dep.get("expected_departure") or "")
            if not stamp.startswith(day):
                continue
            minute = _minute_of_day(stamp[11:16])
            if minute is None or minute < start or minute > end:
                continue
            trains.append({
                "time": stamp[11:16],
                "destination": data.get("to"),
                "route": route.get("label") or data.get("route"),
                "train": dep.get("train"),
                "platform": dep.get("platform"),
                "delay_minutes": dep.get("delay_minutes") or 0,
                "cancelled": bool(dep.get("cancelled")),
            })
    trains.sort(key=lambda t: t["time"])
    snapshot = {
        "available": True,
        "date": day,
        "window": {"start": WIDGET_WINDOW[0], "end": WIDGET_WINDOW[1]},
        "trains": trains[:WIDGET_TRAINS],
        "generated_at": now.isoformat(),
        "timezone": "Europe/Warsaw",
        "plk_calls": 0,
    }
    db.execute(
        "INSERT INTO skill_cache (skill, key, payload, fetched_at) VALUES ('briefing', %s, %s, now()) "
        "ON CONFLICT (skill, key) DO UPDATE SET payload = EXCLUDED.payload, fetched_at = now()",
        (_widget_key(owner), json.dumps(snapshot)),
    )
    return snapshot


def widget_snapshot(owner: str) -> dict:
    """Last frozen snapshot. Never calls PLK: the widget must not poll."""
    row = db.fetch_one(
        "SELECT payload, fetched_at FROM skill_cache WHERE skill = 'briefing' AND key = %s",
        (_widget_key(owner),))
    if not row:
        return {"available": False, "reason": "no_snapshot", "trains": [],
                "window": {"start": WIDGET_WINDOW[0], "end": WIDGET_WINDOW[1]},
                "plk_calls": 0}
    payload = dict(row["payload"] or {}) if isinstance(row["payload"], dict) else {}
    fetched = row["fetched_at"] if isinstance(row, dict) else None
    if fetched is not None:
        payload["fetched_at"] = fetched.isoformat()
        payload["age_seconds"] = int((datetime.now(timezone.utc) - fetched).total_seconds())
    payload["plk_calls"] = 0
    return payload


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




# ------------------------------------------------------------------ station resolution

_ABBREV = {
    "płn": "północny", "pln": "północny", "pn": "północny", "płn.": "północny",
    "pd": "południowy", "pd.": "południowy",
    "wsch": "wschodni", "zach": "zachodni",
    "centr": "centralny", "cent": "centralny",
    "os": "osiedle", "mjr": "majora",
}
# Values are already in the normalised alphabet used by queries (ł -> l).
_ABBREV = {k: v.replace("ł", "l") for k, v in _ABBREV.items()}

_CITY_PREFIXES = ("warszawa", "krakow", "kraków", "lodz", "łódź", "wroclaw", "wrocław",
                  "poznan", "poznań", "gdansk", "gdańsk", "katowice", "szczecin", "lublin")


def normalize_station_name(name: str) -> str:
    text = (name or "").lower().replace("ł", "l")
    text = re.sub(r"[^a-z0-9ąćęłńóśźż ]+", " ", text)
    words = []
    for word in text.split():
        words.append(_ABBREV.get(word, word))
    return " ".join(words)


def _station_index() -> list[dict]:
    """All PLK stations, cached for a week. One request instead of one per lookup."""
    cached = cache_get("stn:index", 7 * 24 * 3600)
    if cached and cached.get("stations"):
        return cached["stations"]
    data = _api_get("/api/v1/dictionaries/stations", {"pageSize": 5000})
    stations = [{"id": str(s.get("id")), "name": s.get("name")}
                for s in (data.get("stations") or []) if s.get("id") is not None]
    if stations:
        cache_put("stn:index", {"stations": stations})
    return stations


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def _token_match(query: str, station_word: str) -> bool:
    """Match inflected Polish tokens ("stadionu" -> "stadion", "ochote" -> "ochota")."""
    if not query or not station_word:
        return False
    if query == station_word:
        return True
    shorter, longer = (query, station_word) if len(query) <= len(station_word) else (station_word, query)
    if len(shorter) < 4:
        return False
    if longer.startswith(shorter):
        return True
    shared = 0
    for a, b in zip(query, station_word):
        if a != b:
            break
        shared += 1
    return shared >= max(4, min(len(query), len(station_word)) - 2)


def resolve_station(name: str, prefer_city: str | None = None) -> dict | None:
    """Fuzzy, abbreviation-aware station lookup against the real dictionary.

    Handles "Ursus Płn", "ursus polnocny", "Warszawa Ochota" and small typos.
    Never invents an id: returns None when nothing matches closely enough.
    """
    raw = (name or "").strip().strip(".,;:")
    if not raw:
        return None
    target = normalize_station_name(raw)
    if not target:
        return None
    index = _station_index()
    if not index:
        return None

    by_norm: dict[str, dict] = {}
    for station in index:
        by_norm.setdefault(normalize_station_name(station["name"]), station)

    if target in by_norm:
        return by_norm[target]

    # "Ursus Płn" -> "warszawa ursus polnocny"
    if not target.startswith(_CITY_PREFIXES):
        for city in ("warszawa",):
            candidate = f"{city} {target}"
            if candidate in by_norm:
                return by_norm[candidate]

    # every token present, shortest name wins ("ursus polnocny")
    tokens = target.split()
    subset = [(norm, s) for norm, s in by_norm.items()
              if all(any(_token_match(tok, part) for part in norm.split()) for tok in tokens)]
    if subset:
        city = (prefer_city or "").split()[0].lower() if prefer_city else ""
        if city:
            preferred = [(norm, s) for norm, s in subset if norm.split()[0] == city]
            if preferred:
                subset = preferred
        subset.sort(key=lambda item: (_ratio(target, item[0]), -len(item[1]["name"])), reverse=True)
        return subset[0][1]

    close = difflib.get_close_matches(target, list(by_norm), n=1, cutoff=0.78)
    if close:
        return by_norm[close[0]]
    return None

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


"""Replacement block for skills.py: real PKP PLK schedules + operations."""

import json
from datetime import datetime, timedelta

# ---------------------------------------------------------------- helpers

def _station_id(name: str) -> str | None:
    """Resolve a station name (abbreviations and typos included) to its PLK id."""
    station = resolve_station(name)
    return str(station["id"]) if station else None


def _at(day: str, hhmmss: str | None) -> datetime | None:
    """PLK sends wall-clock times without an offset; they are Europe/Warsaw."""
    if not hhmmss:
        return None
    text = str(hhmmss)
    if "T" in text:
        return _parse_dt(text)
    try:
        hh, mm, ss = (int(part) for part in text.split(":")[:3])
    except (ValueError, TypeError):
        return None
    date = datetime.fromisoformat(day).date()
    return datetime(date.year, date.month, date.day, hh, mm, ss, tzinfo=WARSAW)


def _scheduled_routes(from_id: str, to_id: str, day: str) -> tuple[list[dict], dict]:
    """Planned timetable rows for one day, with carriers and categories."""
    data = _api_get("/api/v1/schedules", {
        "fromStations": from_id, "toStations": to_id,
        "dateFrom": day, "dateTo": day,
        "fullRoute": "false", "dictionaries": "true",
    })
    return data.get("routes") or [], data.get("dictionaries") or {}


def _operations_live(from_id: str) -> tuple[dict[tuple[int, str], dict], dict]:
    """Real-time executions for one station, keyed by orderId.

    The `since` parameter of this endpoint is a dataVersion UUID, not a time, so
    it is not used here: we fetch the day and match rows against the planned
    timetable by orderId.
    """
    key = railway_key()
    if not key:
        raise SkillError("credentials_required", "PLK API key is not configured.")
    ok, window = _rate_ok()
    if not ok:
        raise SkillError("rate_limited", window or "")
    with httpx.Client(timeout=20, headers={"X-API-Key": key, "Accept": "application/json"}) as c:
        r = c.get(f"{BASE}/api/v1/operations", params={
            "stations": str(from_id),
            "fullRoutes": "true",
            "withPlanned": "true",
            "pageSize": 500,
        })
    limits = {
        "hourly_remaining": r.headers.get("x-ratelimit-hourly-remaining"),
        "daily_remaining": r.headers.get("x-ratelimit-daily-remaining"),
        "hourly_limit": r.headers.get("x-ratelimit-hourly-limit"),
        "daily_limit": r.headers.get("x-ratelimit-daily-limit"),
    }
    if r.status_code == 401:
        raise _auth_error(r)
    if r.status_code == 429:
        raise SkillError("upstream_rate_limited", r.headers.get("retry-after", ""))
    if r.status_code >= 400:
        raise SkillError("upstream_error", str(r.status_code))
    try:
        body = r.json()
    except Exception:  # noqa: BLE001
        raise SkillError("upstream_invalid_json")
    # orderId repeats every day, so the key must include operatingDate or a
    # train from two days ago would satisfy today's lookup.
    index: dict[tuple[int, str], dict] = {}
    for train in body.get("trains") or []:
        order_id = train.get("orderId")
        operating = str(train.get("operatingDate") or "")[:10]
        if order_id is not None and operating:
            index[(int(order_id), operating)] = train
    return index, limits


def _stop_of(train: dict, station_id: str) -> dict | None:
    for stop in train.get("stations") or []:
        if str(stop.get("stationId")) == str(station_id):
            return stop
    return None


# ---------------------------------------------------------------- departures

def departures(from_name: str, to_name: str, count: int = 2, route_label: str | None = None,
               fixture: list | None = None) -> dict:
    now = datetime.now(WARSAW)
    cache_key = f"dep:{_norm(from_name)}:{_norm(to_name)}:{count}"
    cached = cache_get(cache_key, 45)
    if cached:
        return cached

    limits: dict = {}
    meta: dict = {}
    if fixture is not None:
        views = [_departure_view(item, now) for item in fixture]
        source = "fixture"
        meta = {"verified": False, "note": "Test fixture, not live data."}
    else:
        from_id = _station_id(from_name)
        to_id = _station_id(to_name)
        if not from_id or not to_id:
            return {"available": False, "reason": "station_not_found",
                    "from": from_name, "to": to_name,
                    "sources": [{"type": "plk_pdp", "status": "station_not_found"}],
                    "generated_at": now.isoformat()}
        try:
            routes, dictionaries = _scheduled_routes(from_id, to_id, now.date().isoformat())
            live, limits = _operations_live(from_id)
        except SkillError as exc:
            return _unavailable(exc, cache_key, from_name, to_name, route_label)

        carriers = dictionaries.get("carriers") or {}
        categories = dictionaries.get("commercialCategories") or {}
        station_names = dictionaries.get("stations") or {}
        views = []
        for route in routes:
            stops = route.get("stations") or []
            idx_from = next((i for i, s in enumerate(stops)
                             if str(s.get("stationId")) == from_id), None)
            idx_to = next((i for i, s in enumerate(stops)
                           if str(s.get("stationId")) == to_id), None)
            if idx_from is None or idx_to is None or idx_to <= idx_from:
                continue
            dep_stop = stops[idx_from]
            arr_stop = stops[idx_to]
            planned_dep = _at(now.date().isoformat(), dep_stop.get("departureTime"))
            planned_arr = _at(now.date().isoformat(), arr_stop.get("arrivalTime"))
            if planned_dep is None or planned_dep < now - timedelta(minutes=1):
                continue

            order_id = route.get("orderId")
            # The timetable lists several operating dates; we asked for today.
            operating = now.date().isoformat()
            train = live.get((int(order_id), operating)) if order_id is not None else None
            stop = _stop_of(train, from_id) if train else None
            actual_dep = _parse_dt(stop.get("actualDeparture")) if stop else None
            # Guard against a stale record: a real departure never differs from
            # the plan by hours.
            if actual_dep and abs((actual_dep - planned_dep).total_seconds()) > 6 * 3600:
                actual_dep = None
            actual_arr = _stop_of(train, to_id) if train else None
            expected_arr = _parse_dt(actual_arr.get("actualArrival")) if actual_arr else None
            if expected_arr and planned_arr and abs((expected_arr - planned_arr).total_seconds()) > 6 * 3600:
                expected_arr = None

            delay = None
            if stop:
                raw_delay = stop.get("departureDelayMinutes")
                if isinstance(raw_delay, (int, float)):
                    delay = int(raw_delay)
                elif actual_dep and planned_dep:
                    delay = int((actual_dep - planned_dep).total_seconds() // 60)

            carrier_code = route.get("carrierCode")
            category_symbol = route.get("commercialCategorySymbol")
            views.append({
                "train": route.get("nationalNumber") or dep_stop.get("departureTrainNumber"),
                "carrier": carriers.get(carrier_code) or carrier_code,
                "carrier_code": carrier_code,
                "category": categories.get(category_symbol) or category_symbol,
                "planned_departure": planned_dep.isoformat(),
                "expected_departure": (actual_dep or planned_dep).isoformat(),
                "planned_arrival": planned_arr.isoformat() if planned_arr else None,
                "expected_arrival": (expected_arr or planned_arr).isoformat() if (expected_arr or planned_arr) else None,
                "delay_minutes": delay,
                "cancelled": bool(stop.get("isCancelled")) if stop else False,
                "confirmed": bool(stop.get("isConfirmed")) if stop else None,
                "platform": dep_stop.get("departurePlatform") or dep_stop.get("departureTrack"),
                "track": dep_stop.get("departureTrack"),
                "minutes_until": None,
                "realtime": bool(actual_dep),
                "order_id": order_id,
            })
        source = "live"
        meta = {
            "verified": True,
            "station_ids": {"from": from_id, "to": to_id},
            "data_version": None,
            "rate_limits": limits,
            "scheduled_routes": len(routes),
            "live_trains": len(live),
        }

    views = [v for v in views if not v.get("cancelled")]
    for view in views:
        view["minutes_until"] = _minutes_until(_parse_dt(view.get("expected_departure")), now)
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
    build_widget_snapshot(owner, data["routes"])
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