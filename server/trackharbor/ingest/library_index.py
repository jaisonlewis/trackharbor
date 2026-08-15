"""Library DB indexing — populates Artist/Album/Track/AudioFile tables.

After a successful commit (or during a rebuild from sidecars), this module
reads the manifest or ``metadata.json`` sidecars and creates or updates the
library database tables so that the P1 library API can serve browse/search
requests.

Plan rule 0.1.1: the filesystem is authoritative. These DB rows are an
index; they can be deleted and rebuilt at any time via
:func:`rebuild_from_sidecars`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine

from ..db.models.catalog import Album, Artist, AudioFile, Track
from ..db.session import get_session
from ..logging import get_logger

log = get_logger("trackharbor.ingest.library_index")


def index_manifest(
    engine: Engine,
    manifest: dict[str, Any],
) -> dict[str, int]:
    """Populate library DB tables from an import manifest.

    Creates or updates Artist, Album, Track, and AudioFile rows for each
    file in the manifest. Idempotent: re-indexing the same manifest will
    not create duplicate rows (matched by canonical_path / file_hash).

    Returns a summary dict with counts: ``{"artists": N, "albums": N,
    "tracks": N, "audio_files": N}``.
    """
    artist_counts = 0
    album_counts = 0
    track_counts = 0
    file_counts = 0

    with get_session(engine) as session:
        for entry in manifest.get("files", []):
            meta = entry.get("metadata", {})
            artist_name = meta.get("artist") or "Unknown Artist"
            album_title = meta.get("album") or "Unknown Album"
            year = meta.get("year")
            genre = meta.get("genre")
            album_artist = meta.get("album_artist")
            total_tracks = meta.get("total_tracks")
            total_discs = meta.get("total_discs")
            track_title = meta.get("title") or entry.get("relative_path", "Unknown")
            track_number = meta.get("track_number")
            disc_number = meta.get("disc_number", 1)

            # Find or create per-track Artist.
            artist = session.query(Artist).filter_by(name=artist_name).first()
            if artist is None:
                artist = Artist(name=artist_name)
                session.add(artist)
                session.flush()
                artist_counts += 1

            # Album grouping: use album_artist when present (e.g. "Various
            # Artists" for compilations) so multi-artist compilations are
            # grouped as a single album. Falls back to per-track artist.
            grouping_artist_name = album_artist or artist_name
            grouping_artist = session.query(Artist).filter_by(
                name=grouping_artist_name
            ).first()
            if grouping_artist is None:
                grouping_artist = Artist(name=grouping_artist_name)
                session.add(grouping_artist)
                session.flush()
                artist_counts += 1

            # Find or create Album.
            album = session.query(Album).filter_by(
                artist_id=grouping_artist.id, title=album_title
            ).first()
            if album is None:
                album = Album(
                    artist_id=grouping_artist.id,
                    title=album_title,
                    year=year,
                    genre=genre,
                    album_artist=album_artist or artist_name,
                    total_tracks=total_tracks,
                    total_discs=total_discs,
                )
                session.add(album)
                session.flush()
                album_counts += 1
            else:
                if album.year is None and year is not None:
                    album.year = year
                if album.genre is None and genre is not None:
                    album.genre = genre
                if album.album_artist is None and album_artist:
                    album.album_artist = album_artist
                if album.total_tracks is None and total_tracks is not None:
                    album.total_tracks = total_tracks
                if album.total_discs is None and total_discs is not None:
                    album.total_discs = total_discs

            # Find or create Track.
            track = session.query(Track).filter_by(album_id=album.id, title=track_title).first()
            if track is None:
                track = Track(
                    album_id=album.id,
                    title=track_title,
                    track_number=track_number,
                    disc_number=disc_number,
                    duration_seconds=entry.get("duration"),
                    genre=genre,
                )
                session.add(track)
                session.flush()
                track_counts += 1
            elif track.genre is None and genre is not None:
                track.genre = genre

            # Find or create AudioFile (match by canonical_path or file_hash).
            canonical_path = entry.get("canonical_path") or entry.get("relative_path")
            audio_file = session.query(AudioFile).filter_by(canonical_path=canonical_path).first()
            if audio_file is None:
                audio_file = AudioFile(
                    track_id=track.id,
                    relative_path=entry.get("relative_path", canonical_path),
                    canonical_path=canonical_path,
                    file_hash=entry["file_hash"],
                    file_size=entry.get("file_size", 0),
                    codec=entry.get("codec"),
                    sample_rate=entry.get("sample_rate"),
                    bit_rate=entry.get("bit_rate"),
                    channels=entry.get("channels"),
                    bit_depth=entry.get("bit_depth"),
                    tags=meta,
                    has_embedded_artwork=entry.get("has_embedded_artwork", False),
                )
                session.add(audio_file)
                session.flush()
                file_counts += 1
            else:
                # Update existing record.
                audio_file.track_id = track.id
                audio_file.file_hash = entry["file_hash"]
                audio_file.file_size = entry.get("file_size", 0)
                audio_file.codec = entry.get("codec")
                audio_file.sample_rate = entry.get("sample_rate")
                audio_file.bit_rate = entry.get("bit_rate")
                audio_file.channels = entry.get("channels")
                audio_file.bit_depth = entry.get("bit_depth")
                audio_file.tags = meta
                audio_file.has_embedded_artwork = entry.get("has_embedded_artwork", False)

        session.commit()

    summary = {
        "artists": artist_counts,
        "albums": album_counts,
        "tracks": track_counts,
        "audio_files": file_counts,
    }
    log.info("library.indexed", **summary)
    return summary


def rebuild_from_sidecars(engine: Engine, music_root: Path) -> dict[str, int]:
    """Rebuild the library DB by scanning ``metadata.json`` sidecars.

    This implements the S1 acceptance criterion: "Database can be deleted
    and rebuilt from the library plus sidecars."

    Walks ``music_root`` for ``metadata.json`` files, reads each one, and
    populates Artist/Album/Track/AudioFile rows. Existing rows are cleared
    first (the filesystem is authoritative).

    Returns a summary dict with counts.
    """
    music_root = Path(music_root)

    # Clear existing library data.
    with get_session(engine) as session:
        session.query(AudioFile).delete()
        session.query(Track).delete()
        session.query(Album).delete()
        session.query(Artist).delete()
        session.commit()

    log.info("library.cleared_for_rebuild")

    total = {"artists": 0, "albums": 0, "tracks": 0, "audio_files": 0}

    for sidecar_path in music_root.rglob("metadata.json"):
        # Skip files inside .trackharbor directories.
        if ".trackharbor" in sidecar_path.parts:
            continue

        try:
            data = json.loads(sidecar_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            log.warning("sidecar.read_failed", path=str(sidecar_path), error=str(exc))
            continue

        if data.get("schema") != "trackharbor.album_metadata/1":
            continue

        artist_name = data.get("artist") or "Unknown Artist"
        album_title = data.get("album") or "Unknown Album"
        year = data.get("year")
        album_genre = data.get("genre")
        album_artist_name = data.get("album_artist")
        album_total_tracks = data.get("total_tracks")
        album_total_discs = data.get("total_discs")

        # For each track in the sidecar, find the actual audio file.
        for track_entry in data.get("tracks", []):
            canonical_path = track_entry["canonical_path"]
            audio_path = music_root / canonical_path

            # Build a manifest-like entry and index it.
            file_entry = {
                "relative_path": canonical_path,
                "canonical_path": canonical_path,
                "file_hash": track_entry.get("file_hash", ""),
                "file_size": audio_path.stat().st_size if audio_path.exists() else 0,
                "codec": track_entry.get("codec"),
                "duration": track_entry.get("duration"),
                "has_embedded_artwork": False,
                "metadata": {
                    "artist": artist_name,
                    "album": album_title,
                    "title": track_entry.get("title", "Unknown"),
                    "year": year,
                    "genre": track_entry.get("genre") or album_genre,
                    "album_artist": album_artist_name or artist_name,
                    "track_artist": track_entry.get("track_artist"),
                    "composer": track_entry.get("composer"),
                    "isrc": track_entry.get("isrc"),
                    "total_tracks": album_total_tracks,
                    "total_discs": album_total_discs,
                    "track_number": track_entry.get("track_number"),
                    "disc_number": track_entry.get("disc_number", 1),
                },
            }

            result = index_manifest(engine, {"files": [file_entry]})
            for k in total:
                total[k] += result[k]

    log.info("library.rebuilt", **total)
    return total
