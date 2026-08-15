"""Authentication and authorization middleware (S7).

Provides FastAPI dependencies for:
- Device token authentication (bearer token from pairing)
- Role-based access control (admin, household, child, library_manager, guest)
- Per-user scoping for playlists, favourites, and history

Plan S7 acceptance criteria:
- Two users listen independently
- Revoking one phone does not sign out other devices
- Child restrictions are enforced server-side
- Pairing token cannot be reused
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from sqlalchemy.engine import Engine

from ..api.deps import get_engine_dependency
from ..db.models.accounts import Device, User
from ..db.session import get_session


@dataclass
class AuthContext:
    """The authenticated user/device context for a request."""

    user: User | None
    device: Device | None
    user_id: int | None
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_child(self) -> bool:
        return self.role == "child"

    @property
    def is_library_manager(self) -> bool:
        return self.role in ("admin", "library_manager")

    @property
    def can_manage_users(self) -> bool:
        return self.role == "admin"


def authenticate(
    authorization: str | None = Header(default=None),
    engine: Engine = Depends(get_engine_dependency),
) -> AuthContext:
    """Extract and validate the bearer token from the Authorization header.

    Returns an AuthContext with the user and device info. If no token
    is provided, returns an anonymous context (role=guest) for endpoints
    that allow unauthenticated access.
    """
    if authorization is None:
        return AuthContext(user=None, device=None, user_id=None, role="guest")

    # Parse "Bearer <token>".
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="invalid authorization header")

    token = parts[1]

    with get_session(engine) as session:
        device = session.query(Device).filter_by(token_hash=token).first()
        if device is None:
            # Stale or invalid token — fall back to guest rather than
            # rejecting, so the frontend can still read data and re-pair.
            return AuthContext(user=None, device=None, user_id=None, role="guest")

        if device.revoked:
            raise HTTPException(status_code=401, detail="device has been revoked")

        user = session.get(User, device.user_id) if device.user_id else None
        role = user.role if user else "household"

        return AuthContext(
            user=user,
            device=device,
            user_id=device.user_id,
            role=role,
        )


def require_auth(auth: AuthContext = Depends(authenticate)) -> AuthContext:
    """Require an authenticated device (any non-guest role)."""
    if auth.role == "guest":
        raise HTTPException(status_code=401, detail="authentication required")
    return auth


def require_admin(auth: AuthContext = Depends(authenticate)) -> AuthContext:
    """Require admin role."""
    if auth.role != "admin":
        raise HTTPException(status_code=403, detail="admin access required")
    return auth


def require_library_manager(auth: AuthContext = Depends(authenticate)) -> AuthContext:
    """Require admin or library_manager role."""
    if auth.role not in ("admin", "library_manager"):
        raise HTTPException(status_code=403, detail="library manager access required")
    return auth


def require_non_child(auth: AuthContext = Depends(authenticate)) -> AuthContext:
    """Require a non-child role (child restrictions enforced server-side)."""
    if auth.role == "child":
        raise HTTPException(status_code=403, detail="child profile: access restricted")
    return auth


def get_user_id_for_scoping(
    auth: AuthContext = Depends(authenticate),
    user_id: int | None = None,
) -> int | None:
    """Determine the effective user_id for per-user scoping.

    If a user_id query parameter is provided, use it (admin can scope to
    any user). Otherwise, use the authenticated user's ID. For anonymous
    access, returns None.
    """
    if user_id is not None:
        return user_id
    return auth.user_id
