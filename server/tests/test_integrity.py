"""S9 acceptance: duplicate detection, integrity, and recovery."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from trackharbor.analysis.backup import export_config, export_database, restore_database
from trackharbor.analysis.duplicates import (
    find_exact_duplicates,
    find_fingerprint_duplicates,
    quarantine_file,
    rank_quality,
)
from trackharbor.analysis.integrity import (
    audit_checksums,
    audit_metadata_history,
    audit_missing_files,
    run_full_audit,
)
from trackharbor.db.base import Base
from trackharbor.db.models import Album, Artist, AudioFile, TagSnapshot, Track
from trackharbor.db.session import get_session


@pytest.fixture()
def engine() -> Engine:
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


def _make_track(engine: Engine, title: str = "Test Track") -> Track:
    with get_session(engine) as session:
        artist = Artist(name="Test Artist")
        session.add(artist)
        session.flush()
        album = Album(artist_id=artist.id, title="Test Album", year=2020)
        session.add(album)
        session.flush()
        track = Track(album_id=album.id, title=title, track_number=1)
        session.add(track)
        session.flush()
        return track


def _add_audio_file(
    engine: Engine,
    *,
    relative_path: str,
    file_hash: str,
    codec: str | None = "flac",
    file_size: int = 1000,
    track_id: int | None = None,
    canonical_path: str | None = None,
) -> int:
    with get_session(engine) as session:
        af = AudioFile(
            relative_path=relative_path,
            canonical_path=canonical_path or relative_path,
            file_hash=file_hash,
            file_size=file_size,
            codec=codec,
            track_id=track_id,
        )
        session.add(af)
        session.flush()
        return af.id


# --- Duplicate detection ---------------------------------------------------


def test_find_exact_duplicates_groups_by_hash(engine: Engine):
    """Two files with the same hash form one exact-duplicate group."""
    _add_audio_file(engine, relative_path="a.flac", file_hash="h1", codec="flac")
    _add_audio_file(engine, relative_path="b.flac", file_hash="h1", codec="mp3")
    _add_audio_file(engine, relative_path="c.flac", file_hash="h2", codec="flac")

    groups = find_exact_duplicates(engine)
    assert len(groups) == 1
    group = groups[0]
    assert group.kind == "exact"
    assert group.key == "h1"
    assert group.count == 2
    # Best file is the FLAC (higher quality than MP3).
    assert group.best_file_id is not None
    best = next(f for f in group.files if f.audio_file_id == group.best_file_id)
    assert best.codec == "flac"


def test_find_exact_duplicates_empty_when_unique(engine: Engine):
    _add_audio_file(engine, relative_path="a.flac", file_hash="h1")
    _add_audio_file(engine, relative_path="b.flac", file_hash="h2")
    assert find_exact_duplicates(engine) == []


def test_find_fingerprint_duplicates_same_track_different_codec(engine: Engine):
    """Two files sharing a Track but with different hashes are fingerprint dups."""
    track = _make_track(engine)
    _add_audio_file(
        engine,
        relative_path="a.flac",
        file_hash="h1",
        codec="flac",
        track_id=track.id,
    )
    _add_audio_file(
        engine,
        relative_path="a.mp3",
        file_hash="h2",
        codec="mp3",
        track_id=track.id,
    )

    groups = find_fingerprint_duplicates(engine)
    assert len(groups) == 1
    assert groups[0].kind == "same_recording"
    assert groups[0].count == 2
    assert groups[0].best_file_id is not None
    best = next(f for f in groups[0].files if f.audio_file_id == groups[0].best_file_id)
    assert best.codec == "flac"


def test_find_fingerprint_duplicates_skips_pure_exact(engine: Engine):
    """Same track AND same hash is an exact dup, not a fingerprint dup."""
    track = _make_track(engine)
    _add_audio_file(engine, relative_path="a.flac", file_hash="h1", codec="flac", track_id=track.id)
    _add_audio_file(engine, relative_path="b.flac", file_hash="h1", codec="flac", track_id=track.id)
    assert find_fingerprint_duplicates(engine) == []


# --- Quality ranking -------------------------------------------------------


def test_rank_quality_flac_beats_mp3(engine: Engine):
    files = [
        AudioFile(id=1, relative_path="a.mp3", file_hash="h", file_size=10, codec="mp3"),
        AudioFile(id=2, relative_path="a.flac", file_hash="h", file_size=100, codec="flac"),
    ]
    ranked = rank_quality(files)
    assert ranked[0].codec == "flac"
    assert ranked[1].codec == "mp3"


def test_rank_quality_higher_sample_rate_wins(engine: Engine):
    files = [
        AudioFile(
            id=1,
            relative_path="a.flac",
            file_hash="h",
            file_size=10,
            codec="flac",
            sample_rate=44100,
        ),
        AudioFile(
            id=2,
            relative_path="b.flac",
            file_hash="h",
            file_size=10,
            codec="flac",
            sample_rate=96000,
        ),
    ]
    ranked = rank_quality(files)
    assert ranked[0].sample_rate == 96000


# --- Quarantine (never delete) ---------------------------------------------


def test_quarantine_moves_file_not_deletes(tmp_path: Path, engine: Engine):
    """Quarantine moves the file outside the canonical library; it still exists."""
    music_root = tmp_path / "library"
    music_root.mkdir()
    src = music_root / "track.flac"
    src.write_bytes(b"audio-bytes")

    af_id = _add_audio_file(
        engine, relative_path="track.flac", file_hash="h1", canonical_path="track.flac"
    )

    dest = quarantine_file(engine, af_id, music_root)

    # The file is gone from the canonical library...
    assert not src.exists()
    # ...but still exists in the quarantine directory (outside music_root).
    assert dest.is_file()
    assert dest.read_bytes() == b"audio-bytes"
    assert music_root not in dest.parents
    # The DB row's canonical_path preserves the original location.
    with get_session(engine) as session:
        row = session.get(AudioFile, af_id)
        assert row is not None
        assert row.canonical_path == "track.flac"
        # relative_path now points at the quarantined absolute path.
        assert Path(row.relative_path).is_absolute()
        assert Path(row.relative_path) == dest


def test_quarantine_missing_db_row_raises(tmp_path: Path, engine: Engine):
    music_root = tmp_path / "library"
    music_root.mkdir()
    with pytest.raises(FileNotFoundError):
        quarantine_file(engine, 999999, music_root)


def test_quarantine_missing_disk_file_raises(tmp_path: Path, engine: Engine):
    music_root = tmp_path / "library"
    music_root.mkdir()
    af_id = _add_audio_file(engine, relative_path="gone.flac", file_hash="h1")
    with pytest.raises(FileNotFoundError):
        quarantine_file(engine, af_id, music_root)


# --- Checksum audit (detect altered audio) ---------------------------------


def test_audit_checksums_detects_altered_file(tmp_path: Path, engine: Engine):
    """A file whose contents changed is flagged as a checksum mismatch."""
    music_root = tmp_path / "library"
    music_root.mkdir()
    src = music_root / "track.flac"
    src.write_bytes(b"original")

    from trackharbor.ingest.hashing import sha256_file

    stored_hash = sha256_file(src)
    af_id = _add_audio_file(
        engine, relative_path="track.flac", file_hash=stored_hash, canonical_path="track.flac"
    )

    # No mismatch yet.
    assert audit_checksums(engine, music_root) == []

    # Deliberately alter the audio.
    src.write_bytes(b"tampered-different-content")
    mismatches = audit_checksums(engine, music_root)
    assert len(mismatches) == 1
    assert mismatches[0].audio_file_id == af_id
    assert mismatches[0].stored_hash == stored_hash
    assert mismatches[0].actual_hash != stored_hash


def test_audit_checksums_skips_missing_files(tmp_path: Path, engine: Engine):
    music_root = tmp_path / "library"
    music_root.mkdir()
    _add_audio_file(engine, relative_path="ghost.flac", file_hash="h1")
    # File absent on disk -> not a checksum mismatch (reported by missing audit).
    assert audit_checksums(engine, music_root) == []


# --- Missing file audit ----------------------------------------------------


def test_audit_missing_files_finds_absent_rows(tmp_path: Path, engine: Engine):
    music_root = tmp_path / "library"
    music_root.mkdir()
    (music_root / "present.flac").write_bytes(b"x")
    _add_audio_file(engine, relative_path="present.flac", file_hash="h1")
    _add_audio_file(engine, relative_path="ghost.flac", file_hash="h2")

    missing = audit_missing_files(engine, music_root)
    assert len(missing) == 1
    assert missing[0].relative_path == "ghost.flac"


def test_audit_missing_files_handles_quarantined_absolute_path(tmp_path: Path, engine: Engine):
    """A quarantined file (stored as an absolute path) is not 'missing'."""
    music_root = tmp_path / "library"
    music_root.mkdir()
    src = music_root / "track.flac"
    src.write_bytes(b"audio")
    af_id = _add_audio_file(
        engine, relative_path="track.flac", file_hash="h1", canonical_path="track.flac"
    )
    dest = quarantine_file(engine, af_id, music_root)

    # The quarantined file exists at its absolute path -> not missing.
    missing = audit_missing_files(engine, music_root)
    assert missing == []
    assert dest.is_file()


# --- Metadata history audit ------------------------------------------------


def test_audit_metadata_history_finds_orphans(engine: Engine):
    """A tag snapshot whose audio file was deleted is orphaned."""
    af_id = _add_audio_file(engine, relative_path="a.flac", file_hash="h1")
    with get_session(engine) as session:
        session.add(TagSnapshot(audio_file_id=af_id, original_tags={"title": "old"}))
        session.commit()

    # No orphans yet.
    assert audit_metadata_history(engine) == []

    # Delete the audio file row (cascade deletes would normally remove the
    # snapshot, but a snapshot can be orphaned if the FK is set null or the
    # row is removed outside the ORM). Simulate by deleting the audio file
    # and keeping the snapshot.
    with get_session(engine) as session:
        snap = session.query(TagSnapshot).first()
        assert snap is not None
        snap.audio_file_id = 999999  # point at a non-existent file
        session.commit()

    orphans = audit_metadata_history(engine)
    assert len(orphans) == 1
    assert orphans[0].audio_file_id == 999999


# --- Full audit report -----------------------------------------------------


def test_run_full_audit_combines_all(tmp_path: Path, engine: Engine):
    music_root = tmp_path / "library"
    music_root.mkdir()
    (music_root / "ok.flac").write_bytes(b"x")
    _add_audio_file(engine, relative_path="ok.flac", file_hash="h1")
    _add_audio_file(engine, relative_path="ghost.flac", file_hash="h2")

    report = run_full_audit(engine, music_root)
    assert report.scanned == 2
    assert len(report.missing_files) == 1
    assert report.ok is False


# --- Backup / export -------------------------------------------------------


def test_export_database_creates_readable_backup(tmp_path: Path):
    """export_database produces a SQLite file that can be opened and queried."""
    src_db = tmp_path / "src.db"
    eng = create_engine(f"sqlite:///{src_db.as_posix()}")
    Base.metadata.create_all(eng)
    with get_session(eng) as session:
        session.add(Artist(name="Backup Artist"))
        session.commit()
    eng.dispose()

    eng2 = create_engine(f"sqlite:///{src_db.as_posix()}")
    backup_path = export_database(eng2, tmp_path / "backup.db")
    eng2.dispose()

    assert backup_path.is_file()
    # The backup should contain the artist row.
    eng3 = create_engine(f"sqlite:///{backup_path.as_posix()}")
    with get_session(eng3) as session:
        artists = session.query(Artist).all()
        assert any(a.name == "Backup Artist" for a in artists)
    eng3.dispose()


def test_export_config_writes_json(tmp_path: Path):
    from trackharbor.config import Settings

    settings = Settings(environment="test", database_url="sqlite:///./test.db")
    out = export_config(tmp_path / "config.json", settings=settings)
    assert out.is_file()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["environment"] == "test"
    assert data["database_url"] == "sqlite:///./test.db"


def test_restore_database_overwrites_target(tmp_path: Path):
    """restore_database copies a backup into the target database file."""
    # Create a "backup" with one artist.
    backup_db = tmp_path / "backup.db"
    eng = create_engine(f"sqlite:///{backup_db.as_posix()}")
    Base.metadata.create_all(eng)
    with get_session(eng) as session:
        session.add(Artist(name="Restored Artist"))
        session.commit()
    eng.dispose()

    # Target exists but is empty.
    target_db = tmp_path / "target.db"
    target_url = f"sqlite:///{target_db.as_posix()}"
    eng2 = create_engine(target_url)
    Base.metadata.create_all(eng2)
    eng2.dispose()
    assert target_db.is_file()

    restored_path = restore_database(backup_db, target_url)
    assert restored_path == target_db.resolve()

    eng3 = create_engine(target_url)
    with get_session(eng3) as session:
        artists = session.query(Artist).all()
        assert any(a.name == "Restored Artist" for a in artists)
    eng3.dispose()
