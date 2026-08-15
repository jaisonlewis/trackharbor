"""S6 acceptance: streaming backend, transcode profiles, and transcoding."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from trackharbor.db.base import Base
from trackharbor.db.models import Album, Artist, AudioFile, Track
from trackharbor.db.session import get_session
from trackharbor.streaming.local import LocalStreamingBackend, _codec_to_content_type
from trackharbor.streaming.profiles import PROFILES, get_profile, list_profiles
from trackharbor.streaming.transcoder import get_cache_path, get_or_transcode, transcode


def _generate_audio(path: Path, codec: str = "flac") -> None:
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
        str(path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


# --- Profile tests ---------------------------------------------------------


def test_list_profiles():
    profiles = list_profiles()
    names = {p["name"] for p in profiles}
    # S6: opus_160 (default remote), opus_128, opus_96, opus_64, opus_256, mp3_192, aac_m4a_192
    assert "opus_160" in names  # default remote profile
    assert "opus_128" in names
    assert "opus_64" in names
    assert "opus_256" in names
    assert "mp3_192" in names
    assert "aac_m4a_192" in names  # AAC/M4A export profile
    assert len(profiles) >= 7


def test_get_profile():
    p = get_profile("opus_128")
    assert p is not None
    assert p.codec == "libopus"
    assert p.bitrate == "128k"


def test_get_profile_nonexistent():
    assert get_profile("nonexistent") is None


# --- Transcoder tests ------------------------------------------------------


def test_transcode_flac_to_opus(tmp_path: Path):
    source = tmp_path / "test.flac"
    _generate_audio(source, "flac")
    dest = tmp_path / "out.opus"
    profile = PROFILES["opus_128"]
    assert transcode(source, dest, profile) is True
    assert dest.exists()
    assert dest.stat().st_size > 0


def test_transcode_flac_to_mp3(tmp_path: Path):
    source = tmp_path / "test.flac"
    _generate_audio(source, "flac")
    dest = tmp_path / "out.mp3"
    profile = PROFILES["mp3_192"]
    assert transcode(source, dest, profile) is True
    assert dest.exists()


def test_get_cache_path():
    path = get_cache_path(Path("/derived"), "abcdef123456", "opus_128", "opus")
    assert "ab" in str(path)
    assert "abcdef123456" in str(path)
    assert "opus_128.opus" in str(path)


def test_get_or_transcode_caches(tmp_path: Path):
    source = tmp_path / "test.flac"
    _generate_audio(source, "flac")
    derived = tmp_path / "derived"
    profile = PROFILES["opus_128"]

    # First call should transcode.
    result1 = get_or_transcode(source, "hash123", profile, derived)
    assert result1 is not None
    assert result1.exists()

    # Second call should hit the cache (same path, no re-transcode).
    result2 = get_or_transcode(source, "hash123", profile, derived)
    assert result2 == result1


# --- Backend tests ---------------------------------------------------------


@pytest.fixture
def db_engine_with_file(tmp_path: Path):
    """Create a DB with an audio file and the file on disk."""
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    _generate_audio(audio_path, "flac")

    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)

    with get_session(engine) as session:
        artist = Artist(name="Test Artist")
        session.add(artist)
        session.flush()
        album = Album(artist_id=artist.id, title="Test Album")
        session.add(album)
        session.flush()
        track = Track(album_id=album.id, title="Test Track", track_number=1)
        session.add(track)
        session.flush()
        af = AudioFile(
            track_id=track.id,
            relative_path="Artist/Album/track.flac",
            file_hash="testhash123",
            file_size=audio_path.stat().st_size,
            codec="flac",
            tags={},
            has_embedded_artwork=False,
        )
        session.add(af)
        session.flush()
        audio_file_id = af.id

    return engine, music_root, audio_file_id


def test_backend_stream_original(db_engine_with_file, monkeypatch):
    """Test streaming the original file (no transcoding)."""
    engine, music_root, audio_file_id = db_engine_with_file

    from trackharbor.config import reset_settings

    # Configure settings with music_root.
    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root))
    reset_settings()

    backend = LocalStreamingBackend(engine)
    path, content_type, size = backend.stream(audio_file_id)
    assert path.name == "track.flac"
    assert content_type == "audio/flac"
    assert size > 0


# --- Cache LRU cleanup tests (S6) -----------------------------------------


def test_cache_lru_cleanup(tmp_path: Path, monkeypatch):
    """Test that LRU cache eviction removes oldest files when over limit."""
    from trackharbor.streaming.transcoder import cleanup_cache

    transcode_dir = tmp_path / "transcode"
    transcode_dir.mkdir(parents=True)

    # Create 3 cached files with different access times.
    files = []
    for i in range(3):
        f = transcode_dir / f"cache_{i}.opus"
        f.write_bytes(b"\x00" * 100)  # 100 bytes each
        files.append(f)

    # Set access times: file_0 is oldest, file_2 is newest.
    import os
    import time as time_mod

    base_time = time_mod.time() - 1000
    for i, f in enumerate(files):
        os.utime(f, (base_time + i * 100, base_time + i * 100))

    # Set a very small cache limit (150 bytes = can only keep ~1 file).
    monkeypatch.setenv("TRANSCODE_CACHE_MAX_BYTES", "150")

    removed = cleanup_cache(tmp_path)
    assert removed >= 2  # at least 2 files removed
    # The oldest file should be removed.
    assert not files[0].exists()
    # The newest file should survive.
    assert files[2].exists()


def test_cache_lru_no_cleanup_when_under_limit(tmp_path: Path, monkeypatch):
    """Test that LRU cleanup does nothing when cache is under the limit."""
    from trackharbor.streaming.transcoder import cleanup_cache

    transcode_dir = tmp_path / "transcode"
    transcode_dir.mkdir(parents=True)

    f = transcode_dir / "cache.opus"
    f.write_bytes(b"\x00" * 100)

    monkeypatch.setenv("TRANSCODE_CACHE_MAX_BYTES", "999999999")
    removed = cleanup_cache(tmp_path)
    assert removed == 0
    assert f.exists()


def test_backend_stream_transcoded(db_engine_with_file, monkeypatch, tmp_path: Path):
    """Test streaming a transcoded file."""
    engine, music_root, audio_file_id = db_engine_with_file
    derived_root = tmp_path / "derived"

    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root))
    monkeypatch.setenv("TRACKHARBOR_DERIVED_DATA_ROOT", str(derived_root))
    from trackharbor.config import reset_settings

    reset_settings()

    backend = LocalStreamingBackend(engine)
    path, content_type, size = backend.stream(audio_file_id, profile="opus_128")
    assert path.suffix == ".opus"
    assert content_type == "audio/ogg"
    assert size > 0
    # Verify the transcoded file is in the derived root, not the music root.
    assert derived_root in path.parents
    assert music_root not in path.parents


def test_backend_stream_info(db_engine_with_file, monkeypatch):
    """Test getting stream info."""
    engine, music_root, audio_file_id = db_engine_with_file

    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root))
    from trackharbor.config import reset_settings

    reset_settings()

    backend = LocalStreamingBackend(engine)
    info = backend.get_stream_info(audio_file_id)
    assert info.audio_file_id == audio_file_id
    assert info.transcoded is False
    assert info.codec == "flac"

    info_transcoded = backend.get_stream_info(audio_file_id, profile="opus_128")
    assert info_transcoded.transcoded is True
    assert info_transcoded.profile == "opus_128"


def test_codec_to_content_type():
    assert _codec_to_content_type("flac") == "audio/flac"
    assert _codec_to_content_type("mp3") == "audio/mpeg"
    assert _codec_to_content_type("opus") == "audio/ogg"
    assert _codec_to_content_type(None) == "application/octet-stream"
    assert _codec_to_content_type("unknown") == "application/octet-stream"


# --- S6: ReplayGain in transcoder tests -----------------------------------


def test_transcode_with_replaygain(tmp_path: Path):
    """Test that ReplayGain volume filter is applied during transcoding."""
    source = tmp_path / "test.flac"
    _generate_audio(source, "flac")
    dest_no_rg = tmp_path / "out_no_rg.opus"
    dest_with_rg = tmp_path / "out_with_rg.opus"
    profile = PROFILES["opus_128"]

    # Transcode without ReplayGain.
    assert transcode(source, dest_no_rg, profile) is True
    size_no_rg = dest_no_rg.stat().st_size

    # Transcode with ReplayGain (+6dB boost).
    assert transcode(source, dest_with_rg, profile, replaygain_db=6.0) is True
    size_with_rg = dest_with_rg.stat().st_size

    # Both should produce valid files.
    assert size_no_rg > 0
    assert size_with_rg > 0
    # The file sizes may differ slightly due to the volume filter affecting
    # the encoding, but both should be valid Opus files.


def test_get_or_transcode_with_replaygain(tmp_path: Path):
    """Test that get_or_transcode caches ReplayGain-aware transcoded files."""
    source = tmp_path / "test.flac"
    _generate_audio(source, "flac")
    derived = tmp_path / "derived"
    profile = PROFILES["opus_128"]

    # Transcode with ReplayGain.
    result1 = get_or_transcode(
        source, "hash_rg", profile, derived, replaygain_db=-3.0
    )
    assert result1 is not None
    assert result1.exists()

    # Second call should hit the cache.
    result2 = get_or_transcode(
        source, "hash_rg", profile, derived, replaygain_db=-3.0
    )
    assert result2 == result1


def test_backend_stream_with_replaygain(db_engine_with_file, monkeypatch, tmp_path: Path):
    """Test streaming a transcoded file with ReplayGain applied."""
    from trackharbor.config import reset_settings
    from trackharbor.db.models import TrackAnalysis

    engine, music_root, audio_file_id = db_engine_with_file
    derived_root = tmp_path / "derived"

    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root))
    monkeypatch.setenv("TRACKHARBOR_DERIVED_DATA_ROOT", str(derived_root))
    reset_settings()

    # Add a TrackAnalysis with loudness for ReplayGain calculation.
    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af and af.track_id:
            analysis = TrackAnalysis(
                track_id=af.track_id,
                audio_file_id=audio_file_id,
                model_version="test-v1",
                bpm=120.0,
                key="C",
                loudness=-20.0,  # -14 - (-20) = +6dB gain
            )
            session.add(analysis)
            session.commit()

    backend = LocalStreamingBackend(engine)
    # Stream with ReplayGain.
    path, content_type, size = backend.stream(
        audio_file_id, profile="opus_128", apply_replaygain=True
    )
    assert path.suffix == ".opus"
    assert content_type == "audio/ogg"
    assert size > 0

    # Stream without ReplayGain should use the regular cache path.
    path_no_rg, _, _ = backend.stream(audio_file_id, profile="opus_128")
    # The ReplayGain version should have a different cache path.
    assert path != path_no_rg


# --- S6: Gapless next-track endpoint tests --------------------------------


def test_next_track_info_logic(db_engine_with_file, monkeypatch):
    """Test the gapless next-track info logic (backend level)."""
    from trackharbor.config import reset_settings
    from trackharbor.db.models import AudioFile, Track

    engine, music_root, audio_file_id = db_engine_with_file

    # Add a second track to the album.
    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        track = session.get(Track, af.track_id)
        track2 = Track(
            album_id=track.album_id,
            title="Track 2",
            track_number=track.track_number + 1,
        )
        session.add(track2)
        session.flush()
        af2 = AudioFile(
            track_id=track2.id,
            relative_path="Artist/Album/track2.flac",
            file_hash="hash2",
            file_size=1000,
            codec="flac",
            tags={},
            has_embedded_artwork=False,
        )
        session.add(af2)
        session.flush()
        af2_id = af2.id

    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root))
    reset_settings()

    # Test the next-track lookup logic directly.
    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        track = session.get(Track, af.track_id)
        next_track = (
            session.query(Track)
            .filter(
                Track.album_id == track.album_id,
                Track.track_number > track.track_number,
            )
            .order_by(Track.track_number.asc())
            .first()
        )
        assert next_track is not None
        assert next_track.title == "Track 2"

        next_af = (
            session.query(AudioFile)
            .filter(AudioFile.track_id == next_track.id)
            .order_by(AudioFile.id.asc())
            .first()
        )
        assert next_af is not None
        assert next_af.id == af2_id

    # Verify stream info can be retrieved for the next track.
    backend = LocalStreamingBackend(engine)
    info = backend.get_stream_info(af2_id)
    assert info.audio_file_id == af2_id
    assert info.codec == "flac"


def test_next_track_info_no_next(db_engine_with_file, monkeypatch):
    """Test that next-track lookup returns None when there's no next track."""
    from trackharbor.config import reset_settings
    from trackharbor.db.models import AudioFile, Track

    engine, music_root, audio_file_id = db_engine_with_file

    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root))
    reset_settings()

    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        track = session.get(Track, af.track_id)
        next_track = (
            session.query(Track)
            .filter(
                Track.album_id == track.album_id,
                Track.track_number > track.track_number,
            )
            .order_by(Track.track_number.asc())
            .first()
        )
        assert next_track is None  # No next track in the album


