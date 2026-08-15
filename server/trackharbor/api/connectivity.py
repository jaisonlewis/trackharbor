"""Connectivity provider status and control endpoints (S8).

GET   /api/v1/connectivity/status       — all provider statuses
POST  /api/v1/connectivity/enable        — enable a provider
POST  /api/v1/connectivity/disable       — disable a provider (LAN-only mode)
GET   /api/v1/connectivity/route-hints   — route hints for clients

The server initiates outbound tunnel connections, so no router port
forwarding is required. Disabling every external provider leaves the
server LAN-only.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..connectivity import (
    ConnectivityStatus,
    RouteHint,
    get_connectivity_status,
    get_provider,
    get_route_hints,
    set_provider_enabled,
)
from ..users.auth import AuthContext, require_admin
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/connectivity", tags=["connectivity"])


class ProviderActionModel(BaseModel):
    """Request body for enable/disable actions."""

    name: str = Field(..., description="provider name, e.g. 'lan', 'tunnel'")


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/status", response_model=ConnectivityStatus)
def status(request: Request) -> ConnectivityStatus:
    """Return the status of every connectivity provider."""
    return get_connectivity_status(client_ip=_client_ip(request))


@router.post("/enable", response_model=ConnectivityStatus)
def enable(request: ProviderActionModel, http_request: Request) -> ConnectivityStatus:
    """Enable a connectivity provider by name."""
    if get_provider(request.name) is None:
        raise HTTPException(status_code=404, detail=f"unknown provider: {request.name}")
    set_provider_enabled(request.name, True)
    return get_connectivity_status(client_ip=_client_ip(http_request))


@router.post("/disable", response_model=ConnectivityStatus)
def disable(request: ProviderActionModel, http_request: Request) -> ConnectivityStatus:
    """Disable a connectivity provider by name.

    Disabling all external providers puts the server into LAN-only mode.
    The LAN provider itself can also be disabled, though this is unusual.
    """
    if get_provider(request.name) is None:
        raise HTTPException(status_code=404, detail=f"unknown provider: {request.name}")
    set_provider_enabled(request.name, False)
    return get_connectivity_status(client_ip=_client_ip(http_request))


@router.get("/route-hints", response_model=list[RouteHint])
def route_hints(http_request: Request) -> list[RouteHint]:
    """Return ordered route hints a client can try to reach the server."""
    return get_route_hints(client_ip=_client_ip(http_request))


# --- Pairing payload -------------------------------------------------------


class PairResponse(BaseModel):
    """QR pairing payload for remote connectivity."""

    qr_payload: dict[str, Any] = Field(default_factory=dict)
    server_identity: dict[str, Any] = Field(default_factory=dict)
    connection_hints: list[RouteHint] = Field(default_factory=list)
    expires_at: str


@router.post("/pair", response_model=PairResponse)
def post_pair(
    http_request: Request,
    auth: AuthContext = Depends(require_admin),
    engine: Engine = Depends(get_engine_dependency),
) -> PairResponse:
    """Generate a QR pairing payload for remote connectivity.

    Returns the server identity, connection hints, and an expiry timestamp.
    The QR payload bundles these so a remote client can scan and connect.
    """
    from ..api.capabilities import _server_identity

    identity = _server_identity(engine)
    hints = get_route_hints(client_ip=_client_ip(http_request))
    expires_at = datetime.now(UTC) + timedelta(minutes=10)

    qr_payload: dict[str, Any] = {
        "server_id": identity.server_id,
        "display_name": identity.display_name,
        "api_version": identity.api_version,
        "connection_hints": [h.model_dump() for h in hints],
        "expires_at": expires_at.isoformat(),
    }

    return PairResponse(
        qr_payload=qr_payload,
        server_identity={
            "server_id": identity.server_id,
            "display_name": identity.display_name,
            "api_version": identity.api_version,
        },
        connection_hints=hints,
        expires_at=expires_at.isoformat(),
    )


# --- Tunnel management (S11) -----------------------------------------------


class TunnelStartRequest(BaseModel):
    """Request to start a tunnel provider."""

    provider: str = Field(..., description="provider name: 'cloudflare', 'tunnel', or 'tailscale'")
    local_port: int = Field(default=8000, description="local port to tunnel")
    hostname: str | None = Field(default=None, description="optional hostname for named tunnels")


class TunnelStatusResponse(BaseModel):
    """Status of a tunnel provider after start/stop/restart."""

    provider: str
    tunnel_url: str | None = None
    healthy: bool = False
    error: str | None = None


@router.post("/tunnel/start", response_model=TunnelStatusResponse)
def start_tunnel(
    request: TunnelStartRequest,
    auth: AuthContext = Depends(require_admin),
) -> TunnelStatusResponse:
    """Start a tunnel provider's background process (S11).

    For Cloudflare: launches ``cloudflared tunnel --url http://localhost:{port}``
    as a background process and returns the quick tunnel URL.

    For Tailscale: auto-detects the Tailscale hostname/IP.

    The server initiates outbound connections only — no router configuration
    is needed.
    """
    provider = get_provider(request.provider)
    if provider is None:
        raise HTTPException(status_code=404, detail=f"unknown provider: {request.provider}")

    from ..connectivity import AutomaticTunnelProvider, CloudflareTunnelProvider, TailscaleProvider

    if isinstance(provider, CloudflareTunnelProvider):
        if request.hostname:
            provider.hostname = request.hostname
        url = provider.start_tunnel(local_port=request.local_port)
        if url is None:
            return TunnelStatusResponse(
                provider=request.provider,
                error="Failed to start tunnel. Is cloudflared installed?",
            )
        provider.enabled = True
        return TunnelStatusResponse(
            provider=request.provider, tunnel_url=url, healthy=provider.is_healthy()
        )

    if isinstance(provider, AutomaticTunnelProvider):
        url = provider.start_tunnel(local_port=request.local_port)
        if url is None:
            return TunnelStatusResponse(
                provider=request.provider,
                error="Failed to start tunnel. Is cloudflared installed?",
            )
        provider.enabled = True
        return TunnelStatusResponse(
            provider=request.provider, tunnel_url=url, healthy=provider.is_healthy()
        )

    if isinstance(provider, TailscaleProvider):
        hostname = provider.detect_hostname()
        if hostname is None:
            return TunnelStatusResponse(
                provider=request.provider,
                error="Tailscale not detected. Is it installed and running?",
            )
        provider.hostname = hostname
        provider.enabled = True
        return TunnelStatusResponse(
            provider=request.provider, tunnel_url=f"http://{hostname}:{request.local_port}", healthy=True
        )

    raise HTTPException(status_code=400, detail=f"provider {request.provider} does not support tunneling")


@router.post("/tunnel/stop", response_model=TunnelStatusResponse)
def stop_tunnel(
    request: ProviderActionModel,
    auth: AuthContext = Depends(require_admin),
) -> TunnelStatusResponse:
    """Stop a tunnel provider's background process (S11)."""
    provider = get_provider(request.name)
    if provider is None:
        raise HTTPException(status_code=404, detail=f"unknown provider: {request.name}")

    if hasattr(provider, "stop_tunnel"):
        provider.stop_tunnel()
    provider.enabled = False
    return TunnelStatusResponse(provider=request.name, healthy=False)


