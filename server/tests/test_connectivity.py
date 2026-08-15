"""S8 acceptance: automatic remote connectivity providers and endpoints."""

from __future__ import annotations

import pytest

from trackharbor.connectivity import (
    AutomaticTunnelProvider,
    CloudflareTunnelProvider,
    DirectHttpsProvider,
    LanProvider,
    TailscaleProvider,
    detect_local_ip,
    get_connectivity_status,
    get_provider,
    get_providers,
    get_route_hints,
    reset_providers,
    set_provider_enabled,
)


@pytest.fixture(autouse=True)
def _reset_providers():
    """Each test starts with the default provider set."""
    reset_providers()
    yield
    reset_providers()


# --- LanProvider -----------------------------------------------------------


def test_lan_provider_detects_local_ip():
    """LanProvider detects a local IP via the socket probe."""
    provider = LanProvider(enabled=True)
    # is_available() reflects whether a LAN IP was found.
    ip = detect_local_ip()
    assert provider.is_available() == (ip is not None)
    if ip is not None:
        info = provider.get_route_info()
        assert info["type"] == "lan"
        assert info["host"] == ip
        assert info["preferred"] is True


def test_lan_provider_route_hint_when_available():
    provider = LanProvider(enabled=True)
    hint = provider.get_route_hint()
    if detect_local_ip() is None:
        assert hint is None
    else:
        assert hint is not None
        assert hint.type == "lan"
        assert hint.preferred is True


def test_lan_provider_disabled_returns_no_hint():
    provider = LanProvider(enabled=False)
    assert provider.get_route_hint() is None
    status = provider.get_status()
    assert status.enabled is False
    assert status.route_info == {}


# --- Unconfigured external providers report unavailable ---------------------


def test_automatic_tunnel_unconfigured_reports_unavailable():
    provider = AutomaticTunnelProvider(enabled=False)
    assert provider.is_available() is False
    assert provider.get_route_hint() is None


def test_automatic_tunnel_configured_becomes_available():
    provider = AutomaticTunnelProvider(enabled=True, tunnel_url="https://relay.example/th-abc")
    assert provider.is_available() is True
    hint = provider.get_route_hint()
    assert hint is not None
    assert hint.type == "tunnel"
    assert hint.url == "https://relay.example/th-abc"
    assert hint.encrypted is True


# --- Aggregated status ------------------------------------------------------


def test_get_connectivity_status_lists_all_providers():
    status = get_connectivity_status()
    names = {p.name for p in status.providers}
    assert {"lan", "tunnel", "cloudflare", "tailscale", "direct_https"} <= names


def test_default_status_is_lan_only():
    """A fresh install has only LAN enabled; lan_only must be True."""
    status = get_connectivity_status()
    lan = next(p for p in status.providers if p.name == "lan")
    assert lan.enabled is True
    # External providers start disabled.
    for p in status.providers:
        if p.name != "lan":
            assert p.enabled is False
    assert status.lan_only is True


def test_preferred_route_is_lan_when_available():
    status = get_connectivity_status()
    lan = next(p for p in status.providers if p.name == "lan")
    if lan.available:
        assert status.preferred_route == "lan"
    else:
        # No LAN IP in the test sandbox; preferred falls back to None.
        assert status.preferred_route is None


# --- Route hints ordering ---------------------------------------------------


def test_route_hints_lan_first_when_available():
    hints = get_route_hints()
    if detect_local_ip() is not None:
        # LAN hint must come first.
        assert hints[0].type == "lan"
        assert hints[0].preferred is True
    # All returned hints are from enabled+available providers.
    for hint in hints:
        assert hint.type in {"lan", "tunnel", "cloudflare", "tailscale", "direct_https"}


def test_route_hints_empty_when_all_disabled():
    for provider in get_providers():
        provider.enabled = False
    assert get_route_hints() == []


# --- Enable / disable -------------------------------------------------------


def test_set_provider_enabled_toggles_state():
    set_provider_enabled("tunnel", True)
    assert get_provider("tunnel").enabled is True
    set_provider_enabled("tunnel", False)
    assert get_provider("tunnel").enabled is False


def test_set_provider_enabled_unknown_raises():
    with pytest.raises(KeyError):
        set_provider_enabled("nonexistent", True)


