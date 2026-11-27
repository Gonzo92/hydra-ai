"""Onboarding security regressions (no database, no network).

The rule under test: code-less onboarding is allowed only for a request that
entered over the household LAN, and the classification comes from the transport
peer that nginx recorded — never from a header the caller controls.
"""
from __future__ import annotations

import os

os.environ.setdefault("HYDRA_SECRET_KEY", "x" * 44)
os.environ.setdefault("HYDRA_API_KEY", "test")
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@localhost:5432/x")
os.environ.setdefault("HYDRA_PROXY_TOKEN", "test-proxy-token")

from starlette.requests import Request  # noqa: E402

from app import devices  # noqa: E402

TOKEN = {"x-hydra-proxy": "test-proxy-token"}


def req(peer: str, headers: dict | None = None) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "method": "GET", "path": "/assistant/api/onboarding",
                    "client": (peer, 51234), "headers": raw})


def test_lan_peer_can_onboard():
    r = req("192.168.68.50", {**TOKEN, "x-hydra-origin": "lan"})
    assert devices.origin(r) == "lan"
    assert devices.enrollment_allowed(r) is True


def test_tailscale_serve_loopback_is_tailnet_even_with_forged_forwarding():
    # tailscale serve connects from 127.0.0.1; nginx classifies it as tailnet.
    # A forged X-Forwarded-For must not turn it into a household LAN request.
    r = req(
        "172.18.0.4",
        {
            **TOKEN,
            "x-hydra-origin": "tailnet",
            "x-real-ip": "192.168.68.50",
            "x-forwarded-for": "192.168.68.50",
        },
    )
    assert devices.origin(r) == "tailnet"
    assert devices.enrollment_allowed(r) is False


def test_client_cannot_forge_origin_without_proxy_token():
    r = req("100.125.123.9", {"x-hydra-origin": "lan"})
    assert devices.origin(r) == "tailnet"
    assert devices.enrollment_allowed(r) is False


def test_client_cannot_forge_real_ip_without_proxy_token():
    r = req("100.125.123.9", {"x-real-ip": "192.168.68.50"})
    assert devices.client_ip(r) == "100.125.123.9"
    assert devices.enrollment_allowed(r) is False


def test_loopback_peer_without_headers_is_tailnet():
    assert devices.origin(req("127.0.0.1")) == "tailnet"


def test_cgnat_is_tailnet():
    assert devices.origin(req("100.100.44.62")) == "tailnet"


def test_docker_bridge_is_unknown():
    assert devices.origin(req("172.18.0.4")) == "unknown"
    assert devices.enrollment_allowed(req("172.18.0.4")) is False


def test_public_address_is_unknown():
    assert devices.enrollment_allowed(req("8.8.8.8")) is False


def test_rate_limit_buckets_are_per_identity():
    devices._BUCKETS.clear()
    for _ in range(5):
        assert devices.rate_limited("onboard", "lan:192.168.68.50") is False
    assert devices.rate_limited("onboard", "lan:192.168.68.50") is True
    # a different identity is unaffected
    assert devices.rate_limited("onboard", "lan:192.168.68.51") is False
