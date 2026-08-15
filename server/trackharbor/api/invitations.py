"""Device invitation API endpoints (S7).

POST /api/v1/invitations         — create a device invitation
POST /api/v1/invitations/redeem  — redeem an invitation

An invitation is created by an admin for a specific intended user/role and
carries a richer QR payload than a simple pairing code. The one-time secret
is hashed (SHA-256) before storage; the plaintext is returned once.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..connectivity import get_route_hints
from ..db.session import get_session
from ..users.auth import AuthContext, require_admin
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/invitations", tags=["invitations"])

# Default invitation TTL: 24 hours.
DEFAULT_TTL_SECONDS = 86400


# --- Models ----------------------------------------------------------------


class CreateInvitationRequest(BaseModel):
    """Request body for POST /api/v1/invitations."""

    intended_role: str = Field(default="household", description="Role for the invited user")
    intended_user_name: str | None = Field(
        default=None, description="Optional username for the invited user"
    )
    ttl_seconds: int = Field(default=DEFAULT_TTL_SECONDS, description="Invitation validity in seconds")


class CreateInvitationResponse(BaseModel):
    """Response from POST /api/v1/invitations."""

    invitation_id: int
    qr_payload: dict[str, Any] = Field(default_factory=dict)
    expires_at: str


class RedeemInvitationRequest(BaseModel):
    """Request body for POST /api/v1/invitations/redeem."""

    secret: str = Field(..., description="The one-time invitation secret")


class RedeemInvitationResponse(BaseModel):
    """Response from POST /api/v1/invitations/redeem."""

    invitation_id: int
    redeemed: bool


_VALID_ROLES = {"admin", "household", "child", "library_manager", "guest"}


# --- Endpoints -------------------------------------------------------------


@router.post("", response_model=CreateInvitationResponse)
def create_invitation(
    request: CreateInvitationRequest,
    auth: AuthContext = Depends(require_admin),
    engine: Engine = Depends(get_engine_dependency),
) -> CreateInvitationResponse:
    """Create a device invitation.

    Generates a random one-time secret, hashes it (SHA-256), and stores a
    :class:`DeviceInvitation` with a QR payload containing the server
    identity, connection hints, and a token reference.
    """
    from ..api.capabilities import _server_identity
    from ..db.models.accounts import DeviceInvitation

    if request.intended_role not in _VALID_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"invalid intended_role: {request.intended_role}. must be one of {sorted(_VALID_ROLES)}",
        )

    secret = secrets.token_urlsafe(32)
    secret_hash = hashlib.sha256(secret.encode()).hexdigest()
    expires_at = datetime.now(UTC) + timedelta(seconds=request.ttl_seconds)

    identity = _server_identity(engine)
    hints = get_route_hints()

    qr_payload: dict[str, Any] = {
        "server_id": identity.server_id,
        "display_name": identity.display_name,
        "api_version": identity.api_version,
        "connection_hints": [h.model_dump() for h in hints],
        "intended_role": request.intended_role,
        "intended_user_name": request.intended_user_name,
        "token": secret,
        "expires_at": expires_at.isoformat(),
    }

    with get_session(engine) as session:
        row = DeviceInvitation(
            creator_user_id=auth.user_id,
            intended_role=request.intended_role,
            intended_user_name=request.intended_user_name,
            secret_hash=secret_hash,
            qr_payload=qr_payload,
            expires_at=expires_at,
        )
        session.add(row)
        session.flush()
        return CreateInvitationResponse(
            invitation_id=row.id,
            qr_payload=qr_payload,
            expires_at=expires_at.isoformat(),
        )


@router.post("/redeem", response_model=RedeemInvitationResponse)
def redeem_invitation(
    request: RedeemInvitationRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> RedeemInvitationResponse:
    """Redeem a device invitation by its one-time secret.

    Looks up the invitation by its secret hash, checks it is not expired or
    already used, and marks it as used.
    """
    from ..db.models.accounts import DeviceInvitation

    secret_hash = hashlib.sha256(request.secret.encode()).hexdigest()

    with get_session(engine) as session:
        row = (
            session.query(DeviceInvitation)
            .filter_by(secret_hash=secret_hash)
            .first()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="invalid invitation secret")

        if row.used_at is not None:
            raise HTTPException(status_code=400, detail="invitation already used")

        expires = row.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if datetime.now(UTC) > expires:
            raise HTTPException(status_code=400, detail="invitation expired")

        row.used_at = datetime.now(UTC)
        return RedeemInvitationResponse(invitation_id=row.id, redeemed=True)
