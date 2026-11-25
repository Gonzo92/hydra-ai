"""Passwordless device identity.

A device credential is a random 32-byte token. Only its SHA-256 hash is stored.
The cookie is HttpOnly and Secure (over TLS). Device users are always standard
users: the administrator role requires the separate password session.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, Request, Response

from .db import db

DEVICE_COOKIE = "hydra_device"
DEVICE_MAX_AGE = 365 * 24 * 3600


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue(response: Response, device_id: str, token: str, secure: bool = False) -> None:
    response.set_cookie(
        DEVICE_COOKIE, f"{device_id}.{token}", max_age=DEVICE_MAX_AGE, httponly=True,
        samesite="lax", path="/", secure=secure,
    )


def clear(response: Response) -> None:
    response.delete_cookie(DEVICE_COOKIE, path="/")


def create_device(owner_id: str, label: str | None = None) -> tuple[str, str]:
    device_id = uuid.uuid4()
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO devices (id, owner_id, token_hash, label) VALUES (%s,%s,%s,%s)",
        (device_id, owner_id, _hash(token), (label or "")[:80]),
    )
    return str(device_id), token


def device_user(request: Request) -> dict | None:
    raw = request.cookies.get(DEVICE_COOKIE)
    if not raw or "." not in raw:
        return None
    device_id, token = raw.split(".", 1)
    try:
        uuid.UUID(device_id)
    except ValueError:
        return None
    row = db.fetch_one(
        "SELECT d.id AS device_id, d.revoked, d.label, u.id, u.username, u.display_name, u.role, "
        "u.enabled, u.session_version FROM devices d JOIN users u ON u.id = d.owner_id "
        "WHERE d.id = %s AND d.token_hash = %s",
        (device_id, _hash(token)),
    )
    if not row or row["revoked"] or not row["enabled"]:
        return None
    db.execute("UPDATE devices SET last_seen = now() WHERE id = %s", (device_id,))
    row["via"] = "device"
    return row


def revoke(owner_id: str, device_id: str) -> bool:
    try:
        uuid.UUID(device_id)
    except ValueError:
        return False
    row = db.fetch_one("SELECT id FROM devices WHERE id = %s AND owner_id = %s", (device_id, owner_id))
    if not row:
        return False
    db.execute("UPDATE devices SET revoked = true WHERE id = %s", (device_id,))
    return True


def list_devices(owner_id: str) -> list[dict]:
    rows = db.fetch_all(
        "SELECT id, label, created_at, last_seen, revoked FROM devices WHERE owner_id = %s "
        "ORDER BY created_at DESC", (owner_id,))
    for r in rows:
        r["id"] = str(r["id"])
        for k in ("created_at", "last_seen"):
            r[k] = r[k].isoformat() if r[k] else None
    return rows


# ------------------------------------------------------------------ enrollment


def new_pairing_code(owner_id: str, *, role: str = "user", ttl_minutes: int = 10) -> str:
    code = secrets.token_hex(4).upper()
    db.execute(
        "INSERT INTO pairing_codes (code, owner_id, role, expires_at) VALUES (%s,%s,%s, now() + %s * interval '1 minute')",
        (code, owner_id, role, ttl_minutes),
    )
    return code


def redeem_pairing_code(code: str) -> dict | None:
    code = (code or "").strip().upper()
    if not code:
        return None
    row = db.fetch_one(
        "SELECT * FROM pairing_codes WHERE code = %s AND used_at IS NULL AND expires_at > now()", (code,))
    if not row:
        return None
    db.execute("UPDATE pairing_codes SET used_at = now() WHERE code = %s", (code,))
    return row


_TRUSTED_PROXY = os.getenv("HYDRA_PROXY_TOKEN", "")


def client_ip(request: Request) -> str:
    """Only trust X-Real-IP when the caller proves it came through our nginx."""
    peer = request.client.host if request.client else ""
    if _TRUSTED_PROXY and request.headers.get("x-hydra-proxy", "") == _TRUSTED_PROXY:
        forwarded = (request.headers.get("x-real-ip") or peer).split(",")[0].strip()
        return forwarded or peer
    return peer


def enrollment_allowed(request: Request) -> bool:
    """Onboarding without a code is limited to private networks (LAN / tailnet)."""
    if os.getenv("HYDRA_ONBOARD_LAN", "true").strip().lower() not in {"1", "true", "yes", "on"}:
        return False
    try:
        import ipaddress
        ip = ipaddress.ip_address(client_ip(request))
    except Exception:  # noqa: BLE001
        return False
    if ip in ipaddress.ip_network("100.64.0.0/10"):
        # Tailscale CGNAT is not a household LAN: onboarding there needs a code.
        return False
    if ip.is_loopback:
        # tailscale serve connects to nginx from loopback; loopback is never a
        # household LAN, so onboarding there always requires a pairing code.
        return False
    if not ip.is_private:
        return False
    # Docker bridge ranges are never a user household network.
    for net in ("172.16.0.0/12", "10.0.0.0/8"):
        if ip in ipaddress.ip_network(net) and not ip.is_loopback:
            # allow only if the proxy header was validated (handled above by client_ip)
            return _TRUSTED_PROXY != "" and request.headers.get("x-hydra-proxy", "") == _TRUSTED_PROXY
    return True


# ------------------------------------------------------------------ rate limits

_BUCKETS: dict[str, list[float]] = {}
_LIMITS = {"onboard": (5, 900), "pair": (10, 900)}


def rate_limited(bucket: str, identity: str) -> bool:
    import time
    limit, window = _LIMITS.get(bucket, (10, 60))
    now = time.time()
    key = f"{bucket}:{identity}"
    hits = [t for t in _BUCKETS.get(key, []) if now - t < window]
    if len(hits) >= limit:
        _BUCKETS[key] = hits
        return True
    hits.append(now)
    _BUCKETS[key] = hits
    return False
