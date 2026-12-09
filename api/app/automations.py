"""Deterministic personal automations.

A user describes what they want in chat; the model turns that into a *proposal*
through the `propose_automation` tool. Nothing runs until the proposal is
approved. Execution is plain Python — no generated code, no shell, no n8n
requirement. Every action comes from a closed registry that reuses the same
skills the assistant already has.

Design rules:
  * the spec is validated before storage, so a malformed proposal cannot
    become a job;
  * only whitelisted skills are callable and their arguments are typed;
  * every run writes an audit row, including refusals and quota skips;
  * notifications are the only side effect besides reading public data.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Body, HTTPException, Request

from . import auth, notify, skills, web
from .db import db

WARSAW = ZoneInfo("Europe/Warsaw")
ROUTER = APIRouter(prefix="/assistant/api", tags=["automations"])

MAX_RUNS_PER_DAY = 48
MIN_INTERVAL = 5

# ------------------------------------------------------------------ spec model

SKILLS: dict[str, dict] = {
    "railway_departures": {
        "label": "Pociągi",
        "description": "Najbliższe bezpośrednie połączenia dla zapisanej trasy.",
        "args": {"count": (int, 1, 4)},
    },
    "reminder": {
        "label": "Przypomnienie",
        "description": "Jednorazowe lub cykliczne przypomnienie.",
        "args": {"text": (str, 1, 300)},
    },
    "web_watch": {
        "label": "Zmiana na stronie",
        "description": "Sprawdza publiczną stronę i powiadamia o zmianie treści.",
        "args": {"url": (str, 8, 500)},
    },
    "news_digest": {
        "label": "Przegląd wiadomości",
        "description": "Najnowsze nagłówki z kanałów RSS.",
        "args": {"query": (str, 0, 80)},
    },
    "ai_news": {
        "label": "Wiadomości AI",
        "description": "Nagłówki o AI z kanałów RSS.",
        "args": {"query": (str, 0, 80)},
    },
}

TRIGGERS = {"schedule", "interval", "once"}
SKILL_ALIASES = {
    "trains": "railway_departures",
    "railway": "railway_departures",
    "pociagi": "railway_departures",
    "pociągi": "railway_departures",
    "remind": "reminder",
    "przypomnienie": "reminder",
    "web": "web_watch",
    "monitor_web": "web_watch",
    "news": "news_digest",
    "wiadomosci": "news_digest",
}

_TIME = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _norm_skill(value: str) -> str:
    key = str(value or "").strip().lower()
    return SKILL_ALIASES.get(key, key)


class SpecError(ValueError):
    pass


def validate_spec(raw: dict, owner: str) -> dict:
    """Return a normalised spec or raise SpecError with a user-facing reason."""
    if not isinstance(raw, dict):
        raise SpecError("spec must be an object")

    name = " ".join(str(raw.get("name") or "").split())[:80]
    objective = " ".join(str(raw.get("objective") or "").split())[:500]
    if len(name) < 3:
        raise SpecError("name is required (min 3 characters)")
    if len(objective) < 5:
        raise SpecError("objective is required (min 5 characters)")

    skill = _norm_skill(raw.get("skill") or "")
    if skill not in SKILLS:
        raise SpecError(f"unsupported skill: {raw.get('skill')!r}")

    trigger = raw.get("trigger") or {}
    if isinstance(trigger, str):
        trigger = {"kind": trigger}
    kind = str(trigger.get("kind") or "schedule").lower()
    if kind not in TRIGGERS:
        raise SpecError("trigger.kind must be schedule, interval or once")

    tz_name = str(raw.get("timezone") or "Europe/Warsaw")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:  # noqa: BLE001
        raise SpecError("unknown timezone")

    spec_trigger: dict = {"kind": kind}
    if kind == "schedule":
        at = str(trigger.get("at") or "").strip()
        if not _TIME.match(at):
            raise SpecError("trigger.at must be HH:MM")
        hh, mm = (int(part) for part in at.split(":"))
        weekdays = trigger.get("weekdays") or [1, 2, 3, 4, 5]
        if not isinstance(weekdays, list) or not weekdays:
            raise SpecError("trigger.weekdays must be a non-empty list")
        days = sorted({int(d) for d in weekdays})
        if any(d < 1 or d > 7 for d in days):
            raise SpecError("weekdays use ISO numbers 1..7")
        spec_trigger.update({"at": f"{hh:02d}:{mm:02d}", "weekdays": days})
    elif kind == "interval":
        minutes = int(trigger.get("every_minutes") or 0)
        if minutes < MIN_INTERVAL:
            raise SpecError(f"trigger.every_minutes must be >= {MIN_INTERVAL}")
        spec_trigger["every_minutes"] = min(minutes, 24 * 60)
    else:
        once_raw = trigger.get("once_at")
        once = _parse_dt(once_raw)
        if once is None:
            raise SpecError("trigger.once_at must be an ISO datetime")
        if once <= datetime.now(tz):
            raise SpecError("trigger.once_at must be in the future")
        spec_trigger["once_at"] = once.isoformat()

    args_raw = raw.get("actions") if isinstance(raw.get("actions"), dict) else {}
    args: dict = {}
    for key, (typ, lo, hi) in SKILLS[skill]["args"].items():
        if key not in args_raw:
            continue
        value = args_raw[key]
        try:
            value = typ(value)
        except (TypeError, ValueError):
            raise SpecError(f"actions.{key} has the wrong type")
        if typ is str:
            value = " ".join(value.split())[:hi]
            if len(value) < lo:
                raise SpecError(f"actions.{key} is too short")
        else:
            value = max(lo, min(hi, value))
        args[key] = value

    if skill == "reminder" and not args.get("text"):
        raise SpecError("actions.text is required for a reminder")
    if skill == "web_watch":
        if not args.get("url"):
            raise SpecError("actions.url is required")
        try:
            args["url"] = web.validate_url(args["url"])
        except Exception as exc:  # noqa: BLE001
            raise SpecError(f"invalid url: {exc}")

    conditions_raw = raw.get("conditions") if isinstance(raw.get("conditions"), dict) else {}
    conditions: dict = {}
    if "min_delay_minutes" in conditions_raw:
        conditions["min_delay_minutes"] = max(0, min(180, int(conditions_raw["min_delay_minutes"])))
    if "contains" in conditions_raw:
        text = " ".join(str(conditions_raw["contains"]).split())[:60]
        if text:
            conditions["contains"] = text
    if "only_if_changed" in conditions_raw:
        conditions["only_if_changed"] = bool(conditions_raw["only_if_changed"])

    budget_raw = raw.get("budget") if isinstance(raw.get("budget"), dict) else {}
    budget = {
        "runs_per_day": max(1, min(MAX_RUNS_PER_DAY, int(budget_raw.get("runs_per_day") or 8))),
        "max_llm_tokens": 0,
    }
    retry_raw = raw.get("retry") if isinstance(raw.get("retry"), dict) else {}
    retry = {"attempts": max(1, min(3, int(retry_raw.get("attempts") or 1)))}

    notify_raw = raw.get("notify") if isinstance(raw.get("notify"), dict) else {}
    destination = {
        "in_app": bool(notify_raw.get("in_app", True)),
        "push": bool(notify_raw.get("push", False)),
    }

    return {
        "name": name,
        "objective": objective,
        "trigger": spec_trigger,
        "timezone": tz_name,
        "skill": skill,
        "actions": args,
        "conditions": conditions,
        "notify": destination,
        "budget": budget,
        "retry": retry,
    }


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=WARSAW)
    return dt


def describe_trigger(spec: dict) -> str:
    trigger = spec.get("trigger") or {}
    kind = trigger.get("kind")
    if kind == "schedule":
        days = trigger.get("weekdays") or []
        names = {1: "pon", 2: "wt", 3: "śr", 4: "czw", 5: "pt", 6: "sob", 7: "niedz"}
        label = ",".join(names.get(d, str(d)) for d in days)
        return f"{label} o {trigger.get('at')}"
    if kind == "interval":
        return f"co {trigger.get('every_minutes')} min"
    once = _parse_dt(trigger.get("once_at"))
    return f"raz, {once.strftime('%d.%m %H:%M')}" if once else "raz"


def next_run_at(spec: dict, after: datetime | None = None) -> datetime | None:
    """Deterministic next execution time in the spec's timezone."""
    tz = ZoneInfo(spec.get("timezone") or "Europe/Warsaw")
    now = (after or datetime.now(tz)).astimezone(tz)
    trigger = spec.get("trigger") or {}
    kind = trigger.get("kind")
    if kind == "interval":
        return now + timedelta(minutes=int(trigger.get("every_minutes") or 30))
    if kind == "once":
        once = _parse_dt(trigger.get("once_at"))
        return once if once and once > now else None
    hh, mm = (int(part) for part in str(trigger.get("at") or "07:00").split(":"))
    days = trigger.get("weekdays") or [1, 2, 3, 4, 5]
    for offset in range(0, 8):
        candidate = (now + timedelta(days=offset)).replace(
            hour=hh, minute=mm, second=0, microsecond=0)
        if candidate.isoweekday() in days and candidate > now:
            return candidate
    return None


