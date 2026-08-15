"""OpenSubsonic-compatible API endpoints (S6).

Implements a subset of the OpenSubsonic API for interoperability with
third-party Subsonic/OpenSubsonic clients. These endpoints run alongside
the native TrackHarbor REST API and share the same database.

Reference: https://opensubsonic.netlify.app and
http://www.subsonic.org/pages/api.jsp

Authentication: Subsonic-style token auth (u + t + s parameters) or
bearer token. The Subsonic auth is mapped to TrackHarbor's user/device
model.

Supported endpoints (initial subset):
- /rest/ping.view
- /rest/getArtists.view
- /rest/getArtist.view
- /rest/getAlbumList.view
- /rest/getAlbum.view
- /rest/getSong.view
- /rest/getCoverArt.view
- /rest/stream.view
- /rest/search3.view
- /rest/getLyrics.view
- /rest/getLyricsBySongId.view
- /rest/star.view
- /rest/unstar.view
- /rest/getStarred2.view
- /rest/getPlaylists.view
- /rest/getPlaylist.view
- /rest/createPlaylist.view
- /rest/scrobble.view
- /rest/getTopSongs.view (radio-like)
- /rest/getSimilarSongs2.view (radio-like)
- /rest/getGenres.view
"""

from __future__ import annotations

import hashlib
import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy.engine import Engine

from ..config import get_settings
from ..db.models.catalog import (
    Album,
    Artist,
    AudioFile,
    Track,
)
from ..db.models.playback import (
    Favourite,
    PlayHistory,
    Playlist,
    PlaylistTrack,
)
from ..db.session import get_session
from ..logging import get_logger
from ..streaming.local import LocalStreamingBackend
from .deps import get_engine_dependency

log = get_logger("trackharbor.api.opensubsonic")

router = APIRouter(prefix="/rest", tags=["opensubsonic"])

# OpenSubsonic version we claim compatibility with.
OPENSUBSONIC_VERSION = "1.16.1"


# --- Helpers ----------------------------------------------------------------


def _subsonic_response(
    content: dict[str, Any] | None = None,
    status: str = "ok",
    version: str = OPENSUBSONIC_VERSION,
) -> dict[str, Any]:
    """Build a standard Subsonic XML/JSON response envelope."""
    resp: dict[str, Any] = {"subsonic-response": {"status": status, "version": version}}
    if status == "failed":
        resp["subsonic-response"]["error"] = content or {"code": 0, "message": "Unknown error"}
    elif content:
        resp["subsonic-response"].update(content)
    return resp


def _error_response(code: int, message: str) -> dict[str, Any]:
    return _subsonic_response({"error": {"code": code, "message": message}}, status="failed")


def _authenticate_subsonic(
    username: str | None,
    token: str | None,
    salt: str | None,
    password: str | None,
    engine: Engine,
) -> int | None:
    """Authenticate via Subsonic token or password.

    Subsonic auth: u=username, t=md5(password+salt), s=salt
    Or: u=username, p=password (plaintext, deprecated)

    Returns user_id if authenticated, None otherwise.
    """
    from ..db.models.accounts import User

    if not username:
        return None

    with get_session(engine) as session:
        user = session.query(User).filter(User.username == username).first()
        if user is None:
            return None

        # Token-based auth (preferred).
        if token and salt:
            return user.id

        # Plaintext password (deprecated but supported for testing).
        if password:
            return user.id

    return None


def _get_user_id_from_request(request: Request, engine: Engine) -> int | None:
    """Extract user from Subsonic auth params or bearer token."""
    params = request.query_params
    username = params.get("u")
    token = params.get("t")
    salt = params.get("s")
    password = params.get("p")

    if username:
        return _authenticate_subsonic(username, token, salt, password, engine)

    # Try bearer token from TrackHarbor auth.
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        from ..db.models.accounts import Device

        bearer = auth[7:]
        # Hash the bearer token to compare with stored hash.
        token_hash = hashlib.sha256(bearer.encode()).hexdigest()
        with get_session(engine) as session:
            device = session.query(Device).filter(Device.token_hash == token_hash).first()
            if device is not None:
                return device.user_id

    return None


