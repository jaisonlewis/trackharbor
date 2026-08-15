"""Library Radio API endpoints (S11).

POST /api/v1/radio/play              — parse a query, create a session, return queue
POST /api/v1/radio/feedback          — like / less-like-this feedback
GET  /api/v1/radio/session/{id}      — session status (queue + feedback)
POST /api/v1/radio/session/{id}/next — pop the next track(s)

Queues are built from owned music (the local DB) by default. When the query
includes ``host_scope="federated"`` or ``"all"`` (parsed from phrases like
"play from all servers"), the session also queries registered remote hosts
and merges their matching tracks into the queue (Phase 9 federated radio).
Parsing is deterministic (no LLM, no API calls for the local query).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..radio import (
    RadioQuery,
    ScoredTrack,
    create_session,
    get_radio_session,
    next_tracks,
    parse_query,
    record_feedback,
    regenerate_queue,
)
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/radio", tags=["radio"])


# --- Models ----------------------------------------------------------------


class PlayRequest(BaseModel):
    """A natural-language radio request.

    ``query`` is a free-text phrase parsed deterministically into a
    ``RadioQuery``. ``current_track_id`` is used to resolve "more like this"
    into a similarity seed.
    """

    query: str = Field(..., description="natural-language radio query")
    current_track_id: int | None = Field(
        default=None, description="currently playing track (for 'more like this')"
    )
    user_id: int | None = None
    limit: int = Field(default=20, ge=1, le=100)
    seed: int | None = Field(default=None, description="RNG seed for reproducible queues")


class ScoredTrackModel(BaseModel):
    track_id: int
    title: str
    artist: str | None = None
    artist_id: int | None = None
    album: str | None = None
    album_id: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    duration_seconds: float | None = None
    audio_file_id: int | None = None
    genre: str | None = None
    score: float
    explanation: dict[str, Any] = Field(default_factory=dict)


class RadioQueryModel(BaseModel):
    year_range: list[int] | None = None
    decade: int | None = None
    genres: list[str] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)
    moods: list[str] = Field(default_factory=list)
    valence_min: float | None = None
    valence_max: float | None = None
    arousal_min: float | None = None
    arousal_max: float | None = None
    danceability_min: float | None = None
    danceability_max: float | None = None
    party_min: float | None = None
    party_max: float | None = None
    bpm_min: float | None = None
    bpm_max: float | None = None
    artist_include: list[str] = Field(default_factory=list)
    artist_exclude: list[str] = Field(default_factory=list)
    host_scope: str | None = None
    similarity_seed: int | None = None
    continuous: bool = False
    more_like_this: bool = False


class PlayResponse(BaseModel):
    session_id: str
    parsed_query: RadioQueryModel
    queue: list[ScoredTrackModel]


class FeedbackRequest(BaseModel):
    session_id: str
    track_id: int
    kind: str = Field(..., description="'like' or 'less_like_this'")
    regenerate: bool = Field(default=True, description="re-rank queue after feedback")


class FeedbackResponse(BaseModel):
    session_id: str
    recorded: bool
    queue: list[ScoredTrackModel] = Field(default_factory=list)


class SessionStatus(BaseModel):
    session_id: str
    parsed_query: RadioQueryModel
    queue: list[ScoredTrackModel] = Field(default_factory=list)
    played: list[int] = Field(default_factory=list)
    liked: list[int] = Field(default_factory=list)
    less_like_this: list[int] = Field(default_factory=list)
    created_at: str = ""


class NextRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=50)


class NextResponse(BaseModel):
    session_id: str
    tracks: list[ScoredTrackModel] = Field(default_factory=list)
    remaining: int


# --- Saved stations ---------------------------------------------------------


class SavedStationResponse(BaseModel):
    """A saved radio station."""

    station_id: int
    name: str
    description: str | None = None
    seed_track_ids: list[int] = Field(default_factory=list)
    settings: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class CreateSavedStationRequest(BaseModel):
    """Request body for POST /api/v1/radio/stations."""

    name: str = Field(..., description="station name")
    description: str | None = None
    seed_track_ids: list[int] = Field(default_factory=list)
    settings: dict[str, Any] = Field(default_factory=dict)


# --- Helpers ----------------------------------------------------------------


def _query_to_model(q: RadioQuery) -> RadioQueryModel:
    return RadioQueryModel(
        year_range=list(q.year_range) if q.year_range else None,
        decade=q.decade,
        genres=q.genres,
        styles=q.styles,
        moods=q.moods,
        valence_min=q.valence_min,
        valence_max=q.valence_max,
        arousal_min=q.arousal_min,
        arousal_max=q.arousal_max,
        danceability_min=q.danceability_min,
        danceability_max=q.danceability_max,
        party_min=q.party_min,
        party_max=q.party_max,
        bpm_min=q.bpm_min,
        bpm_max=q.bpm_max,
        artist_include=q.artist_include,
        artist_exclude=q.artist_exclude,
        host_scope=q.host_scope,
        similarity_seed=q.similarity_seed,
        continuous=q.continuous,
        more_like_this=q.more_like_this,
    )


def _scored_to_model(s: ScoredTrack, engine: Engine | None = None) -> ScoredTrackModel:
    """Convert a ScoredTrack to a ScoredTrackModel, enriching with DB details.

    When ``engine`` is provided, looks up the full track/album/artist/audio
    file info so the frontend has everything needed for playback.
    """
    extra: dict[str, Any] = {}
    if engine is not None:
        from ..db.models.catalog import Album, Artist, AudioFile, Track
        from ..db.session import get_session
        from sqlalchemy import select

        with get_session(engine) as session:
            t = session.get(Track, s.track_id)
            if t:
                extra["track_number"] = t.track_number
                extra["disc_number"] = t.disc_number
                extra["duration_seconds"] = t.duration_seconds
                extra["genre"] = t.genre
                extra["album_id"] = t.album_id
                album = session.get(Album, t.album_id) if t.album_id else None
                if album:
                    extra["artist_id"] = album.artist_id
                af = session.scalar(
                    select(AudioFile).where(AudioFile.track_id == t.id).limit(1)
                )
                if af:
                    extra["audio_file_id"] = af.id

    return ScoredTrackModel(
        track_id=s.track_id,
        title=s.title,
        artist=s.artist,
        album=s.album,
        score=s.score,
        explanation=s.explanation,
        **extra,
    )


# --- Endpoints -------------------------------------------------------------


@router.post("/play", response_model=PlayResponse)
def post_play(
    request: PlayRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> PlayResponse:
    """Parse a natural-language query and start a radio session.

    When ``host_scope`` is ``"federated"`` or ``"all"`` (parsed from phrases
    like "play from all servers" or "federated radio"), the session queries
    registered remote hosts and merges their matching tracks into the queue
    alongside local results. Each track is tagged with its ``host_id`` so
    the client knows where to stream from.
    """
    query = parse_query(request.query)
    if query.more_like_this:
        if request.current_track_id is None:
            raise HTTPException(
                status_code=400,
                detail="'more like this' requires current_track_id",
            )
        query.similarity_seed = request.current_track_id

    session = create_session(
        engine,
        query,
        user_id=request.user_id,
        limit=request.limit,
        seed=request.seed,
    )

    # Federated radio fan-out (Phase 9): if host_scope includes remote hosts,
    # query them and merge results into the queue.
    if query.host_scope in ("federated", "all") and query.host_scope is not None:
        _federated_fanout(session, engine, request.limit)

    return PlayResponse(
        session_id=session.session_id,
        parsed_query=_query_to_model(session.query),
        queue=[_scored_to_model(s, engine) for s in session.queue],
    )


def _federated_fanout(session: Any, engine: Engine, limit: int) -> None:
    """Query registered remote hosts and merge their tracks into the radio queue.

    Remote hosts are queried with unauthenticated GET to their
    ``/api/v1/library/search`` endpoint using the radio query's raw text.
    Results are appended to the session queue with a ``host_id`` tag.
    Offline hosts are silently skipped.
    """
    import httpx
    from sqlalchemy import select

    from ..db.models.federation import FederatedHost
    from ..db.session import get_session
    from ..federation import HostInfo

    with get_session(engine) as sess:
        rows = session_scalars(sess, select(FederatedHost))
        hosts = [
            HostInfo(
                server_id=r.server_id,
                display_name=r.display_name,
                api_url=r.api_url,
                api_version=r.api_version,
                capabilities=r.capabilities or [],
                availability="unknown",
            )
            for r in rows
        ]

    if not hosts:
        return

    query_text = session.query.raw_text or ""
    if not query_text:
        return

    client = httpx.Client()
    try:
        for host in hosts:
            try:
                url = host.api_url.rstrip("/") + "/api/v1/library/search"
                resp = client.get(url, params={"q": query_text, "limit": limit}, timeout=5.0)
                resp.raise_for_status()
                body = resp.json()
                for t in body.get("tracks", body.get("items", [])):
                    # Add remote tracks to the queue with a host_id tag.
                    scored = ScoredTrack(
                        track_id=t.get("track_id") or t.get("id") or 0,
                        title=t.get("title", ""),
                        artist=t.get("artist"),
                        album=t.get("album"),
                        score=0.3,  # Base score for federated results
                        explanation={"source": "federated", "host_id": host.server_id},
                    )
                    session.queue.append(scored)
            except Exception:
                continue  # Offline host is non-fatal.
    finally:
        client.close()


def session_scalars(sess: Any, stmt: Any) -> Any:
    """Wrapper for session.scalars that works across SQLAlchemy versions."""
    return sess.scalars(stmt)


@router.post("/feedback", response_model=FeedbackResponse)
def post_feedback(
    request: FeedbackRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> FeedbackResponse:
    """Record like / less-like-this feedback and optionally re-rank."""
    session = get_radio_session(request.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"session {request.session_id} not found")
    if request.kind not in ("like", "less_like_this"):
        raise HTTPException(status_code=400, detail="kind must be 'like' or 'less_like_this'")

    record_feedback(session, request.track_id, request.kind)
    queue = session.queue
    if request.regenerate:
        queue = regenerate_queue(engine, session, seed=0)
    return FeedbackResponse(
        session_id=session.session_id,
        recorded=True,
        queue=[_scored_to_model(s, engine) for s in queue],
    )


@router.get("/session/{session_id}", response_model=SessionStatus)
def get_session_status(
    session_id: str,
    engine: Engine = Depends(get_engine_dependency),
) -> SessionStatus:
    session = get_radio_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} not found")
    return SessionStatus(
        session_id=session.session_id,
        parsed_query=_query_to_model(session.query),
        queue=[_scored_to_model(s, engine) for s in session.queue],
        played=list(session.played),
        liked=list(session.liked),
        less_like_this=list(session.less_like_this),
        created_at=session.created_at,
    )


@router.post("/session/{session_id}/next", response_model=NextResponse)
def post_next(
    session_id: str,
    request: NextRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> NextResponse:
    session = get_radio_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"session {session_id} not found")
    tracks = next_tracks(session, count=request.count)
    # Continuous sessions refill the queue when it runs low.
    if session.query.continuous and len(session.queue) < request.count:
        regenerate_queue(engine, session, seed=0)
    return NextResponse(
        session_id=session.session_id,
        tracks=[_scored_to_model(s, engine) for s in tracks],
        remaining=len(session.queue),
    )


# --- Saved stations ---------------------------------------------------------


@router.get("/stations", response_model=list[SavedStationResponse])
def list_stations(
    engine: Engine = Depends(get_engine_dependency),
) -> list[SavedStationResponse]:
    """List all saved radio stations, newest first."""
    from sqlalchemy import select

    from ..db.models.radio import RadioStation
    from ..db.session import get_session

    with get_session(engine) as session:
        rows = session.scalars(
            select(RadioStation).order_by(RadioStation.created_at.desc())
        ).all()
        return [_station_to_response(row) for row in rows]


@router.post("/stations", response_model=SavedStationResponse)
def create_station(
    request: CreateSavedStationRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> SavedStationResponse:
    """Create a saved radio station."""
    from ..db.models.radio import RadioStation
    from ..db.session import get_session

    with get_session(engine) as session:
        row = RadioStation(
            name=request.name,
            natural_language_query=request.description,
            structured_rules={
                "seed_track_ids": request.seed_track_ids,
                "settings": request.settings,
            },
        )
        session.add(row)
        session.flush()
        return _station_to_response(row)


@router.delete("/stations/{station_id}", status_code=204)
def delete_station(
    station_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> None:
    """Delete a saved radio station by ID."""
    from ..db.models.radio import RadioStation
    from ..db.session import get_session

    with get_session(engine) as session:
        row = session.get(RadioStation, station_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"station {station_id} not found")
        session.delete(row)


def _station_to_response(row: Any) -> SavedStationResponse:
    rules = row.structured_rules or {}
    return SavedStationResponse(
        station_id=row.id,
        name=row.name,
        description=row.natural_language_query,
        seed_track_ids=list(rules.get("seed_track_ids", [])),
        settings=dict(rules.get("settings", {})),
        created_at=row.created_at.isoformat(),
    )


# --- Spec-compliant path aliases (compat) -----------------------------------


class _NextAliasRequest(BaseModel):
    feedback: str | None = None
    context_track_id: int | None = None


compat_router = APIRouter(prefix="/api/v1", tags=["compat"])


@compat_router.post("/radio/resolve-query")
def alias_radio_resolve_query(
    request: dict[str, Any],
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/radio/play``."""
    from .radio import PlayRequest, post_play

    req = PlayRequest(**request)
    return post_play(req, engine)


@compat_router.post("/radio/sessions")
def alias_radio_create_session(
    request: dict[str, Any],
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/radio/play`` (creates a session implicitly)."""
    from .radio import PlayRequest, post_play

    req = PlayRequest(**request)
    return post_play(req, engine)


@compat_router.get("/radio/sessions/{session_id}/next")
def alias_radio_session_next(
    session_id: str,
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/radio/session/{id}/next`` (GET form)."""
    from .radio import NextRequest, post_next

    return post_next(session_id, NextRequest(), engine)
