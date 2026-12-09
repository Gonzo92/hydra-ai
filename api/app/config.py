import os
from dataclasses import dataclass
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    litellm_url: str
    litellm_master_key: str
    api_key: str
    usage_key: str
    secret_key: str
    session_secret: str
    admin_password: str
    strict_zero_cost: bool
    allow_restricted_terms: bool
    dedupe_window: int
    registry_path: Path
    local_registry_path: Path
    litellm_config_path: Path
    host_prefix: str
    version: str
    request_timeout: float
    max_attempts_per_candidate: int

    @staticmethod
    def load() -> "Settings":
        return Settings(
            database_url=os.getenv("DATABASE_URL", ""),
            litellm_url=os.getenv("LITELLM_URL", "http://litellm:4000").rstrip("/"),
            litellm_master_key=os.getenv("LITELLM_MASTER_KEY", ""),
            api_key=os.getenv("HYDRA_API_KEY", ""),
            usage_key=os.getenv("HYDRA_USAGE_KEY", ""),
            secret_key=os.getenv("HYDRA_SECRET_KEY", ""),
            session_secret=os.getenv("HYDRA_SESSION_SECRET", ""),
            admin_password=os.getenv("HYDRA_ADMIN_PASSWORD", ""),
            strict_zero_cost=_bool("HYDRA_STRICT_ZERO_COST", True),
            allow_restricted_terms=_bool("HYDRA_ALLOW_RESTRICTED_TERMS", False),
            dedupe_window=int(os.getenv("HYDRA_DEDUPE_WINDOW", "30")),
            registry_path=Path(os.getenv("HYDRA_REGISTRY", "/app/registry/providers.yaml")),
            local_registry_path=Path(os.getenv("HYDRA_LOCAL_REGISTRY", "/app/registry/local.yaml")),
            litellm_config_path=Path(os.getenv("HYDRA_LITELLM_CONFIG", "/app/litellm/config.generated.yaml")),
            host_prefix=os.getenv("HYDRA_HOST_PREFIX", "/hostfs"),
            version=os.getenv("HYDRA_VERSION", "dev"),
            request_timeout=float(os.getenv("HYDRA_REQUEST_TIMEOUT", "120")),
            max_attempts_per_candidate=int(os.getenv("HYDRA_MAX_ATTEMPTS", "2")),
        )


settings = Settings.load()
