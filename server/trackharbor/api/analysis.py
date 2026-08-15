"""Music Intelligence API endpoints (S10).

POST /api/v1/analysis/analyze/{audio_file_id}  — run analysis for a file
GET  /api/v1/analysis/{track_id}               — get latest analysis for a track
POST /api/v1/analysis/{track_id}/override      — user correction of classification

The analysis provider is optional: when none is configured the analyze
endpoint reports ``analysis_disabled`` and the GET endpoint still returns
whatever analysis rows already exist (graceful degradation).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..analysis.analysis_provider import (
    AudioAnalysisProvider,
    analyze_track,
    apply_override,
    get_latest_analysis,
)
from ..analysis.ffmpeg_provider import FFmpegAnalysisProvider
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/analysis", tags=["analysis"])


# --- Provider resolution ---------------------------------------------------

# Use the real FFmpeg-based provider by default (extracts real BPM, key,
# loudness, mood scores from audio). Falls back to DummyAnalysisProvider
# in tests via set_analysis_provider().
_PROVIDER: AudioAnalysisProvider | None = FFmpegAnalysisProvider()


def set_analysis_provider(provider: AudioAnalysisProvider | None) -> None:
    """Configure the process-wide analysis provider (tests / wiring)."""
    global _PROVIDER
    _PROVIDER = provider


def get_analysis_provider() -> AudioAnalysisProvider | None:
    return _PROVIDER


# --- Models ----------------------------------------------------------------


class AnalysisModel(BaseModel):
    id: int
    track_id: int
    audio_file_id: int
    bpm: float | None = None
    key: str | None = None
    loudness: float | None = None
    valence: float | None = None
    arousal: float | None = None
    danceability: float | None = None
    party_score: float | None = None
    moods: dict[str, float] = Field(default_factory=dict)
    styles: dict[str, float] = Field(default_factory=dict)
    embedding: list[float] = Field(default_factory=list)
    model_version: str = ""
    provenance: dict[str, Any] = Field(default_factory=dict)
    override: dict[str, Any] = Field(default_factory=dict)
    overridden: bool = False
    created_at: str | None = None


class AnalyzeResponse(BaseModel):
    audio_file_id: int
    track_id: int
    analysis: AnalysisModel
    model_version: str


class OverrideRequest(BaseModel):
    """User corrections to analysis classifications.

    Any subset of fields may be supplied; only the provided keys override
    the model output. Overrides are stored separately from authoritative
    MusicBrainz tags and never rewrite genre metadata automatically.
    """

    bpm: float | None = None
    key: str | None = None
    loudness: float | None = None
    valence: float | None = None
    arousal: float | None = None
    danceability: float | None = None
    party_score: float | None = None
    moods: dict[str, float] | None = None
    styles: dict[str, float] | None = None


class CreateAnalysisJobRequest(BaseModel):
    """Request body for POST /api/v1/analysis/jobs."""

    audio_file_ids: list[int] = Field(
        ..., description="IDs of the audio files to analyze in this batch"
    )


class AnalysisJobResponse(BaseModel):
    """An analysis job record."""

    job_id: int
    kind: str
    state: str
    audio_file_ids: list[int] = Field(default_factory=list)
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None


# --- Endpoints -------------------------------------------------------------


@router.post("/analyze/{audio_file_id}", response_model=AnalyzeResponse)
def post_analyze(
    audio_file_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> AnalyzeResponse:
    """Run analysis for an audio file and persist the result.

    Re-analysis with the same model version upserts the row; a different
    model version creates a coexisting row. Authoritative MusicBrainz tags
    are never modified.
    """
    provider = get_analysis_provider()
    if provider is None:
        raise HTTPException(
            status_code=503,
            detail={
                "analysis_disabled": True,
                "error": "no analysis provider configured",
            },
        )

    from ..db.models.catalog import AudioFile
    from ..db.session import get_session

    track_id: int | None = None
    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is None:
            raise HTTPException(status_code=404, detail=f"audio_file {audio_file_id} not found")
        if af.track_id is None:
            raise HTTPException(
                status_code=400, detail=f"audio_file {audio_file_id} has no associated track"
            )
        track_id = int(af.track_id)

    assert track_id is not None  # narrowed: set unless we raised above
    result = analyze_track(engine, audio_file_id, provider)
    latest = get_latest_analysis(engine, track_id)
    assert latest is not None  # we just wrote it
    return AnalyzeResponse(
        audio_file_id=audio_file_id,
        track_id=track_id,
        analysis=AnalysisModel(**latest),
        model_version=result.model_version,
    )


@router.get("/{track_id}", response_model=AnalysisModel)
def get_analysis(
    track_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> AnalysisModel:
    """Get the latest analysis for a track (override-aware)."""
    latest = get_latest_analysis(engine, track_id)
    if latest is None:
        raise HTTPException(status_code=404, detail=f"no analysis for track {track_id}")
    return AnalysisModel(**latest)


@router.post("/{track_id}/override", response_model=AnalysisModel)
def post_override(
    track_id: int,
    request: OverrideRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> AnalysisModel:
    """Apply user corrections to a track's latest analysis.

    Overrides layer on top of model output and are preserved across
    re-analysis with the same model version. They never rewrite
    MusicBrainz genre/style tags.
    """
    overrides: dict[str, Any] = {k: v for k, v in request.model_dump().items() if v is not None}
    merged = apply_override(engine, track_id, overrides)
    if merged is None:
        raise HTTPException(status_code=404, detail=f"no analysis for track {track_id}")
    return AnalysisModel(**merged)


# --- Batch analysis jobs ---------------------------------------------------


@router.post("/jobs", response_model=AnalysisJobResponse)
def post_analysis_job(
    request: CreateAnalysisJobRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> AnalysisJobResponse:
    """Create a batch analysis job for multiple audio files.

    Creates a :class:`Job` row with ``kind="analysis"`` and the list of
    audio file IDs in the payload. A worker picks up the job and runs
    analysis for each file.
    """
    from ..db.models.jobs import Job
    from ..db.session import get_session

    if not request.audio_file_ids:
        raise HTTPException(status_code=400, detail="audio_file_ids must not be empty")

    with get_session(engine) as session:
        row = Job(
            kind="analysis",
            state="pending",
            payload={"audio_file_ids": list(request.audio_file_ids)},
        )
        session.add(row)
        session.flush()
        return _job_to_response(row)


@router.get("/jobs/{job_id}", response_model=AnalysisJobResponse)
def get_analysis_job(
    job_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> AnalysisJobResponse:
    """Return the status of an analysis job by ID."""
    from ..db.models.jobs import Job
    from ..db.session import get_session

    with get_session(engine) as session:
        row = session.get(Job, job_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"analysis job {job_id} not found")
        if row.kind != "analysis":
            raise HTTPException(status_code=404, detail=f"job {job_id} is not an analysis job")
        return _job_to_response(row)


def _job_to_response(row: Any) -> AnalysisJobResponse:
    payload = row.payload or {}
    audio_file_ids: list[int] = list(payload.get("audio_file_ids", []))
    return AnalysisJobResponse(
        job_id=row.id,
        kind=row.kind,
        state=row.state,
        audio_file_ids=audio_file_ids,
        created_at=row.created_at.isoformat(),
        started_at=row.started_at.isoformat() if row.started_at else None,
        finished_at=row.finished_at.isoformat() if row.finished_at else None,
        error=row.error,
    )
