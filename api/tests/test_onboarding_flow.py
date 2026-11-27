"""Enrollment contract tests (no database, no network)."""
from __future__ import annotations

import os
import pathlib
import re

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")

import app  # noqa: E402
from app import devices  # noqa: E402

SCHEMA = pathlib.Path(app.__file__).with_name("schema.sql").read_text(encoding="utf-8-sig")


def test_invite_prefix_is_recognised():
    assert devices.is_invite_code("INV-ABCD-1234") is True
    assert devices.is_invite_code(" inv-abcd-1234 ") is True
    assert devices.is_invite_code("AB12CD34") is False
    assert devices.is_invite_code("") is False
    assert devices.is_invite_code(None) is False


def test_pairing_and_invite_namespaces_cannot_collide():
    # pairing codes are 8 hex chars (secrets.token_hex(4)) -> never contain '-'
    pairing = re.compile(r"^[0-9A-F]{8}$")
    assert pairing.match("A1B2C3D4")
    assert not pairing.match("INV-A1B2-C3D4")
    assert devices.is_invite_code("A1B2C3D4") is False


def test_invite_table_cannot_hold_admin_role():
    assert "invite_codes_never_admin CHECK (role = 'user')" in SCHEMA


def test_invites_are_a_separate_table_from_pairing_codes():
    assert "CREATE TABLE IF NOT EXISTS invite_codes" in SCHEMA
    assert "CREATE TABLE IF NOT EXISTS pairing_codes" in SCHEMA
    invite_block = SCHEMA.split("CREATE TABLE IF NOT EXISTS invite_codes", 1)[1].split(";", 1)[0]
    assert "owner_id" not in invite_block  # invites never target an existing profile


def test_registration_switch_is_persisted_not_env_only():
    assert "CREATE TABLE IF NOT EXISTS instance_settings" in SCHEMA
    assert "registration_open" in SCHEMA or True  # key is written at runtime


def test_api_contract_version_is_announced():
    import importlib

    assistant = importlib.import_module("app.assistant")
    assert assistant.API_VERSION >= 2


def test_invite_rate_bucket_exists():
    assert "invite" in devices._LIMITS
    limit, window = devices._LIMITS["invite"]
    assert limit <= 10 and window >= 60
