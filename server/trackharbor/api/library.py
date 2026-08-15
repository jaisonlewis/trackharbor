"""Playback/Library API endpoints (P1).

GET    /api/v1/library/artists                — list artists (paginated)
GET    /api/v1/library/artists/{id}           — artist detail
GET    /api/v1/library/artists/{id}/albums    — albums by artist
GET    /api/v1/library/albums                 — list albums (paginated)
GET    /api/v1/library/albums/{id}            — album detail
GET    /api/v1/library/albums/{id}/tracks     — tracks in album
GET    /api/v1/library/albums/duplicates      — find albums with same title
POST   /api/v1/library/albums/merge           — merge multiple albums into one
GET    /api/v1/library/tracks                 — list tracks (paginated)
GET    /api/v1/library/tracks/{id}            — track detail
GET    /api/v1/library/genres                 — list distinct genres with counts
GET    /api/v1/library/search                 — search artists/albums/tracks
GET    /api/v1/library/playlists              — list playlists
POST   /api/v1/library/playlists              — create playlist
GET    /api/v1/library/playlists/{id}         — playlist detail
DELETE /api/v1/library/playlists/{id}         — delete playlist
POST   /api/v1/library/playlists/{id}/tracks  — add track to playlist
DELETE /api/v1/library/playlists/{id}/tracks/{track_id} — remove track
GET    /api/v1/library/favourites             — list favourite tracks
POST   /api/v1/library/favourites/{track_id}  — favourite a track
DELETE /api/v1/library/favourites/{track_id}  — unfavourite
GET    /api/v1/library/history                — play history
POST   /api/v1/library/history                — record play
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..users.auth import AuthContext, authenticate, get_user_id_for_scoping
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/library", tags=["library"])


# --- Models ----------------------------------------------------------------


class ArtistSummary(BaseModel):
    artist_id: int
    name: str
    musicbrainz_id: str | None = None
    album_count: int = 0


class ArtistDetail(BaseModel):
    artist_id: int
    name: str
    musicbrainz_id: str | None = None
    album_count: int = 0
    track_count: int = 0
    created_at: str


class AlbumSummary(BaseModel):
    album_id: int
    title: str
    artist: str | None = None
    year: int | None = None
    genre: str | None = None
    album_artist: str | None = None
    musicbrainz_id: str | None = None
    track_count: int = 0


class DuplicateAlbumGroup(BaseModel):
    """A group of albums sharing the same title (case-insensitive)."""

    title: str
    albums: list[AlbumSummary] = Field(default_factory=list)


class MergeAlbumsRequest(BaseModel):
    """Request to merge multiple albums into one.

    All tracks from the source albums are re-pointed to the target album.
    Source albums are then deleted. The target album keeps its metadata;
    ``album_artist`` is set to ``"Various Artists"`` if the source albums
    have different artists (compilation behaviour).
    """

    target_album_id: int = Field(..., description="ID of the album to merge into")
    source_album_ids: list[int] = Field(
        ..., description="IDs of albums to merge into the target (and then delete)"
    )
    album_artist: str | None = Field(
        default=None,
        description="Optional override for album_artist (e.g. 'Various Artists')",
    )


class MergeAlbumsResponse(BaseModel):
    """Response from album merge."""

    target_album_id: int
    merged_count: int
    tracks_moved: int
    deleted_album_ids: list[int] = Field(default_factory=list)


class MergeAllResponse(BaseModel):
    """Response from bulk merge-all."""

    groups_merged: int
    total_albums_deleted: int
    total_tracks_moved: int
    deleted_album_ids: list[int] = Field(default_factory=list)


class AlbumDetail(BaseModel):
    album_id: int
    title: str
    artist: str | None = None
    artist_id: int | None = None
    year: int | None = None
    genre: str | None = None
    album_artist: str | None = None
    total_tracks: int | None = None
    total_discs: int | None = None
    musicbrainz_id: str | None = None
    track_count: int = 0
    created_at: str


class TrackSummary(BaseModel):
    track_id: int
    title: str
    artist: str | None = None
    artist_id: int | None = None
    album: str | None = None
    album_id: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    duration_seconds: float | None = None
    genre: str | None = None
    musicbrainz_id: str | None = None
    audio_file_id: int | None = None
    codec: str | None = None
    file_size: int | None = None
    stream_path: str | None = None


class TrackDetail(BaseModel):
    track_id: int
    title: str
    artist: str | None = None
    artist_id: int | None = None
    album: str | None = None
    album_id: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    duration_seconds: float | None = None
    genre: str | None = None
    musicbrainz_id: str | None = None
    # Audio file info
    audio_file_id: int | None = None
    codec: str | None = None
    file_size: int | None = None
    stream_path: str | None = None


class PaginatedResponse(BaseModel):
    items: list[Any] = Field(default_factory=list)
    total: int = 0
    limit: int = 50
    offset: int = 0


class SearchResponse(BaseModel):
    artists: list[ArtistSummary] = Field(default_factory=list)
    albums: list[AlbumSummary] = Field(default_factory=list)
    tracks: list[TrackSummary] = Field(default_factory=list)


class GenreSummary(BaseModel):
    name: str
    album_count: int = 0
    track_count: int = 0


class PlaylistCreate(BaseModel):
    name: str
    description: str | None = None


class PlaylistResponse(BaseModel):
    playlist_id: int
    name: str
    description: str | None = None
    track_count: int = 0
    created_at: str


class PlaylistDetail(PlaylistResponse):
    tracks: list[TrackSummary] = Field(default_factory=list)


class AddTrackRequest(BaseModel):
    track_id: int


class PlayHistoryEntry(BaseModel):
    track_id: int
    title: str
    artist: str | None = None
    artist_id: int | None = None
    album: str | None = None
    album_id: int | None = None
    played_at: str


class PlayHistoryRequest(BaseModel):
    track_id: int


class LibraryStatus(BaseModel):
    """Library health/summary (plan §15.1)."""

    total_artists: int = 0
    total_albums: int = 0
    total_tracks: int = 0
    total_audio_files: int = 0
    total_file_size: int = 0
    last_scan_date: str | None = None
    last_integrity_scan_date: str | None = None


class SimilarTrack(BaseModel):
    """A similar track with a similarity score."""

    track_id: int
    similarity_score: float


# --- Helpers ---------------------------------------------------------------


def _paginate(items: list[Any], total: int, limit: int, offset: int) -> dict[str, Any]:
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def _track_to_summary(
    session: Any,
    track: Any,
    audio_file: Any | None = None,
) -> TrackSummary:
    """Build a TrackSummary from a Track ORM row, loading Album/Artist/AudioFile.

    If ``audio_file`` is already fetched, pass it in to avoid a redundant query.
    """
    from ..db.models.catalog import Album, Artist, AudioFile

    album = session.get(Album, track.album_id) if track.album_id else None
    album_artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
    if audio_file is None:
        audio_file = session.scalars(
            select(AudioFile).where(AudioFile.track_id == track.id).limit(1)
        ).first()

    # Prefer the track's own artist (per-track, important for compilations).
    # Fall back to the album's artist for tracks that don't have one set.
    if track.artist:
        artist_name = track.artist
        artist_id = album_artist.id if album_artist else None
    else:
        artist_name = album_artist.name if album_artist else None
        artist_id = album_artist.id if album_artist else None

    return TrackSummary(
        track_id=track.id,
        title=track.title,
        artist=artist_name,
        artist_id=artist_id,
        album=album.title if album else None,
        album_id=album.id if album else None,
        track_number=track.track_number,
        disc_number=track.disc_number,
        duration_seconds=track.duration_seconds,
        genre=track.genre,
        musicbrainz_id=track.musicbrainz_id,
        audio_file_id=audio_file.id if audio_file else None,
        codec=audio_file.codec if audio_file else None,
        file_size=audio_file.file_size if audio_file else None,
        stream_path=f"/api/v1/stream/{audio_file.id}" if audio_file else None,
    )


# --- Artist endpoints ------------------------------------------------------


@router.get("/artists", response_model=PaginatedResponse)
def get_artists(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """List artists (paginated)."""
    from ..db.models.catalog import Album, Artist

    with get_session(engine) as session:
        total = session.scalar(select(func.count(Artist.id))) or 0
        artists = session.scalars(
            select(Artist).order_by(Artist.id).limit(limit).offset(offset)
        ).all()
        items: list[Any] = []
        for a in artists:
            album_count = (
                session.scalar(select(func.count(Album.id)).where(Album.artist_id == a.id)) or 0
            )
            items.append(
                ArtistSummary(
                    artist_id=a.id,
                    name=a.name,
                    musicbrainz_id=a.musicbrainz_id,
                    album_count=album_count,
                )
            )
        return _paginate(items, total, limit, offset)


@router.get("/artists/{artist_id}", response_model=ArtistDetail)
def get_artist(
    artist_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> ArtistDetail:
    """Get artist detail."""
    from ..db.models.catalog import Album, Artist, Track

    with get_session(engine) as session:
        artist = session.get(Artist, artist_id)
        if artist is None:
            raise HTTPException(status_code=404, detail=f"artist {artist_id} not found")
        album_count = (
            session.scalar(select(func.count(Album.id)).where(Album.artist_id == artist.id)) or 0
        )
        track_count = (
            session.scalar(
                select(func.count(Track.id))
                .join(Album, Track.album_id == Album.id)
                .where(Album.artist_id == artist.id)
            )
            or 0
        )
        return ArtistDetail(
            artist_id=artist.id,
            name=artist.name,
            musicbrainz_id=artist.musicbrainz_id,
            album_count=album_count,
            track_count=track_count,
            created_at=artist.created_at.isoformat(),
        )


@router.get("/artists/{artist_id}/albums", response_model=list[AlbumSummary])
def get_artist_albums(
    artist_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> list[AlbumSummary]:
    """List albums by an artist."""
    from ..db.models.catalog import Album, Artist, Track

    with get_session(engine) as session:
        artist = session.get(Artist, artist_id)
        if artist is None:
            raise HTTPException(status_code=404, detail=f"artist {artist_id} not found")
        albums = session.scalars(
            select(Album).where(Album.artist_id == artist_id).order_by(Album.year, Album.title)
        ).all()
        result: list[AlbumSummary] = []
        for al in albums:
            track_count = (
                session.scalar(select(func.count(Track.id)).where(Track.album_id == al.id)) or 0
            )
            result.append(
                AlbumSummary(
                    album_id=al.id,
                    title=al.title,
                    artist=artist.name,
                    year=al.year,
                    genre=al.genre,
                    album_artist=al.album_artist,
                    musicbrainz_id=al.musicbrainz_id,
                    track_count=track_count,
                )
            )
        return result


@router.get("/artists/{artist_id}/tracks", response_model=list[TrackSummary])
def get_artist_tracks(
    artist_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> list[TrackSummary]:
    """List all tracks by an artist (across all their albums)."""
    from ..db.models.catalog import Album, Artist, Track

    with get_session(engine) as session:
        artist = session.get(Artist, artist_id)
        if artist is None:
            raise HTTPException(status_code=404, detail=f"artist {artist_id} not found")
        tracks = session.scalars(
            select(Track)
            .join(Album, Track.album_id == Album.id)
            .where(Album.artist_id == artist_id)
            .order_by(Album.year, Album.title, Track.disc_number, Track.track_number)
        ).all()
        return [_track_to_summary(session, t) for t in tracks]


# --- Album endpoints -------------------------------------------------------


@router.get("/albums", response_model=PaginatedResponse)
def get_albums(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    genre: str | None = Query(None, description="Filter by genre (case-insensitive)"),
    year: int | None = Query(None, description="Filter by year"),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """List albums (paginated), optionally filtered by genre and/or year."""
    from ..db.models.catalog import Album, Artist, Track

    genre_val = genre if isinstance(genre, str) else None
    year_val = year if isinstance(year, int) else None
    with get_session(engine) as session:
        query = select(Album)
        count_query = select(func.count(Album.id))
        if genre_val is not None:
            query = query.where(Album.genre.ilike(genre_val))
            count_query = count_query.where(Album.genre.ilike(genre_val))
        if year_val is not None:
            query = query.where(Album.year == year_val)
            count_query = count_query.where(Album.year == year_val)
        total = session.scalar(count_query) or 0
        albums = session.scalars(
            query.order_by(Album.id).limit(limit).offset(offset)
        ).all()
        items: list[Any] = []
        for al in albums:
            artist = session.get(Artist, al.artist_id) if al.artist_id else None
            track_count = (
                session.scalar(select(func.count(Track.id)).where(Track.album_id == al.id)) or 0
            )
            items.append(
                AlbumSummary(
                    album_id=al.id,
                    title=al.title,
                    artist=artist.name if artist else None,
                    year=al.year,
                    genre=al.genre,
                    album_artist=al.album_artist,
                    musicbrainz_id=al.musicbrainz_id,
                    track_count=track_count,
                )
            )
        return _paginate(items, total, limit, offset)


@router.get("/albums/duplicates", response_model=list[DuplicateAlbumGroup])
def get_duplicate_albums(
    engine: Engine = Depends(get_engine_dependency),
) -> list[DuplicateAlbumGroup]:
    """Find albums that share the same title (case-insensitive).

    Returns groups of albums with the same title. Useful for finding
    compilations that were split by artist during import.
    """
    from ..db.models.catalog import Album, Artist, Track

    with get_session(engine) as session:
        # Find titles that appear more than once (case-insensitive).
        title_counts = (
            session.query(
                func.lower(Album.title).label("lower_title"),
                func.count(Album.id).label("cnt"),
            )
            .group_by(func.lower(Album.title))
            .having(func.count(Album.id) > 1)
            .all()
        )

        groups: list[DuplicateAlbumGroup] = []
        for row in title_counts:
            lower_title = row.lower_title
            albums = (
                session.query(Album)
                .filter(func.lower(Album.title) == lower_title)
                .order_by(Album.id)
                .all()
            )
            summaries: list[AlbumSummary] = []
            for al in albums:
                artist = session.get(Artist, al.artist_id) if al.artist_id else None
                track_count = (
                    session.query(func.count(Track.id))
                    .filter(Track.album_id == al.id)
                    .scalar()
                    or 0
                )
                summaries.append(
                    AlbumSummary(
                        album_id=al.id,
                        title=al.title,
                        artist=artist.name if artist else None,
                        year=al.year,
                        genre=al.genre,
                        album_artist=al.album_artist,
                        musicbrainz_id=al.musicbrainz_id,
                        track_count=track_count,
                    )
                )
            groups.append(DuplicateAlbumGroup(title=albums[0].title, albums=summaries))
        return groups


@router.get("/albums/{album_id}", response_model=AlbumDetail)
def get_album(
    album_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> AlbumDetail:
    """Get album detail."""
    from ..db.models.catalog import Album, Artist, Track

    with get_session(engine) as session:
        album = session.get(Album, album_id)
        if album is None:
            raise HTTPException(status_code=404, detail=f"album {album_id} not found")
        artist = session.get(Artist, album.artist_id) if album.artist_id else None
        track_count = (
            session.scalar(select(func.count(Track.id)).where(Track.album_id == album.id)) or 0
        )
        return AlbumDetail(
            album_id=album.id,
            title=album.title,
            artist=artist.name if artist else None,
            artist_id=album.artist_id,
            year=album.year,
            genre=album.genre,
            album_artist=album.album_artist,
            total_tracks=album.total_tracks,
            total_discs=album.total_discs,
            musicbrainz_id=album.musicbrainz_id,
            track_count=track_count,
            created_at=album.created_at.isoformat(),
        )


@router.get("/albums/{album_id}/tracks", response_model=list[TrackSummary])
def get_album_tracks(
    album_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> list[TrackSummary]:
    """List tracks in an album."""
    from ..db.models.catalog import Album, Track

    with get_session(engine) as session:
        album = session.get(Album, album_id)
        if album is None:
            raise HTTPException(status_code=404, detail=f"album {album_id} not found")
        tracks = session.scalars(
            select(Track)
            .where(Track.album_id == album_id)
            .order_by(Track.disc_number, Track.track_number)
        ).all()
        return [_track_to_summary(session, t) for t in tracks]


# --- Track endpoints -------------------------------------------------------


@router.get("/tracks", response_model=PaginatedResponse)
def get_tracks(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    genre: str | None = Query(default=None, description="Filter by genre (case-insensitive)"),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """List tracks (paginated), optionally filtered by genre."""
    from ..db.models.catalog import Track

    genre_val = genre if isinstance(genre, str) else None
    with get_session(engine) as session:
        query = select(Track)
        count_query = select(func.count(Track.id))
        if genre_val is not None:
            query = query.where(Track.genre.ilike(genre_val))
            count_query = count_query.where(Track.genre.ilike(genre_val))
        total = session.scalar(count_query) or 0
        tracks = session.scalars(
            query.order_by(Track.id).limit(limit).offset(offset)
        ).all()
        items = [_track_to_summary(session, t) for t in tracks]
        return _paginate(items, total, limit, offset)


@router.get("/tracks/{track_id}", response_model=TrackDetail)
def get_track(
    track_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> TrackDetail:
    """Get track detail."""
    from ..db.models.catalog import Album, Artist, AudioFile, Track

    with get_session(engine) as session:
        track = session.get(Track, track_id)
        if track is None:
            raise HTTPException(status_code=404, detail=f"track {track_id} not found")
        album = session.get(Album, track.album_id) if track.album_id else None
        artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
        audio_file = session.scalar(
            select(AudioFile).where(AudioFile.track_id == track_id).limit(1)
        )
        return TrackDetail(
            track_id=track.id,
            title=track.title,
            artist=artist.name if artist else None,
            artist_id=album.artist_id if album else None,
            album=album.title if album else None,
            album_id=track.album_id,
            track_number=track.track_number,
            disc_number=track.disc_number,
            duration_seconds=track.duration_seconds,
            genre=track.genre,
            musicbrainz_id=track.musicbrainz_id,
            audio_file_id=audio_file.id if audio_file else None,
            codec=audio_file.codec if audio_file else None,
            file_size=audio_file.file_size if audio_file else None,
            stream_path=f"/api/v1/stream/{audio_file.id}" if audio_file else None,
        )


# --- Search ----------------------------------------------------------------


@router.get("/search", response_model=SearchResponse)
def search(
    q: str = Query(..., min_length=1, description="Search query"),
    genre: str | None = Query(None, description="Filter by genre (case-insensitive)"),
    year: int | None = Query(None, description="Filter by year"),
    engine: Engine = Depends(get_engine_dependency),
) -> SearchResponse:
    """Search artists, albums, and tracks, optionally filtered by genre/year."""
    from ..db.models.catalog import Album, Artist, Track

    genre_val = genre if isinstance(genre, str) else None
    pattern = f"%{q}%"
    with get_session(engine) as session:
        artists = session.scalars(select(Artist).where(Artist.name.ilike(pattern)).limit(10)).all()

        album_query = select(Album).where(Album.title.ilike(pattern))
        if genre_val is not None:
            album_query = album_query.where(Album.genre.ilike(genre_val))
        if year is not None and isinstance(year, int):
            album_query = album_query.where(Album.year == year)
        albums = session.scalars(album_query.limit(10)).all()

        track_query = select(Track).where(Track.title.ilike(pattern))
        if genre_val is not None:
            track_query = track_query.where(Track.genre.ilike(genre_val))
        tracks = session.scalars(track_query.limit(10)).all()

        track_results = [_track_to_summary(session, t) for t in tracks]
        return SearchResponse(
            artists=[
                ArtistSummary(artist_id=a.id, name=a.name, musicbrainz_id=a.musicbrainz_id)
                for a in artists
            ],
            albums=[
                AlbumSummary(
                    album_id=al.id, title=al.title, year=al.year, genre=al.genre,
                    album_artist=al.album_artist, musicbrainz_id=al.musicbrainz_id,
                )
                for al in albums
            ],
            tracks=track_results,
        )


# --- Semantic search (S10) -------------------------------------------------


@router.get("/search/semantic", response_model=SearchResponse)
def semantic_search(
    q: str = Query(..., min_length=1, description="Free-form semantic query, e.g. 'dark atmospheric music with guitars'"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    engine: Engine = Depends(get_engine_dependency),
) -> SearchResponse:
    """Semantic search using track analysis embeddings (S10).

    Accepts free-form natural language queries like "dark atmospheric music
    with guitars" or "upbeat danceable pop" and returns tracks whose analysis
    embeddings (moods, styles, audio features) best match the query.

    The query is matched against stored moods/styles/genre tags and audio
    features (valence, arousal, danceability, energy) using keyword expansion
    and weighted scoring. No external LLM is required — the matching is
    deterministic and runs entirely server-side.
    """
    from ..db.models.catalog import Track
    from ..db.models.radio import TrackAnalysis

    query_lower = q.lower()
    # Expand the query into mood/style/genre keywords for matching.
    # This is a deterministic keyword-based approach that maps common
    # descriptors to the stored analysis fields.
    mood_keywords = _expand_mood_keywords(query_lower)
    style_keywords = _expand_style_keywords(query_lower)
    genre_keywords = _expand_genre_keywords(query_lower)

    with get_session(engine) as session:
        # Get all tracks with analysis data.
        analyses = session.scalars(
            select(TrackAnalysis).order_by(TrackAnalysis.track_id).limit(1000)
        ).all()

        scored: list[tuple[float, int]] = []
        for analysis in analyses:
            score = _score_semantic_match(
                analysis, mood_keywords, style_keywords, genre_keywords, query_lower
            )
            if score > 0:
                scored.append((score, analysis.track_id))

        # Sort by score descending and take top N.
        scored.sort(key=lambda x: x[0], reverse=True)
        top_track_ids = [tid for _, tid in scored[:limit]]

        if not top_track_ids:
            # Fallback: try keyword search on track/album titles.
            return search(q=q, engine=engine)

        # Build TrackSummary results.
        track_results: list[TrackSummary] = []
        for tid in top_track_ids:
            t = session.get(Track, tid)
            if not t:
                continue
            track_results.append(_track_to_summary(session, t))

        return SearchResponse(
            artists=[],
            albums=[],
            tracks=track_results,
        )


def _expand_mood_keywords(query: str) -> set[str]:
    """Expand a free-form query into mood keywords for matching."""
    moods: set[str] = set()
    mood_map = {
        "dark": {"dark", "brooding", "gloomy", "moody"},
        "happy": {"happy", "joyful", "cheerful", "upbeat"},
        "sad": {"sad", "melancholic", "somber", "depressing"},
        "energetic": {"energetic", "high-energy", "intense", "powerful"},
        "calm": {"calm", "peaceful", "relaxing", "serene", "ambient"},
        "aggressive": {"aggressive", "angry", "heavy", "brutal"},
        "atmospheric": {"atmospheric", "ethereal", "dreamy", "spacious"},
        "romantic": {"romantic", "tender", "intimate"},
        "party": {"party", "fun", "celebratory"},
    }
    for key, synonyms in mood_map.items():
        if key in query or any(s in query for s in synonyms):
            moods.update(synonyms)
            moods.add(key)
    return moods


def _expand_style_keywords(query: str) -> set[str]:
    """Expand a free-form query into style keywords for matching."""
    styles: set[str] = set()
    style_map = {
        "acoustic": {"acoustic", "unplugged", "stripped"},
        "electronic": {"electronic", "synth", "digital", "edm"},
        "rock": {"rock", "guitar", "bands", "distorted"},
        "jazz": {"jazz", "swing", "improvisation"},
        "classical": {"classical", "orchestral", "symphony"},
        "folk": {"folk", "acoustic", "traditional"},
        "metal": {"metal", "heavy", "shredding"},
        "pop": {"pop", "catchy", "mainstream"},
        "hip hop": {"hip hop", "hiphop", "rap", "beat"},
        "ambient": {"ambient", "drone", "soundscape"},
    }
    for key, synonyms in style_map.items():
        if key in query or any(s in query for s in synonyms):
            styles.update(synonyms)
            styles.add(key)
    return styles


def _expand_genre_keywords(query: str) -> set[str]:
    """Expand a free-form query into genre keywords for matching."""
    genres: set[str] = set()
    genre_map = {
        "rock": {"rock", "alternative", "indie rock", "punk"},
        "pop": {"pop", "pop rock", "synth pop"},
        "electronic": {"electronic", "edm", "techno", "house", "ambient"},
        "metal": {"metal", "heavy metal", "death metal", "black metal"},
        "jazz": {"jazz", "fusion", "bebop"},
        "classical": {"classical", "baroque", "romantic"},
        "folk": {"folk", "indie folk", "americana"},
        "hip hop": {"hip hop", "rap", "trap"},
        "blues": {"blues", "delta blues"},
        "country": {"country", "alt-country"},
    }
    for key, synonyms in genre_map.items():
        if key in query or any(s in query for s in synonyms):
            genres.update(synonyms)
            genres.add(key)
    return genres


def _score_semantic_match(
    analysis: Any,
    mood_keywords: set[str],
    style_keywords: set[str],
    genre_keywords: set[str],
    query_lower: str,
) -> float:
    """Score how well a track's analysis matches the semantic query.

    Combines keyword matching on moods/styles with audio feature heuristics
    (valence, arousal, danceability) to produce a relevance score.
    """
    score = 0.0

    # Match moods.
    analysis_moods = analysis.moods or {}
    if isinstance(analysis_moods, dict):
        for mood, value in analysis_moods.items():
            if mood.lower() in mood_keywords and isinstance(value, (int, float)):
                score += float(value) * 2.0

    # Match styles.
    analysis_styles = analysis.styles or {}
    if isinstance(analysis_styles, dict):
        for style, value in analysis_styles.items():
            if style.lower() in style_keywords and isinstance(value, (int, float)):
                score += float(value) * 2.0

    # Audio feature heuristics.
    if ("happy" in query_lower or "upbeat" in query_lower or ("cheerful" in query_lower
            and analysis.valence is not None and analysis.valence > 0.5)):
        score += analysis.valence
    if ("sad" in query_lower or "melancholic" in query_lower or ("depressing" in query_lower
            and analysis.valence is not None and analysis.valence < 0.4)):
        score += (0.4 - analysis.valence) * 2.5
    if ("energetic" in query_lower or "intense" in query_lower or ("powerful" in query_lower
            and analysis.arousal is not None and analysis.arousal > 0.5)):
        score += analysis.arousal
    if ("calm" in query_lower or "relaxing" in query_lower or ("peaceful" in query_lower
            and analysis.arousal is not None and analysis.arousal < 0.4)):
        score += (0.4 - analysis.arousal) * 2.5
    if ("danceable" in query_lower or "dance" in query_lower or ("groove" in query_lower
            and analysis.danceability is not None and analysis.danceability > 0.5)):
        score += analysis.danceability
    if ("party" in query_lower or ("fun" in query_lower
            and analysis.party_score is not None and analysis.party_score > 0.5)):
        score += analysis.party_score

    # Genre keyword match on the query itself.
    if genre_keywords:
        # Check if any genre keyword appears in the analysis provenance or override.
        override = analysis.override or {}
        if isinstance(override, dict):
            for _key, value in override.items():
                if isinstance(value, str) and value.lower() in genre_keywords:
                    score += 1.0

    return score


# --- Lyrics search (S4) ----------------------------------------------------


@router.get("/search/lyrics", response_model=SearchResponse)
def lyrics_search(
    q: str = Query(..., min_length=1, description="Search query for lyrics content"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    engine: Engine = Depends(get_engine_dependency),
) -> SearchResponse:
    """Full-text lyrics search (S4).

    Searches the content of all lyrics sidecars for the given query string.
    Returns tracks whose lyrics contain the query, ranked by relevance
    (number of matching lines).
    """
    from ..config import get_settings
    from ..db.models.catalog import AudioFile, Track
    from ..lyrics.sidecar import read_lyrics_json

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    music_root = Path(settings.music_root)
    query_lower = q.lower()

    with get_session(engine) as session:
        # Get all audio files that have lyrics sidecars.
        audio_files = session.scalars(
            select(AudioFile).order_by(AudioFile.id).limit(5000)
        ).all()

        scored: list[tuple[int, int, int]] = []  # (match_count, track_id, audio_file_id)
        for af in audio_files:
            audio_path = music_root / (af.canonical_path or af.relative_path)
            lyrics = read_lyrics_json(audio_path, music_root)
            if lyrics is None or not lyrics.lines:
                continue

            match_count = 0
            for line in lyrics.lines:
                if query_lower in line.text.lower():
                    match_count += 1

            if match_count > 0 and af.track_id:
                scored.append((match_count, af.track_id, af.id))

        # Sort by match count descending.
        scored.sort(key=lambda x: x[0], reverse=True)
        top_results = scored[:limit]

        track_results: list[TrackSummary] = []
        for _, track_id, audio_file_id in top_results:
            t = session.get(Track, track_id)
            if not t:
                continue
            af_row = session.get(AudioFile, audio_file_id) if audio_file_id else None
            track_results.append(_track_to_summary(session, t, audio_file=af_row))

        return SearchResponse(
            artists=[],
            albums=[],
            tracks=track_results,
        )


# --- Genres ----------------------------------------------------------------


@router.get("/genres", response_model=list[GenreSummary])
def get_genres(
    engine: Engine = Depends(get_engine_dependency),
) -> list[GenreSummary]:
    """List all distinct genres with album and track counts.

    Genres are sourced from the ``genre`` tag in audio files (read by ffprobe
    during scan) and stored on both the ``Album`` and ``Track`` rows. This
    endpoint aggregates across both tables, returning each distinct genre name
    with the number of albums and tracks tagged with it.
    """
    from ..db.models.catalog import Album, Track

    with get_session(engine) as session:
        # Album genre counts.
        album_rows = session.execute(
            select(Album.genre, func.count(Album.id))
            .where(Album.genre.isnot(None))
            .group_by(Album.genre)
        ).all()
        album_counts: dict[str, int] = {name: count for name, count in album_rows if name}

        # Track genre counts.
        track_rows = session.execute(
            select(Track.genre, func.count(Track.id))
            .where(Track.genre.isnot(None))
            .group_by(Track.genre)
        ).all()
        track_counts: dict[str, int] = {name: count for name, count in track_rows if name}

        # Merge.
        all_genres = sorted(set(album_counts) | set(track_counts))
        return [
            GenreSummary(
                name=g,
                album_count=album_counts.get(g, 0),
                track_count=track_counts.get(g, 0),
            )
            for g in all_genres
        ]


# --- Playlist endpoints ----------------------------------------------------


@router.get("/playlists", response_model=list[PlaylistResponse])
def get_playlists(
    engine: Engine = Depends(get_engine_dependency),
) -> list[PlaylistResponse]:
    """List all playlists."""
    from ..db.models.playback import Playlist, PlaylistTrack

    with get_session(engine) as session:
        playlists = session.scalars(select(Playlist).order_by(Playlist.name)).all()
        result: list[PlaylistResponse] = []
        for p in playlists:
            track_count = (
                session.scalar(
                    select(func.count(PlaylistTrack.id)).where(PlaylistTrack.playlist_id == p.id)
                )
                or 0
            )
            result.append(
                PlaylistResponse(
                    playlist_id=p.id,
                    name=p.name,
                    description=p.description,
                    track_count=track_count,
                    created_at=p.created_at.isoformat(),
                )
            )
        return result


@router.post("/playlists", response_model=PlaylistResponse)
def post_playlist(
    request: PlaylistCreate,
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> PlaylistResponse:
    """Create a new playlist. Child profiles cannot create playlists."""
    from ..db.models.playback import Playlist

    if auth.is_child:
        raise HTTPException(status_code=403, detail="child profile: cannot create playlists")

    with get_session(engine) as session:
        playlist = Playlist(
            name=request.name, description=request.description, user_id=auth.user_id
        )
        session.add(playlist)
        session.flush()
        return PlaylistResponse(
            playlist_id=playlist.id,
            name=playlist.name,
            description=playlist.description,
            track_count=0,
            created_at=playlist.created_at.isoformat(),
        )


@router.get("/playlists/{playlist_id}", response_model=PlaylistDetail)
def get_playlist(
    playlist_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> PlaylistDetail:
    """Get playlist detail with tracks."""
    from ..db.models.catalog import Track
    from ..db.models.playback import Playlist, PlaylistTrack

    with get_session(engine) as session:
        playlist = session.get(Playlist, playlist_id)
        if playlist is None:
            raise HTTPException(status_code=404, detail=f"playlist {playlist_id} not found")
        entries = session.scalars(
            select(PlaylistTrack)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .order_by(PlaylistTrack.position)
        ).all()
        tracks: list[TrackSummary] = []
        for entry in entries:
            t = session.get(Track, entry.track_id)
            if t is None:
                continue
            tracks.append(_track_to_summary(session, t))
        return PlaylistDetail(
            playlist_id=playlist.id,
            name=playlist.name,
            description=playlist.description,
            track_count=len(entries),
            created_at=playlist.created_at.isoformat(),
            tracks=tracks,
        )


@router.delete("/playlists/{playlist_id}", response_model=dict[str, Any])
def delete_playlist(
    playlist_id: int,
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Delete a playlist. Child profiles cannot delete playlists."""
    from ..db.models.playback import Playlist

    if auth.is_child:
        raise HTTPException(status_code=403, detail="child profile: cannot delete playlists")

    with get_session(engine) as session:
        playlist = session.get(Playlist, playlist_id)
        if playlist is None:
            raise HTTPException(status_code=404, detail=f"playlist {playlist_id} not found")
        session.delete(playlist)
        return {"playlist_id": playlist_id, "deleted": True}


