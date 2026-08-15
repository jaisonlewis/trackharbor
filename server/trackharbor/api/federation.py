"""Federation API endpoints (plan S12).

Federation is **client-orchestrated**: this server stores a registry of
*pointers* to other TrackHarbor hosts (server id + API URL) and exposes its
own library data in a portable form. It never stores credentials for a remote
host and never requires them. The federated search endpoint contacts
registered remote hosts on behalf of the caller using httpx, but only with
public, unauthenticated GET requests — a remote host being offline simply
yields no results for that host and does not affect the others.

Endpoints:

- ``GET    /api/v1/federation/hosts``                  — list known hosts
- ``POST   /api/v1/federation/hosts``                  — register a host
- ``GET    /api/v1/federation/hosts/{server_id}``      — get host info
- ``DELETE /api/v1/federation/hosts/{server_id}``      — remove a host
- ``GET    /api/v1/federation/logical/{mb_recording_id}`` — logical recording group
- ``GET    /api/v1/federation/search?q=``              — federated search
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..federation import (
    HostInfo,
    group_logical_recordings,
)
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/federation", tags=["federation"])

# Per-host request timeout for federated search. Short so one slow/offline
# host does not block the others (acceptance: one host offline has no effect
# on the other).
_REMOTE_TIMEOUT_SECONDS = 5.0


def get_http_client() -> Iterator[httpx.Client]:
    """Dependency that provides an httpx client for cross-host queries.

    Tests override this via ``app.dependency_overrides`` to inject a mock
    transport. The server never sends credentials to a remote host — only
    unauthenticated GET requests.
    """
    client = httpx.Client()
    try:
        yield client
    finally:
        client.close()


# --- Models ----------------------------------------------------------------


class HostRegisterRequest(BaseModel):
    """Body for registering a remote host."""

    server_id: str = Field(..., description="stable server id of the remote host")
    display_name: str = Field(..., description="human-readable name")
    api_url: str = Field(..., description="base API URL of the remote host")
    api_version: str | None = Field(default=None, description="remote API version label")
    capabilities: list[dict[str, Any]] = Field(default_factory=list)


class HostResponse(BaseModel):
    server_id: str
    display_name: str
    api_url: str
    api_version: str | None = None
    capabilities: list[dict[str, Any]] = Field(default_factory=list)
    last_seen_at: str | None = None
    created_at: str


class HostListResponse(BaseModel):
    hosts: list[HostResponse] = Field(default_factory=list)


class SourceSummaryResponse(BaseModel):
    host_id: str
    track_id: int | str
    quality: str | None = None
    codec: str | None = None
    available: bool = True


class LogicalRecordingResponse(BaseModel):
    logical_id_kind: str
    logical_id_value: str
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    duration_seconds: float | None = None
    sources: list[SourceSummaryResponse] = Field(default_factory=list)


class FederatedTrackHit(BaseModel):
    """A single track hit from a federated search, tagged with its host."""

    host_id: str
    track_id: int | str
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    duration_seconds: float | None = None
    musicbrainz_id: str | None = None
    codec: str | None = None


class FederatedSearchResponse(BaseModel):
    query: str
    results: list[FederatedTrackHit] = Field(default_factory=list)
    errors: dict[str, str] = Field(
        default_factory=dict,
        description="host_id -> error message for hosts that could not be queried",
    )


# --- Helpers ---------------------------------------------------------------


def _row_to_response(row: Any) -> HostResponse:
    return HostResponse(
        server_id=row.server_id,
        display_name=row.display_name,
        api_url=row.api_url,
        api_version=row.api_version,
        capabilities=row.capabilities or [],
        last_seen_at=row.last_seen_at.isoformat() if row.last_seen_at else None,
        created_at=row.created_at.isoformat(),
    )


def _local_tracks_with_mb(engine: Engine, mb_recording_id: str) -> list[dict[str, Any]]:
    """Return local tracks matching a MusicBrainz recording id, as plain dicts.

    One source entry is produced per AudioFile (so a FLAC + MP3 pair of the
    same recording yields two sources, not one).
    """
    from ..db.models.catalog import Album, Artist, AudioFile, Track

    out: list[dict[str, Any]] = []
    with get_session(engine) as session:
        tracks = session.scalars(select(Track).where(Track.musicbrainz_id == mb_recording_id)).all()
        for t in tracks:
            album = session.get(Album, t.album_id) if t.album_id else None
            artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
            audio_files = session.scalars(select(AudioFile).where(AudioFile.track_id == t.id)).all()
            if not audio_files:
                out.append(
                    {
                        "host_id": "local",
                        "track_id": t.id,
                        "title": t.title,
                        "artist": artist.name if artist else None,
                        "album": album.title if album else None,
                        "duration_seconds": t.duration_seconds,
                        "musicbrainz_id": t.musicbrainz_id,
                        "fingerprint": None,
                        "quality": _quality_for_codec(None),
                        "codec": None,
                        "available": True,
                    }
                )
            for af in audio_files:
                out.append(
                    {
                        "host_id": "local",
                        "track_id": t.id,
                        "title": t.title,
                        "artist": artist.name if artist else None,
                        "album": album.title if album else None,
                        "duration_seconds": t.duration_seconds,
                        "musicbrainz_id": t.musicbrainz_id,
                        "fingerprint": None,
                        "quality": _quality_for_codec(af.codec),
                        "codec": af.codec,
                        "available": True,
                    }
                )
    return out


def _quality_for_codec(codec: str | None) -> str | None:
    if codec is None:
        return None
    c = codec.lower()
    if c in {"flac", "alac", "wav", "aiff"}:
        return "lossless"
    if c in {"opus", "aac", "m4a"}:
        return "high"
    return "lossy"


def _group_to_response(group: Any) -> LogicalRecordingResponse:
    return LogicalRecordingResponse(
        logical_id_kind=group.logical_id.kind,
        logical_id_value=group.logical_id.value,
        title=group.title,
        artist=group.artist,
        album=group.album,
        duration_seconds=group.duration_seconds,
        sources=[
            SourceSummaryResponse(
                host_id=s.host_id,
                track_id=s.track_id,
                quality=s.quality,
                codec=s.codec,
                available=s.available,
            )
            for s in group.sources
        ],
    )


def _fetch_remote_logical(
    client: httpx.Client, host: HostInfo, mb_recording_id: str
) -> list[dict[str, Any]]:
    """Fetch logical-recording sources from a remote host (unauthenticated)."""
    url = host.api_url.rstrip("/") + f"/api/v1/federation/logical/{mb_recording_id}"
    resp = client.get(url, timeout=_REMOTE_TIMEOUT_SECONDS)
    resp.raise_for_status()
    body = resp.json()
    sources = body.get("sources", [])
    out: list[dict[str, Any]] = []
    for s in sources:
        out.append(
            {
                "host_id": host.server_id,
                "track_id": s.get("track_id"),
                "title": body.get("title"),
                "artist": body.get("artist"),
                "album": body.get("album"),
                "duration_seconds": body.get("duration_seconds"),
                "musicbrainz_id": mb_recording_id,
                "fingerprint": None,
                "quality": s.get("quality"),
                "codec": s.get("codec"),
                "available": s.get("available", True),
            }
        )
    return out


def _fetch_remote_search(client: httpx.Client, host: HostInfo, query: str) -> list[dict[str, Any]]:
    """Search a remote host's library (unauthenticated GET)."""
    url = host.api_url.rstrip("/") + "/api/v1/library/search"
    resp = client.get(url, params={"q": query}, timeout=_REMOTE_TIMEOUT_SECONDS)
    resp.raise_for_status()
    body = resp.json()
    out: list[dict[str, Any]] = []
    for t in body.get("tracks", []):
        out.append(
            {
                "host_id": host.server_id,
                "track_id": t.get("track_id"),
                "title": t.get("title"),
                "artist": t.get("artist"),
                "album": t.get("album"),
                "duration_seconds": t.get("duration_seconds"),
                "musicbrainz_id": t.get("musicbrainz_id"),
                "codec": t.get("codec"),
            }
        )
    return out


