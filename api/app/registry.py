from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from .config import settings

STATUSES = {
    "FREE_VERIFIED",
    "FREE_UNVERIFIED",
    "REQUIRES_CONFIGURATION",
    "TEMPORARILY_UNAVAILABLE",
    "PAID_BLOCKED",
    # Explicitly paid: charged per token. Refused while HYDRA_STRICT_ZERO_COST
    # is true (the default); with it false, only an explicit model pin or the
    # hydra-paid alias may select these models. Never hydra-auto, never fallback.
    "PAID",
    # Own hardware (Ollama, LM Studio, llama.cpp). No cloud account, no price,
    # no verification date to expire: the cost is your electricity bill.
    "LOCAL",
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
    # Marks models a paid provider may serve through the explicit hydra-paid
    # alias. hydra-auto never matches this capability.
    "paid",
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

    @property
    def paid_pricing_known(self) -> bool:
        """True only when both per-token prices are present and positive."""
        return (
            self.pricing_input_per_1m is not None
            and self.pricing_output_per_1m is not None
            and self.pricing_input_per_1m > 0
            and self.pricing_output_per_1m > 0
        )

    def cost_usd(self, prompt_tokens: int | None, completion_tokens: int | None) -> float | None:
        """Estimated charge for one call, or None when it cannot be proven.

        Prices are catalog USD per 1M tokens. Provider-reported token usage is
        the caller's responsibility; this method only does the arithmetic.
        """
        if prompt_tokens is None or completion_tokens is None:
            return None
        if self.pricing_input_per_1m is None or self.pricing_output_per_1m is None:
            return None
        return round(
            (int(prompt_tokens) / 1_000_000) * float(self.pricing_input_per_1m)
            + (int(completion_tokens) / 1_000_000) * float(self.pricing_output_per_1m),
            6,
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

    @property
    def is_local(self) -> bool:
        """True for a provider running on the household's own hardware."""
        return self.status == "LOCAL"

    @property
    def is_paid(self) -> bool:
        """True only for a provider explicitly marked paid (charged per token)."""
        return self.status == "PAID"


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


def _build_provider(p: Mapping[str, Any]) -> Provider:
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
    return Provider(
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


def _local_dict(raw: Mapping[str, Any]) -> dict[str, Any] | None:
    """Turn the small editable local.yaml into a registry provider."""
    if not isinstance(raw, Mapping):
        raise ValueError("local.yaml root must be a mapping")
    p = raw.get("provider")
    if p is None:
        p = {}
    if not isinstance(p, Mapping):
        raise ValueError("local.yaml 'provider' must be a mapping")
    base_url = str(p.get("base_url") or "").strip().rstrip("/")
    model_id = str(p.get("model") or "").strip()
    if not base_url or not model_id:
        return None
    if not re.match(r"^https?://[^\s/]+", base_url):
        raise ValueError(f"base_url is not an http(s) URL: {base_url!r}")
    if not base_url.endswith("/v1"):
        raise ValueError(f"base_url must end with /v1: {base_url!r}")
    caps = [c for c in (p.get("capabilities") or ["auto"]) if c in CAPABILITIES] or ["auto"]
    auth = p.get("auth") or ("bearer" if p.get("api_key_env") else "none")
    return {
        "id": p.get("id") or "local",
        "name": p.get("name") or "Lokalny (własny sprzęt)",
        "status": "LOCAL",
        "base_url": base_url,
        "auth": auth,
        "api_key_env": p.get("api_key_env"),
        "api_key_header": p.get("api_key_header"),
        "docs": p.get("docs", "docs/LOCAL-PROVIDER.md"),
        "verified_at": None,
        "zero_cost_guaranteed": True,
        "requires_payment_method": False,
        "commercial_use": "allowed",
        "effective_cost": "zero",
        "limits": {"note": "Własny sprzęt — bez limitu dostawcy i bez opłaty za token."},
        "notes": "Skierowany ręcznie w local.yaml; nie podlega weryfikacji darmowości.",
        "models": [{
            "id": model_id,
            "name": p.get("model_name") or model_id,
            "capabilities": caps,
            "context": int(p.get("context") or 8192),
            "tools": bool(p.get("tools", "tools" in caps)),
            "vision": bool(p.get("vision", "vision" in caps)),
            "stream": bool(p.get("stream", True)),
            "pricing_input_per_1m": 0.0,
            "pricing_output_per_1m": 0.0,
        }],
    }


def _enabled(value: Any, path) -> bool:
    """Parse the local.yaml switch. Quoted \"false\" must not enable the provider."""
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"0", "false", "no", "off"}:
            return False
        if text in {"1", "true", "yes", "on"}:
            return True
        if text:
            warnings.warn(
                f"local provider file {path}: enabled={value!r} interpreted as true "
                "(use true/false)"
            )
            return True
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if value is None:
        return False
    warnings.warn(
        f"local provider file {path}: enabled={value!r} interpreted as {bool(value)} "
        "(use true/false)"
    )
    return bool(value)


def _load_local(path) -> list[Provider]:
    """Read the optional local-model file. Disabled or malformed: no provider."""
    import yaml

    if not path or not Path(path).exists():
        return []
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8-sig")) or {}
    except Exception as exc:  # noqa: BLE001 - a broken local file must not stop HYDRA
        warnings.warn(f"local provider file {path} is not valid YAML: {exc}")
        return []
    if not isinstance(raw, Mapping):
        warnings.warn(
            f"local provider file {path} must be a YAML mapping with 'enabled' and "
            "'provider'; the local provider is ignored"
        )
        return []
    if not _enabled(raw.get("enabled"), path):
        return []
    try:
        data = _local_dict(raw)
    except (AttributeError, TypeError, ValueError) as exc:
        warnings.warn(f"local provider file {path} is enabled but invalid: {exc}")
        return []
    if data is None:
        warnings.warn(
            f"local provider file {path} is enabled but base_url/model is missing; "
            "the local provider is ignored"
        )
        return []
    try:
        return [_build_provider(data)]
    except (KeyError, TypeError, ValueError) as exc:
        warnings.warn(f"local provider file {path} is enabled but invalid: {exc}")
        return []


def _load(path) -> list[Provider]:
    import yaml

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: list[Provider] = []
    for p in raw.get("providers", []):
        out.append(_build_provider(p))
    return out


class Registry:
    def __init__(self, path=None, local_path=None) -> None:
        self.path = path or settings.registry_path
        self.local_path = local_path or settings.local_registry_path
        self.providers: list[Provider] = []
        self.loaded_at: datetime | None = None

    def _resolved_local_path(self) -> Path:
        """Prefer the configured file; on a dev checkout fall back to repo/registry."""
        path = Path(self.local_path) if self.local_path else Path("/app/registry/local.yaml")
        if path.exists():
            return path
        if str(path).replace("\\", "/") == "/app/registry/local.yaml":
            fallback = Path(__file__).resolve().parents[2] / "registry" / "local.yaml"
            if fallback.exists():
                return fallback
        return path

    def load(self) -> None:
        providers = _load(self.path)
        known = {p.id for p in providers}
        for local in _load_local(self._resolved_local_path()):
            if local.id in known:
                warnings.warn(
                    f"local provider id {local.id!r} collides with a cloud provider; "
                    "the local entry is ignored"
                )
                continue
            providers.append(local)
            known.add(local.id)
        self.providers = providers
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
        if provider.is_local:
            return True, "local_own_hardware"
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

    def paid_verdict(
        self,
        provider: Provider,
        model: ModelEntry,
        *,
        paid_request: bool,
    ) -> tuple[bool, str]:
        """Explicit opt-in gate for a PAID provider.

        HYDRA_STRICT_ZERO_COST=true keeps the historical behaviour: paid models
        are refused outright. With it false, a paid model still needs an explicit
        request (a pinned model id or the hydra-paid alias), a known positive
        input and output price, a dashboard-enabled provider and a key. Unknown
        or zero pricing is always refused, even with the opt-in.
        """
        if settings.strict_zero_cost:
            return False, "status_paid"
        if not paid_request:
            return False, "paid_requires_explicit_request"
        if model.pricing_input_per_1m is None or model.pricing_output_per_1m is None:
            return False, "paid_pricing_unknown"
        if model.pricing_input_per_1m <= 0 or model.pricing_output_per_1m <= 0:
            return False, "paid_pricing_not_positive"
        return True, "paid_opt_in"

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
        paid_request: bool = False,
    ) -> tuple[bool, str]:
        if provider.synthetic and not include_synthetic:
            return False, "synthetic_excluded"
        if not enabled:
            return False, "disabled_in_dashboard"
        if provider.status not in ("FREE_VERIFIED", "LOCAL", "PAID"):
            return False, f"status_{provider.status.lower()}"
        if provider.is_paid:
            # A paid provider owes the customer a price, not a free-plan story.
            ok, reason = self.paid_verdict(provider, model, paid_request=paid_request)
            if not ok:
                return False, reason
            if provider.commercial_use == "restricted" and not settings.allow_restricted_terms:
                return False, "commercial_use_restricted"
        else:
            # A local model needs no payment method, commercial-use verdict or
            # account evidence; those rules exist to stop silent cloud charges.
            if not provider.is_local:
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
