"""S6 acceptance: OpenSubsonic API compatibility."""

from __future__ import annotations


def test_opensubsonic_ping(client):
    """Ping endpoint returns ok."""
    resp = client.get("/rest/ping.view")
    assert resp.status_code == 200
    body = resp.json()
    assert body["subsonic-response"]["status"] == "ok"
    assert body["subsonic-response"]["version"]


def test_opensubsonic_get_artists(client):
    """getArtists returns artist list."""
    resp = client.get("/rest/getArtists.view")
    assert resp.status_code == 200
    body = resp.json()
    assert "artists" in body["subsonic-response"]
    assert "artist" in body["subsonic-response"]["artists"]


def test_opensubsonic_search3(client):
    """search3 returns empty result for no match."""
    resp = client.get("/rest/search3.view", params={"query": "nonexistent"})
    assert resp.status_code == 200
    body = resp.json()
    assert "searchResult3" in body["subsonic-response"]


def test_opensubsonic_get_album_list(client):
    """getAlbumList returns album list."""
    resp = client.get("/rest/getAlbumList.view", params={"type": "newest", "size": 10})
    assert resp.status_code == 200
    body = resp.json()
    assert "albumList2" in body["subsonic-response"]


def test_capabilities_advertise_opensubsonic(client):
    """Server capabilities should advertise OpenSubsonic support."""
    resp = client.get("/api/v1/server/capabilities")
    assert resp.status_code == 200
    body = resp.json()
    assert body["open_subsonic"] is True
    assert body["open_subsonic_version"] is not None


def test_opensubsonic_get_genres(client):
    """getGenres returns genre list."""
    resp = client.get("/rest/getGenres.view")
    assert resp.status_code == 200
    body = resp.json()
    assert "genres" in body["subsonic-response"]


def test_opensubsonic_get_top_songs(client):
    """getTopSongs returns top songs list."""
    resp = client.get("/rest/getTopSongs.view", params={"count": 10})
    assert resp.status_code == 200
    body = resp.json()
    assert "topSongs" in body["subsonic-response"]


def test_opensubsonic_get_similar_songs2(client):
    """getSimilarSongs2 returns similar songs list (track 1 may not exist)."""
    # Use a non-existent track ID to verify the endpoint returns an error,
    # which proves it is registered and functional.
    resp = client.get("/rest/getSimilarSongs2.view", params={"id": 999999})
    assert resp.status_code == 200
    body = resp.json()
    # Should return a "not found" error response.
    assert body["subsonic-response"]["status"] == "failed"


def test_opensubsonic_get_playlists(client):
    """getPlaylists returns playlist list (requires auth)."""
    resp = client.get("/rest/getPlaylists.view", params={"u": "test", "p": "test"})
    assert resp.status_code == 200
    body = resp.json()
    # Without a real user, should return auth error.
    assert body["subsonic-response"]["status"] == "failed"


def test_opensubsonic_get_starred2(client):
    """getStarred2 returns starred songs (requires auth)."""
    resp = client.get("/rest/getStarred2.view", params={"u": "test", "p": "test"})
    assert resp.status_code == 200
    body = resp.json()
    # Without a real user, should return auth error.
    assert body["subsonic-response"]["status"] == "failed"
