"""Users and devices API endpoints (S7 basic).

POST   /api/v1/users/pairing/code      — generate a pairing code (admin)
POST   /api/v1/users/pairing/pair       — pair a device with a code
GET    /api/v1/users/devices            — list devices
POST   /api/v1/users/devices/{id}/revoke — revoke a device
GET    /api/v1/users                    — list users
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..connectivity import RouteHint, get_route_hints
from ..db.session import get_session
from ..users.auth import AuthContext, require_admin
from ..users.pairing import (
    generate_pairing_code,
    list_devices,
    pair_device,
    revoke_device,
)
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/users", tags=["users"])


# --- Models ----------------------------------------------------------------


class GenerateCodeRequest(BaseModel):
    """Request to generate a pairing code."""

    role: str = Field(default="household", description="Role for the paired user")
    ttl_seconds: int = Field(default=600, description="Code validity in seconds")


class GenerateCodeResponse(BaseModel):
    """Pairing code response."""

    code: str
    role: str
    expires_in_seconds: int


class PairRequest(BaseModel):
    """Request to pair a device."""

    code: str
    device_name: str
    platform: str | None = None
    username: str | None = None


class PairResponse(BaseModel):
    """Successful pairing response."""

    device_id: int
    user_id: int
    username: str
    device_token: str
    # S8: route hints the client can try to reach the server. LAN is
    # preferred; tunnels/direct HTTPS provide remote access without port
    # forwarding.
    route_hints: list[RouteHint] = Field(default_factory=list)


class DeviceResponse(BaseModel):
    """A device in the list."""

    device_id: int
    user_id: int
    name: str
    platform: str | None = None
    revoked: bool
    paired_at: str
    last_seen_at: str | None = None


class UserResponse(BaseModel):
    """A user in the list."""

    user_id: int
    username: str
    role: str
    created_at: str


class CreateUserRequest(BaseModel):
    """Request body for POST /api/v1/users."""

    name: str = Field(..., description="Username for the new user")
    role: str = Field(default="household", description="Role: admin|household|child|library_manager|guest")
    password: str = Field(..., description="Plaintext password (hashed before storage)")


class CreateUserResponse(BaseModel):
    """Response from POST /api/v1/users (never includes the password hash)."""

    user_id: int
    username: str
    role: str
    created_at: str


_VALID_ROLES = {"admin", "household", "child", "library_manager", "guest"}


# --- Endpoints -------------------------------------------------------------


@router.post("/pairing/code", response_model=GenerateCodeResponse)
def post_generate_code(
    request: GenerateCodeRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> GenerateCodeResponse:
    """Generate a pairing code for a new device.

    The code is valid for ``ttl_seconds`` and can only be used once.
    """
    code = generate_pairing_code(engine, role=request.role, ttl_seconds=request.ttl_seconds)
    return GenerateCodeResponse(
        code=code,
        role=request.role,
        expires_in_seconds=request.ttl_seconds,
    )


@router.post("/pairing/pair", response_model=PairResponse)
def post_pair(
    request: PairRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> PairResponse:
    """Pair a device using a pairing code."""
    try:
        result = pair_device(
            engine,
            request.code,
            request.device_name,
            platform=request.platform,
            username=request.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PairResponse(
        device_id=result.device_id,
        user_id=result.user_id,
        username=result.username,
        device_token=result.device_token,
        route_hints=get_route_hints(),
    )


@router.get("/devices", response_model=list[DeviceResponse])
def get_devices(
    user_id: int | None = None,
    engine: Engine = Depends(get_engine_dependency),
) -> list[DeviceResponse]:
    """List all devices, optionally filtered by user."""
    devices = list_devices(engine, user_id=user_id)
    return [
        DeviceResponse(
            device_id=d["device_id"],
            user_id=d["user_id"],
            name=d["name"],
            platform=d.get("platform"),
            revoked=d["revoked"],
            paired_at=d["paired_at"],
            last_seen_at=d.get("last_seen_at"),
        )
        for d in devices
    ]


@router.post("/devices/{device_id}/revoke", response_model=dict[str, Any])
def post_revoke(
    device_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Revoke a device's credentials."""
    try:
        revoke_device(engine, device_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"device_id": device_id, "revoked": True}


@router.post("", response_model=CreateUserResponse)
def create_user(
    request: CreateUserRequest,
    auth: AuthContext = Depends(require_admin),
    engine: Engine = Depends(get_engine_dependency),
) -> CreateUserResponse:
    """Create a new user.

    The password is hashed with bcrypt (§16 security requirement) and
    stored in ``credential_hash``. The response never includes the hash.
    """
    from ..db.models.accounts import User
    from ..users.passwords import hash_password

    if request.role not in _VALID_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"invalid role: {request.role}. must be one of {sorted(_VALID_ROLES)}",
        )

    credential_hash = hash_password(request.password)

    with get_session(engine) as session:
        existing = session.query(User).filter_by(username=request.name).first()
        if existing is not None:
            raise HTTPException(status_code=400, detail=f"user {request.name!r} already exists")
        user = User(
            username=request.name,
            role=request.role,
            credential_hash=credential_hash,
        )
        session.add(user)
        session.flush()
        from ..middleware.audit import log_audit_event

        log_audit_event("user.created", user_id=user.id, resource=f"user:{request.name}", action="create")
        return CreateUserResponse(
            user_id=user.id,
            username=user.username,
            role=user.role,
            created_at=user.created_at.isoformat(),
        )


@router.get("", response_model=list[UserResponse])
def get_users(
    engine: Engine = Depends(get_engine_dependency),
) -> list[UserResponse]:
    """List all users."""
    from ..db.models.accounts import User

    with get_session(engine) as session:
        users = session.query(User).order_by(User.created_at).all()
        return [
            UserResponse(
                user_id=u.id,
                username=u.username,
                role=u.role,
                created_at=u.created_at.isoformat(),
            )
            for u in users
        ]


# --- Spec-compliant path aliases (compat) -----------------------------------


compat_router = APIRouter(prefix="/api/v1", tags=["compat"])


@compat_router.get("/users/{user_id}/devices")
def alias_user_devices(
    user_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``GET /api/v1/users/devices`` with user_id filter."""
    from .users import get_devices

    return get_devices(user_id=user_id, engine=engine)


@compat_router.delete("/devices/{device_id}")
def alias_delete_device(
    device_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/users/devices/{id}/revoke``."""
    from .users import post_revoke

    return post_revoke(device_id, engine=engine)
