"""Tests for Phase 9: cross-host duplicate grouping and federated radio."""

from __future__ import annotations

from trackharbor.federation import (
    group_logical_recordings,
)


def test_group_logical_recordings_mbid():
    """Tracks with the same MBID across hosts are grouped."""
    tracks = [
        {
            "host_id": "local",
            "track_id": 1,
            "title": "Song A",
            "artist": "Artist X",
            "musicbrainz_id": "abc-123",
            "codec": "flac",
            "quality": "lossless",
        },
        {
            "host_id": "remote-1",
            "track_id": 42,
            "title": "Song A",
            "artist": "Artist X",
            "musicbrainz_id": "abc-123",
            "codec": "mp3",
            "quality": "lossy",
        },
    ]
    groups = group_logical_recordings(tracks)
    assert len(groups) == 1
    assert groups[0].logical_id.kind == "mbid"
    assert groups[0].logical_id.value == "abc-123"
    assert len(groups[0].sources) == 2
    assert groups[0].sources[0].host_id == "local"
    assert groups[0].sources[1].host_id == "remote-1"


def test_group_logical_recordings_fingerprint():
    """Tracks with the same fingerprint but no MBID are grouped."""
    tracks = [
        {
            "host_id": "local",
            "track_id": 1,
            "title": "Song B",
            "fingerprint": "fp-xyz",
        },
        {
            "host_id": "remote-1",
            "track_id": 2,
            "title": "Song B",
            "fingerprint": "fp-xyz",
        },
    ]
    groups = group_logical_recordings(tracks)
    assert len(groups) == 1
    assert groups[0].logical_id.kind == "fingerprint"
    assert len(groups[0].sources) == 2


def test_group_logical_recordings_metadata_fallback():
    """Tracks without MBID or fingerprint are grouped by normalised metadata."""
    tracks = [
        {
            "host_id": "local",
            "track_id": 1,
            "title": "Same Song",
            "artist": "Same Artist",
            "album": "Same Album",
            "duration_seconds": 180.0,
        },
        {
            "host_id": "remote-1",
            "track_id": 2,
            "title": "Same Song",
            "artist": "Same Artist",
            "album": "Same Album",
            "duration_seconds": 180.4,  # Close enough (rounded to 180)
        },
    ]
    groups = group_logical_recordings(tracks)
    assert len(groups) == 1
    assert groups[0].logical_id.kind == "metadata"
    assert len(groups[0].sources) == 2


def test_group_logical_recordings_different_tracks_not_grouped():
    """Different tracks are not grouped together."""
    tracks = [
        {"host_id": "local", "track_id": 1, "title": "Song A", "musicbrainz_id": "mbid-1"},
        {"host_id": "remote", "track_id": 2, "title": "Song B", "musicbrainz_id": "mbid-2"},
    ]
    groups = group_logical_recordings(tracks)
    assert len(groups) == 2


def test_duplicates_endpoint_returns_200(client):
    """The /federation/duplicates endpoint should return 200."""
    resp = client.get("/api/v1/federation/duplicates")
    assert resp.status_code == 200
    body = resp.json()
    assert "total_groups" in body
    assert "duplicate_groups" in body
    assert "groups" in body
    assert "errors" in body


def test_federated_radio_play_returns_200(client):
    """A radio play request with federated scope should return 200."""
    resp = client.post(
        "/api/v1/radio/play",
        json={"query": "play sad music from all servers", "limit": 5},
    )
    # The endpoint should succeed even with no remote hosts registered.
    assert resp.status_code == 200
    body = resp.json()
    assert "session_id" in body
    assert "queue" in body