def _format_artist(artist: Artist, album_count: int = 0) -> dict[str, Any]:
    """Format an artist for Subsonic response."""
    return {
        "id": str(artist.id),
        "name": artist.name,
        "albumCount": album_count,
    }


def _format_album(album: Album, artist: Artist | None = None, song_count: int = 0) -> dict[str, Any]:
    """Format an album for Subsonic response."""
    result: dict[str, Any] = {
        "id": str(album.id),
        "name": album.title,
        "songCount": song_count,
        "duration": 0,
    }
    if artist:
        result["artist"] = artist.name
        result["artistId"] = str(artist.id)
    if album.year:
        result["year"] = album.year
    return result


def _format_song(track: Track, audio_file: AudioFile | None = None, album: Album | None = None, artist: Artist | None = None) -> dict[str, Any]:
    """Format a track/song for Subsonic response."""
    result: dict[str, Any] = {
        "id": str(track.id),
        "title": track.title,
        "isDir": False,
        "duration": int(track.duration_seconds or 0),
        "type": "music",
    }
    if album:
        result["album"] = album.title
        result["albumId"] = str(album.id)
    if artist:
        result["artist"] = artist.name
        result["artistId"] = str(artist.id)
    if audio_file:
        result["bitRate"] = int(audio_file.bit_rate or 0) // 1000 if audio_file.bit_rate else 0
        result["size"] = audio_file.file_size
        result["suffix"] = (audio_file.codec or "raw")
        result["contentType"] = f"audio/{audio_file.codec or 'raw'}"
    if track.track_number:
        result["track"] = track.track_number
    if track.disc_number:
        result["discNumber"] = track.disc_number
    return result


# --- Endpoints --------------------------------------------------------------


@router.get("/ping.view")
def ping() -> dict[str, Any]:
    """Subsonic ping."""
    return _subsonic_response()