# ------------------------------------------------------------------ storage

def _row_public(row: dict) -> dict:
    spec = row.get("spec") if isinstance(row.get("spec"), dict) else {}
    return {
        "id": str(row["id"]),
        "name": row.get("name") or spec.get("name") or "Automatyzacja",
        "objective": row.get("objective") or spec.get("objective"),
        "status": row.get("status") or "active",
        "enabled": bool(row.get("enabled")),
        "skill": row.get("skill") or spec.get("skill"),
        "trigger_text": describe_trigger(spec),
        "trigger": spec.get("trigger"),
        "actions": spec.get("actions"),
        "conditions": spec.get("conditions"),
        "notify": spec.get("notify"),
        "budget": spec.get("budget"),
        "retry": spec.get("retry"),
        "timezone": spec.get("timezone"),
        "next_run_at": row["next_run_at"].isoformat() if row.get("next_run_at") else None,
        "last_run_at": row["last_run_at"].isoformat() if row.get("last_run_at") else None,
        "last_status": row.get("last_status"),
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        "spec": spec,
    }


def list_automations(owner: str, include_proposals: bool = True) -> list[dict]:
    statuses = ("active", "paused", "proposed") if include_proposals else ("active", "paused")
    rows = db.fetch_all(
        "SELECT * FROM automations WHERE owner_id = %s AND status = ANY(%s) "
        "ORDER BY created_at DESC", (owner, list(statuses)))
    return [_row_public(r) for r in rows]


