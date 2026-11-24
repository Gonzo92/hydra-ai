#!/usr/bin/env python3
"""Generate the LiteLLM config from the provider registry.

Only FREE_VERIFIED providers with proven zero pricing are emitted. Paid,
unverified and unknown-pricing providers never reach the inference layer.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = Path(os.getenv("HYDRA_REGISTRY", ROOT / "registry" / "providers.yaml"))
OUT = Path(os.getenv("HYDRA_LITELLM_CONFIG", ROOT / "litellm" / "config.generated.yaml"))

SAFE_OPENAI = "openai"


def emit(provider: dict) -> list[dict]:
    models = []
    needs_key = provider.get("auth") != "none"
    for model in provider.get("models", []):
        pin = model.get("pricing_input_per_1m")
        pout = model.get("pricing_output_per_1m")
        if provider.get("status") != "FREE_VERIFIED":
            continue
        if not provider.get("zero_cost_guaranteed"):
            continue
        if provider.get("requires_payment_method"):
            continue
        if pin is None or pout is None or pin != 0 or pout != 0:
            continue
        api_base = provider["base_url"].rstrip("/")
        if "{account_id}" in api_base:
            account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
            if not account:
                continue
            api_base = api_base.replace("{account_id}", account)
        params = {
            "model": f"{SAFE_OPENAI}/{model['id']}",
            "api_base": api_base,
            "timeout": 120,
            "stream_timeout": 120,
            "max_retries": 0,
        }
        env = provider.get("api_key_env")
        if needs_key and env:
            params["api_key"] = f"os.environ/{env}"
        else:
            params["api_key"] = "sk-hydra-noauth"
        models.append({"model_name": f"{provider['id']}/{model['id']}", "litellm_params": params})
    return models


def main() -> int:
    data = yaml.safe_load(REGISTRY.read_text(encoding="utf-8")) or {}
    model_list: list[dict] = []
    for provider in data.get("providers", []):
        model_list.extend(emit(provider))

    config = {
        "model_list": model_list,
        "router_settings": {
            "routing_strategy": "simple-shuffle",
            "num_retries": 0,
            "timeout": 120,
            "allowed_fails": 2,
            "cooldown_time": 30,
        },
        "litellm_settings": {
            "drop_params": True,
            "set_verbose": False,
            "json_logs": False,
            "request_timeout": 120,
        },
        "general_settings": {
            "master_key": "os.environ/LITELLM_MASTER_KEY",
            "disable_spend_logs": True,
        },
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    header = "# GENERATED FILE - do not edit. Source: registry/providers.yaml\n"
    OUT.write_text(header + yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(json.dumps({"output": str(OUT), "models": [m["model_name"] for m in model_list]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
