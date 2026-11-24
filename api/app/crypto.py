from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken

from .config import settings

_fernet: Fernet | None = None
if settings.secret_key:
    try:
        _fernet = Fernet(settings.secret_key.encode())
    except (ValueError, TypeError):
        _fernet = None


def available() -> bool:
    return _fernet is not None


def encrypt(plaintext: str) -> str:
    if _fernet is None:
        raise RuntimeError("HYDRA_SECRET_KEY is missing or invalid")
    return _fernet.encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    if _fernet is None:
        raise RuntimeError("HYDRA_SECRET_KEY is missing or invalid")
    try:
        return _fernet.decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("stored credential cannot be decrypted with current key") from exc


def provider_key(provider_id: str, api_key_env: str | None, db_fetch) -> str | None:
    """DB-stored key wins over environment, so the dashboard is authoritative."""
    row = db_fetch(provider_id)
    if row:
        try:
            return decrypt(row["ciphertext"])
        except Exception:
            pass
    if api_key_env:
        return os.getenv(api_key_env) or None
    return None