# --- API endpoints ----------------------------------------------------------


def test_api_status_endpoint(client):
    resp = client.get("/api/v1/connectivity/status")
    assert resp.status_code == 200
    body = resp.json()
    names = {p["name"] for p in body["providers"]}
    assert "lan" in names
    assert body["lan_only"] is True


def test_api_enable_provider(client):
    resp = client.post("/api/v1/connectivity/enable", json={"name": "tunnel"})
    assert resp.status_code == 200
    body = resp.json()
    tunnel = next(p for p in body["providers"] if p["name"] == "tunnel")
    assert tunnel["enabled"] is True
    # lan_only is still True because the tunnel is enabled but not yet
    # configured (no URL set), so it's not "available".
    assert body["lan_only"] is True


# --- Configured external provider tests (S8) --------------------------------


def test_cloudflare_provider_configured():
    """CloudflareTunnelProvider reports available when tunnel_url is set."""
    reset_providers()
    p = CloudflareTunnelProvider(enabled=True, tunnel_url="https://my-tunnel.example.com")
    assert p.is_available() is True
    info = p.get_route_info()
    assert info["url"] == "https://my-tunnel.example.com"
    assert info["encrypted"] is True


def test_tailscale_provider_configured():
    """TailscaleProvider reports available when hostname is set."""
    reset_providers()
    p = TailscaleProvider(enabled=True, hostname="my-server.tail-scale.ts.net")
    assert p.is_available() is True
    info = p.get_route_info()
    assert info["host"] == "my-server.tail-scale.ts.net"
    assert info["encrypted"] is True


def test_direct_https_provider_configured():
    """DirectHttpsProvider reports available when url is set."""
    reset_providers()
    p = DirectHttpsProvider(enabled=True, url="https://music.example.com")
    assert p.is_available() is True
    info = p.get_route_info()
    assert info["url"] == "https://music.example.com"
    assert info["encrypted"] is True


def test_external_provider_route_hint_when_configured():
    """A configured external provider produces a route hint."""
    reset_providers()
    p = CloudflareTunnelProvider(enabled=True, tunnel_url="https://tunnel.example.com")
    hint = p.get_route_hint()
    assert hint is not None
    assert hint.type == "cloudflare"
    assert hint.url == "https://tunnel.example.com"
    assert hint.encrypted is True
    assert hint.same_lan is False


def test_api_disable_provider(client):
    # Enable then disable the tunnel.
    client.post("/api/v1/connectivity/enable", json={"name": "tunnel"})
    resp = client.post("/api/v1/connectivity/disable", json={"name": "tunnel"})
    assert resp.status_code == 200
    body = resp.json()
    tunnel = next(p for p in body["providers"] if p["name"] == "tunnel")
    assert tunnel["enabled"] is False
    assert body["lan_only"] is True


def test_api_disable_lan_leaves_no_preferred(client):
    resp = client.post("/api/v1/connectivity/disable", json={"name": "lan"})
    assert resp.status_code == 200
    body = resp.json()
    lan = next(p for p in body["providers"] if p["name"] == "lan")
    assert lan["enabled"] is False
    assert body["preferred_route"] is None


def test_api_enable_unknown_provider_404(client):
    resp = client.post("/api/v1/connectivity/enable", json={"name": "nope"})
    assert resp.status_code == 404


def test_api_route_hints_endpoint(client):
    resp = client.get("/api/v1/connectivity/route-hints")
    assert resp.status_code == 200
    hints = resp.json()
    if detect_local_ip() is not None:
        assert hints[0]["type"] == "lan"
        assert hints[0]["preferred"] is True


# --- Pairing response includes route hints ----------------------------------


def test_pairing_response_includes_route_hints(client):
    # Generate a pairing code, then pair a device.
    code = client.post(
        "/api/v1/users/pairing/code", json={"role": "household", "ttl_seconds": 300}
    ).json()["code"]
    resp = client.post(
        "/api/v1/users/pairing/pair",
        json={"code": code, "device_name": "My Phone", "username": "alice"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "route_hints" in body
    hints = body["route_hints"]
    if detect_local_ip() is not None:
        assert any(h["type"] == "lan" for h in hints)
