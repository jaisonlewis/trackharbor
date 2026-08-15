"""S2 acceptance: metadata correction commit/rollback and provenance."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from trackharbor.db.base import Base
from trackharbor.db.models import Album, Artist, AudioFile, TagSnapshot, Track
from trackharbor.db.session import get_session
from trackharbor.ingest.scanner import ScannedFile
from trackharbor.metadata.correction import apply_correction, build_correction, rollback_correction
from trackharbor.metadata.matcher import MatchCandidate


def _generate_audio(path: Path, codec: str = "flac", tags: dict[str, str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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
    for key, value in (tags or {}).items():
        cmd.extend(["-metadata", f"{key}={value}"])
    cmd.append(str(path))
    subprocess.run(cmd, check=True, capture_output=True)


@pytest.fixture
def db_engine(tmp_path: Path):
    """Create an in-memory SQLite engine with all tables."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    return engine


def _seed_audio_file(engine, tags: dict[str, str]) -> int:
    """Seed an AudioFile in the DB and return its ID."""
    with get_session(engine) as session:
        artist = Artist(name=tags.get("artist", "Unknown"))
        session.add(artist)
        session.flush()

        album = Album(artist_id=artist.id, title=tags.get("album", "Unknown"))
        session.add(album)
        session.flush()

        track = Track(
            album_id=album.id,
            title=tags.get("title", "Unknown"),
            track_number=int(tags.get("track", "1")),
        )
        session.add(track)
        session.flush()

        audio_file = AudioFile(
            track_id=track.id,
            relative_path="test.flac",
            file_hash="abc123",
            file_size=1000,
            codec="flac",
            tags=tags,
            has_embedded_artwork=False,
        )
        session.add(audio_file)
        session.flush()
        return audio_file.id


def test_build_correction_preserves_original_tags(db_engine):
    """Plan rule 0.1.2: original tags must remain recoverable."""
    original_tags = {"artist": "Wrong Artist", "title": "Wrong Title"}
    audio_file_id = _seed_audio_file(db_engine, original_tags)

    scanned = ScannedFile(
        relative_path="test.flac",
        absolute_path="/tmp/test.flac",
        file_hash="abc123",
        file_size=1000,
        codec="flac",
        sample_rate=44100,
        bit_rate=800000,
        channels=2,
        bit_depth=16,
        duration=180.0,
        tags=original_tags,
        has_embedded_artwork=False,
        format="flac",
    )

    candidate = MatchCandidate(
        source="fingerprint",
        confidence=0.95,
        proposed_metadata={"artist": "Correct Artist", "title": "Correct Title"},
        provenance={"musicbrainz_recording_id": "mb-123"},
    )

    correction = build_correction(audio_file_id, scanned, candidate)
    assert correction.original_tags == original_tags
    assert correction.corrected_tags["artist"] == "Correct Artist"
    assert correction.corrected_tags["title"] == "Correct Title"
    assert correction.provenance["musicbrainz_recording_id"] == "mb-123"


def test_apply_and_rollback_correction(db_engine):
    """Apply a correction then roll it back, verifying tags are restored."""
    original_tags = {"artist": "Wrong Artist", "title": "Wrong Title"}
    audio_file_id = _seed_audio_file(db_engine, original_tags)

    scanned = ScannedFile(
        relative_path="test.flac",
        absolute_path="/tmp/test.flac",
        file_hash="abc123",
        file_size=1000,
        codec="flac",
        sample_rate=44100,
        bit_rate=800000,
        channels=2,
        bit_depth=16,
        duration=180.0,
        tags=original_tags,
        has_embedded_artwork=False,
        format="flac",
    )

    candidate = MatchCandidate(
        source="fingerprint",
        confidence=0.95,
        proposed_metadata={"artist": "Correct Artist", "title": "Correct Title"},
    )

    correction = build_correction(audio_file_id, scanned, candidate)
    snapshot_id = apply_correction(db_engine, correction)

    # Verify tags were updated.
    with get_session(db_engine) as session:
        af = session.get(AudioFile, audio_file_id)
        assert af.tags["artist"] == "Correct Artist"
        assert af.tags["title"] == "Correct Title"

    # Roll back.
    rollback_correction(db_engine, snapshot_id)

    # Verify original tags are restored.
    with get_session(db_engine) as session:
        af = session.get(AudioFile, audio_file_id)
        assert af.tags["artist"] == "Wrong Artist"
        assert af.tags["title"] == "Wrong Title"


def test_tag_snapshot_stored_on_apply(db_engine):
    """Verify a TagSnapshot row is created when applying a correction."""
    audio_file_id = _seed_audio_file(db_engine, {"artist": "A", "title": "T"})

    scanned = ScannedFile(
        relative_path="test.flac",
        absolute_path="/tmp/test.flac",
        file_hash="abc123",
        file_size=1000,
        codec="flac",
        sample_rate=44100,
        bit_rate=800000,
        channels=2,
        bit_depth=16,
        duration=180.0,
        tags={"artist": "A", "title": "T"},
        has_embedded_artwork=False,
        format="flac",
    )

    candidate = MatchCandidate(
        source="musicbrainz",
        confidence=0.90,
        proposed_metadata={"artist": "New A", "title": "New T"},
    )

    correction = build_correction(audio_file_id, scanned, candidate)
    snapshot_id = apply_correction(db_engine, correction)

    with get_session(db_engine) as session:
        snapshot = session.get(TagSnapshot, snapshot_id)
        assert snapshot is not None
        assert snapshot.original_tags == {"artist": "A", "title": "T"}
        assert snapshot.corrected_tags["artist"] == "New A"


def test_correction_stores_musicbrainz_id_on_track(db_engine):
    """Verify MusicBrainz recording ID is stored on the track."""
    audio_file_id = _seed_audio_file(db_engine, {"artist": "A", "title": "T"})

    scanned = ScannedFile(
        relative_path="test.flac",
        absolute_path="/tmp/test.flac",
        file_hash="abc123",
        file_size=1000,
        codec="flac",
        sample_rate=44100,
        bit_rate=800000,
        channels=2,
        bit_depth=16,
        duration=180.0,
        tags={"artist": "A", "title": "T"},
        has_embedded_artwork=False,
        format="flac",
    )

    candidate = MatchCandidate(
        source="musicbrainz",
        confidence=0.95,
        proposed_metadata={"artist": "A", "title": "T", "musicbrainz_recording_id": "mb-rec-123"},
    )

    correction = build_correction(audio_file_id, scanned, candidate)
    apply_correction(db_engine, correction)

    with get_session(db_engine) as session:
        af = session.get(AudioFile, audio_file_id)
        track = session.get(Track, af.track_id)
        assert track.musicbrainz_id == "mb-rec-123"