def get_automation(owner: str, automation_id: str) -> dict:
    try:
        uuid.UUID(automation_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid automation id")
    row = db.fetch_one("SELECT * FROM automations WHERE id = %s AND owner_id = %s",
                       (automation_id, owner))
    if not row:
        raise HTTPException(status_code=404, detail="automation not found")
    return row


def create(owner: str, raw_spec: dict, *, status: str = "active", source: str = "chat") -> dict:
    spec = validate_spec(raw_spec, owner)
    run_at = next_run_at(spec) if status == "active" else None
    row = db.fetch_one(
        "INSERT INTO automations (id, owner_id, name, objective, spec, skill, status, enabled, "
        "next_run_at, source) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (uuid.uuid4(), owner, spec["name"], spec["objective"], json.dumps(spec), spec["skill"],
         status, status == "active", run_at, source))
    return _row_public(row)


# ------------------------------------------------------------------ execution

def _runs_today(owner: str, automation_id: str) -> int:
    row = db.fetch_one(
        "SELECT count(*) AS n FROM automation_runs WHERE automation_id = %s "
        "AND started_at >= date_trunc('day', now())", (automation_id,))
    return int(row["n"]) if row else 0


def _discord(*_args) -> None:  # placeholder kept out of the registry on purpose
    raise RuntimeError("not a skill")


