"""Wantlist API endpoints.

A "wantlist" is a wishlist of music the user wants to buy or add to their
collection. Entries can be created manually or via audio identification
(the "listen and identify" feature using the microphone + AcoustID).

Endpoints:
    POST   /api/v1/wantlist/identify   — identify an audio clip via AcoustID
    GET    /api/v1/wantlist             — list wantlist entries
    POST   /api/v1/wantlist             — add a manual entry
    PUT    /api/v1/wantlist/{id}        — update an entry (status, note)
    DELETE /api/v1/wantlist/{id}        — remove an entry
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.engine import Engine

from ..db.models.catalog import Album, Artist, Track, WantlistEntry
from ..db.session import get_session
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/wantlist", tags=["wantlist"])


# --- Models ----------------------------------------------------------------


class WantlistEntryResponse(BaseModel):
    """A wantlist entry as returned by the API."""

    id: int
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    year: int | None = None
    musicbrainz_recording_id: str | None = None
    musicbrainz_release_id: str | None = None
    acoustid_score: float | None = None
    status: str = "wanted"
    note: str | None = None
    source: str = "manual"
    matched_track_id: int | None = None
    in_library: bool = False
    created_at: str
    updated_at: str


class WantlistListResponse(BaseModel):
    """Paginated wantlist response."""

    items: list[WantlistEntryResponse]
    total: int


class CreateWantlistEntryRequest(BaseModel):
    """Manual wantlist entry creation."""

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    year: int | None = None
    musicbrainz_recording_id: str | None = None
    note: str | None = None


class UpdateWantlistEntryRequest(BaseModel):
    """Update a wantlist entry."""

    status: str | None = Field(default=None, description="wanted, acquired, or ignored")
    note: str | None = None
    title: str | None = None
    artist: str | None = None
    album: str | None = None


class IdentifyResponse(BaseModel):
    """Response from audio identification."""

    identified: bool
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    musicbrainz_recording_id: str | None = None
    score: float | None = None
    in_library: bool = False
    matched_track_id: int | None = None
    error: str | None = None


# --- Helpers ----------------------------------------------------------------


def _entry_to_response(entry: WantlistEntry, in_library: bool = False) -> WantlistEntryResponse:
    return WantlistEntryResponse(
        id=entry.id,
        title=entry.title,
        artist=entry.artist,
        album=entry.album,
        year=entry.year,
        musicbrainz_recording_id=entry.musicbrainz_recording_id,
        musicbrainz_release_id=entry.musicbrainz_release_id,
        acoustid_score=entry.acoustid_score,
        status=entry.status,
        note=entry.note,
        source=entry.source,
        matched_track_id=entry.matched_track_id,
        in_library=in_library,
        created_at=entry.created_at.isoformat() if entry.created_at else "",
        updated_at=entry.updated_at.isoformat() if entry.updated_at else "",
    )


def _check_in_library(engine: Engine, title: str | None, artist: str | None) -> tuple[bool, int | None]:
    """Check if a track matching title+artist exists in the library."""
    if not title:
        return False, None
    with get_session(engine) as session:
        q = session.query(Track).filter(func.lower(Track.title) == func.lower(title))
        if artist:
            q = (
                session.query(Track)
                .join(Album, Track.album_id == Album.id)
                .join(Artist, Album.artist_id == Artist.id)
                .filter(func.lower(Track.title) == func.lower(title))
                .filter(func.lower(Artist.name) == func.lower(artist))
            )
        track = q.first()
        if track:
            return True, track.id
    return False, None


# --- Endpoints --------------------------------------------------------------


@router.post("/identify", response_model=IdentifyResponse)
async def identify_audio(
    audio: UploadFile = File(...),
    engine: Engine = Depends(get_engine_dependency),
) -> IdentifyResponse:
    """Identify an audio clip via Chromaprint fingerprint + AcoustID lookup.

    Accepts a short audio recording (5-30 seconds) from the microphone.
    Generates a Chromaprint fingerprint, looks it up via AcoustID, and
    returns the identified track metadata. Does NOT add to the wantlist
    automatically — the frontend should call POST /wantlist after
    confirmation.
    """
    from ..metadata.fingerprint import generate_fingerprint, is_available

    if not is_available():
        return IdentifyResponse(
            identified=False,
            error="fpcalc (Chromaprint) is not installed on the server. "
            "Install it to enable audio identification.",
        )

    # Save uploaded audio to a temp file.
    contents = await audio.read()
    if not contents:
        return IdentifyResponse(identified=False, error="empty audio upload")

    suffix = Path(audio.filename or "clip.webm").suffix or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(contents)
        tmp_path = Path(tmp.name)

    try:
        fp = generate_fingerprint(tmp_path)
        if fp is None:
            return IdentifyResponse(identified=False, error="fingerprint generation failed")
    finally:
        with contextlib.suppress(OSError):
            tmp_path.unlink(missing_ok=True)

    # Look up via AcoustID.
    from ..config import get_settings

    settings = get_settings()
    api_key = getattr(settings, "acoustid_api_key", None)
    if not api_key:
        api_key = os.environ.get("ACOUSTID_API_KEY")

    if not api_key:
        return IdentifyResponse(
            identified=False,
            error="AcoustID API key not configured. Set ACOUSTID_API_KEY env var.",
        )

    from ..metadata.acoustid import AcoustIDError
    from ..metadata.acoustid import lookup as acoustid_lookup

    try:
        results = acoustid_lookup(fp.fingerprint, fp.duration, api_key)
    except AcoustIDError as exc:
        return IdentifyResponse(identified=False, error=str(exc))

    if not results or not results[0].title:
        return IdentifyResponse(identified=False, error="no match found")

    best = results[0]
    in_library, matched_track_id = _check_in_library(engine, best.title, best.artist)

    return IdentifyResponse(
        identified=True,
        title=best.title,
        artist=best.artist,
        musicbrainz_recording_id=best.musicbrainz_recording_id,
        score=best.score,
        in_library=in_library,
        matched_track_id=matched_track_id,
    )


@router.get("", response_model=WantlistListResponse)
def list_wantlist(
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
    engine: Engine = Depends(get_engine_dependency),
) -> WantlistListResponse:
    """List wantlist entries, optionally filtered by status."""
    with get_session(engine) as session:
        q = session.query(WantlistEntry)
        if status:
            q = q.filter(WantlistEntry.status == status)
        total = q.count()
        entries = (
            q.order_by(WantlistEntry.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        items = []
        for e in entries:
            in_lib = e.matched_track_id is not None
            if not in_lib and e.title:
                in_lib, _ = _check_in_library(engine, e.title, e.artist)
            items.append(_entry_to_response(e, in_lib))
        return WantlistListResponse(items=items, total=total)


@router.post("", response_model=WantlistEntryResponse)
def create_entry(
    request: CreateWantlistEntryRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> WantlistEntryResponse:
    """Add a manual entry to the wantlist."""
    if not request.title and not request.artist:
        raise HTTPException(status_code=400, detail="title or artist is required")

    in_library, matched_track_id = _check_in_library(engine, request.title, request.artist)

    with get_session(engine) as session:
        entry = WantlistEntry(
            title=request.title,
            artist=request.artist,
            album=request.album,
            year=request.year,
            musicbrainz_recording_id=request.musicbrainz_recording_id,
            note=request.note,
            source="manual",
            matched_track_id=matched_track_id if in_library else None,
        )
        session.add(entry)
        session.commit()
        session.refresh(entry)
        return _entry_to_response(entry, in_library)


@router.put("/{entry_id}", response_model=WantlistEntryResponse)
def update_entry(
    entry_id: int,
    request: UpdateWantlistEntryRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> WantlistEntryResponse:
    """Update a wantlist entry (status, note, metadata)."""
    with get_session(engine) as session:
        entry = session.get(WantlistEntry, entry_id)
        if entry is None:
            raise HTTPException(status_code=404, detail=f"wantlist entry {entry_id} not found")

        if request.status is not None:
            if request.status not in ("wanted", "acquired", "ignored"):
                raise HTTPException(status_code=400, detail="status must be wanted, acquired, or ignored")
            entry.status = request.status
        if request.note is not None:
            entry.note = request.note
        if request.title is not None:
            entry.title = request.title
        if request.artist is not None:
            entry.artist = request.artist
        if request.album is not None:
            entry.album = request.album

        session.commit()
        session.refresh(entry)
        in_lib = entry.matched_track_id is not None
        if not in_lib and entry.title:
            in_lib, _ = _check_in_library(engine, entry.title, entry.artist)
        return _entry_to_response(entry, in_lib)


@router.delete("/{entry_id}", response_model=dict[str, Any])
def delete_entry(
    entry_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Remove a wantlist entry."""
    with get_session(engine) as session:
        entry = session.get(WantlistEntry, entry_id)
        if entry is None:
            raise HTTPException(status_code=404, detail=f"wantlist entry {entry_id} not found")
        session.delete(entry)
        session.commit()
        return {"deleted": True, "id": entry_id}
