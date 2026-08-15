"""CD ripping API endpoints (S5).

GET    /api/v1/ripping/drives       — list optical drives
POST   /api/v1/ripping/scan          — scan a disc: TOC + disc ID + MusicBrainz lookup
POST   /api/v1/ripping/rip           — start a rip job (returns job_id)
GET    /api/v1/ripping/jobs          — list rip jobs
GET    /api/v1/ripping/jobs/{id}     — get rip job status
POST   /api/v1/ripping/jobs/{id}/pause — pause a rip job
POST   /api/v1/ripping/jobs/{id}/retry — retry a failed rip job
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..config import get_settings
from ..db.session import get_session
from ..logging import get_logger
from ..ripping import (
    DEFAULT_CODEC,
    CyanripNotAvailableError,
    NoDiscError,
    RippingError,
    compute_disc_id,
    cyanrip_available,
    detect_drives,
    lookup_disc,
    read_toc,
    start_rip,
)
from .deps import get_engine_dependency

log = get_logger("trackharbor.api.ripping")

router = APIRouter(prefix="/api/v1/ripping", tags=["ripping"])


# --- Request / response models --------------------------------------------


class DriveInfo(BaseModel):
    """A detected optical drive."""

    device: str
    name: str
    has_disc: bool = False


class ScanRequest(BaseModel):
    """Request body for POST /api/v1/ripping/scan."""

    device: str = Field(..., description="OS device path, e.g. 'D:\\' or '/dev/cdrom'")


class TocTrackInfo(BaseModel):
    """A single track in a scanned disc TOC."""

    track_number: int
    start_sector: int
    length_sectors: int


class ScanResponse(BaseModel):
    """Response from POST /api/v1/ripping/scan."""

    device: str
    disc_id: str
    track_count: int
    leadout_sector: int
    tracks: list[TocTrackInfo]
    releases: list[dict[str, Any]] = Field(default_factory=list)


class RipRequest(BaseModel):
    """Request body for POST /api/v1/ripping/rip."""

    device: str = Field(..., description="OS device path to rip from")
    musicbrainz_release_id: str | None = Field(
        default=None, description="MusicBrainz release ID to tag the output with"
    )
    output_dir: str | None = Field(
        default=None,
        description="Output directory. Defaults to derived_data_root/rips/<disc_id>.",
    )
    drive_offset: int = Field(
        default=0, description="Read offset in samples for AccurateRip verification"
    )
    codec: str = Field(default=DEFAULT_CODEC, description="Output codec (default: flac)")
    disc_number: int = Field(default=1, description="Disc number for multi-disc releases")


class RipJobResponse(BaseModel):
    """Response describing a rip job."""

    job_id: int
    device: str
    disc_id: str | None = None
    musicbrainz_release_id: str | None = None
    state: str
    output_path: str | None = None
    checksums: dict[str, str] = Field(default_factory=dict)
    accuraterip: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    created_at: str
    updated_at: str


class RipStartResponse(BaseModel):
    """Response from POST /api/v1/ripping/rip."""

    job_id: int
    state: str
    cyanrip_available: bool
    message: str = ""


# --- Helpers ---------------------------------------------------------------


def _resolve_output_dir(requested: str | None, disc_id: str | None) -> Path:
    """Resolve the output directory for a rip job."""
    if requested:
        return Path(requested)
    settings = get_settings()
    base = settings.derived_data_root / "rips"
    suffix = disc_id or "unknown"
    return base / suffix


def _rip_job_to_response(row: Any) -> RipJobResponse:
    return RipJobResponse(
        job_id=row.id,
        device=row.device,
        disc_id=row.disc_id,
        musicbrainz_release_id=row.musicbrainz_release_id,
        state=row.state,
        output_path=row.output_path,
        checksums=row.checksums or {},
        accuraterip=row.accuraterip or [],
        error=row.error,
        created_at=row.created_at.isoformat(),
        updated_at=row.updated_at.isoformat(),
    )


# --- Endpoints -------------------------------------------------------------


@router.get("/drives", response_model=list[DriveInfo])
def get_drives() -> list[DriveInfo]:
    """List optical drives detected on this host.

    Returns an empty list when no drives are present (graceful
    degradation). Each drive reports whether a disc appears to be
    inserted.
    """
    drives = detect_drives()
    return [DriveInfo(device=d.device, name=d.name, has_disc=d.has_disc) for d in drives]


@router.post("/scan", response_model=ScanResponse)
def post_scan(request: ScanRequest) -> ScanResponse:
    """Scan a disc: read the TOC, compute the MusicBrainz Disc ID, and
    look up release candidates.

    If no disc is present this returns 409 with a ``no_disc`` detail.
    MusicBrainz lookup failures degrade to an empty release list rather
    than an error so the disc ID is still returned to the client.
    """
    try:
        toc = read_toc(request.device)
    except NoDiscError as exc:
        raise HTTPException(status_code=409, detail=f"no disc: {exc}") from exc
    except RippingError as exc:
        raise HTTPException(status_code=500, detail=f"toc read failed: {exc}") from exc

    disc_id = compute_disc_id(toc)
    releases = lookup_disc(disc_id)

    return ScanResponse(
        device=request.device,
        disc_id=disc_id,
        track_count=toc.track_count,
        leadout_sector=toc.leadout_sector,
        tracks=[
            TocTrackInfo(
                track_number=t.track_number,
                start_sector=t.start_sector,
                length_sectors=t.length_sectors,
            )
            for t in toc.tracks
        ],
        releases=[
            {
                "release_id": r.release_id,
                "title": r.title,
                "artist": r.artist,
                "date": r.date,
                "disc_count": r.disc_count,
                "medium_number": r.medium_number,
                "barcode": r.barcode,
            }
            for r in releases
        ],
    )


@router.post("/rip", response_model=RipStartResponse)
def post_rip(
    request: RipRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> RipStartResponse:
    """Start a rip job.

    Creates a ``rip_jobs`` row in the ``pending`` state and attempts to
    run cyanrip immediately. If cyanrip is not installed the job is
    recorded in the ``error`` state with a clear message so the client
    can report "cyanrip not available" and retry later.
    """
    from ..db.models.ripping import RipJob as RipJobRow

    # First, scan the disc to get the disc_id for the output path.
    disc_id: str | None = None
    try:
        toc = read_toc(request.device)
        disc_id = compute_disc_id(toc)
    except (NoDiscError, RippingError) as exc:
        log.info("ripping.rip_no_disc", device=request.device, error=str(exc))

    output_dir = _resolve_output_dir(request.output_dir, disc_id)
    cyanrip_ok = cyanrip_available()

    with get_session(engine) as session:
        row = RipJobRow(
            device=request.device,
            disc_id=disc_id,
            musicbrainz_release_id=request.musicbrainz_release_id,
            state="pending",
            output_path=str(output_dir),
            checksums={},
            accuraterip={},
        )
        session.add(row)
        session.flush()

        job_id = row.id

        if not cyanrip_ok:
            row.state = "error"
            row.error = "cyanrip not available"
            row.updated_at = datetime.now(UTC)
            return RipStartResponse(
                job_id=job_id,
                state=row.state,
                cyanrip_available=False,
                message="cyanrip not available",
            )

        # Attempt the rip synchronously (a real worker would run this
        # asynchronously; for S5 we keep it simple and inline).
        try:
            row.state = "ripping"
            row.updated_at = datetime.now(UTC)
            result = start_rip(
                request.device,
                request.musicbrainz_release_id,
                output_dir,
                drive_offset=request.drive_offset,
                codec=request.codec,
                disc_number=request.disc_number,
            )
            row.state = "done"
            row.checksums = result.checksums
            row.accuraterip = [
                {
                    "track_number": ar.track_number,
                    "confidence": ar.confidence,
                    "accurate": ar.accurate,
                    "crc": ar.crc,
                }
                for ar in result.accuraterip
            ]
            row.updated_at = datetime.now(UTC)
            return RipStartResponse(
                job_id=job_id,
                state=row.state,
                cyanrip_available=True,
                message="rip complete",
            )
        except CyanripNotAvailableError as exc:
            row.state = "error"
            row.error = str(exc)
            row.updated_at = datetime.now(UTC)
            return RipStartResponse(
                job_id=job_id,
                state=row.state,
                cyanrip_available=False,
                message=str(exc),
            )
        except RippingError as exc:
            row.state = "error"
            row.error = str(exc)
            row.updated_at = datetime.now(UTC)
            return RipStartResponse(
                job_id=job_id,
                state=row.state,
                cyanrip_available=True,
                message=str(exc),
            )


@router.get("/jobs", response_model=list[RipJobResponse])
def list_jobs(
    engine: Engine = Depends(get_engine_dependency),
) -> list[RipJobResponse]:
    """List all rip jobs, newest first."""
    from ..db.models.ripping import RipJob as RipJobRow

    with get_session(engine) as session:
        rows = session.query(RipJobRow).order_by(RipJobRow.id.desc()).all()
        return [_rip_job_to_response(r) for r in rows]


@router.get("/jobs/{job_id}", response_model=RipJobResponse)
def get_job(
    job_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> RipJobResponse:
    """Get the status of a rip job."""
    from ..db.models.ripping import RipJob as RipJobRow

    with get_session(engine) as session:
        row = session.get(RipJobRow, job_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"rip job {job_id} not found")
        return _rip_job_to_response(row)


@router.post("/jobs/{job_id}/pause", response_model=RipJobResponse)
def pause_job(
    job_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> RipJobResponse:
    """Pause a rip job (transition to the ``paused`` state)."""
    from ..db.models.ripping import RipJob as RipJobRow

    with get_session(engine) as session:
        row = session.get(RipJobRow, job_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"rip job {job_id} not found")
        if row.state not in {"pending", "ripping", "encoding"}:
            raise HTTPException(
                status_code=409,
                detail=f"cannot pause job in state {row.state}",
            )
        row.state = "paused"
        row.updated_at = datetime.now(UTC)
        return _rip_job_to_response(row)


@router.post("/jobs/{job_id}/retry", response_model=RipJobResponse)
def retry_job(
    job_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> RipJobResponse:
    """Retry a failed rip job (transition from ``error`` to ``pending``)."""
    from ..db.models.ripping import RipJob as RipJobRow

    with get_session(engine) as session:
        row = session.get(RipJobRow, job_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"rip job {job_id} not found")
        if row.state != "error":
            raise HTTPException(
                status_code=409,
                detail=f"cannot retry job in state {row.state}",
            )
        row.state = "pending"
        row.error = None
        row.updated_at = datetime.now(UTC)
        return _rip_job_to_response(row)


# --- Spec-compliant path aliases (compat) -----------------------------------


compat_router = APIRouter(prefix="/api/v1", tags=["compat"])


@compat_router.post("/discs/identify")
def alias_discs_identify(request: dict[str, Any]) -> Any:
    """Alias for ``POST /api/v1/ripping/scan``."""
    from .ripping import ScanRequest, post_scan

    req = ScanRequest(**request)
    return post_scan(req)


@compat_router.post("/discs/rip")
def alias_discs_rip(
    request: dict[str, Any],
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/ripping/rip``."""
    from .ripping import RipRequest, post_rip

    req = RipRequest(**request)
    return post_rip(req, engine)


@compat_router.get("/discs/drives")
def alias_discs_drives() -> Any:
    """Alias for ``GET /api/v1/ripping/drives``."""
    from .ripping import get_drives

    return get_drives()
