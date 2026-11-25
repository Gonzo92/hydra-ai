from __future__ import annotations

import hmac

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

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


def admin_hash() -> str | None:
    stored = db.get_config("admin_hash")
    if stored:
        return stored
    if settings.admin_password:
        generated = hash_password(settings.admin_password)
        db.set_config("admin_hash", generated)
        return generated
    return None


def set_admin_password(password: str) -> None:
    db.set_config("admin_hash", hash_password(password))


def issue_session(response: Response, user: str = "admin") -> None:
    token = _serializer.dumps({"u": user})
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_session(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


def session_user(request: Request) -> str | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    try:
        data = _serializer.loads(token, max_age=SESSION_MAX_AGE)
        return data.get("u")
    except (BadSignature, SignatureExpired):
        return None


def require_admin(request: Request) -> str:
    user = session_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="authentication required")
    return user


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
        raise HTTPException(
            status_code=401,
            detail="invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_usage_key(request: Request) -> str:
    """Read-only scope for automation (n8n). Accepts the dedicated usage key or the full API key."""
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
    raise HTTPException(
        status_code=401,
        detail="invalid usage key",
        headers={"WWW-Authenticate": "Bearer"},
    )
