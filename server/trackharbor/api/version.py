"""API version endpoint (P0).

Returns the versioned TrackHarbor REST API version. Breaking changes
require an explicit ``major`` bump (see
``docs/adr/ADR-0001-protocol-versioning.md``).
"""

from __future__ import annotations

from fastapi import APIRouter

from ..domain.schemas import ApiVersion, current_api_version

router = APIRouter(tags=["meta"])


@router.get("/api/v1/version", response_model=ApiVersion)
def api_version() -> ApiVersion:
    """Return the TrackHarbor REST API version implemented by this server."""
    return current_api_version()