def _registered_hosts(engine: Engine) -> list[HostInfo]:
    from ..db.models.federation import FederatedHost

    with get_session(engine) as session:
        rows = session.scalars(select(FederatedHost)).all()
        return [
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


# --- Endpoints -------------------------------------------------------------


@router.get("/hosts", response_model=HostListResponse)
def list_hosts(engine: Engine = Depends(get_engine_dependency)) -> HostListResponse:
    """List known federated hosts (empty initially)."""
    from ..db.models.federation import FederatedHost

    with get_session(engine) as session:
        rows = session.scalars(select(FederatedHost).order_by(FederatedHost.display_name)).all()
        return HostListResponse(hosts=[_row_to_response(r) for r in rows])


@router.post("/hosts", response_model=HostResponse, status_code=201)
def register_host(
    body: HostRegisterRequest, engine: Engine = Depends(get_engine_dependency)
) -> HostResponse:
    """Register a remote host (upsert by server_id)."""
    from ..db.models.federation import FederatedHost

    with get_session(engine) as session:
        row = session.scalar(select(FederatedHost).where(FederatedHost.server_id == body.server_id))
        if row is None:
            row = FederatedHost(
                server_id=body.server_id,
                display_name=body.display_name,
                api_url=body.api_url,
                api_version=body.api_version,
                capabilities=body.capabilities,
                last_seen_at=datetime.now(UTC),
            )
            session.add(row)
        else:
            row.display_name = body.display_name
            row.api_url = body.api_url
            row.api_version = body.api_version
            row.capabilities = body.capabilities
            row.last_seen_at = datetime.now(UTC)
        session.flush()
        return _row_to_response(row)


@router.get("/hosts/{server_id}", response_model=HostResponse)
def get_host(server_id: str, engine: Engine = Depends(get_engine_dependency)) -> HostResponse:
    """Get a single registered host."""
    from ..db.models.federation import FederatedHost

    with get_session(engine) as session:
        row = session.scalar(select(FederatedHost).where(FederatedHost.server_id == server_id))
        if row is None:
            raise HTTPException(status_code=404, detail=f"host {server_id} not found")
        return _row_to_response(row)


@router.delete("/hosts/{server_id}", status_code=204)
def remove_host(server_id: str, engine: Engine = Depends(get_engine_dependency)) -> None:
    """Remove a registered host."""
    from ..db.models.federation import FederatedHost

    with get_session(engine) as session:
        row = session.scalar(select(FederatedHost).where(FederatedHost.server_id == server_id))
        if row is None:
            raise HTTPException(status_code=404, detail=f"host {server_id} not found")
        session.delete(row)


@router.get("/logical/{mb_recording_id}", response_model=LogicalRecordingResponse)
def get_logical_recording(
    mb_recording_id: str,
    engine: Engine = Depends(get_engine_dependency),
    client: httpx.Client = Depends(get_http_client),
) -> LogicalRecordingResponse:
    """Get a logical recording group across the local host and registered remote hosts.

    Physical files are never merged: each host contributes its own
    :class:`SourceSummary` entries. Remote hosts are queried with
    unauthenticated GET requests; an offline host contributes no sources and
    does not affect the others.
    """
    tracks: list[dict[str, Any]] = _local_tracks_with_mb(engine, mb_recording_id)

    hosts = _registered_hosts(engine)
    for host in hosts:
        try:
            tracks.extend(_fetch_remote_logical(client, host, mb_recording_id))
        except Exception:  # offline host is non-fatal
            continue

    groups = group_logical_recordings(tracks)
    # The requested MB id should produce exactly one mbid-kind group.
    for g in groups:
        if g.logical_id.kind == "mbid" and g.logical_id.value == mb_recording_id:
            return _group_to_response(g)
    # Fallback: if no local/remote track had the MB id, return an empty group
    # keyed by the requested id so callers can distinguish "known but absent"
    # from "unknown id".
    return LogicalRecordingResponse(
        logical_id_kind="mbid",
        logical_id_value=mb_recording_id,
        sources=[],
    )


@router.get("/search", response_model=FederatedSearchResponse)
def federated_search(
    q: str = Query(..., min_length=1, description="Search query"),
    engine: Engine = Depends(get_engine_dependency),
    client: httpx.Client = Depends(get_http_client),
) -> FederatedSearchResponse:
    """Search the local library plus all registered remote hosts.

    Each remote host is queried with an unauthenticated GET to its
    ``/api/v1/library/search`` endpoint. A host that errors or times out is
    recorded in ``errors`` and does not affect results from other hosts.
    """
    from ..db.models.catalog import Album, Artist, AudioFile, Track

    results: list[dict[str, Any]] = []
    errors: dict[str, str] = {}

    # Local search.
    pattern = f"%{q}%"
    with get_session(engine) as session:
        tracks = session.scalars(select(Track).where(Track.title.ilike(pattern)).limit(20)).all()
        for t in tracks:
            album = session.get(Album, t.album_id) if t.album_id else None
            artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
            audio_file = session.scalar(
                select(AudioFile).where(AudioFile.track_id == t.id).limit(1)
            )
            results.append(
                {
                    "host_id": "local",
                    "track_id": t.id,
                    "title": t.title,
                    "artist": artist.name if artist else None,
                    "album": album.title if album else None,
                    "duration_seconds": t.duration_seconds,
                    "musicbrainz_id": t.musicbrainz_id,
                    "codec": audio_file.codec if audio_file else None,
                }
            )

    # Remote search.
    hosts = _registered_hosts(engine)
    for host in hosts:
        try:
            results.extend(_fetch_remote_search(client, host, q))
        except Exception as exc:  # offline host is non-fatal
            errors[host.server_id] = str(exc)

    return FederatedSearchResponse(
        query=q,
        results=[FederatedTrackHit(**r) for r in results],
        errors=errors,
    )


class DuplicateGroupResponse(BaseModel):
    """A group of duplicate tracks across hosts."""

    logical_id_kind: str
    logical_id_value: str
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    sources: list[SourceSummaryResponse] = Field(default_factory=list)
    is_duplicate: bool = True


class FederatedDuplicatesResponse(BaseModel):
    """Cross-host duplicate grouping result."""

    total_groups: int
    duplicate_groups: int
    groups: list[DuplicateGroupResponse] = Field(default_factory=list)
    errors: dict[str, str] = Field(default_factory=dict)


@router.get("/duplicates", response_model=FederatedDuplicatesResponse)
def federated_duplicates(
    engine: Engine = Depends(get_engine_dependency),
    client: httpx.Client = Depends(get_http_client),
) -> FederatedDuplicatesResponse:
    """Group all tracks across the local host and registered remote hosts by
    logical recording ID. Groups with more than one source are duplicates.

    This implements the Phase 9 cross-host duplicate grouping requirement:
    tracks on different hosts that represent the same recording (by MBID,
    fingerprint, or normalised metadata) are grouped together so the user
    can choose which source to stream from.

    Remote hosts are queried with unauthenticated GET requests to their
    ``/api/v1/library/tracks`` endpoint; an offline host is recorded in
    ``errors`` and does not affect the result.
    """
    all_tracks: list[dict[str, Any]] = []
    errors: dict[str, str] = {}

    # Gather local tracks.
    from ..db.models.catalog import Album, Artist, AudioFile, Track

    with get_session(engine) as session:
        tracks = session.scalars(select(Track).limit(500)).all()
        for t in tracks:
            album = session.get(Album, t.album_id) if t.album_id else None
            artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
            af = session.scalar(select(AudioFile).where(AudioFile.track_id == t.id).limit(1))
            all_tracks.append({
                "host_id": "local",
                "track_id": t.id,
                "title": t.title,
                "artist": artist.name if artist else None,
                "album": album.title if album else None,
                "duration_seconds": t.duration_seconds,
                "musicbrainz_id": t.musicbrainz_id,
                "codec": af.codec if af else None,
                "quality": _quality_for_codec(af.codec) if af else None,
                "available": True,
            })

    # Gather remote tracks.
    hosts = _registered_hosts(engine)
    for host in hosts:
        try:
            url = host.api_url.rstrip("/") + "/api/v1/library/tracks"
            resp = client.get(url, params={"limit": 500}, timeout=_REMOTE_TIMEOUT_SECONDS)
            resp.raise_for_status()
            body = resp.json()
            for t in body.get("items", body.get("tracks", [])):
                all_tracks.append({
                    "host_id": host.server_id,
                    "track_id": t.get("track_id") or t.get("id"),
                    "title": t.get("title"),
                    "artist": t.get("artist"),
                    "album": t.get("album"),
                    "duration_seconds": t.get("duration_seconds"),
                    "musicbrainz_id": t.get("musicbrainz_id"),
                    "codec": t.get("codec"),
                    "quality": _quality_for_codec(t.get("codec")),
                    "available": True,
                })
        except Exception as exc:
            errors[host.server_id] = str(exc)

    # Group by logical ID.
    groups = group_logical_recordings(all_tracks)
    group_responses: list[DuplicateGroupResponse] = []
    dup_count = 0
    for g in groups:
        is_dup = len(g.sources) > 1
        if is_dup:
            dup_count += 1
        group_responses.append(DuplicateGroupResponse(
            logical_id_kind=g.logical_id.kind,
            logical_id_value=g.logical_id.value,
            title=g.title,
            artist=g.artist,
            album=g.album,
            sources=[
                SourceSummaryResponse(
                    host_id=s.host_id,
                    track_id=s.track_id,
                    quality=s.quality,
                    codec=s.codec,
                    available=s.available,
                )
                for s in g.sources
            ],
            is_duplicate=is_dup,
        ))

    return FederatedDuplicatesResponse(
        total_groups=len(group_responses),
        duplicate_groups=dup_count,
        groups=group_responses,
        errors=errors,
    )
