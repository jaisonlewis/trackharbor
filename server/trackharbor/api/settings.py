"""Server settings API endpoints.

GET    /api/v1/settings                — get current settings
PUT    /api/v1/settings/music-root     — set the canonical music root

The canonical music root is the TrackHarbor-managed directory where imported
music is copied. External folders are import sources only; they are never
used as canonical library locations (plan rule 0.1.1 + user clarification).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config import get_settings, reset_settings

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


class SettingsResponse(BaseModel):
    """Current server settings (read-only view)."""

    music_root: str | None = None
    derived_data_root: str
    environment: str
    host: str
    port: int


class MusicRootRequest(BaseModel):
    """Request body for PUT /api/v1/settings/music-root."""

    music_root: str = Field(
        ...,
        description="Absolute or relative path to the canonical music root directory.",
    )


class MusicRootResponse(BaseModel):
    """Response from PUT /api/v1/settings/music-root."""

    music_root: str
    created: bool = Field(
        default=False,
        description="True if the directory was created by this request.",
    )


@router.get("", response_model=SettingsResponse)
def get_settings_view() -> SettingsResponse:
    """Return the current server settings."""
    settings = get_settings()
    return SettingsResponse(
        music_root=str(settings.music_root) if settings.music_root else None,
        derived_data_root=str(settings.derived_data_root),
        environment=settings.environment,
        host=settings.host,
        port=settings.port,
    )


@router.put("/music-root", response_model=MusicRootResponse)
def set_music_root(request: MusicRootRequest) -> MusicRootResponse:
    """Set the canonical music root directory.

    The music root is where TrackHarbor manages the imported music collection.
    If the directory does not exist, it will be created.
    """
    import os

    path = Path(request.music_root)
    created = False
    if not path.is_absolute():
        # Resolve relative to CWD for consistency.
        path = Path.cwd() / path
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
        created = True
    elif not path.is_dir():
        raise HTTPException(
            status_code=400,
            detail=f"Path exists but is not a directory: {path}",
        )

    # Persist via environment variable so the running process picks it up.
    os.environ["TRACKHARBOR_MUSIC_ROOT"] = str(path)
    reset_settings()
    settings = get_settings()
    return MusicRootResponse(
        music_root=str(settings.music_root) if settings.music_root else str(path),
        created=created,
    )
