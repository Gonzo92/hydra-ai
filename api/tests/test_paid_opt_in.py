"""Tests for the explicit paid-provider opt-in.

Run inside the API image (no network, no database required):

    pip install pytest && python -m pytest -q tests
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")

from app import orchestrator  # noqa: E402
from app.config import settings  # noqa: E402
from app.registry import (  # noqa: E402
    Candidate,
    ModelEntry,
    Provider,
    Registry,
)


@pytest.fixture
def opt_in():
    """Settings is frozen, so flip the switch with object.__setattr__."""
    old = settings.strict_zero_cost
    object.__setattr__(settings, "strict_zero_cost", False)
    try:
        yield
    finally:
        object.__setattr__(settings, "strict_zero_cost", old)


def _provider(**kw) -> Provider:
    base = dict(
        id="paidco",
        name="PaidCo",
        status="PAID",
        base_url="https://paid.example.test/v1",
        auth="none",
        api_key_env=None,
        api_key_header=None,
        docs="",
        verified_at=None,
        zero_cost_guaranteed=False,
        requires_payment_method=True,
        commercial_use="allowed",
        extra_env_required=[],
    )
    base.update(kw)
    return Provider(**base)


def _model(**kw) -> ModelEntry:
    base = dict(
        id="big-model",
        name="Big Model",
        pricing_input_per_1m=0.60,
        pricing_output_per_1m=2.40,
        capabilities=["auto", "paid"],
    )
    base.update(kw)
    return ModelEntry(**base)


# ------------------------------------------------------------------ policy gate


def test_paid_is_refused_by_default():
    """HYDRA_STRICT_ZERO_COST=true refuses PAID even when pinned."""
    reg = Registry()
    ok, reason = reg.eligibility(_provider(), _model(), paid_request=True, exact=True)
    assert ok is False and reason == "status_paid"


def test_paid_needs_explicit_request(opt_in):
    reg = Registry()
    ok, reason = reg.eligibility(_provider(), _model(), paid_request=False)
    assert ok is False and reason == "paid_requires_explicit_request"
    ok, reason = reg.eligibility(_provider(), _model(), paid_request=True, exact=True)
    assert ok is True and reason == "ok"


def test_paid_unknown_pricing_refused_even_when_opted_in(opt_in):
    reg = Registry()
    ok, reason = reg.eligibility(
        _provider(), _model(pricing_input_per_1m=None), paid_request=True, exact=True)
    assert ok is False and reason == "paid_pricing_unknown"
    ok, reason = reg.eligibility(
        _provider(), _model(pricing_output_per_1m=None), paid_request=True, exact=True)
    assert ok is False and reason == "paid_pricing_unknown"


def test_paid_zero_pricing_refused_even_when_opted_in(opt_in):
    reg = Registry()
    ok, reason = reg.eligibility(
        _provider(), _model(pricing_input_per_1m=0.0), paid_request=True, exact=True)
    assert ok is False and reason == "paid_pricing_not_positive"
    ok, reason = reg.eligibility(
        _provider(), _model(pricing_output_per_1m=-1.0), paid_request=True, exact=True)
    assert ok is False and reason == "paid_pricing_not_positive"


def test_paid_disabled_or_without_key_refused(opt_in):
    reg = Registry()
    ok, reason = reg.eligibility(_provider(), _model(), paid_request=True, exact=True, enabled=False)
    assert ok is False and reason == "disabled_in_dashboard"
    needs_key = _provider(auth="bearer", api_key_env="PAID_TEST_KEY_NOT_SET")
    ok, reason = reg.eligibility(needs_key, _model(), paid_request=True, exact=True)
    assert ok is False and reason == "missing_api_key"
    ok, reason = reg.eligibility(needs_key, _model(), paid_request=True, exact=True, db_key="stored")
    assert ok is True and reason == "ok"


def test_paid_alias_requires_paid_capability(opt_in):
    reg = Registry()
    ok, reason = reg.eligibility(_provider(), _model(capabilities=["auto"]), alias="paid",
                                 paid_request=True)
    assert ok is False and reason == "capability_paid_missing"
    ok, reason = reg.eligibility(_provider(), _model(), alias="paid", paid_request=True)
    assert ok is True and reason == "ok"


def test_free_rules_unchanged_with_opt_in(opt_in):
    """Turning the switch off must not loosen the free-tier gate."""
    reg = Registry()
    free = _provider(id="free", status="FREE_VERIFIED", requires_payment_method=False)
    ok, reason = reg.eligibility(free, _model(pricing_input_per_1m=None))
    assert ok is False and reason == "pricing_unknown"
    ok, reason = reg.eligibility(free, _model(pricing_input_per_1m=1.0, pricing_output_per_1m=1.0))
    assert ok is False and reason == "pricing_unknown"


# ------------------------------------------------------------------ routing


def _fake_registry(providers: list[Provider]) -> Registry:
    reg = Registry()
    reg.providers = providers
    reg.loaded_at = datetime.now(timezone.utc)
    return reg


@pytest.fixture
def routing(opt_in, monkeypatch):
    providers = [_provider(models=[_model()])]
    reg = _fake_registry(providers)
    monkeypatch.setattr(orchestrator, "registry", reg)
    monkeypatch.setattr(orchestrator, "provider_state", lambda: {})
    monkeypatch.setattr(orchestrator, "model_state", lambda: {})
    monkeypatch.setattr(orchestrator.quota, "counter_utilisation", lambda p, m: {"headroom": 1.0})
    return reg


def test_hydra_auto_never_selects_paid(routing):
    ok, rejected = orchestrator.candidates_for("auto")
    assert ok == []
    assert any(r["reason"] == "paid_requires_explicit_request" for r in rejected)


def test_hydra_paid_alias_selects_paid(routing):
    ok, _ = orchestrator.candidates_for("paid")
    assert [c.model.id for c in ok] == ["big-model"]


def test_pinned_paid_model_is_selected(routing):
    ok, _ = orchestrator.candidates_for("auto", only="paidco/big-model")
    assert [c.model.id for c in ok] == ["big-model"]


def test_unpinned_background_never_uses_paid(routing):
    ok, rejected = orchestrator.candidates_for("auto", priority="background")
    assert ok == []
    assert all(r["reason"] != "ok" for r in rejected)
    ok, _ = orchestrator.candidates_for("paid", priority="background")
    assert ok == []


def test_pinned_background_may_use_paid(routing):
    ok, _ = orchestrator.candidates_for("auto", only="paidco/big-model", priority="background")
    assert [c.model.id for c in ok] == ["big-model"]


def test_strict_mode_hides_paid_from_routing(monkeypatch):
    providers = [_provider(models=[_model()])]
    monkeypatch.setattr(orchestrator, "registry", _fake_registry(providers))
    monkeypatch.setattr(orchestrator, "provider_state", lambda: {})
    monkeypatch.setattr(orchestrator, "model_state", lambda: {})
    monkeypatch.setattr(orchestrator.quota, "counter_utilisation", lambda p, m: {"headroom": 1.0})
    ok, _ = orchestrator.candidates_for("auto", only="paidco/big-model")
    assert ok == []


def test_resolve_alias_forms():
    assert orchestrator.resolve_alias("hydra-auto") == ("auto", None)
    assert orchestrator.resolve_alias("hydra-paid") == ("paid", None)
    assert orchestrator.resolve_alias("paidco/big-model") == ("auto", "paidco/big-model")


# ------------------------------------------------------------------ cost


def test_cost_uses_prices_per_million():
    model = _model()
    assert model.cost_usd(1_000_000, 1_000_000) == pytest.approx(3.0)
    assert model.cost_usd(1000, 500) == pytest.approx(0.0018)
    assert model.cost_usd(None, 500) is None
    assert _model(pricing_input_per_1m=None).cost_usd(10, 10) is None


def test_paid_cost_only_from_provider_usage():
    cand = Candidate(provider=_provider(), model=_model())
    usage = {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500}
    assert orchestrator._paid_cost(cand, usage, "provider") == pytest.approx(0.0018)
    assert orchestrator._paid_cost(cand, usage, "estimated") is None
    free = Candidate(provider=_provider(status="FREE_VERIFIED"), model=_model())
    assert orchestrator._paid_cost(free, usage, "provider") is None
