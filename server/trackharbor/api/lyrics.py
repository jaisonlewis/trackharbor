"""Lyrics API endpoints (S4).

GET    /api/v1/lyrics/{audio_file_id}        — get lyrics for a track
POST   /api/v1/lyrics/{audio_file_id}        — write lyrics sidecar
POST   /api/v1/lyrics/{audio_file_id}/fetch  — fetch from LRCLIB
GET    /api/v1/lyrics/{audio_file_id}/lrc    — get LRC format text
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from ..config import get_settings
from ..db.session import get_session
from ..lyrics.lrclib import LRCLIBError, get_best_match, to_lrc
from ..lyrics.schema import LyricLine, Lyrics, LyricWord
from ..lyrics.sidecar import (
    read_lyrics_json,
    write_all_sidecars,
)
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/lyrics", tags=["lyrics"])


# --- Models ----------------------------------------------------------------


class LyricWordModel(BaseModel):
    """A single word with optional sync timestamp (word-level karaoke)."""

    text: str
    time: float | None = None


class LyricLineModel(BaseModel):
    text: str
    time: float | None = None
    words: list[LyricWordModel] = Field(default_factory=list)
    voice: str = "lead"  # S10: vocal track for overlapping lines (duets, backing)


class LyricsModel(BaseModel):
    """Lyrics in trackharbor.lyrics/1 format."""

    schema_: str = Field(default="trackharbor.lyrics/1", alias="schema")
    title: str
    artist: str
    duration_seconds: float | None = None
    synced: bool = False
    sync_mode: str = "none"  # "none", "line", or "word"
    lines: list[LyricLineModel] = Field(default_factory=list)
    source: str = "manual"
    provenance: dict[str, Any] = Field(default_factory=dict)
    locked_by_user: bool = False

    model_config = {"populate_by_name": True}


class FetchLyricsRequest(BaseModel):
    """Request to fetch lyrics from LRCLIB."""

    artist: str | None = None
    title: str | None = None
    album: str | None = None
    duration: float | None = None


class FetchLyricsResponse(BaseModel):
    """Response from lyrics fetch."""

    audio_file_id: int
    fetched: bool
    lyrics: LyricsModel | None = None
    error: str | None = None


class LrcResponse(BaseModel):
    """LRC format text response."""

    audio_file_id: int
    lrc: str | None = None


# --- Endpoints -------------------------------------------------------------


def _get_audio_file_path(engine: Engine, audio_file_id: int) -> tuple[Path, Path]:
    """Return (audio_file_path, music_root) for an audio file ID."""
    from ..db.models.catalog import AudioFile

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is None:
            raise HTTPException(status_code=404, detail=f"audio_file {audio_file_id} not found")
        music_root = Path(settings.music_root)
        return music_root / (af.canonical_path or af.relative_path), music_root


@router.get("/{audio_file_id}", response_model=LyricsModel)
def get_lyrics(
    audio_file_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> LyricsModel:
    """Get lyrics for a track (reads the .lyrics.json sidecar)."""
    audio_path, music_root = _get_audio_file_path(engine, audio_file_id)
    lyrics = read_lyrics_json(audio_path, music_root)
    if lyrics is None:
        raise HTTPException(status_code=404, detail="no lyrics sidecar found")
    return LyricsModel(**lyrics.to_dict())


@router.post("/{audio_file_id}", response_model=LyricsModel)
def post_lyrics(
    audio_file_id: int,
    request: LyricsModel,
    engine: Engine = Depends(get_engine_dependency),
) -> LyricsModel:
    """Write lyrics sidecar for a track."""
    audio_path, music_root = _get_audio_file_path(engine, audio_file_id)

    lyrics = Lyrics(
        title=request.title,
        artist=request.artist,
        duration_seconds=request.duration_seconds,
        synced=request.synced,
        sync_mode=request.sync_mode,  # type: ignore[arg-type]
        lines=[
            LyricLine(
                text=line.text,
                time=line.time,
                words=[LyricWord(text=w.text, time=w.time) for w in line.words],
                voice=line.voice,
            )
            for line in request.lines
        ],
        source=request.source,
        provenance=request.provenance,
        # Manual writes lock the lyrics so automated fetch cannot overwrite.
        locked_by_user=True,
    )
    write_all_sidecars(audio_path, music_root, lyrics)

    return LyricsModel(**lyrics.to_dict())


@router.post("/{audio_file_id}/fetch", response_model=FetchLyricsResponse)
def post_fetch_lyrics(
    audio_file_id: int,
    request: FetchLyricsRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> FetchLyricsResponse:
    """Fetch lyrics from LRCLIB and write the sidecar."""
    from ..db.models.catalog import AudioFile

    audio_path, music_root = _get_audio_file_path(engine, audio_file_id)

    # Plan S4 acceptance: "User-edited lyrics are never silently overwritten."
    existing = read_lyrics_json(audio_path, music_root)
    if existing is not None and existing.locked_by_user:
        return FetchLyricsResponse(
            audio_file_id=audio_file_id,
            fetched=False,
            error="lyrics are locked by user edit; use force=true to override",
        )

    # Get artist/title from request or DB tags.
    artist = request.artist
    title = request.title
    if not artist or not title:
        with get_session(engine) as session:
            af = session.get(AudioFile, audio_file_id)
            if af is None:
                raise HTTPException(status_code=404, detail=f"audio_file {audio_file_id} not found")
            tags = af.tags
            # Prefer track_artist (per-track, correct for compilations) over
            # artist (which may be wrong on compilation files).
            artist = artist or tags.get("track_artist") or tags.get("artist", "")
            title = title or tags.get("title", "")

    if not artist or not title:
        return FetchLyricsResponse(
            audio_file_id=audio_file_id,
            fetched=False,
            error="no artist/title available for lookup",
        )

    try:
        lyrics = get_best_match(
            artist,
            title,
            album=request.album,
            duration=request.duration,
        )
    except LRCLIBError as exc:
        return FetchLyricsResponse(audio_file_id=audio_file_id, fetched=False, error=str(exc))

    if lyrics is None:
        return FetchLyricsResponse(
            audio_file_id=audio_file_id, fetched=False, error="no lyrics found"
        )

    write_all_sidecars(audio_path, music_root, lyrics)

    return FetchLyricsResponse(
        audio_file_id=audio_file_id,
        fetched=True,
        lyrics=LyricsModel(**lyrics.to_dict()),
    )


@router.get("/{audio_file_id}/lrc", response_model=LrcResponse)
def get_lrc(
    audio_file_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> LrcResponse:
    """Get lyrics in LRC text format."""
    audio_path, music_root = _get_audio_file_path(engine, audio_file_id)
    lyrics = read_lyrics_json(audio_path, music_root)
    if lyrics is None:
        raise HTTPException(status_code=404, detail="no lyrics sidecar found")
    return LrcResponse(audio_file_id=audio_file_id, lrc=to_lrc(lyrics))


class AlignLyricsResponse(BaseModel):
    """Response from forced alignment."""

    audio_file_id: int
    aligned: bool
    lyrics: LyricsModel | None = None
    sync_mode: str = "line"
    error: str | None = None


@router.post("/{audio_file_id}/align", response_model=AlignLyricsResponse)
def post_align_lyrics(
    audio_file_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> AlignLyricsResponse:
    """Run forced alignment on plain lyrics.

    Takes existing plain (unsynced) lyrics and aligns them to the audio
    using vocal segment detection. Produces line-level and word-level
    timestamps. Plan §13.3: forced alignment for plain lyrics.
    """
    from ..db.models.catalog import AudioFile
    from ..lyrics.alignment import align_lyrics

    audio_path, music_root = _get_audio_file_path(engine, audio_file_id)

    existing = read_lyrics_json(audio_path, music_root)
    if existing is None:
        return AlignLyricsResponse(
            audio_file_id=audio_file_id,
            aligned=False,
            error="no lyrics sidecar found; fetch or write lyrics first",
        )

    if existing.synced and existing.sync_mode != "none":
        return AlignLyricsResponse(
            audio_file_id=audio_file_id,
            aligned=False,
            error=f"lyrics already synced (mode={existing.sync_mode}); nothing to align",
        )

    if not existing.lines:
        return AlignLyricsResponse(
            audio_file_id=audio_file_id,
            aligned=False,
            error="no lyric lines to align",
        )

    # Get duration from the associated track.
    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is None:
            raise HTTPException(status_code=404, detail=f"audio_file {audio_file_id} not found")
        duration = 0.0
        if af.track_id:
            from ..db.models.catalog import Track

            track = session.get(Track, af.track_id)
            if track and track.duration_seconds:
                duration = float(track.duration_seconds)

    if duration <= 0:
        return AlignLyricsResponse(
            audio_file_id=audio_file_id,
            aligned=False,
            error="audio duration unknown; run ffprobe analysis first",
        )

    # Run alignment.
    aligned_lines = align_lyrics(existing.lines, audio_path, duration)

    # Update the lyrics object.
    existing.lines = aligned_lines
    existing.synced = True
    existing.sync_mode = "word" if any(line.words for line in aligned_lines) else "line"
    existing.source = f"{existing.source}+forced_alignment"

    # Write back all sidecar formats.
    write_all_sidecars(audio_path, music_root, existing)

    return AlignLyricsResponse(
        audio_file_id=audio_file_id,
        aligned=True,
        lyrics=LyricsModel(**existing.to_dict()),
        sync_mode=existing.sync_mode,
    )


# --- Spec-compliant path aliases (compat) -----------------------------------


compat_router = APIRouter(prefix="/api/v1", tags=["compat"])


@compat_router.get("/tracks/{track_id}/lyrics")
def alias_track_lyrics(
    track_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``GET /api/v1/lyrics/{audio_file_id}``.

    The spec uses ``/tracks/{id}/lyrics`` but the implementation keys
    lyrics by ``audio_file_id``. This alias resolves the track to its
    audio file and delegates.
    """
    from ..db.models.catalog import AudioFile, Track
    from ..db.session import get_session
    from .lyrics import get_lyrics

    with get_session(engine) as session:
        track = session.get(Track, track_id)
        if track is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail=f"track {track_id} not found")
        audio_file = (
            session.query(AudioFile).filter_by(track_id=track_id).first()
        )
        if audio_file is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="track has no audio file")

    return get_lyrics(audio_file.id)


