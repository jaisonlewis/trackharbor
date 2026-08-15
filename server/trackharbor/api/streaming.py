"""Streaming API endpoints (S6).

GET    /api/v1/stream/{audio_file_id}           — stream an audio file
GET    /api/v1/stream/profiles                   — list transcode profiles
GET    /api/v1/stream/{audio_file_id}/info       — get stream info
GET    /api/v1/stream/{audio_file_id}/export     — export/download a file

Supports HTTP Range headers for seeking (S6 acceptance: range requests/seeking).
Includes ReplayGain/loudness metadata in stream info when available (S6).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy.engine import Engine

from ..streaming.local import LocalStreamingBackend
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/stream", tags=["streaming"])


# --- Endpoints -------------------------------------------------------------


@router.get("/profiles", response_model=list[dict[str, Any]])
def get_profiles() -> list[dict[str, Any]]:
    """List available transcode profiles."""
    from ..streaming.profiles import list_profiles

    return list_profiles()


@router.get("/{audio_file_id}/info", response_model=dict[str, Any])
def get_stream_info(
    audio_file_id: int,
    profile: str | None = Query(default=None),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get stream info for an audio file, including ReplayGain metadata."""
    backend = LocalStreamingBackend(engine)
    try:
        info = backend.get_stream_info(audio_file_id, profile=profile)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    result: dict[str, Any] = {
        "audio_file_id": info.audio_file_id,
        "relative_path": info.relative_path,
        "codec": info.codec,
        "duration": info.duration,
        "file_size": info.file_size,
        "stream_path": info.stream_path,
        "transcoded": info.transcoded,
        "profile": info.profile,
        "sample_rate": info.sample_rate,
        "channels": info.channels,
        "replaygain_gain_db": info.replaygain_gain_db,
    }

    return result


@router.get("/{audio_file_id}")
def stream_audio(
    audio_file_id: int,
    request: Request,
    profile: str | None = Query(default=None),
    replaygain: bool = Query(default=False, description="Apply ReplayGain loudness normalisation during transcoding"),
    range_header: str | None = Header(default=None, alias="Range"),
    engine: Engine = Depends(get_engine_dependency),
) -> FileResponse:
    """Stream an audio file, optionally transcoded to a different profile.

    Supports HTTP Range requests for seeking (S6).

    When ``replaygain=true`` and a transcode profile is specified, the
    FFmpeg volume filter is applied during transcoding to pre-normalise
    loudness (S6). This eliminates the need for client-side Web Audio API
    gain for transcoded streams.
    """
    backend = LocalStreamingBackend(engine)
    try:
        path, content_type, size = backend.stream(
            audio_file_id, profile=profile, apply_replaygain=replaygain
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    # If a Range header is present, serve a partial content response.
    if range_header:
        return _serve_range(path, content_type, size, range_header)

    # No Range header: serve the full file with Accept-Ranges for seeking.
    return FileResponse(
        path=str(path),
        media_type=content_type,
        headers={
            "Content-Length": str(size),
            "Accept-Ranges": "bytes",
        },
    )


@router.get("/{audio_file_id}/next-info")
def get_next_track_info(
    audio_file_id: int,
    profile: str | None = Query(default=None),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get stream info for the next track in the same album (S6 gapless).

    Returns the stream info for the track that follows ``audio_file_id``
    in the same album, ordered by track number. This allows clients to
    preload the next track for seamless gapless playback.

    Returns 404 if there is no next track (end of album).
    """
    from ..db.models.catalog import AudioFile, Track
    from ..db.session import get_session

    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is None:
            raise HTTPException(status_code=404, detail="audio_file not found")
        if af.track_id is None:
            raise HTTPException(status_code=404, detail="no associated track")

        track = session.get(Track, af.track_id)
        if track is None or track.album_id is None:
            raise HTTPException(status_code=404, detail="no associated album")

        # Find the next track in the album by track number.
        next_track = (
            session.query(Track)
            .filter(
                Track.album_id == track.album_id,
                Track.track_number > track.track_number,
            )
            .order_by(Track.track_number.asc())
            .first()
        )
        if next_track is None:
            raise HTTPException(status_code=404, detail="no next track in album")

        next_af = (
            session.query(AudioFile)
            .filter(AudioFile.track_id == next_track.id)
            .order_by(AudioFile.id.asc())
            .first()
        )
        if next_af is None:
            raise HTTPException(status_code=404, detail="no audio file for next track")

    backend = LocalStreamingBackend(engine)
    info = backend.get_stream_info(next_af.id, profile=profile)
    return {
        "audio_file_id": info.audio_file_id,
        "relative_path": info.relative_path,
        "codec": info.codec,
        "duration": info.duration,
        "file_size": info.file_size,
        "stream_path": info.stream_path,
        "transcoded": info.transcoded,
        "profile": info.profile,
        "sample_rate": info.sample_rate,
        "channels": info.channels,
        "replaygain_gain_db": info.replaygain_gain_db,
    }


@router.get("/{audio_file_id}/export")
def export_audio(
    audio_file_id: int,
    profile: str | None = Query(default=None, description="Transcode profile for export (none = original)"),
    engine: Engine = Depends(get_engine_dependency),
) -> FileResponse:
    """Export/download an audio file (S6 file export).

    Without a profile, downloads the original file.
    With a profile, downloads a transcoded copy.
    """
    backend = LocalStreamingBackend(engine)
    try:
        path, content_type, size = backend.stream(audio_file_id, profile=profile)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Determine a download filename.
    from ..db.models.catalog import AudioFile
    from ..db.session import get_session

    filename = f"track_{audio_file_id}"
    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af and (af.canonical_path or af.relative_path):
            from pathlib import Path

            filename = Path(af.canonical_path or af.relative_path).name

    return FileResponse(
        path=str(path),
        media_type=content_type,
        filename=filename,
        headers={
            "Content-Length": str(size),
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


# --- Helpers ----------------------------------------------------------------


def _parse_range(range_header: str, file_size: int) -> tuple[int, int]:
    """Parse a Range header value into (start, end) byte offsets."""
    try:
        unit, ranges = range_header.split("=")
        if unit.strip() != "bytes":
            raise ValueError("only byte ranges supported")
        start_str, end_str = ranges.split("-")
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
        if end >= file_size:
            end = file_size - 1
        if start > end:
            raise ValueError("invalid range")
        return start, end
    except (ValueError, IndexError) as exc:
        raise HTTPException(status_code=416, detail="Range Not Satisfiable") from exc


def _serve_range(
    path: Any, content_type: str, file_size: int, range_header: str
) -> FileResponse:
    """Serve a partial content response for a Range request."""
    start, end = _parse_range(range_header, file_size)
    content_length = end - start + 1

    return FileResponse(
        path=str(path),
        media_type=content_type,
        status_code=206,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Content-Length": str(content_length),
            "Accept-Ranges": "bytes",
        },
    )