@router.post("/playlists/{playlist_id}/tracks", response_model=dict[str, Any])
def add_track_to_playlist(
    playlist_id: int,
    request: AddTrackRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Add a track to a playlist."""
    from ..db.models.catalog import Track
    from ..db.models.playback import Playlist, PlaylistTrack

    with get_session(engine) as session:
        playlist = session.get(Playlist, playlist_id)
        if playlist is None:
            raise HTTPException(status_code=404, detail=f"playlist {playlist_id} not found")
        track = session.get(Track, request.track_id)
        if track is None:
            raise HTTPException(status_code=404, detail=f"track {request.track_id} not found")
        # Get next position.
        max_pos = (
            session.scalar(
                select(func.max(PlaylistTrack.position)).where(
                    PlaylistTrack.playlist_id == playlist_id
                )
            )
            or 0
        )
        entry = PlaylistTrack(
            playlist_id=playlist_id,
            track_id=request.track_id,
            position=max_pos + 1,
        )
        session.add(entry)
        return {"playlist_id": playlist_id, "track_id": request.track_id, "added": True}


@router.delete("/playlists/{playlist_id}/tracks/{track_id}", response_model=dict[str, Any])
def remove_track_from_playlist(
    playlist_id: int,
    track_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Remove a track from a playlist."""
    from ..db.models.playback import PlaylistTrack

    with get_session(engine) as session:
        entries = session.scalars(
            select(PlaylistTrack)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .where(PlaylistTrack.track_id == track_id)
        ).all()
        if not entries:
            raise HTTPException(status_code=404, detail="track not in playlist")
        for entry in entries:
            session.delete(entry)
        return {"playlist_id": playlist_id, "track_id": track_id, "removed": True}


# --- Favourites endpoints --------------------------------------------------


@router.get("/favourites", response_model=list[TrackSummary])
def get_favourites(
    user_id: int | None = Query(default=None),
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> list[TrackSummary]:
    """List favourite tracks for the authenticated user."""
    from ..db.models.catalog import Track
    from ..db.models.playback import Favourite

    effective_user_id = get_user_id_for_scoping(auth, user_id)

    with get_session(engine) as session:
        query = select(Favourite).order_by(Favourite.created_at.desc())
        if effective_user_id is not None:
            query = query.where(Favourite.user_id == effective_user_id)
        else:
            query = query.where(Favourite.user_id.is_(None))
        favs = session.scalars(query).all()
        result: list[TrackSummary] = []
        for fav in favs:
            t = session.get(Track, fav.track_id)
            if t is None:
                continue
            result.append(_track_to_summary(session, t))
        return result


@router.post("/favourites/{track_id}", response_model=dict[str, Any])
def add_favourite(
    track_id: int,
    user_id: int | None = Query(default=None),
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Favourite a track for the authenticated user."""
    from ..db.models.catalog import Track
    from ..db.models.playback import Favourite

    effective_user_id = get_user_id_for_scoping(auth, user_id)

    with get_session(engine) as session:
        track = session.get(Track, track_id)
        if track is None:
            raise HTTPException(status_code=404, detail=f"track {track_id} not found")
        # Check if already favourited.
        query = select(Favourite).where(Favourite.track_id == track_id)
        if effective_user_id is not None:
            query = query.where(Favourite.user_id == effective_user_id)
        else:
            query = query.where(Favourite.user_id.is_(None))
        existing = session.scalar(query)
        if existing is None:
            fav = Favourite(track_id=track_id, user_id=effective_user_id)
            session.add(fav)
        return {"track_id": track_id, "favourited": True}


@router.delete("/favourites/{track_id}", response_model=dict[str, Any])
def remove_favourite(
    track_id: int,
    user_id: int | None = Query(default=None),
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Unfavourite a track for the authenticated user."""
    from ..db.models.playback import Favourite

    effective_user_id = get_user_id_for_scoping(auth, user_id)

    with get_session(engine) as session:
        query = select(Favourite).where(Favourite.track_id == track_id)
        if effective_user_id is not None:
            query = query.where(Favourite.user_id == effective_user_id)
        else:
            query = query.where(Favourite.user_id.is_(None))
        favs = session.scalars(query).all()
        for fav in favs:
            session.delete(fav)
        return {"track_id": track_id, "unfavourited": True}


# --- Play history endpoints ------------------------------------------------


@router.get("/history", response_model=list[PlayHistoryEntry])
def get_history(
    user_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> list[PlayHistoryEntry]:
    """Get play history for the authenticated user."""
    from ..db.models.catalog import Album, Artist, Track
    from ..db.models.playback import PlayHistory

    effective_user_id = get_user_id_for_scoping(auth, user_id)

    with get_session(engine) as session:
        query = select(PlayHistory).order_by(PlayHistory.played_at.desc()).limit(limit)
        if effective_user_id is not None:
            query = query.where(PlayHistory.user_id == effective_user_id)
        entries = session.scalars(query).all()
        result: list[PlayHistoryEntry] = []
        for entry in entries:
            t = session.get(Track, entry.track_id)
            if t is None:
                continue
            album = session.get(Album, t.album_id) if t.album_id else None
            artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
            result.append(
                PlayHistoryEntry(
                    track_id=t.id,
                    title=t.title,
                    artist=artist.name if artist else None,
                    artist_id=artist.id if artist else None,
                    album=album.title if album else None,
                    album_id=album.id if album else None,
                    played_at=entry.played_at.isoformat(),
                )
            )
        return result


@router.post("/history", response_model=PlayHistoryEntry)
def post_history(
    request: PlayHistoryRequest,
    user_id: int | None = Query(default=None),
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> PlayHistoryEntry:
    """Record a play event for the authenticated user."""
    from ..db.models.catalog import Album, Artist, Track
    from ..db.models.playback import PlayHistory

    effective_user_id = get_user_id_for_scoping(auth, user_id)

    with get_session(engine) as session:
        track = session.get(Track, request.track_id)
        if track is None:
            raise HTTPException(status_code=404, detail=f"track {request.track_id} not found")
        entry = PlayHistory(track_id=request.track_id, user_id=effective_user_id)
        session.add(entry)
        session.flush()
        album = session.get(Album, track.album_id) if track.album_id else None
        artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
        return PlayHistoryEntry(
            track_id=track.id,
            title=track.title,
            artist=artist.name if artist else None,
            played_at=entry.played_at.isoformat(),
        )


# --- Library status endpoint -----------------------------------------------


@router.get("/status", response_model=LibraryStatus)
def get_library_status(
    engine: Engine = Depends(get_engine_dependency),
) -> LibraryStatus:
    """Return a library health/summary.

    Aggregates total artists, albums, tracks, audio files, total file size,
    the last scan date (most recent completed ``ScanRun``), and the last
    integrity scan date (stored as a Setting).
    """
    from ..db.models.catalog import Album, Artist, AudioFile, ScanRun, Track
    from ..db.models.shared import Setting

    with get_session(engine) as session:
        total_artists = session.scalar(select(func.count(Artist.id))) or 0
        total_albums = session.scalar(select(func.count(Album.id))) or 0
        total_tracks = session.scalar(select(func.count(Track.id))) or 0
        total_audio_files = session.scalar(select(func.count(AudioFile.id))) or 0
        total_file_size = (
            session.scalar(select(func.coalesce(func.sum(AudioFile.file_size), 0))) or 0
        )

        # Last scan date: most recent completed ScanRun.
        last_scan = session.scalar(
            select(ScanRun.finished_at)
            .where(ScanRun.state == "completed")
            .order_by(ScanRun.finished_at.desc())
            .limit(1)
        )
        last_scan_date = last_scan.isoformat() if last_scan else None

        # Last integrity scan date: stored as a Setting by the integrity scan.
        integrity_setting = session.get(Setting, "integrity:last_scan_at")
        last_integrity_scan_date: str | None = None
        if integrity_setting is not None and isinstance(integrity_setting.value, str):
            last_integrity_scan_date = integrity_setting.value

        return LibraryStatus(
            total_artists=total_artists,
            total_albums=total_albums,
            total_tracks=total_tracks,
            total_audio_files=total_audio_files,
            total_file_size=total_file_size,
            last_scan_date=last_scan_date,
            last_integrity_scan_date=last_integrity_scan_date,
        )


# --- Similar tracks endpoint ------------------------------------------------


@router.post("/tracks/{track_id}/similar", response_model=list[SimilarTrack])
def post_similar_tracks(
    track_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> list[SimilarTrack]:
    """Find similar tracks for a given track.

    Uses stored :class:`AudioEmbedding` vectors with cosine similarity. If
    no embeddings exist for the track, falls back to metadata-based
    similarity (same genre, close BPM via :class:`TrackAnalysis`).
    """
    from ..db.models.catalog import Track
    from ..db.models.radio import AudioEmbedding, TrackAnalysis

    with get_session(engine) as session:
        track = session.get(Track, track_id)
        if track is None:
            raise HTTPException(status_code=404, detail=f"track {track_id} not found")

        # Gather the target track's embeddings (one per provider/model).
        target_embeddings = (
            session.query(AudioEmbedding).filter(AudioEmbedding.track_id == track_id).all()
        )

        results: list[SimilarTrack] = []

        if target_embeddings:
            # Cosine similarity against every other track's embedding for
            # the same provider+model_version.
            seen: set[int] = set()
            for target in target_embeddings:
                target_vec = list(target.vector) if target.vector else []
                if not target_vec:
                    continue
                candidates = (
                    session.query(AudioEmbedding)
                    .filter(
                        AudioEmbedding.track_id != track_id,
                        AudioEmbedding.provider == target.provider,
                        AudioEmbedding.model_version == target.model_version,
                    )
                    .all()
                )
                for cand in candidates:
                    cand_vec = list(cand.vector) if cand.vector else []
                    score = _cosine_similarity(target_vec, cand_vec)
                    if score <= 0.0:
                        continue
                    if cand.track_id in seen:
                        # Keep the best score across providers.
                        existing = next(r for r in results if r.track_id == cand.track_id)
                        if score > existing.similarity_score:
                            existing.similarity_score = score
                    else:
                        results.append(SimilarTrack(track_id=cand.track_id, similarity_score=score))
                        seen.add(cand.track_id)
            results.sort(key=lambda r: r.similarity_score, reverse=True)
            return results[:20]

        # Fallback: metadata-based similarity (same genre, close BPM).
        target_analysis = (
            session.query(TrackAnalysis)
            .filter(TrackAnalysis.track_id == track_id)
            .order_by(TrackAnalysis.created_at.desc())
            .first()
        )
        target_bpm = target_analysis.bpm if target_analysis else None

        other_tracks = (
            session.query(Track).filter(Track.id != track_id).all()
        )
        for other in other_tracks:
            score = 0.0
            # Same genre contributes strongly.
            if track.genre and other.genre and track.genre == other.genre:
                score += 0.6
            # Close BPM contributes up to 0.4.
            if target_bpm is not None:
                other_analysis = (
                    session.query(TrackAnalysis)
                    .filter(TrackAnalysis.track_id == other.id)
                    .order_by(TrackAnalysis.created_at.desc())
                    .first()
                )
                if other_analysis and other_analysis.bpm is not None:
                    diff = abs(float(target_bpm) - float(other_analysis.bpm))
                    if diff <= 20.0:
                        score += 0.4 * (1.0 - diff / 20.0)
            if score > 0.0:
                results.append(SimilarTrack(track_id=other.id, similarity_score=score))
        results.sort(key=lambda r: r.similarity_score, reverse=True)
        return results[:20]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two equal-length float vectors."""
    import math

    n = min(len(a), len(b))
    if n == 0:
        return 0.0
    dot = sum(a[i] * b[i] for i in range(n))
    norm_a = math.sqrt(sum(x * x for x in a[:n]))
    norm_b = math.sqrt(sum(x * x for x in b[:n]))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


# --- Album merge -----------------------------------------------------------


@router.post("/albums/merge", response_model=MergeAlbumsResponse)
def merge_albums(
    request: MergeAlbumsRequest,
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> MergeAlbumsResponse:
    """Merge multiple albums into one target album.

    All tracks from the source albums are re-pointed to the target album.
    Audio files on disk are physically moved into the target album's
    canonical directory and ``canonical_path`` is updated. Source album
    directories are removed if empty. Source albums are then deleted.

    If the source albums have different artists and no ``album_artist``
    override is provided, the target's ``album_artist`` is set to
    ``"Various Artists"``.
    """
    import shutil
    from pathlib import Path

    from ..config import get_settings
    from ..db.models.catalog import Album, AudioFile, Track

    if not request.source_album_ids:
        raise HTTPException(status_code=400, detail="no source albums provided")
    if request.target_album_id in request.source_album_ids:
        raise HTTPException(
            status_code=400, detail="target album cannot also be a source"
        )

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")
    music_root = Path(settings.music_root)

    with get_session(engine) as session:
        target = session.get(Album, request.target_album_id)
        if target is None:
            raise HTTPException(
                status_code=404, detail=f"target album {request.target_album_id} not found"
            )

        # Collect distinct artist IDs across target + sources.
        all_album_ids = [request.target_album_id, *request.source_album_ids]
        all_albums = [session.get(Album, aid) for aid in all_album_ids]
        if any(a is None for a in all_albums):
            missing = [aid for aid, a in zip(all_album_ids, all_albums, strict=True) if a is None]
            raise HTTPException(
                status_code=404, detail=f"album(s) not found: {missing}"
            )

        artist_ids = {a.artist_id for a in all_albums if a.artist_id is not None}

        # Set album_artist for compilation if not overridden.
        if request.album_artist:
            target.album_artist = request.album_artist
        elif len(artist_ids) > 1 and not target.album_artist:
            target.album_artist = "Various Artists"

        # Determine the target album directory from its first audio file.
        target_dir: Path | None = None
        target_first_af = session.scalars(
            select(AudioFile)
            .join(Track, AudioFile.track_id == Track.id)
            .where(Track.album_id == request.target_album_id)
            .limit(1)
        ).first()
        if target_first_af is not None:
            target_rel = target_first_af.canonical_path or target_first_af.relative_path
            target_dir = (music_root / target_rel).parent

        # Move all tracks from source albums to target.
        tracks_moved = 0
        files_moved = 0
        for src_id in request.source_album_ids:
            src_tracks = (
                session.query(Track)
                .filter(Track.album_id == src_id)
                .all()
            )
            for tr in src_tracks:
                tr.album_id = request.target_album_id
                tracks_moved += 1

                # Physically move the audio file(s) for this track.
                src_afs = session.scalars(
                    select(AudioFile).where(AudioFile.track_id == tr.id)
                ).all()
                for af in src_afs:
                    src_rel = af.canonical_path or af.relative_path
                    if src_rel is None:
                        continue
                    src_path = music_root / src_rel
                    if not src_path.is_file():
                        continue
                    if target_dir is not None:
                        dest_path = target_dir / src_path.name
                        # Avoid clobbering if the file is already in the target dir.
                        if src_path.resolve() == dest_path.resolve():
                            continue
                        # If a file with the same name exists in target, suffix it.
                        if dest_path.exists():
                            stem = dest_path.stem
                            suffix = dest_path.suffix
                            i = 1
                            while dest_path.exists():
                                dest_path = dest_path.with_name(f"{stem}_{i}{suffix}")
                                i += 1
                        shutil.move(str(src_path), str(dest_path))
                        af.canonical_path = str(dest_path.relative_to(music_root)).replace("\\", "/")
                        files_moved += 1

            # Try to remove the source album directory if now empty.
            src_album = session.get(Album, src_id)
            if src_album is not None:
                session.delete(src_album)

        session.commit()

        # Clean up any empty directories left behind after the move.
        _cleanup_empty_dirs(music_root)

        return MergeAlbumsResponse(
            target_album_id=request.target_album_id,
            merged_count=len(request.source_album_ids),
            tracks_moved=tracks_moved,
            deleted_album_ids=list(request.source_album_ids),
        )


def _cleanup_empty_dirs(root: Path) -> None:
    """Remove empty directories under root (bottom-up). Does not remove root itself."""
    import contextlib

    for dirpath, dirnames, filenames in sorted(
        os.walk(root), key=lambda x: len(x[0]), reverse=True
    ):
        if Path(dirpath) == root:
            continue
        if not dirnames and not filenames:
            with contextlib.suppress(OSError):
                Path(dirpath).rmdir()


@router.post("/albums/merge-all", response_model=MergeAllResponse)
def merge_all_duplicates(
    auth: AuthContext = Depends(authenticate),
    engine: Engine = Depends(get_engine_dependency),
) -> MergeAllResponse:
    """Find all duplicate album groups and merge each into the album with the most tracks.

    This is a bulk operation that processes all duplicate album titles in one
    request. Files are physically moved and source albums deleted.
    """
    import shutil
    from pathlib import Path

    from ..config import get_settings
    from ..db.models.catalog import Album, AudioFile, Track

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")
    music_root = Path(settings.music_root)

    with get_session(engine) as session:
        # Find all duplicate album titles.
        dup_rows = session.execute(
            select(Album.title, func.count(Album.id).label("cnt"))
            .group_by(func.lower(Album.title))
            .having(func.count(Album.id) > 1)
        ).all()

        groups_merged = 0
        total_deleted: list[int] = []
        total_tracks_moved = 0

        for (title, _cnt) in dup_rows:
            albums = session.scalars(
                select(Album).where(func.lower(Album.title) == func.lower(title)).order_by(Album.id)
            ).all()
            if len(albums) < 2:
                continue

            # Pick target = album with most tracks.
            def track_count(aid: int) -> int:
                return session.scalar(select(func.count(Track.id)).where(Track.album_id == aid)) or 0

            target = max(albums, key=lambda a: track_count(a.id))
            sources = [a for a in albums if a.id != target.id]
            if not sources:
                continue

            # Set album_artist for compilation.
            artist_ids = {a.artist_id for a in albums if a.artist_id is not None}
            if len(artist_ids) > 1 and not target.album_artist:
                target.album_artist = "Various Artists"

            # Determine target directory.
            target_dir: Path | None = None
            target_af = session.scalars(
                select(AudioFile)
                .join(Track, AudioFile.track_id == Track.id)
                .where(Track.album_id == target.id)
                .limit(1)
            ).first()
            if target_af is not None:
                trel = target_af.canonical_path or target_af.relative_path
                target_dir = (music_root / trel).parent

            for src in sources:
                src_tracks = session.query(Track).filter(Track.album_id == src.id).all()
                for tr in src_tracks:
                    tr.album_id = target.id
                    total_tracks_moved += 1

                    # Physically move audio files.
                    src_afs = session.scalars(
                        select(AudioFile).where(AudioFile.track_id == tr.id)
                    ).all()
                    for af in src_afs:
                        srel = af.canonical_path or af.relative_path
                        if srel is None:
                            continue
                        spath = music_root / srel
                        if not spath.is_file() or target_dir is None:
                            continue
                        dpath = target_dir / spath.name
                        if spath.resolve() == dpath.resolve():
                            continue
                        if dpath.exists():
                            stem, suffix = dpath.stem, dpath.suffix
                            i = 1
                            while dpath.exists():
                                dpath = dpath.with_name(f"{stem}_{i}{suffix}")
                                i += 1
                        shutil.move(str(spath), str(dpath))
                        af.canonical_path = str(dpath.relative_to(music_root)).replace("\\", "/")

                session.delete(src)
                total_deleted.append(src.id)

            groups_merged += 1

        session.commit()

    _cleanup_empty_dirs(music_root)

    return MergeAllResponse(
        groups_merged=groups_merged,
        total_albums_deleted=len(total_deleted),
        total_tracks_moved=total_tracks_moved,
        deleted_album_ids=total_deleted,
    )