@router.post("/tunnel/restart", response_model=TunnelStatusResponse)
def restart_tunnel(
    request: ProviderActionModel,
    auth: AuthContext = Depends(require_admin),
) -> TunnelStatusResponse:
    """Restart a tunnel provider's background process (S11).

    Useful for recovering from a dead tunnel process.
    """
    provider = get_provider(request.name)
    if provider is None:
        raise HTTPException(status_code=404, detail=f"unknown provider: {request.name}")

    if hasattr(provider, "restart_tunnel"):
        url = provider.restart_tunnel()
        return TunnelStatusResponse(
            provider=request.name,
            tunnel_url=url,
            healthy=provider.is_healthy() if hasattr(provider, "is_healthy") else False,
            error=None if url else "restart failed",
        )

    raise HTTPException(status_code=400, detail=f"provider {request.name} does not support restart")


@router.get("/tunnel/health", response_model=list[TunnelStatusResponse])
def tunnel_health() -> list[TunnelStatusResponse]:
    """Check the health of all tunnel providers (S11).

    Returns the health status of each provider that supports tunneling.
    Unhealthy tunnels can be restarted via ``POST /tunnel/restart``.
    """
    from ..connectivity import get_providers

    results: list[TunnelStatusResponse] = []
    for provider in get_providers():
        if hasattr(provider, "is_healthy"):
            results.append(
                TunnelStatusResponse(
                    provider=provider.name,
                    tunnel_url=getattr(provider, "tunnel_url", None),
                    healthy=provider.is_healthy(),
                )
            )
    return results


# --- P2P / NAT traversal (S11) ---------------------------------------------


class P2PStatusResponse(BaseModel):
    """P2P/NAT traversal status."""

    public_ip: str | None = None
    public_port: int | None = None
    stun_server: str | None = None
    ice_candidate: str | None = None
    relay_url: str | None = None
    error: str | None = None


@router.get("/p2p/status", response_model=P2PStatusResponse)
def p2p_status() -> P2PStatusResponse:
    """Discover the host's public endpoint via STUN (S11).

    Performs a STUN binding request to determine the host's public IP
    and port, and returns a ready-to-use ICE candidate for WebRTC
    peer connection establishment.
    """
    from ..connectivity.p2p import discover_public_endpoint

    result = discover_public_endpoint()
    if result is None:
        return P2PStatusResponse(error="STUN discovery failed; no public STUN servers reachable")
    return P2PStatusResponse(
        public_ip=result["public_ip"],
        public_port=result["public_port"],
        stun_server=result["stun_server"],
        ice_candidate=result["ice_candidate"],
    )


# --- Spec-compliant path aliases (compat) -----------------------------------


class _ProviderEnableRequest(BaseModel):
    provider: str
    hostname: str | None = None


compat_router = APIRouter(prefix="/api/v1", tags=["compat"])


@compat_router.post("/connectivity/providers/{provider_name}/enable")
def alias_enable_provider(
    provider_name: str,
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/connectivity/enable`` with path param."""
    from fastapi import Request as _Request

    from .connectivity import ProviderActionModel, enable

    req = ProviderActionModel(name=provider_name)
    # Create a minimal request object for the _client_ip extraction.
    return enable(req, _Request(scope={"type": "http", "client": ("", 0)}))