def _run_railway(owner: str, spec: dict) -> dict:
    cfg = skills.get_config(owner, "railway")
    routes = cfg.get("routes") or []
    actions = spec.get("actions") or {}
    count = int(actions.get("count") or 2)
    if routes:
        route = routes[0]
        data = skills.departures(route["from"], route["to"], count, route.get("label"))
    else:
        raise SpecError("no railway route configured")
    if not data.get("available"):
        return {"ok": False, "reason": data.get("reason"), "data": data}
    condition = (spec.get("conditions") or {}).get("min_delay_minutes")
    departures = data.get("departures") or []
    if condition is not None:
        interesting = [d for d in departures if (d.get("delay_minutes") or 0) >= int(condition)]
        if not interesting:
            return {"ok": True, "skip_notification": True, "summary": "Brak opóźnień powyżej progu."}
        departures = interesting
    if not departures:
        return {"ok": True, "skip_notification": True, "summary": "Brak nadchodzących pociągów."}
    parts = []
    for dep in departures:
        when = (dep.get("expected_departure") or "")[11:16]
        mins = dep.get("minutes_until")
        delay = dep.get("delay_minutes")
        extra = f" +{delay} min" if isinstance(delay, int) and delay > 0 else ""
        plat = f", peron {dep['platform']}" if dep.get("platform") else ""
        parts.append(f"{when}{extra}{plat}" + (f" (za {mins} min)" if isinstance(mins, int) else ""))
    return {"ok": True, "summary": data.get("route", "Pociągi") + ": " + "; ".join(parts),
            "data": data}


def _run_reminder(owner: str, spec: dict) -> dict:
    text = (spec.get("actions") or {}).get("text") or spec.get("objective")
    return {"ok": True, "summary": str(text)[:300]}


def _run_web_watch(owner: str, spec: dict, state: dict) -> dict:
    url = (spec.get("actions") or {}).get("url")
    page = web.fetch(url)
    body = (page.get("text") or "")[:20000]
    digest = __import__("hashlib").sha256(body.encode("utf-8", "replace")).hexdigest()
    previous = (state or {}).get("digest")
    state["digest"] = digest
    state["checked_at"] = datetime.now(timezone.utc).isoformat()
    if previous == digest:
        return {"ok": True, "skip_notification": True, "summary": "Bez zmian.", "state": state}
    snippet = " ".join(body.split())[:200]
    title = page.get("title") or url
    return {"ok": True, "summary": f"Zmiana na {title}: {snippet}", "state": state,
            "first_check": previous is None}


def _run_news(owner: str, spec: dict) -> dict:
    query = (spec.get("actions") or {}).get("query") or ""
    result = web.news(query, 5)
    items = result.get("items") or []
    if not items:
        return {"ok": False, "reason": "no_items"}
    lines = [f"• {i.get('title')}" for i in items[:5] if i.get("title")]
    return {"ok": True, "summary": "\n".join(lines)[:500], "data": result}


def execute(owner: str, spec: dict, state: dict | None = None) -> dict:
    """Run one action. Returns summary/state/notification intent."""
    skill = spec.get("skill")
    state = dict(state or {})
    if skill == "railway_departures":
        return _run_railway(owner, spec)
    if skill == "reminder":
        return _run_reminder(owner, spec)
    if skill == "web_watch":
        return _run_web_watch(owner, spec, state)
    if skill in ("news_digest", "ai_news"):
        return _run_news(owner, spec)
    return {"ok": False, "reason": f"unsupported skill {skill}"}


def run_now(owner: str, automation_id: str, *, manual: bool = False) -> dict:
    row = get_automation(owner, automation_id)
    spec = row.get("spec") or {}
    budget = (spec.get("budget") or {}).get("runs_per_day") or 8
    if not manual and _runs_today(owner, automation_id) >= int(budget):
        _record(owner, automation_id, "skipped", "Dzienny limit uruchomień osiągnięty.")
        _schedule_next(row, spec)
        return {"ok": False, "reason": "budget_exhausted"}

    attempts = int((spec.get("retry") or {}).get("attempts") or 1)
    last: dict = {}
    for _ in range(max(1, attempts)):
        try:
            last = execute(owner, spec, row.get("state") if isinstance(row.get("state"), dict) else {})
        except Exception as exc:  # noqa: BLE001
            last = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}
        if last.get("ok"):
            break

    if last.get("state"):
        db.execute("UPDATE automations SET state = %s WHERE id = %s",
                   (json.dumps(last["state"]), automation_id))

    status = "success" if last.get("ok") else "failed"
    summary = last.get("summary") or last.get("reason") or ""
    _record(owner, automation_id, status, str(summary)[:500], detail=last.get("data"))

    delivered = False
    if last.get("ok") and not last.get("skip_notification") and last.get("summary"):
        destination = (spec.get("notify") or {}).get("in_app", True)
        if destination:
            kind = "reminder" if spec.get("skill") == "reminder" else "task_completed"
            res = notify.notify(owner, kind, spec.get("name") or "Automatyzacja",
                                str(last["summary"])[:400], url="/app/#automations",
                                ref=f"automation-{automation_id}")
            delivered = bool(res.get("ok"))

    _schedule_next(row, spec, allow_disable=True)
    return {"ok": bool(last.get("ok")), "status": status, "summary": summary,
            "notified": delivered}