@compat_router.put("/tracks/{track_id}/lyrics")
def alias_track_lyrics_put(
    track_id: int,
    request: dict[str, Any],
    engine: Engine = Depends(get_engine_dependency),
) -> Any:
    """Alias for ``POST /api/v1/lyrics/{audio_file_id}``.

    The spec uses ``PUT /tracks/{id}/lyrics`` but the implementation uses
    ``POST /lyrics/{audio_file_id}``. This alias resolves the track to its
    audio file and delegates.

    **Idempotent replacement semantics**: PUT is idempotent — calling it
    multiple times with the same body produces the same result. The
    underlying ``write_all_sidecars()`` overwrites the .lyrics.json,
    .lyricsfile.yaml, and .lrc files completely, so repeated PUT calls
    with the same body yield identical sidecar state. This matches the
    HTTP PUT semantic (full replacement, not partial update).
    """
    from ..db.models.catalog import AudioFile, Track
    from ..db.session import get_session
    from .lyrics import LyricsModel, post_lyrics

    with get_session(engine) as session:
        track = session.get(Track, track_id)
        if track is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail=f"track {track_id} not found")
        audio_file = (
            session.query(AudioFile).filter_by(track_id=track_id).first()
        )
        if audio_file is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="track has no audio file")

    body = LyricsModel(**request)
    return post_lyrics(audio_file.id, body, engine)
