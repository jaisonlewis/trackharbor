"""Export job API endpoints (S6).

GET  /api/v1/exports — list all export jobs
POST /api/v1/exports — create an export job
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..users.auth import AuthContext, require_non_child
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/exports", tags=["exports"])


# --- Models ----------------------------------------------------------------


class CreateExportRequest(BaseModel):
    """Request body for POST /api/v1/exports."""

    item_type: str = Field(default="track", description='"track", "album", or "playlist"')
    item_id: int = Field(..., description="ID of the item to export")
    format: str = Field(default="original", description="format: original|aac_m4a|opus|mp3")
    include_sidecars: bool = Field(
        default=True, description="whether to include sidecars (lyrics, artwork, markdown)"
    )


class ExportResponse(BaseModel):
    """An export job record."""

    id: int
    user_id: int | None = None
    item_type: str
    item_id: int
    format: str
    include_sidecars: bool
    state: str
    output_path: str | None = None
    bytes_total: int = 0
    error: str | None = None
    created_at: str
    completed_at: str | None = None


# --- Endpoints -------------------------------------------------------------


_VALID_ITEM_TYPES = {"track", "album", "playlist"}
_VALID_FORMATS = {"original", "aac_m4a", "opus", "mp3"}


@router.get("", response_model=list[ExportResponse])
def list_exports(
    engine: Engine = Depends(get_engine_dependency),
) -> list[ExportResponse]:
    """List all export jobs, newest first."""
    from sqlalchemy import select

    from ..db.models.playback import ExportJob

    with get_session(engine) as session:
        rows = session.scalars(
            select(ExportJob).order_by(ExportJob.created_at.desc())
        ).all()
        return [_to_response(row) for row in rows]


@router.post("", response_model=ExportResponse)
def create_export(
    request: CreateExportRequest,
    auth: AuthContext = Depends(require_non_child),
    engine: Engine = Depends(get_engine_dependency),
) -> ExportResponse:
    """Create an export job.

    Exports produce ordinary files (original/AAC/Opus/MP3) that can be
    copied to other devices. May include sidecars and documentation.
    """
    from ..db.models.playback import ExportJob

    if request.item_type not in _VALID_ITEM_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"invalid item_type: {request.item_type}. must be one of {sorted(_VALID_ITEM_TYPES)}",
        )
    if request.format not in _VALID_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=f"invalid format: {request.format}. must be one of {sorted(_VALID_FORMATS)}",
        )

    with get_session(engine) as session:
        row = ExportJob(
            user_id=auth.user_id,
            item_type=request.item_type,
            item_id=request.item_id,
            format=request.format,
            include_sidecars=request.include_sidecars,
            state="pending",
        )
        session.add(row)
        session.flush()
        return _to_response(row)


def _to_response(row: object) -> ExportResponse:
    return ExportResponse(
        id=row.id,  # type: ignore[attr-defined]
        user_id=row.user_id,  # type: ignore[attr-defined]
        item_type=row.item_type,  # type: ignore[attr-defined]
        item_id=row.item_id,  # type: ignore[attr-defined]
        format=row.format,  # type: ignore[attr-defined]
        include_sidecars=row.include_sidecars,  # type: ignore[attr-defined]
        state=row.state,  # type: ignore[attr-defined]
        output_path=row.output_path,  # type: ignore[attr-defined]
        bytes_total=row.bytes_total,  # type: ignore[attr-defined]
        error=row.error,  # type: ignore[attr-defined]
        created_at=row.created_at.isoformat(),  # type: ignore[attr-defined]
        completed_at=row.completed_at.isoformat() if row.completed_at else None,  # type: ignore[attr-defined]
    )
