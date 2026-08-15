"""Playback quality profile API endpoints (S6).

GET  /api/v1/playback/profile — get the current user's playback quality profile
PUT  /api/v1/playback/profile — update the current user's playback profile

The profile is stored as a Setting keyed ``playback_profile:{user_id}``.
Defaults: local=original, remote_wifi=opus_160, remote_mobile=opus_96,
remote_high=opus_256.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..users.auth import AuthContext, require_auth
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/playback", tags=["playback"])


# --- Models ----------------------------------------------------------------


class PlaybackProfile(BaseModel):
    """A user's playback quality profile."""

    local: str = Field(default="original", description="quality for local playback")
    remote_wifi: str = Field(default="opus_160", description="quality for Wi-Fi remote playback")
    remote_mobile: str = Field(default="opus_96", description="quality for mobile remote playback")
    remote_high: str = Field(default="opus_256", description="high-quality remote playback")


_DEFAULT_PROFILE = PlaybackProfile()


# --- Endpoints -------------------------------------------------------------


def _profile_setting_key(user_id: int) -> str:
    return f"playback_profile:{user_id}"


@router.get("/profile", response_model=PlaybackProfile)
def get_playback_profile(
    auth: AuthContext = Depends(require_auth),
    engine: Engine = Depends(get_engine_dependency),
) -> PlaybackProfile:
    """Return the current user's playback quality profile.

    Returns defaults if no profile has been stored yet.
    """
    from ..db.models.shared import Setting

    if auth.user_id is None:
        raise HTTPException(status_code=401, detail="authentication required")

    with get_session(engine) as session:
        row = session.get(Setting, _profile_setting_key(auth.user_id))
        if row is None or not isinstance(row.value, dict):
            return _DEFAULT_PROFILE.model_copy()
        return PlaybackProfile(**row.value)


@router.put("/profile", response_model=PlaybackProfile)
def put_playback_profile(
    request: PlaybackProfile,
    auth: AuthContext = Depends(require_auth),
    engine: Engine = Depends(get_engine_dependency),
) -> PlaybackProfile:
    """Update the current user's playback quality profile."""
    from ..db.models.shared import Setting

    if auth.user_id is None:
        raise HTTPException(status_code=401, detail="authentication required")

    with get_session(engine) as session:
        key = _profile_setting_key(auth.user_id)
        row = session.get(Setting, key)
        value = request.model_dump()
        if row is None:
            session.add(Setting(key=key, value=value))
        else:
            row.value = value
        return request