def _record(owner: str, automation_id: str, status: str, summary: str, detail=None) -> None:
    db.execute(
        "INSERT INTO automation_runs (automation_id, owner_id, status, summary, detail, finished_at) "
        "VALUES (%s,%s,%s,%s,%s, now())",
        (automation_id, owner, status, summary[:500],
         json.dumps(detail)[:20000] if detail is not None else None))
    db.execute(
        "UPDATE automations SET last_run_at = now(), last_status = %s WHERE id = %s",
        (status, automation_id))


def _schedule_next(row: dict, spec: dict, allow_disable: bool = False) -> None:
    nxt = next_run_at(spec)
    if nxt is None and allow_disable:
        db.execute("UPDATE automations SET next_run_at = NULL, enabled = false, status = 'paused' "
                   "WHERE id = %s", (str(row["id"]),))
        return
    db.execute("UPDATE automations SET next_run_at = %s WHERE id = %s",
               (nxt.isoformat() if nxt else None, str(row["id"])))


def due_automations(now: datetime | None = None, limit: int = 10) -> list[dict]:
    rows = db.fetch_all(
        "SELECT * FROM automations WHERE enabled AND status = 'active' "
        "AND next_run_at IS NOT NULL AND next_run_at <= now() ORDER BY next_run_at LIMIT %s",
        (limit,))
    return rows



# ------------------------------------------------------------------ deterministic draft

_TIME_HINT = re.compile(r"\b(?:o\s+)?([01]?\d|2[0-3])[:.]([0-5]\d)\b")
_HOUR_HINT = re.compile(r"\bo\s+([01]?\d|2[0-3])\b")
_INTERVAL = re.compile(r"co\s+(\d{1,3})\s*(min|minut|minutes|godzin|godziny|hours?|h)\b",
                       re.IGNORECASE)
_URL = re.compile(r"https?://[^\s)\]]+")
_WEEKEND = re.compile(r"weekend|sobot|niedziel", re.IGNORECASE)
_WEEKLY = re.compile(r"co tydzie|cotygodniow|weekly", re.IGNORECASE)
_DAILY = re.compile(r"codziennie|co dzie|every ?day|daily|ka[zż]dego dnia", re.IGNORECASE)
_REMIND_WORDS = re.compile(r"^(?:przypomnij(?:\s+mi)?(?:\s+o)?|remind me(?:\s+to)?)\s*", re.IGNORECASE)


def draft_from_text(owner: str, text: str) -> dict | None:
    """Turn a plain Polish/English request into a proposal without the model.

    Used only when a model refuses to call `propose_automation`. It is
    deliberately conservative: no confident cadence or skill -> no draft.
    """
    body = " ".join((text or "").split())
    if not body or len(body) < 10:
        return None

    interval = _INTERVAL.search(body)
    time_match = _TIME_HINT.search(body)
    hour_match = _HOUR_HINT.search(body)
    if not (_DAILY.search(body) or _WEEKLY.search(body) or _WEEKEND.search(body) or interval):
        return None

    trigger: dict = {}
    if interval:
        minutes = int(interval.group(1))
        unit = interval.group(2).lower()
        if unit.startswith("g") or unit.startswith("h"):
            minutes *= 60
        trigger = {"kind": "interval", "every_minutes": max(MIN_INTERVAL, min(minutes, 1440))}
    elif _WEEKLY.search(body) and not _DAILY.search(body):
        trigger = {"kind": "schedule", "at": _clock(time_match, hour_match),
                   "weekdays": [datetime.now(WARSAW).isoweekday()]}
    else:
        days = [6, 7] if _WEEKEND.search(body) and not _DAILY.search(body) else [1, 2, 3, 4, 5]
        trigger = {"kind": "schedule", "at": _clock(time_match, hour_match), "weekdays": days}

    url = _URL.search(body)
    lower = body.lower()
    skill = None
    actions: dict = {}
    if url:
        skill, actions = "web_watch", {"url": url.group(0)}
    elif any(word in lower for word in ("pociąg", "pociag", "pociagi", "train", "kolej")):
        skill, actions = "railway_departures", {"count": 2}
    elif any(word in lower for word in ("news", "wiadomo", "nagłówek", "naglowek")):
        skill = "ai_news" if " ai" in f" {lower}" else "news_digest"
        actions = {"query": "AI" if skill == "ai_news" else ""}
    elif any(word in lower for word in ("przypomnij", "remind")):
        skill = "reminder"
        actions = {"text": _REMIND_WORDS.sub("", body)[:300] or body[:300]}
    if not skill:
        return None

    return {
        "name": _draft_name(body),
        "objective": body[:500],
        "skill": skill,
        "trigger": trigger,
        "actions": actions,
    }


