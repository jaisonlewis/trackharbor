"""Offline download API endpoints (S6).

GET    /api/v1/downloads        — list all offline download jobs
POST   /api/v1/downloads        — create an offline download job
GET    /api/v1/downloads/{id}   — get the status of a download
DELETE /api/v1/downloads/{id}   — cancel and remove a download
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..users.auth import AuthContext, require_non_child
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/downloads", tags=["downloads"])


# --- Models ----------------------------------------------------------------


class CreateDownloadRequest(BaseModel):
    """Request body for POST /api/v1/downloads."""

    item_type: str = Field(default="track", description='"track" or "album"')
    item_id: int = Field(..., description="ID of the item to download")
    format_profile: str = Field(
        default="opus_160", description="format profile: original|opus_160|opus_96|opus_256"
    )


class DownloadResponse(BaseModel):
    """An offline download record."""

    id: int
    user_id: int | None = None
    item_type: str
    item_id: int
    format_profile: str
    state: str
    bytes_total: int = 0
    bytes_downloaded: int = 0
    error: str | None = None
    created_at: str
    completed_at: str | None = None


# --- Endpoints -------------------------------------------------------------


@router.get("", response_model=list[DownloadResponse])
def list_downloads(
    engine: Engine = Depends(get_engine_dependency),
) -> list[DownloadResponse]:
    """List all offline download jobs, newest first."""
    from sqlalchemy import select

    from ..db.models.playback import OfflineDownload

    with get_session(engine) as session:
        rows = session.scalars(
            select(OfflineDownload).order_by(OfflineDownload.created_at.desc())
        ).all()
        return [_to_response(row) for row in rows]


@router.post("", response_model=DownloadResponse)
def create_download(
    request: CreateDownloadRequest,
    auth: AuthContext = Depends(require_non_child),
    engine: Engine = Depends(get_engine_dependency),
) -> DownloadResponse:
    """Create an offline download job.

    The job starts in the ``pending`` state; a worker picks it up and
    transitions it through ``downloading`` -> ``ready`` (or ``failed``).
    """
    from ..db.models.playback import OfflineDownload

    if request.item_type not in ("track", "album"):
        raise HTTPException(
            status_code=400, detail=f"invalid item_type: {request.item_type}. must be 'track' or 'album'"
        )

    with get_session(engine) as session:
        row = OfflineDownload(
            user_id=auth.user_id,
            item_type=request.item_type,
            item_id=request.item_id,
            format_profile=request.format_profile,
            state="pending",
        )
        session.add(row)
        session.flush()
        return _to_response(row)


@router.get("/{download_id}", response_model=DownloadResponse)
def get_download(
    download_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> DownloadResponse:
    """Return the status of an offline download by ID."""
    from ..db.models.playback import OfflineDownload

    with get_session(engine) as session:
        row = session.get(OfflineDownload, download_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"download {download_id} not found")
        return _to_response(row)


@router.delete("/{download_id}", status_code=204)
def delete_download(
    download_id: int,
    auth: AuthContext = Depends(require_non_child),
    engine: Engine = Depends(get_engine_dependency),
) -> None:
    """Cancel and remove an offline download by ID."""
    from ..db.models.playback import OfflineDownload

    with get_session(engine) as session:
        row = session.get(OfflineDownload, download_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"download {download_id} not found")
        session.delete(row)


def _to_response(row: object) -> DownloadResponse:
    return DownloadResponse(
        id=row.id,  # type: ignore[attr-defined]
        user_id=row.user_id,  # type: ignore[attr-defined]
        item_type=row.item_type,  # type: ignore[attr-defined]
        item_id=row.item_id,  # type: ignore[attr-defined]
        format_profile=row.format_profile,  # type: ignore[attr-defined]
        state=row.state,  # type: ignore[attr-defined]
        bytes_total=row.bytes_total,  # type: ignore[attr-defined]
        bytes_downloaded=row.bytes_downloaded,  # type: ignore[attr-defined]
        error=row.error,  # type: ignore[attr-defined]
        created_at=row.created_at.isoformat(),  # type: ignore[attr-defined]
        completed_at=row.completed_at.isoformat() if row.completed_at else None,  # type: ignore[attr-defined]
    )
