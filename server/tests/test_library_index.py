"""Tests for library DB indexing and rebuild-from-sidecars (S1/P1 acceptance)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from trackharbor.db.base import Base
from trackharbor.db.models import Album, Artist, AudioFile, Track
from trackharbor.db.session import get_session
from trackharbor.ingest.commit import commit_manifest
from trackharbor.ingest.library_index import index_manifest, rebuild_from_sidecars
from trackharbor.ingest.manifest import build_manifest
from trackharbor.ingest.scanner import scan_directory


@pytest.fixture()
def engine() -> Engine:
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


def _generate_audio(path: Path, codec: str = "flac") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    import subprocess

    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "quiet",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-c:a",
        codec,
    ]
    if codec == "flac":
        cmd.extend(
            [
                "-metadata",
                "artist=Test Artist",
                "-metadata",
                "album=Test Album",
                "-metadata",
                "title=Test Track",
                "-metadata",
                "track=1",
                "-metadata",
                "date=2020",
            ]
        )
    cmd.append(str(path))
    subprocess.run(cmd, check=True, capture_output=True)


def test_index_manifest_populates_tables(engine: Engine):
    """index_manifest creates Artist/Album/Track/AudioFile rows."""
    manifest = {
        "files": [
            {
                "relative_path": "raw/track.flac",
                "canonical_path": "Test Artist/Test Album/Test Track.flac",
                "file_hash": "abc123",
                "file_size": 50000,
                "codec": "flac",
                "duration": 1.0,
                "has_embedded_artwork": False,
                "metadata": {
                    "artist": "Test Artist",
                    "album": "Test Album",
                    "title": "Test Track",
                    "year": 2020,
                    "track_number": 1,
                },
            },
        ]
    }

    result = index_manifest(engine, manifest)
    assert result["artists"] == 1
    assert result["albums"] == 1
    assert result["tracks"] == 1
    assert result["audio_files"] == 1

    with get_session(engine) as session:
        artists = session.query(Artist).all()
        assert len(artists) == 1
        assert artists[0].name == "Test Artist"

        albums = session.query(Album).all()
        assert len(albums) == 1
        assert albums[0].title == "Test Album"
        assert albums[0].year == 2020

        tracks = session.query(Track).all()
        assert len(tracks) == 1
        assert tracks[0].title == "Test Track"

        files = session.query(AudioFile).all()
        assert len(files) == 1
        assert files[0].file_hash == "abc123"
        assert files[0].codec == "flac"


def test_index_manifest_is_idempotent(engine: Engine):
    """Re-indexing the same manifest does not create duplicates."""
    manifest = {
        "files": [
            {
                "relative_path": "raw/track.flac",
                "canonical_path": "Artist/Album/Track.flac",
                "file_hash": "abc123",
                "file_size": 50000,
                "codec": "flac",
                "duration": 1.0,
                "has_embedded_artwork": False,
                "metadata": {
                    "artist": "Artist",
                    "album": "Album",
                    "title": "Track",
                    "year": 2020,
                    "track_number": 1,
                },
            },
        ]
    }

    index_manifest(engine, manifest)
    result = index_manifest(engine, manifest)

    # Second run should find all existing rows.
    assert result["artists"] == 0
    assert result["albums"] == 0
    assert result["tracks"] == 0
    assert result["audio_files"] == 0

    with get_session(engine) as session:
        assert session.query(Artist).count() == 1
        assert session.query(Album).count() == 1
        assert session.query(Track).count() == 1
        assert session.query(AudioFile).count() == 1


def test_rebuild_from_sidecars(tmp_path: Path, engine: Engine):
    """rebuild_from_sidecars reconstructs the DB from metadata.json files."""
    # Create a metadata.json sidecar manually.
    album_dir = tmp_path / "Test Artist" / "2020 - Test Album"
    album_dir.mkdir(parents=True)
    (album_dir / "Test Track.flac").write_bytes(b"\x00" * 100)

    sidecar_data = {
        "schema": "trackharbor.album_metadata/1",
        "artist": "Test Artist",
        "album": "Test Album",
        "year": 2020,
        "tracks": [
            {
                "canonical_path": "Test Artist/2020 - Test Album/Test Track.flac",
                "file_hash": "abc123",
                "codec": "flac",
                "duration": 1.0,
                "title": "Test Track",
                "track_number": 1,
            },
        ],
    }
    (album_dir / "metadata.json").write_text(json.dumps(sidecar_data))

    result = rebuild_from_sidecars(engine, tmp_path)
    assert result["artists"] == 1
    assert result["albums"] == 1
    assert result["tracks"] == 1
    assert result["audio_files"] == 1

    with get_session(engine) as session:
        artist = session.query(Artist).first()
        assert artist is not None
        assert artist.name == "Test Artist"


def test_end_to_end_scan_commit_index(tmp_path: Path, engine: Engine):
    """Full flow: scan → commit → library DB populated."""
    _generate_audio(tmp_path / "track.flac")

    scan = scan_directory(tmp_path)
    manifest = build_manifest(scan)

    # Commit moves the file.
    result = commit_manifest(manifest, tmp_path, dry_run=False)
    assert result.move_count == 1

    # Index the manifest into the DB.
    index_result = index_manifest(engine, manifest)
    assert index_result["artists"] == 1
    assert index_result["albums"] == 1
    assert index_result["tracks"] == 1
    assert index_result["audio_files"] == 1

    # Verify the library API can serve the data.
    with get_session(engine) as session:
        artists = session.query(Artist).all()
        assert any(a.name == "Test Artist" for a in artists)


def test_rebuild_clears_existing_data(tmp_path: Path, engine: Engine):
    """rebuild_from_sidecars clears existing rows before re-indexing."""
    # Seed some data.
    with get_session(engine) as session:
        session.add(Artist(name="Old Artist"))
        session.commit()

    # Create a sidecar.
    album_dir = tmp_path / "New Artist" / "2020 - Album"
    album_dir.mkdir(parents=True)
    (album_dir / "track.flac").write_bytes(b"\x00" * 50)
    (album_dir / "metadata.json").write_text(
        json.dumps(
            {
                "schema": "trackharbor.album_metadata/1",
                "artist": "New Artist",
                "album": "Album",
                "year": 2020,
                "tracks": [
                    {
                        "canonical_path": "New Artist/2020 - Album/track.flac",
                        "file_hash": "xyz",
                        "codec": "flac",
                        "duration": 1.0,
                        "title": "Track",
                        "track_number": 1,
                    }
                ],
            }
        )
    )

    rebuild_from_sidecars(engine, tmp_path)

    with get_session(engine) as session:
        artists = session.query(Artist).all()
        assert len(artists) == 1
        assert artists[0].name == "New Artist"
