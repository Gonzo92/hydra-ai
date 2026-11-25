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

CAPABILITIES = {"auto", "code", "reasoning", "fast", "long-context", "vision"}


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


def _load(path) -> list[Provider]:
    import yaml

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: list[Provider] = []
    for p in raw.get("providers", []):
        if p.get("status") not in STATUSES:
            raise ValueError(f"invalid status for provider {p.get('id')}: {p.get('status')}")
        models = [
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
            )
            for m in p.get("models", [])
        ]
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

    def eligibility(
        self,
        provider: Provider,
        model: ModelEntry,
        *,
        db_key: str | None = None,
        enabled: bool = True,
        cooldown: bool = False,
        alias: str = "auto",
        include_synthetic: bool = False,
    ) -> tuple[bool, str]:
        if provider.synthetic and not include_synthetic:
            return False, "synthetic_excluded"
        if not enabled:
            return False, "disabled_in_dashboard"
        if provider.status != "FREE_VERIFIED":
            return False, f"status_{provider.status.lower()}"
        if not provider.zero_cost_guaranteed:
            return False, "zero_cost_not_guaranteed"
        if provider.requires_payment_method:
            return False, "requires_payment_method"
        if provider.commercial_use == "restricted" and not settings.allow_restricted_terms:
            return False, "commercial_use_restricted"
        if settings.strict_zero_cost and not model.pricing_known_zero:
            return False, "pricing_unknown"
        if provider.zero_cost_model_suffix and not model.id.endswith(provider.zero_cost_model_suffix):
            return False, "not_a_zero_cost_model_id"
        if cooldown:
            return False, "provider_cooldown"
        if not self.key_available(provider, db_key):
            return False, "missing_api_key"
        if alias != "auto" and alias not in model.capabilities:
            return False, f"capability_{alias}_missing"
        return True, "ok"


registry = Registry()

ALIASES = [f"hydra-{c}" for c in CAPABILITIES]

_DURATION_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h|d)", re.IGNORECASE)
_UNIT_SECONDS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_duration(value: str | None) -> float | None:
    """Parse '1m30s', '120', '500ms' into seconds."""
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
    """Normalise a reset header (duration, ISO-8601, or epoch) into UTC."""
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
        numeric = float(text)
    except ValueError:
        numeric = None
    if numeric is not None:
        if numeric > 1e11:
            return datetime.fromtimestamp(numeric / 1000, tz=timezone.utc)
        if numeric > 1e9:
            return datetime.fromtimestamp(numeric, tz=timezone.utc)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None
