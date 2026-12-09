"""Self-hosted Web Push (VAPID) + persistent notification history.

No AI inference is involved. Passwords, tokens and conversation content are
never placed into a notification body.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone

from .db import db

_lock = threading.Lock()
_vapid = {"private": os.getenv("VAPID_PRIVATE_KEY", ""), "public": os.getenv("VAPID_PUBLIC_KEY", ""),
          "subject": os.getenv("VAPID_SUBJECT", "mailto:admin@hydra.local")}

KINDS = {
    "reminder": "Przypomnienie",
    "task_completed": "Zadanie zakończone",
    "task_failed": "Zadanie nie powiodło się",
    "task_approval": "Zadanie wymaga zgody",
    "task_started": "Zadanie rozpoczęte",
    "quota_exhausted": "Wyczerpano darmową kwotę",
    "quota_restored": "Kwota znów dostępna",
    "provider_failure": "Awaria providera",
    "research_ready": "Raport gotowy",
}

DEFAULT_PREFS = {k: True for k in KINDS}


def available() -> bool:
    return bool(_vapid["private"] and _vapid["public"])


def public_key() -> str | None:
    return _vapid["public"] or None


def _prefs(owner: str) -> dict:
    row = db.fetch_one("SELECT value FROM user_preferences WHERE owner_id = %s AND key = 'notifications'", (owner,))
    prefs = dict(DEFAULT_PREFS)
    if row and isinstance(row["value"], dict):
        for k, v in row["value"].items():
            if k in prefs:
                prefs[k] = bool(v)
    return prefs


def _quiet_hours(owner: str) -> bool:
    row = db.fetch_one("SELECT value FROM user_preferences WHERE owner_id = %s AND key = 'quiet_hours'", (owner,))
    if not row or not isinstance(row["value"], dict):
        return False
    start = int(row["value"].get("start", -1)); end = int(row["value"].get("end", -1))
    if not (0 <= start <= 23 and 0 <= end <= 23) or start == end:
        return False
    hour = datetime.now().hour
    return start < end and start <= hour < end or start > end and (hour >= start or hour < end)


def notify(owner: str, kind: str, title: str, body: str, *, url: str | None = None,
           ref: str | None = None, respect_quiet: bool = True) -> dict:
    """Store the notification and best-effort push it. Never raises."""
    if kind not in KINDS:
        return {"ok": False, "reason": "unknown_kind"}
    if not _prefs(owner).get(kind, True):
        return {"ok": False, "reason": "disabled_by_preference"}
    if respect_quiet and _quiet_hours(owner):
        return {"ok": False, "reason": "quiet_hours"}

    try:
        row = db.fetch_one(
            "INSERT INTO notifications (owner_id, kind, title, body, url, ref) "
            "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (owner, kind, title[:120], body[:400], url, ref),
        )
    except Exception:
        return {"ok": False, "reason": "duplicate"}

    delivered = 0
    if available():
        subs = db.fetch_all("SELECT * FROM push_subscriptions WHERE owner_id = %s", (owner,))
        payload = json.dumps({"title": title[:120], "body": body[:300], "url": url or "/app/", "kind": kind,
                              "id": int(row["id"])})
        for sub in subs:
            if _push(sub, payload):
                delivered += 1
    db.execute("UPDATE notifications SET delivered = %s WHERE id = %s", (delivered, row["id"]))
    return {"ok": True, "id": int(row["id"]), "delivered": delivered, "subscriptions": delivered}


def _push(sub: dict, payload: str) -> bool:
    try:
        from pywebpush import WebPushException, webpush
    except Exception:
        return False
    try:
        webpush(
            subscription_info={"endpoint": sub["endpoint"],
                               "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
            data=payload,
            vapid_private_key=_vapid["private"],
            vapid_claims={"sub": _vapid["subject"]},
            timeout=10,
        )
        db.execute("UPDATE push_subscriptions SET last_ok = now(), failures = 0 WHERE id = %s", (sub["id"],))
        return True
    except Exception as exc:  # noqa: BLE001
        code = getattr(getattr(exc, "response", None), "status_code", None)
        if code in (404, 410):
            db.execute("DELETE FROM push_subscriptions WHERE id = %s", (sub["id"],))
        else:
            db.execute("UPDATE push_subscriptions SET failures = failures + 1 WHERE id = %s", (sub["id"],))
            if int(sub.get("failures") or 0) >= 4:
                db.execute("DELETE FROM push_subscriptions WHERE id = %s", (sub["id"],))
        return False


def add_subscription(owner: str, sub: dict, user_agent: str | None) -> bool:
    endpoint = sub.get("endpoint")
    keys = sub.get("keys") or {}
    if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
        return False
    db.execute(
        "INSERT INTO push_subscriptions (owner_id, endpoint, p256dh, auth, user_agent) "
        "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (endpoint) DO UPDATE SET owner_id = EXCLUDED.owner_id, "
        "p256dh = EXCLUDED.p256dh, auth = EXCLUDED.auth, failures = 0",
        (owner, endpoint, keys["p256dh"], keys["auth"], (user_agent or "")[:200]),
    )
    return True


def remove_subscription(owner: str, endpoint: str) -> None:
    db.execute("DELETE FROM push_subscriptions WHERE owner_id = %s AND endpoint = %s", (owner, endpoint))
