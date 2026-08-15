"""Tests for .trackharbor/history.json sidecar (§5.1)."""

from __future__ import annotations

from pathlib import Path

from trackharbor.metadata.history import (
    SCHEMA_VERSION,
    get_change_history,
    get_original_tags,
    mark_reversed,
    read_history,
    record_change,
    record_original_tags,
)


def test_record_and_read_original_tags(tmp_path: Path):
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    tags = {"artist": "Queen", "title": "Bohemian Rhapsody"}
    record_original_tags(audio_path, music_root, tags)

    # History file should exist at album/.trackharbor/history.json.
    history_file = audio_path.parent / ".trackharbor" / "history.json"
    assert history_file.exists()

    data = read_history(audio_path, music_root)
    assert data["schema"] == SCHEMA_VERSION
    assert "track.flac" in data["entries"]

    original = get_original_tags(audio_path, music_root)
    assert original == tags


def test_record_change_and_mark_reversed(tmp_path: Path):
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    before = {"title": "Unknown"}
    after = {"title": "Bohemian Rhapsody"}
    record_change(
        audio_path,
        music_root,
        before=before,
        after=after,
        source="musicbrainz",
        confidence=0.92,
        snapshot_id=1,
    )

    changes = get_change_history(audio_path, music_root)
    assert len(changes) == 1
    assert changes[0]["source"] == "musicbrainz"
    assert changes[0]["confidence"] == 0.92
    assert changes[0]["snapshot_id"] == 1
    assert not changes[0].get("reversed")

    # Mark reversed.
    assert mark_reversed(audio_path, music_root, snapshot_id=1) is True

    changes = get_change_history(audio_path, music_root)
    assert changes[0]["reversed"] is True
    assert "reversed_at" in changes[0]


def test_multiple_files_share_album_history(tmp_path: Path):
    """Multiple tracks in the same album share one history.json file."""
    music_root = tmp_path / "Music"
    album_dir = music_root / "Artist" / "Album"
    track1 = album_dir / "01 - Track1.flac"
    track2 = album_dir / "02 - Track2.flac"
    album_dir.mkdir(parents=True)
    track1.write_bytes(b"fake")
    track2.write_bytes(b"fake")

    record_original_tags(track1, music_root, {"title": "Track1"})
    record_original_tags(track2, music_root, {"title": "Track2"})

    # Both entries should be in the same history.json.
    history_file = album_dir / ".trackharbor" / "history.json"
    assert history_file.exists()

    data1 = read_history(track1, music_root)
    data2 = read_history(track2, music_root)
    # Same file, same data.
    assert data1 == data2
    assert "01 - Track1.flac" in data1["entries"]
    assert "02 - Track2.flac" in data1["entries"]


def test_record_original_tags_not_overwritten(tmp_path: Path):
    """Calling record_original_tags twice does not overwrite the first recording."""
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    record_original_tags(audio_path, music_root, {"title": "Original"})
    record_original_tags(audio_path, music_root, {"title": "Should Not Overwrite"})

    original = get_original_tags(audio_path, music_root)
    assert original == {"title": "Original"}


def test_missing_history_returns_empty(tmp_path: Path):
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    data = read_history(audio_path, music_root)
    assert data["schema"] == SCHEMA_VERSION
    assert data["entries"] == {}

    assert get_original_tags(audio_path, music_root) is None
    assert get_change_history(audio_path, music_root) == []
