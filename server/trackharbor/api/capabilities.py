"""Server capability negotiation endpoint (P0).

Clients call this during/after pairing to learn which feature surfaces the
server implements. Capabilities are additive and versioned; removing or
renaming one is a breaking change requiring an API ``major`` bump.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..domain.schemas import (
    AuthModel,
    AuthScheme,
    ServerCapabilities,
    ServerCapability,
    ServerIdentity,
    current_api_version,
)
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1", tags=["meta"])


def _server_identity(engine: Engine) -> ServerIdentity:
    """Load or generate the stable server identity row."""
    from ..config import get_settings
    from ..db.models.federation import ServerIdentity as IdentityRow

    settings = get_settings()
    with get_session(engine) as session:
        row = session.query(IdentityRow).first()
        if row is None:
            # First boot: generate a stable id. UUID4 hex is 32 chars; we
            # prefix with "th-" for human readability. Persisted so the id
            # survives restarts (plan S12 federation relies on this).
            import uuid

            server_id = settings.server_id or f"th-{uuid.uuid4().hex}"
            row = IdentityRow(server_id=server_id, display_name="TrackHarbor")
            session.add(row)
            session.flush()
        return ServerIdentity(
            server_id=row.server_id,
            display_name=row.display_name,
            api_version=current_api_version(),
            created_at=row.created_at.isoformat(),
        )


def _fingerprinting_available() -> bool:
    """Check if fpcalc (Chromaprint) is installed."""
    try:
        from ..metadata.fingerprint import is_available

        return is_available()
    except Exception:
        return False


@router.get("/server/capabilities", response_model=ServerCapabilities)
def capabilities(engine: Engine = Depends(get_engine_dependency)) -> ServerCapabilities:
    """Advertise server capabilities and OpenSubsonic compatibility."""
    identity = _server_identity(engine)
    caps = [
        ServerCapability(name="health", enabled=True, version="1"),
        ServerCapability(name="meta.version", enabled=True, version="1"),
        ServerCapability(name="meta.capabilities", enabled=True, version="1"),
        ServerCapability(name="meta.identity", enabled=True, version="1"),
        # S1: filesystem scanner is now available.
        ServerCapability(name="ingest.scan", enabled=True, version="1"),
        # S2: metadata matching is now available.
        ServerCapability(name="metadata.match", enabled=True, version="1"),
        # S3: artwork and Markdown enrichment is now available.
        ServerCapability(name="artwork", enabled=True, version="1"),
        # S4: lyrics is now available.
        ServerCapability(name="lyrics", enabled=True, version="1"),
        # S6: streaming and transcoding is now available.
        ServerCapability(name="streaming", enabled=True, version="1"),
        # S8: automatic remote connectivity (LAN + outbound tunnels).
        ServerCapability(name="connectivity", enabled=True, version="1"),
        # S5: CD ripping is now available.
        ServerCapability(name="ripping.cd", enabled=True, version="1"),
        # S10: music intelligence (audio analysis) is now available.
        ServerCapability(name="analysis", enabled=True, version="1"),
        # S11: natural-language search and library radio is now available.
        ServerCapability(name="radio", enabled=True, version="1"),
        # S12: federation (client-orchestrated multi-host support) is available.
        ServerCapability(name="federation", enabled=True, version="1"),
        # Fingerprinting (Chromaprint/fpcalc) — dynamically detected.
        ServerCapability(
            name="fingerprinting",
            enabled=_fingerprinting_available(),
            version="1",
        ),
    ]
    return ServerCapabilities(
        server=identity,
        capabilities=caps,
        open_subsonic=True,
        open_subsonic_version="1.16.1",
    )


@router.get("/server/identity", response_model=ServerIdentity)
def identity(engine: Engine = Depends(get_engine_dependency)) -> ServerIdentity:
    """Return the stable server identity."""
    return _server_identity(engine)


@router.get("/auth", response_model=AuthModel)
def auth_model() -> AuthModel:
    """Advertise accepted authentication schemes (P0: model only)."""
    return AuthModel(
        schemes=[
            AuthScheme(
                scheme="bearer",
                description="Bearer token issued by the pairing flow (S7)",
                header="Authorization",
            ),
            AuthScheme(
                scheme="pairing-token",
                description="One-time QR pairing token (S7)",
                header="X-TrackHarbor-Pairing-Token",
            ),
        ],
        pairing_supported=True,  # S7: device pairing is implemented
    )
