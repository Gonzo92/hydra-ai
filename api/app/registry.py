from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from .config import settings

STATUSES = {
    "FREE_VERIFIED",
    "FREE_UNVERIFIED",
    "REQUIRES_CONFIGURATION",
    "TEMPORARILY_UNAVAILABLE",
    "PAID_BLOCKED",
}

CAPABILITIES = {
    "auto",
    "code",
    "reasoning",
    "fast",
    "long-context",
    "vision",
    "json",
    "tools",
    "stt",
    "safety",
}

PROVENANCE = {
    "provider_reported",
    "user_verified_console",
    "official_documentation",
    "locally_estimated",
    "theoretical",
    "unknown",
}

PLANS = {"free", "paid", "trial", "unknown"}
OVERAGE = {"blocked", "billed", "unknown"}


@dataclass
class AccountPlan:
    """What the account is allowed to do, separate from catalog prices."""
    plan: str = "unknown"
    price_usd: float | None = None
    organization: str | None = None
    project: str | None = None
    billing_enabled: bool | None = None
    overage: str = "unknown"
    evidence: str = "unknown"
    verified_at: str | None = None
    expires_at: str | None = None
    notes: str = ""

    def problem(self, now: datetime | None = None) -> str | None:
        """Fail-closed validation. Returns None when the account is provably free."""
        now = now or datetime.now(timezone.utc)
        if self.plan != "free":
            return f"account_plan_{self.plan}"
        if self.billing_enabled is not False:
            return "billing_state_unknown_or_enabled"
        if self.overage != "blocked":
            return f"overage_{self.overage}"
        if self.evidence not in PROVENANCE:
            return "account_evidence_invalid"
        if self.evidence == "unknown":
            return "account_evidence_unknown"
        if not self.verified_at:
            return "account_not_verified"
        if self.expires_at:
            try:
                expiry = datetime.fromisoformat(self.expires_at.replace("Z", "+00:00"))
                if expiry.tzinfo is None:
                    expiry = expiry.replace(tzinfo=timezone.utc)
                if expiry < now:
                    return "account_verification_expired"
            except ValueError:
                return "account_expiry_unparseable"
        return None


@dataclass
class ModelEntry:
    id: str
    name: str
    capabilities: list[str] = field(default_factory=list)
    context: int | None = None
    tools: bool = False
    stream: bool = True
    vision: bool = False
    pricing_input_per_1m: float | None = None
    pricing_output_per_1m: float | None = None
    notes: str = ""
    limits: dict[str, int] = field(default_factory=dict)
    limits_source: str = "unknown"
    shared_group: str | None = None
    quality: int | None = None

    @property
    def pricing_known_zero(self) -> bool:
        return (
            self.pricing_input_per_1m is not None
            and self.pricing_output_per_1m is not None
            and self.pricing_input_per_1m == 0
            and self.pricing_output_per_1m == 0
        )


@dataclass
class Provider:
    id: str
    name: str
    status: str
    base_url: str
    auth: str
    api_key_env: str | None
    api_key_header: str | None
    docs: str
    verified_at: str | None
    zero_cost_guaranteed: bool
    requires_payment_method: bool
    commercial_use: str
    limits: dict[str, Any] = field(default_factory=dict)
    models: list[ModelEntry] = field(default_factory=list)
    notes: str = ""
    synthetic: bool = False
    zero_cost_model_suffix: str | None = None
    extra_env_required: list[str] = field(default_factory=list)
    account: AccountPlan | None = None
    quota_relationship: str = "unknown"
    effective_cost: str = "unknown"  # zero | unknown | nonzero

    @property
    def needs_key(self) -> bool:
        return self.auth != "none"


@dataclass
class Candidate:
    provider: Provider
    model: ModelEntry

    @property
    def litellm_model(self) -> str:
        return f"{self.provider.id}/{self.model.id}"

    @property
    def openai_model(self) -> str:
        return self.model.id


def _account(raw: Mapping[str, Any] | None) -> AccountPlan | None:
    if not raw:
        return None
    return AccountPlan(
        plan=raw.get("plan", "unknown"),
        price_usd=raw.get("price_usd"),
        organization=raw.get("organization"),
        project=raw.get("project"),
        billing_enabled=raw.get("billing_enabled"),
        overage=raw.get("overage", "unknown"),
        evidence=raw.get("evidence", "unknown"),
        verified_at=raw.get("verified_at"),
        expires_at=raw.get("expires_at"),
        notes=raw.get("notes", ""),
    )


