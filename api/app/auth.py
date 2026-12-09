from __future__ import annotations

import hmac
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from . import devices
from .config import settings
from .db import db

COOKIE = "hydra_session"
SESSION_MAX_AGE = 12 * 3600

_serializer = URLSafeTimedSerializer(settings.session_secret or "insecure-dev", salt="hydra-session")
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, Exception):
        return False


# ------------------------------------------------------------------ bootstrap


def ensure_admin() -> dict:
    """Make sure an admin account exists and adopt all pre-5.1 data."""
    row = db.fetch_one("SELECT * FROM users WHERE role = 'admin' ORDER BY created_at LIMIT 1")
    if row is not None:
        _adopt_orphans(row["id"])
        return row

    legacy_hash = db.get_config("admin_hash")
    password = settings.admin_password
    if not legacy_hash:
        if not password:
            raise RuntimeError("no admin hash and no HYDRA_ADMIN_PASSWORD to bootstrap from")
        legacy_hash = hash_password(password)
        db.set_config("admin_hash", legacy_hash)

    user_id = uuid.uuid4()
    db.execute(
        "INSERT INTO users (id, username, display_name, password_hash, role) "
        "VALUES (%s, 'admin', 'Administrator', %s, 'admin')",
        (user_id, legacy_hash),
    )
    _adopt_orphans(user_id)
    return db.fetch_one("SELECT * FROM users WHERE id = %s", (user_id,))


def _adopt_orphans(owner_id) -> None:
    """Existing Phase 5 data belongs to the first admin. Idempotent."""
    db.execute("UPDATE conversations SET owner_id = %s WHERE owner_id IS NULL", (owner_id,))
    db.execute("UPDATE memories SET owner_id = %s WHERE owner_id IS NULL", (owner_id,))
    db.execute("UPDATE task_queue SET owner_id = %s WHERE owner_id IS NULL", (owner_id,))
    legacy = db.fetch_all("SELECT key, value FROM preferences")
    for pref in legacy:
        db.execute(
            "INSERT INTO user_preferences (owner_id, key, value) VALUES (%s, %s, %s) "
            "ON CONFLICT (owner_id, key) DO NOTHING",
            (owner_id, pref["key"], pref["value"]),
        )


# ------------------------------------------------------------------ sessions


def issue_session(response: Response, user: dict, secure: bool = False) -> None:
    token = _serializer.dumps({"uid": str(user["id"]), "u": user["username"], "r": user["role"],
                               "sv": int(user.get("session_version") or 0)})
    response.set_cookie(
        COOKIE, token, max_age=SESSION_MAX_AGE, httponly=True, samesite="lax", path="/",
    )


def clear_session(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


def session_payload(request: Request) -> dict | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    try:
        return _serializer.loads(token, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None


def current_user(request: Request) -> dict | None:
    payload = session_payload(request)
    if not payload or not payload.get("uid"):
        return None
    row = db.fetch_one(
        "SELECT id, username, display_name, role, enabled, session_version FROM users WHERE id = %s",
        (payload["uid"],),
    )
    if not row or not row.get("enabled"):
        return None
    if int(payload.get("sv") or 0) != int(row.get("session_version") or 0):
        return None
    return row


def require_user(request: Request) -> dict:
    """Password session first, then a valid device credential."""
    user = current_user(request)
    if user:
        user["via"] = "session"
        return user
    device = devices.device_user(request)
    if device:
        return device
    raise HTTPException(status_code=401, detail="authentication required")


def require_admin(request: Request) -> dict:
    """Administrator access always requires the password session, never a device."""
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="administrator password session required")
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="administrator role required")
    return user


# ------------------------------------------------------------------ api keys


def require_api_key(request: Request) -> None:
    expected = settings.api_key
    if not expected:
        raise HTTPException(status_code=503, detail="HYDRA_API_KEY is not configured on the server")
    provided = ""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        provided = auth[7:].strip()
    if not provided:
        provided = request.headers.get("x-api-key", "").strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="invalid API key",
                            headers={"WWW-Authenticate": "Bearer"})


def require_usage_key(request: Request) -> str:
    candidates = [k for k in (settings.usage_key, settings.api_key) if k]
    if not candidates:
        raise HTTPException(status_code=503, detail="no usage key configured on the server")
    provided = ""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        provided = auth[7:].strip()
    if not provided:
        provided = request.headers.get("x-api-key", "").strip()
    if provided and any(hmac.compare_digest(provided, expected) for expected in candidates):
        if settings.usage_key and hmac.compare_digest(provided, settings.usage_key):
            return "usage"
        return "api"
    raise HTTPException(status_code=401, detail="invalid usage key",
                        headers={"WWW-Authenticate": "Bearer"})


# ------------------------------------------------------------------ legacy helpers


def admin_hash() -> str | None:
    """Kept for the dashboard settings page."""
    row = db.fetch_one("SELECT password_hash FROM users WHERE role = 'admin' ORDER BY created_at LIMIT 1")
    return row["password_hash"] if row else db.get_config("admin_hash")


def set_admin_password(password: str) -> None:
    db.execute(
        "UPDATE users SET password_hash = %s WHERE role = 'admin'", (hash_password(password),)
    )
    db.set_config("admin_hash", hash_password(password))

def bump_session_version(user_id) -> None:
    """Invalidate every existing cookie for this account (password rotation, logout-all)."""
    db.execute("UPDATE users SET session_version = session_version + 1 WHERE id = %s", (user_id,))