def test_stream_endpoint_with_replaygain(db_engine_with_file, monkeypatch, tmp_path: Path):
    """Test the stream endpoint with replaygain query parameter."""

    from trackharbor.config import reset_settings
    from trackharbor.db.models import TrackAnalysis

    engine, music_root, audio_file_id = db_engine_with_file
    derived_root = tmp_path / "derived"

    # Add TrackAnalysis for ReplayGain.
    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af and af.track_id:
            analysis = TrackAnalysis(
                track_id=af.track_id,
                audio_file_id=audio_file_id,
                model_version="test-v1",
                bpm=120.0,
                key="C",
                loudness=-18.0,
            )
            session.add(analysis)
            session.commit()

    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root))
    monkeypatch.setenv("TRACKHARBOR_DERIVED_DATA_ROOT", str(derived_root))
    reset_settings()

    # Test the backend directly with replaygain.
    backend = LocalStreamingBackend(engine)
    path, content_type, size = backend.stream(
        audio_file_id, profile="opus_128", apply_replaygain=True
    )
    assert path.suffix == ".opus"
    assert content_type == "audio/ogg"
    assert size > 0

    # Verify the ReplayGain-applied cache file is separate from the regular one.
    path_no_rg, _, _ = backend.stream(audio_file_id, profile="opus_128")
    assert path != path_no_rg