def _load(path) -> list[Provider]:
    import yaml

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: list[Provider] = []
    for p in raw.get("providers", []):
        if p.get("status") not in STATUSES:
            raise ValueError(f"invalid status for provider {p.get('id')}: {p.get('status')}")
        models = []
        for m in p.get("models", []):
            limits = {k: int(v) for k, v in (m.get("limits") or {}).items() if v is not None}
            models.append(
                ModelEntry(
                    id=m["id"],
                    name=m.get("name", m["id"]),
                    capabilities=list(m.get("capabilities", [])),
                    context=m.get("context"),
                    tools=bool(m.get("tools", False)),
                    stream=bool(m.get("stream", True)),
                    vision=bool(m.get("vision", False)),
                    pricing_input_per_1m=m.get("pricing_input_per_1m"),
                    pricing_output_per_1m=m.get("pricing_output_per_1m"),
                    notes=m.get("notes", ""),
                    limits=limits,
                    limits_source=m.get("limits_source", "unknown"),
                    shared_group=m.get("shared_group"),
                    quality=m.get("quality"),
                )
            )
        out.append(
            Provider(
                id=p["id"],
                name=p.get("name", p["id"]),
                status=p["status"],
                base_url=p["base_url"],
                auth=p.get("auth", "bearer"),
                api_key_env=p.get("api_key_env"),
                api_key_header=p.get("api_key_header"),
                docs=p.get("docs", ""),
                verified_at=p.get("verified_at"),
                zero_cost_guaranteed=bool(p.get("zero_cost_guaranteed", False)),
                requires_payment_method=bool(p.get("requires_payment_method", True)),
                commercial_use=p.get("commercial_use", "unknown"),
                limits=p.get("limits", {}) or {},
                models=models,
                notes=p.get("notes", ""),
                synthetic=bool(p.get("synthetic", False)),
                zero_cost_model_suffix=p.get("zero_cost_model_suffix"),
                extra_env_required=list(p.get("extra_env_required", []) or []),
                account=_account(p.get("account")),
                quota_relationship=p.get("quota_relationship", "unknown"),
                effective_cost=p.get("effective_cost", "unknown"),
            )
        )
    return out


class Registry:
    def __init__(self, path=None) -> None:
        self.path = path or settings.registry_path
        self.providers: list[Provider] = []
        self.loaded_at: datetime | None = None

    def load(self) -> None:
        self.providers = _load(self.path)
        self.loaded_at = datetime.now(timezone.utc)

    def by_id(self, provider_id: str) -> Provider | None:
        return next((p for p in self.providers if p.id == provider_id), None)

    def key_available(self, provider: Provider, db_key: str | None = None) -> bool:
        if any(not os.getenv(name) for name in provider.extra_env_required):
            return False
        if not provider.needs_key:
            return True
        if db_key:
            return True
        if provider.api_key_env and os.getenv(provider.api_key_env):
            return True
        return False

    def effective_cost(self, provider: Provider, model: ModelEntry) -> tuple[bool, str]:
        """Account-aware cost verdict. Catalog price is never rewritten."""
        if model.pricing_known_zero:
            return True, "catalog_zero"
        account = provider.account
        if account is None:
            return False, "pricing_unknown"
        problem = account.problem()
        if problem:
            return False, problem
        # Free plan, billing off, overage blocked: the provider cannot charge.
        if account.plan == "free" and account.billing_enabled is False and account.overage == "blocked":
            return True, "account_free_no_billing"
        return False, "pricing_unknown"

    def eligibility(
        self,
        provider: Provider,
        model: ModelEntry,
        *,
        db_key: str | None = None,
        enabled: bool = True,
        cooldown: bool = False,
        model_cooldown: bool = False,
        alias: str = "auto",
        include_synthetic: bool = False,
        capability: str | None = None,
        exact: bool = False,
    ) -> tuple[bool, str]:
        if provider.synthetic and not include_synthetic:
            return False, "synthetic_excluded"
        if not enabled:
            return False, "disabled_in_dashboard"
        if provider.status != "FREE_VERIFIED":
            return False, f"status_{provider.status.lower()}"
        if provider.requires_payment_method:
            return False, "requires_payment_method"
        if provider.commercial_use == "restricted" and not settings.allow_restricted_terms:
            return False, "commercial_use_restricted"
        ok, reason = self.effective_cost(provider, model)
        if not ok:
            return False, reason
        if provider.zero_cost_model_suffix and not model.id.endswith(provider.zero_cost_model_suffix):
            return False, "not_a_zero_cost_model_id"
        if model_cooldown:
            return False, "model_cooldown"
        if cooldown:
            return False, "provider_cooldown"
        if not self.key_available(provider, db_key):
            return False, "missing_api_key"
        wanted = capability or alias
        if not exact and wanted and wanted not in model.capabilities:
            return False, f"capability_{wanted}_missing"
        return True, "ok"


registry = Registry()

ALIASES = [f"hydra-{c}" for c in CAPABILITIES]

_DURATION_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h|d)", re.IGNORECASE)
_UNIT_SECONDS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_duration(value: str | None) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return float(text)
    total = 0.0
    found = False
    for amount, unit in _DURATION_RE.findall(text):
        total += float(amount) * _UNIT_SECONDS[unit.lower()]
        found = True
    return total if found else None


def reset_to_datetime(value: str | Mapping | None, now: datetime | None = None) -> datetime | None:
    if value is None:
        return None
    now = now or datetime.now(timezone.utc)
    if isinstance(value, Mapping):
        value = value.get("seconds") or value.get("value")
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d{10,}", text):
        numeric = float(text)
        if numeric > 1e11:
            return datetime.fromtimestamp(numeric / 1000, tz=timezone.utc)
        if numeric > 1e9:
            return datetime.fromtimestamp(numeric, tz=timezone.utc)
    seconds = parse_duration(text)
    if seconds is not None:
        return now + timedelta(seconds=seconds)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
