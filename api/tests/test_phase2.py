"""Unit tests for Phase 2 quota intelligence and policy rules.

Run inside the API image (no network, no database required):

    pip install pytest && python -m pytest -q tests
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")

from app import quota  # noqa: E402
from app.registry import (  # noqa: E402
    ModelEntry,
    Provider,
    Registry,
    parse_duration,
    reset_to_datetime,
)

NOW = datetime(2026, 11, 25, 12, 0, 0, tzinfo=timezone.utc)


# ------------------------------------------------------------------ durations


def test_parse_duration_units():
    assert parse_duration("1m30s") == 90
    assert parse_duration("500ms") == 0.5
    assert parse_duration("120") == 120
    assert parse_duration("2h") == 7200
    assert parse_duration("") is None
    assert parse_duration(None) is None


def test_reset_to_datetime_forms():
    assert reset_to_datetime("30s", NOW) == NOW + timedelta(seconds=30)
    epoch_ms = int((NOW + timedelta(seconds=60)).timestamp() * 1000)
    assert reset_to_datetime(str(epoch_ms), NOW) == NOW + timedelta(seconds=60)
    iso = (NOW + timedelta(minutes=5)).isoformat()
    assert reset_to_datetime(iso, NOW) == NOW + timedelta(minutes=5)
    assert reset_to_datetime("not-a-date", NOW) is None


# ------------------------------------------------------------------ headers


def test_silent_provider_yields_none():
    """No fabricated quota when the provider says nothing."""
    assert quota.parse_quota_headers({"content-type": "application/json"}, NOW) is None


def test_parses_openai_style_headers():
    parsed = quota.parse_quota_headers(
        {
            "x-ratelimit-limit-requests": "14400",
            "x-ratelimit-remaining-requests": "14399",
            "x-ratelimit-reset-requests": "1m30s",
            "x-ratelimit-limit-tokens": "6000",
            "x-ratelimit-remaining-tokens": "5980",
            "x-ratelimit-reset-tokens": "20s",
            "content-type": "application/json",
        },
        NOW,
    )
    assert parsed is not None
    assert parsed["source"] == "provider"
    assert parsed["requests_limit"] == 14400
    assert parsed["requests_remaining"] == 14399
    assert parsed["tokens_limit"] == 6000
    assert parsed["tokens_remaining"] == 5980
    assert parsed["requests_reset_at"] == (NOW + timedelta(seconds=90)).isoformat()
    assert parsed["tokens_reset_at"] == (NOW + timedelta(seconds=20)).isoformat()


def test_retry_after_only():
    parsed = quota.parse_quota_headers({"Retry-After": "45"}, NOW)
    assert parsed is not None
    assert parsed["retry_after_seconds"] == 45.0
    assert parsed["requests_limit"] is None
    assert parsed["requests_remaining"] is None


def test_missing_fields_stay_none():
    parsed = quota.parse_quota_headers({"x-ratelimit-limit-requests": "10"}, NOW)
    assert parsed["requests_limit"] == 10
    assert parsed["requests_remaining"] is None
    assert parsed["tokens_limit"] is None
    assert parsed["requests_reset_at"] is None


def test_confidence_mapping():
    assert quota.confidence("provider") == "high"
    assert quota.confidence("estimated") == "medium"
    assert quota.confidence("unknown") == "none"
    assert quota.confidence("garbage") == "none"


# ------------------------------------------------------------------ policy


def _provider(**kw) -> Provider:
    base = dict(
        id="p",
        name="P",
        status="FREE_VERIFIED",
        base_url="https://example.test/v1",
        auth="none",
        api_key_env=None,
        api_key_header=None,
        docs="",
        verified_at="2026-11-25",
        zero_cost_guaranteed=True,
        requires_payment_method=False,
        commercial_use="allowed",
    )
    base.update(kw)
    return Provider(**base)


def _model(**kw) -> ModelEntry:
    base = dict(id="m", name="M", pricing_input_per_1m=0.0, pricing_output_per_1m=0.0)
    base.update(kw)
    return ModelEntry(**base)


def test_synthetic_excluded_by_default():
    reg = Registry()
    provider = _provider(synthetic=True)
    ok, reason = reg.eligibility(provider, _model())
    assert ok is False and reason == "synthetic_excluded"
    ok, reason = reg.eligibility(provider, _model(), include_synthetic=True)
    assert ok is True and reason == "ok"


def test_openrouter_suffix_rule():
    reg = Registry()
    provider = _provider(id="openrouter", zero_cost_model_suffix=":free")
    ok, reason = reg.eligibility(provider, _model(id="meta-llama/llama-3-8b"))
    assert ok is False and reason == "not_a_zero_cost_model_id"
    ok, reason = reg.eligibility(provider, _model(id="meta-llama/llama-3-8b:free"))
    assert ok is True and reason == "ok"


def test_unknown_pricing_blocked():
    reg = Registry()
    ok, reason = reg.eligibility(_provider(), _model(pricing_input_per_1m=None))
    assert ok is False and reason == "pricing_unknown"


def test_paid_and_payment_method_blocked():
    reg = Registry()
    ok, reason = reg.eligibility(_provider(status="PAID_BLOCKED"), _model())
    assert ok is False and reason == "status_paid_blocked"
    ok, reason = reg.eligibility(_provider(requires_payment_method=True), _model())
    assert ok is False and reason == "requires_payment_method"


def test_extra_env_required():
    reg = Registry()
    provider = _provider(api_key_env="NOPE_NOT_SET", extra_env_required=["ALSO_NOT_SET"])
    assert reg.key_available(provider, db_key="db-key") is False