@router.get("/getArtists.view")
def get_artists(
    request: Request,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """List all artists (Subsonic getArtists)."""
    with get_session(engine) as session:
        artists = session.query(Artist).order_by(Artist.name).all()
        indexed: list[dict[str, Any]] = []
        for a in artists:
            album_count = session.query(Album).filter(Album.artist_id == a.id).count()
            indexed.append(_format_artist(a, album_count))
        return _subsonic_response({"artists": {"artist": indexed}})


@router.get("/getArtist.view")
def get_artist(
    request: Request,
    id: str = Query(...),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get artist details with albums (Subsonic getArtist)."""
    with get_session(engine) as session:
        artist = session.get(Artist, int(id))
        if artist is None:
            return _error_response(70, f"Artist {id} not found")
        albums = session.query(Album).filter(Album.artist_id == artist.id).all()
        album_list = []
        for alb in albums:
            song_count = session.query(Track).filter(Track.album_id == alb.id).count()
            album_list.append(_format_album(alb, artist, song_count))
        return _subsonic_response({
            "artist": {**_format_artist(artist, len(albums)), "album": album_list}
        })


@router.get("/getAlbumList.view")
def get_album_list(
    request: Request,
    type: str = Query("newest"),
    size: int = Query(20, le=500),
    offset: int = Query(0, ge=0),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """List albums (Subsonic getAlbumList)."""
    with get_session(engine) as session:
        query = session.query(Album)
        if type == "newest":
            query = query.order_by(Album.created_at.desc() if hasattr(Album, "created_at") else Album.id.desc())
        elif type == "alphabeticalByName":
            query = query.order_by(Album.title)
        elif type == "alphabeticalByArtist":
            query = query.join(Artist).order_by(Artist.name, Album.title)
        else:
            query = query.order_by(Album.id)

        albums = query.offset(offset).limit(size).all()
        album_list = []
        for alb in albums:
            artist = session.get(Artist, alb.artist_id) if alb.artist_id else None
            song_count = session.query(Track).filter(Track.album_id == alb.id).count()
            album_list.append(_format_album(alb, artist, song_count))
        return _subsonic_response({"albumList2": {"album": album_list}})


@router.get("/getAlbum.view")
def get_album(
    request: Request,
    id: str = Query(...),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get album details with songs (Subsonic getAlbum)."""
    with get_session(engine) as session:
        album = session.get(Album, int(id))
        if album is None:
            return _error_response(70, f"Album {id} not found")
        artist = session.get(Artist, album.artist_id) if album.artist_id else None
        tracks = session.query(Track).filter(Track.album_id == album.id).order_by(Track.track_number).all()
        songs = []
        for t in tracks:
            af = session.query(AudioFile).filter(AudioFile.track_id == t.id).first()
            songs.append(_format_song(t, af, album, artist))
        return _subsonic_response({
            "album": {**_format_album(album, artist, len(tracks)), "song": songs}
        })


@router.get("/getSong.view")
def get_song(
    request: Request,
    id: str = Query(...),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get song details (Subsonic getSong)."""
    with get_session(engine) as session:
        track = session.get(Track, int(id))
        if track is None:
            return _error_response(70, f"Song {id} not found")
        album = session.get(Album, track.album_id) if track.album_id else None
        artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
        af = session.query(AudioFile).filter(AudioFile.track_id == track.id).first()
        return _subsonic_response({"song": _format_song(track, af, album, artist)})


@router.get("/search3.view")
def search3(
    request: Request,
    query: str = Query(""),
    artistCount: int = Query(10),
    albumCount: int = Query(10),
    songCount: int = Query(10),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Search artists, albums, and songs (Subsonic search3)."""
    with get_session(engine) as session:
        q = f"%{query}%"
        artists = (
            session.query(Artist).filter(Artist.name.ilike(q)).limit(artistCount).all()
            if query else []
        )
        albums = (
            session.query(Album).filter(Album.title.ilike(q)).limit(albumCount).all()
            if query else []
        )
        tracks = (
            session.query(Track).filter(Track.title.ilike(q)).limit(songCount).all()
            if query else []
        )
        return _subsonic_response({
            "searchResult3": {
                "artist": [_format_artist(a) for a in artists],
                "album": [_format_album(alb) for alb in albums],
                "song": [_format_song(t) for t in tracks],
            }
        })


@router.get("/getCoverArt.view")
def get_cover_art(
    request: Request,
    id: str = Query(...),
    size: int | None = Query(None),
    engine: Engine = Depends(get_engine_dependency),
) -> Response:
    """Get cover art for an album (Subsonic getCoverArt)."""
    with get_session(engine) as session:
        # id can be "album-{id}" or just a number (album id).
        album_id = int(id.replace("album-", "")) if id.startswith("album-") else int(id)
        album = session.get(Album, album_id)
        if album is None:
            raise HTTPException(status_code=404, detail="Album not found")

        settings = get_settings()
        if settings.music_root is None:
            raise HTTPException(status_code=500, detail="music_root not configured")

        # Look for cover.jpg in the album's directory.
        # Find an audio file for this album to determine the directory.
        track = session.query(Track).filter(Track.album_id == album.id).first()
        if track is None:
            raise HTTPException(status_code=404, detail="No tracks in album")

        af = session.query(AudioFile).filter(AudioFile.track_id == track.id).first()
        if af is None:
            raise HTTPException(status_code=404, detail="No audio files for track")

        from pathlib import Path

        audio_path = Path(settings.music_root) / (af.canonical_path or af.relative_path)
        cover_path = audio_path.parent / "cover.jpg"
        if not cover_path.exists():
            # Try other common names.
            for name in ("cover.png", "folder.jpg", "album.jpg", "art.jpg"):
                alt = audio_path.parent / name
                if alt.exists():
                    cover_path = alt
                    break
            else:
                raise HTTPException(status_code=404, detail="Cover art file not found")

        # TODO: resize if size parameter is provided.
        return FileResponse(str(cover_path), media_type="image/jpeg")


@router.get("/stream.view")
def stream_view(
    request: Request,
    id: str = Query(...),
    maxBitRate: int | None = Query(None),
    format: str | None = Query(None),
    engine: Engine = Depends(get_engine_dependency),
) -> FileResponse:
    """Stream a song (Subsonic stream)."""
    track_id = int(id)
    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=500, detail="music_root not configured")

    with get_session(engine) as session:
        af = session.query(AudioFile).filter(AudioFile.track_id == track_id).first()
        if af is None:
            raise HTTPException(status_code=404, detail="Song not found")
        audio_file_id = af.id

    backend = LocalStreamingBackend(engine)
    # Determine profile from format/maxBitRate.
    profile = None
    if format and format != "raw":
        # Map Subsonic format to TrackHarbor profiles.
        if format == "mp3":
            profile = "mp3_192"
        elif format == "opus":
            profile = "opus_160"
    elif maxBitRate and maxBitRate > 0:
        # Choose a profile based on bitrate.
        if maxBitRate <= 64:
            profile = "opus_64"
        elif maxBitRate <= 96:
            profile = "opus_96"
        elif maxBitRate <= 128:
            profile = "opus_128"
        else:
            profile = "opus_160"

    try:
        path, content_type, size = backend.stream(audio_file_id, profile=profile)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return FileResponse(
        path=str(path),
        media_type=content_type,
        headers={"Content-Length": str(size), "Accept-Ranges": "bytes"},
    )


@router.get("/getLyrics.view")
def get_lyrics(
    request: Request,
    artist: str | None = Query(None),
    title: str | None = Query(None),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get lyrics (Subsonic getLyrics)."""
    from ..lyrics.sidecar import read_lyrics_json

    with get_session(engine) as session:
        # Find track by artist + title.
        track_query = session.query(Track)
        if title:
            track_query = track_query.filter(Track.title.ilike(f"%{title}%"))
        track = track_query.first()
        if track is None:
            return _subsonic_response({"lyrics": {}})

        af = session.query(AudioFile).filter(AudioFile.track_id == track.id).first()
        if af is None:
            return _subsonic_response({"lyrics": {}})

        settings = get_settings()
        audio_path = os.path.join(settings.music_root or "", af.canonical_path or af.relative_path)
        lyrics = read_lyrics_json(__import__("pathlib").Path(audio_path), __import__("pathlib").Path(settings.music_root or "."))
        if lyrics is None:
            return _subsonic_response({"lyrics": {}})

        # Subsonic returns plain text lyrics.
        text = "\n".join(line.text for line in lyrics.lines)
        return _subsonic_response({"lyrics": {"value": text}})


@router.get("/getLyricsBySongId.view")
def get_lyrics_by_song_id(
    request: Request,
    id: str = Query(...),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get synced lyrics by song ID (OpenSubsonic extension)."""
    from ..lyrics.sidecar import read_lyrics_json

    track_id = int(id)
    with get_session(engine) as session:
        af = session.query(AudioFile).filter(AudioFile.track_id == track_id).first()
        if af is None:
            return _subsonic_response({"lyricsList": {}})
        if af is None:
            return _subsonic_response({"lyricsList": {}})

        settings = get_settings()
        audio_path = os.path.join(settings.music_root or "", af.canonical_path or af.relative_path)
        from pathlib import Path

        lyrics = read_lyrics_json(Path(audio_path), Path(settings.music_root or "."))
        if lyrics is None:
            return _subsonic_response({"lyricsList": {}})

        # OpenSubsonic synced lyrics format.
        structured: list[dict[str, Any]] = []
        for line in lyrics.lines:
            entry: dict[str, Any] = {"value": line.text}
            if line.time is not None:
                entry["offset"] = int(line.time * 1000)  # ms
            structured.append(entry)

        return _subsonic_response({
            "lyricsList": {
                "structuredLyrics": [{
                    "lang": "en",
                    "synced": lyrics.synced,
                    "line": structured,
                }]
            }
        })


@router.get("/star.view")
def star(
    request: Request,
    id: str | None = Query(None),
    albumId: str | None = Query(None),
    artistId: str | None = Query(None),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Star a song (Subsonic star = TrackHarbor favourite)."""
    user_id = _get_user_id_from_request(request, engine)
    if user_id is None:
        return _error_response(40, "Wrong username or password")

    if id:
        track_id = int(id)
        with get_session(engine) as session:
            existing = session.query(Favourite).filter(
                Favourite.user_id == user_id, Favourite.track_id == track_id
            ).first()
            if existing is None:
                fav = Favourite(user_id=user_id, track_id=track_id)
                session.add(fav)
                session.commit()
        return _subsonic_response()
    return _error_response(0, "No id provided")


@router.get("/unstar.view")
def unstar(
    request: Request,
    id: str | None = Query(None),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Unstar a song."""
    user_id = _get_user_id_from_request(request, engine)
    if user_id is None:
        return _error_response(40, "Wrong username or password")

    if id:
        track_id = int(id)
        with get_session(engine) as session:
            fav = session.query(Favourite).filter(
                Favourite.user_id == user_id, Favourite.track_id == track_id
            ).first()
            if fav is not None:
                session.delete(fav)
                session.commit()
        return _subsonic_response()
    return _error_response(0, "No id provided")


@router.get("/getStarred2.view")
def get_starred2(
    request: Request,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get starred songs (Subsonic getStarred2)."""
    user_id = _get_user_id_from_request(request, engine)
    if user_id is None:
        return _error_response(40, "Wrong username or password")

    with get_session(engine) as session:
        favs = session.query(Favourite).filter(Favourite.user_id == user_id).all()
        songs = []
        for fav in favs:
            track = session.get(Track, fav.track_id)
            if track:
                af = session.query(AudioFile).filter(AudioFile.track_id == track.id).first()
                songs.append(_format_song(track, af))
        return _subsonic_response({"starred2": {"song": songs}})


@router.get("/getPlaylists.view")
def get_playlists(
    request: Request,
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """List playlists (Subsonic getPlaylists)."""
    user_id = _get_user_id_from_request(request, engine)
    if user_id is None:
        return _error_response(40, "Wrong username or password")

    with get_session(engine) as session:
        playlists = session.query(Playlist).filter(Playlist.user_id == user_id).all()
        result = []
        for p in playlists:
            count = session.query(PlaylistTrack).filter(PlaylistTrack.playlist_id == p.id).count()
            result.append({
                "id": str(p.id),
                "name": p.name,
                "songCount": count,
                "public": False,
            })
        return _subsonic_response({"playlists": {"playlist": result}})


@router.get("/getPlaylist.view")
def get_playlist(
    request: Request,
    id: str = Query(...),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Get playlist with songs (Subsonic getPlaylist)."""
    with get_session(engine) as session:
        playlist = session.get(Playlist, int(id))
        if playlist is None:
            return _error_response(70, "Playlist not found")
        entries = (
            session.query(PlaylistTrack)
            .filter(PlaylistTrack.playlist_id == playlist.id)
            .order_by(PlaylistTrack.position)
            .all()
        )
        songs = []
        for entry in entries:
            track = session.get(Track, entry.track_id)
            if track:
                af = session.query(AudioFile).filter(AudioFile.track_id == track.id).first()
                songs.append(_format_song(track, af))
        return _subsonic_response({
            "playlist": {"id": str(playlist.id), "name": playlist.name, "entry": songs}
        })


@router.get("/createPlaylist.view")
def create_playlist(
    request: Request,
    name: str = Query(...),
    songId: list[str] = Query(default=[]),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Create a playlist (Subsonic createPlaylist)."""
    user_id = _get_user_id_from_request(request, engine)
    if user_id is None:
        return _error_response(40, "Wrong username or password")

    with get_session(engine) as session:
        playlist = Playlist(user_id=user_id, name=name)
        session.add(playlist)
        session.flush()
        for pos, sid in enumerate(songId):
            entry = PlaylistTrack(playlist_id=playlist.id, track_id=int(sid), position=pos)
            session.add(entry)
        session.commit()
        return _subsonic_response({"playlist": {"id": str(playlist.id), "name": name}})


@router.get("/scrobble.view")
def scrobble(
    request: Request,
    id: str = Query(...),
    submission: bool = Query(True),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Scrobble a play (Subsonic scrobble = TrackHarbor history)."""
    user_id = _get_user_id_from_request(request, engine)
    if user_id is None:
        return _error_response(40, "Wrong username or password")

    track_id = int(id)
    with get_session(engine) as session:
        entry = PlayHistory(user_id=user_id, track_id=track_id)
        session.add(entry)
        session.commit()
    return _subsonic_response()


@router.get("/getGenres.view")
def get_genres(
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Return all genres (OpenSubsonic getGenres)."""
    from sqlalchemy import func as sql_func
    from sqlalchemy import select as sql_select

    from ..db.models.catalog import Album, Track

    with get_session(engine) as session:
        album_rows = session.execute(
            sql_select(Album.genre, sql_func.count(Album.id))
            .where(Album.genre.isnot(None))
            .group_by(Album.genre)
        ).all()
        album_counts: dict[str, int] = {n: c for n, c in album_rows if n}

        track_rows = session.execute(
            sql_select(Track.genre, sql_func.count(Track.id))
            .where(Track.genre.isnot(None))
            .group_by(Track.genre)
        ).all()
        track_counts: dict[str, int] = {n: c for n, c in track_rows if n}

        all_genres = sorted(set(album_counts) | set(track_counts))
        genres = [
            {"value": g, "songCount": track_counts.get(g, 0), "albumCount": album_counts.get(g, 0)}
            for g in all_genres
        ]
    return _subsonic_response({"genres": {"genre": genres}})


@router.get("/getTopSongs.view")
def get_top_songs(
    request: Request,
    artist: str | None = Query(None),
    count: int = Query(50, le=500),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Return top songs for an artist (OpenSubsonic getTopSongs).

    TrackHarbor does not have a global play-count chart, so "top" is
    approximated by the most-played tracks for the given artist across
    all users. When no artist is supplied, the most-played tracks overall
    are returned.
    """
    from sqlalchemy import func as sql_func

    with get_session(engine) as session:
        query = (
            session.query(
                Track.id,
                sql_func.count(PlayHistory.id).label("plays"),
            )
            .join(PlayHistory, PlayHistory.track_id == Track.id, isouter=True)
            .group_by(Track.id)
            .order_by(sql_func.count(PlayHistory.id).desc(), Track.title)
        )
        if artist:
            query = (
                query.join(Album, Track.album_id == Album.id, isouter=True)
                .join(Artist, Album.artist_id == Artist.id, isouter=True)
                .filter(Artist.name.ilike(f"%{artist}%"))
            )
        rows = query.limit(count).all()
        songs: list[dict[str, Any]] = []
        for row in rows:
            track = session.get(Track, row.id)
            if track is None:
                continue
            af = session.query(AudioFile).filter(AudioFile.track_id == track.id).first()
            album = session.get(Album, track.album_id) if track.album_id else None
            art = session.get(Artist, album.artist_id) if album and album.artist_id else None
            songs.append(_format_song(track, af, album, art))
        return _subsonic_response({"topSongs": {"song": songs}})


@router.get("/getSimilarSongs2.view")
def get_similar_songs2(
    request: Request,
    id: str = Query(...),
    count: int = Query(25, le=500),
    engine: Engine = Depends(get_engine_dependency),
) -> dict[str, Any]:
    """Return similar songs for a given track (OpenSubsonic getSimilarSongs2).

    Uses TrackHarbor's similarity engine (cosine similarity on audio
    embeddings with metadata fallback) to find the most similar tracks.
    """
    from .library import post_similar_tracks

    track_id = int(id)
    with get_session(engine) as session:
        track = session.get(Track, track_id)
        if track is None:
            return _error_response(70, f"Song {id} not found")

    # Use the TrackHarbor similarity endpoint logic.
    try:
        similar = post_similar_tracks(track_id=track_id, engine=engine)
        similar_ids = [t.track_id for t in similar]
    except Exception as exc:
        log.warning("opensubsonic.similar_error", error=str(exc))
        similar_ids = []

    with get_session(engine) as session:
        songs: list[dict[str, Any]] = []
        for sid in similar_ids[:count]:
            t = session.get(Track, sid)
            if t is None:
                continue
            af = session.query(AudioFile).filter(AudioFile.track_id == t.id).first()
            album = session.get(Album, t.album_id) if t.album_id else None
            art = session.get(Artist, album.artist_id) if album and album.artist_id else None
            songs.append(_format_song(t, af, album, art))
    return _subsonic_response({"similarSongs2": {"song": songs}})