def _clock(time_match, hour_match) -> str:
    if time_match:
        return f"{int(time_match.group(1)):02d}:{int(time_match.group(2)):02d}"
    if hour_match:
        return f"{int(hour_match.group(1)):02d}:00"
    return "07:00"


def _draft_name(body: str) -> str:
    cleaned = re.sub(r"^(?:codziennie|co dzień|co dzien|every day|daily|proszę|please)\s*",
                     "", body, flags=re.IGNORECASE)
    words = cleaned.split()[:6]
    name = " ".join(words).strip(" ,.;:")
    return (name[:60] or "Automatyzacja").capitalize()


# ------------------------------------------------------------------ chat tools

def tool_propose(owner: str, args: dict, priority: str = "normal") -> dict:
    """Store a proposal; it does nothing until the user approves it."""
    try:
        public = create(owner, args, status="proposed", source="chat")
    except SpecError as exc:
        return {"ok": False, "error": "invalid_spec", "detail": str(exc)}
    return {"ok": True, "proposal_id": public["id"], "name": public["name"],
            "trigger": public["trigger_text"], "skill": public["skill"],
            "detail": "Propozycja zapisana. Uruchomi się dopiero po zatwierdzeniu."}


def tool_list(owner: str, args: dict, priority: str = "normal") -> dict:
    items = list_automations(owner, include_proposals=False)
    return {"ok": True, "automations": [
        {"id": a["id"], "name": a["name"], "status": a["status"],
         "trigger": a["trigger_text"], "next_run_at": a["next_run_at"]} for a in items],
        "count": len(items)}


def tool_control(owner: str, args: dict, priority: str = "normal") -> dict:
    action = str(args.get("action") or "").lower()
    automation_id = str(args.get("id") or "")
    if action not in {"pause", "resume", "run", "cancel"}:
        return {"ok": False, "error": "unsupported action"}
    try:
        row = get_automation(owner, automation_id)
    except HTTPException as exc:
        return {"ok": False, "error": str(exc.detail)}
    spec = row.get("spec") or {}
    if action == "pause":
        db.execute("UPDATE automations SET enabled=false, status='paused' WHERE id=%s", (automation_id,))
        return {"ok": True, "status": "paused"}
    if action == "resume":
        nxt = next_run_at(spec)
        db.execute("UPDATE automations SET enabled=true, status='active', next_run_at=%s WHERE id=%s",
                   (nxt.isoformat() if nxt else None, automation_id))
        return {"ok": True, "status": "active"}
    if action == "run":
        return run_now(owner, automation_id, manual=True)
    db.execute("DELETE FROM automations WHERE id=%s AND owner_id=%s", (automation_id, owner))
    return {"ok": True, "status": "deleted"}


TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "propose_automation",
        "description": ("Zaproponuj automatyzację, gdy użytkownik chce czegoś cyklicznego "
                        "(codzienne pociągi, przegląd wiadomości, monitorowanie strony, "
                        "przypomnienie). Nie twierdź, że działa — czeka na zatwierdzenie."),
        "parameters": {"type": "object", "required": ["name", "objective", "skill", "trigger"],
                       "properties": {
                           "name": {"type": "string"},
                           "objective": {"type": "string"},
                           "skill": {"type": "string",
                                     "enum": list(SKILLS)},
                           "trigger": {"type": "object", "required": ["kind"], "properties": {
                               "kind": {"type": "string", "enum": ["schedule", "interval", "once"]},
                               "at": {"type": "string", "description": "HH:MM"},
                               "weekdays": {"type": "array", "items": {"type": "integer"}},
                               "every_minutes": {"type": "integer"},
                               "once_at": {"type": "string"}}},
                           "actions": {"type": "object"},
                           "conditions": {"type": "object"},
                           "budget": {"type": "object"}}}}},
    {"type": "function", "function": {
        "name": "list_automations",
        "description": "Lista automatyzacji użytkownika.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "control_automation",
        "description": "Wstrzymaj, wznów, uruchom teraz lub usuń automatyzację.",
        "parameters": {"type": "object", "required": ["id", "action"],
                       "properties": {"id": {"type": "string"},
                                      "action": {"type": "string",
                                                 "enum": ["pause", "resume", "run", "cancel"]}}}}},
]


# ------------------------------------------------------------------ routes

@ROUTER.get("/automations")
async def api_list(request: Request):
    user = auth.require_user(request)
    return {"automations": list_automations(str(user["id"]))}


@ROUTER.post("/automations")
async def api_create(request: Request, payload: dict = Body(...)):
    user = auth.require_user(request)
    try:
        created = create(str(user["id"]), payload, status="active", source="app")
    except SpecError as exc:
        raise HTTPException(status_code=400, detail={"error": "invalid_spec", "detail": str(exc)})
    return {"ok": True, "automation": created}


@ROUTER.get("/automations/{automation_id}")
async def api_get(automation_id: str, request: Request):
    user = auth.require_user(request)
    row = get_automation(str(user["id"]), automation_id)
    return {"automation": _row_public(row)}


@ROUTER.post("/automations/{automation_id}/{action}")
async def api_action(automation_id: str, action: str, request: Request):
    user = auth.require_user(request)
    owner = str(user["id"])
    row = get_automation(owner, automation_id)
    spec = row.get("spec") or {}
    if action == "approve":
        nxt = next_run_at(spec)
        db.execute("UPDATE automations SET status='active', enabled=true, next_run_at=%s "
                   "WHERE id=%s", (nxt.isoformat() if nxt else None, automation_id))
        return {"ok": True, "status": "active", "next_run_at": nxt.isoformat() if nxt else None}
    if action == "reject":
        db.execute("DELETE FROM automations WHERE id=%s AND owner_id=%s", (automation_id, owner))
        return {"ok": True, "status": "deleted"}
    if action == "pause":
        db.execute("UPDATE automations SET enabled=false, status='paused' WHERE id=%s", (automation_id,))
        return {"ok": True, "status": "paused"}
    if action == "resume":
        nxt = next_run_at(spec)
        db.execute("UPDATE automations SET enabled=true, status='active', next_run_at=%s WHERE id=%s",
                   (nxt.isoformat() if nxt else None, automation_id))
        return {"ok": True, "status": "active"}
    if action == "run":
        return run_now(owner, automation_id, manual=True)
    raise HTTPException(status_code=400, detail="unsupported action")


@ROUTER.delete("/automations/{automation_id}")
async def api_delete(automation_id: str, request: Request):
    user = auth.require_user(request)
    get_automation(str(user["id"]), automation_id)
    db.execute("DELETE FROM automation_runs WHERE automation_id=%s", (automation_id,))
    db.execute("DELETE FROM automations WHERE id=%s", (automation_id,))
    return {"ok": True}


@ROUTER.get("/automations/{automation_id}/runs")
async def api_runs(automation_id: str, request: Request, limit: int = 30):
    user = auth.require_user(request)
    owner = str(user["id"])
    get_automation(owner, automation_id)
    rows = db.fetch_all(
        "SELECT id, status, summary, started_at, finished_at FROM automation_runs "
        "WHERE automation_id=%s AND owner_id=%s ORDER BY id DESC LIMIT %s",
        (automation_id, owner, max(1, min(limit, 100))))
    for row in rows:
        for key in ("started_at", "finished_at"):
            row[key] = row[key].isoformat() if row[key] else None
        row["id"] = int(row["id"])
    return {"runs": rows}


async def scheduler_loop() -> None:
    import asyncio

    await asyncio.sleep(45)
    while True:
        try:
            for row in due_automations():
                run_now(str(row["owner_id"]), str(row["id"]))
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(30)
