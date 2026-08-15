"""S12 acceptance: multi-host / federation support.

Federation is client-orchestrated: the server exposes identity, capabilities,
and library data in a portable form, and stores a registry of pointers to
other hosts. The server never requires credentials for a remote host.

Acceptance covered here:
- Two independent hosts return compatible catalogue/radio data.
- Same MusicBrainz recording is logically equivalent without merging files.
- One host being offline has no effect on the other.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from trackharbor.api.federation import get_http_client
from trackharbor.db.base import Base
from trackharbor.db.session import get_session

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def db_with_music():
    """An in-memory DB seeded with two tracks sharing one MusicBrainz id."""
    from trackharbor.db.models import Album, Artist, AudioFile, Track

    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with get_session(engine) as session:
        jd = Artist(name="Joy Division", musicbrainz_id="mb-jd")
        session.add(jd)
        session.flush()
        closer = Album(artist_id=jd.id, title="Closer", year=1980, musicbrainz_id="mb-closer")
        session.add(closer)
        session.flush()
        # Two physical files (FLAC + MP3) of the SAME recording.
        t1 = Track(
            album_id=closer.id,
            title="Decades",
            track_number=1,
            duration_seconds=350.0,
            musicbrainz_id="mb-rec-123",
        )
        session.add(t1)
        session.flush()
        af_flac = AudioFile(
            track_id=t1.id,
            relative_path="Joy Division/1980 - Closer/01 - Decades.flac",
            file_hash="hash1",
            file_size=50000,
            codec="flac",
            tags={},
            has_embedded_artwork=False,
        )
        af_mp3 = AudioFile(
            track_id=t1.id,
            relative_path="Joy Division/1980 - Closer/01 - Decades.mp3",
            file_hash="hash2",
            file_size=15000,
            codec="mp3",
            tags={},
            has_embedded_artwork=False,
        )
        session.add_all([af_flac, af_mp3])

    return engine


class FakeResponse:
    """A minimal httpx.Response stand-in for federated-search tests."""

    def __init__(self, status_code: int, json_data: Any):
        self.status_code = status_code
        self._json = json_data

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("error", request=None, response=self)  # type: ignore[arg-type]

    def json(self) -> Any:
        return self._json


class FakeHttpClient:
    """An httpx.Client stand-in that routes requests to canned handlers.

    Each handler is keyed by a substring of the URL and either returns a
    FakeResponse or raises an exception (simulating an offline host).
    """

    def __init__(self, handlers: dict[str, Any]):
        self.handlers = handlers
        self.requests: list[str] = []

    def get(
        self, url: str, params: dict[str, Any] | None = None, timeout: Any = None
    ) -> FakeResponse:
        self.requests.append(url)
        for key, handler in self.handlers.items():
            if key in url:
                return handler(url, params)
        raise httpx.ConnectError(f"no handler for {url}")

    def close(self) -> None:
        pass


def _override_client(app: Any, client: FakeHttpClient) -> None:
    """Override the get_http_client dependency with a fake client."""

    def _factory() -> FakeHttpClient:
        return client

    app.dependency_overrides[get_http_client] = _factory


# ---------------------------------------------------------------------------
# Host registry tests
# ---------------------------------------------------------------------------


def test_host_registration(client):
    """Registering a host stores it and it appears in the list."""
    resp = client.get("/api/v1/federation/hosts")
    assert resp.status_code == 200
    assert resp.json() == {"hosts": []}

    body = {
        "server_id": "th-remote-a",
        "display_name": "Remote A",
        "api_url": "https://remote-a.example/api",
        "api_version": "0.1.0",
        "capabilities": [{"name": "federation", "enabled": True}],
    }
    resp = client.post("/api/v1/federation/hosts", json=body)
    assert resp.status_code == 201
    created = resp.json()
    assert created["server_id"] == "th-remote-a"
    assert created["display_name"] == "Remote A"
    assert created["api_url"] == "https://remote-a.example/api"
    assert created["capabilities"] == [{"name": "federation", "enabled": True}]
    assert created["created_at"]

    # Now appears in the list.
    resp = client.get("/api/v1/federation/hosts")
    assert resp.status_code == 200
    hosts = resp.json()["hosts"]
    assert len(hosts) == 1
    assert hosts[0]["server_id"] == "th-remote-a"

    # Get single host.
    resp = client.get("/api/v1/federation/hosts/th-remote-a")
    assert resp.status_code == 200
    assert resp.json()["server_id"] == "th-remote-a"


def test_host_registration_upsert(client):
    """Re-registering the same server_id updates rather than duplicating."""
    body = {
        "server_id": "th-remote-b",
        "display_name": "Remote B",
        "api_url": "https://b.example/api",
    }
    client.post("/api/v1/federation/hosts", json=body)

    updated = {
        "server_id": "th-remote-b",
        "display_name": "Remote B (renamed)",
        "api_url": "https://b2.example/api",
    }
    resp = client.post("/api/v1/federation/hosts", json=updated)
    assert resp.status_code == 201
    assert resp.json()["display_name"] == "Remote B (renamed)"
    assert resp.json()["api_url"] == "https://b2.example/api"

    resp = client.get("/api/v1/federation/hosts")
    assert len(resp.json()["hosts"]) == 1


def test_host_removal(client):
    """Deleting a host removes it from the registry."""
    body = {
        "server_id": "th-remote-c",
        "display_name": "Remote C",
        "api_url": "https://c.example/api",
    }
    client.post("/api/v1/federation/hosts", json=body)

    resp = client.delete("/api/v1/federation/hosts/th-remote-c")
    assert resp.status_code == 204

    resp = client.get("/api/v1/federation/hosts")
    assert resp.json() == {"hosts": []}

    # Deleting again is 404.
    resp = client.delete("/api/v1/federation/hosts/th-remote-c")
    assert resp.status_code == 404


def test_get_unknown_host_404(client):
    resp = client.get("/api/v1/federation/hosts/does-not-exist")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Logical recording identity tests
# ---------------------------------------------------------------------------


def test_logical_id_prefers_mbid():
    from trackharbor.federation import compute_logical_id

    track = {
        "musicbrainz_id": "mb-rec-123",
        "fingerprint": "fp-abc",
        "title": "Decades",
        "artist": "Joy Division",
        "duration_seconds": 350.0,
    }
    lid = compute_logical_id(track)
    assert lid is not None
    assert lid.kind == "mbid"
    assert lid.value == "mb-rec-123"


def test_logical_id_falls_back_to_fingerprint():
    from trackharbor.federation import compute_logical_id

    track = {"fingerprint": "fp-abc", "title": "Decades", "duration_seconds": 350.0}
    lid = compute_logical_id(track)
    assert lid is not None
    assert lid.kind == "fingerprint"
    assert lid.value == "fp-abc"


def test_logical_id_falls_back_to_metadata():
    from trackharbor.federation import compute_logical_id

    track = {"title": "Decades", "artist": "Joy Division", "duration_seconds": 350.0}
    lid = compute_logical_id(track)
    assert lid is not None
    assert lid.kind == "metadata"


def test_same_mbid_groups_to_one_logical_recording():
    """Two hosts with the same MB id produce ONE logical recording, two sources."""
    from trackharbor.federation import group_logical_recordings

    tracks = [
        {
            "host_id": "th-local",
            "track_id": 1,
            "musicbrainz_id": "mb-rec-123",
            "title": "Decades",
            "artist": "Joy Division",
            "codec": "flac",
            "available": True,
        },
        {
            "host_id": "th-remote",
            "track_id": 42,
            "musicbrainz_id": "mb-rec-123",
            "title": "Decades",
            "artist": "Joy Division",
            "codec": "mp3",
            "available": True,
        },
    ]
    groups = group_logical_recordings(tracks)
    assert len(groups) == 1
    group = groups[0]
    assert group.logical_id.kind == "mbid"
    assert group.logical_id.value == "mb-rec-123"
    # Two sources, one per host — files are NOT merged.
    assert len(group.sources) == 2
    host_ids = {s.host_id for s in group.sources}
    assert host_ids == {"th-local", "th-remote"}
    codecs = {s.codec for s in group.sources}
    assert codecs == {"flac", "mp3"}


def test_different_mbid_does_not_merge():
    from trackharbor.federation import group_logical_recordings

    tracks = [
        {"host_id": "a", "track_id": 1, "musicbrainz_id": "mb-1", "title": "X"},
        {"host_id": "b", "track_id": 2, "musicbrainz_id": "mb-2", "title": "Y"},
    ]
    groups = group_logical_recordings(tracks)
    assert len(groups) == 2


def test_logical_recording_endpoint_local(db_with_music, app, client):
    """The logical-recording endpoint returns local sources for a known MB id."""
    # Swap the app engine to our seeded in-memory DB.
    from trackharbor import app as app_module

    original = app_module._APP_ENGINE
    app_module._APP_ENGINE = db_with_music
    try:
        resp = client.get("/api/v1/federation/logical/mb-rec-123")
    finally:
        app_module._APP_ENGINE = original
    assert resp.status_code == 200
    body = resp.json()
    assert body["logical_id_kind"] == "mbid"
    assert body["logical_id_value"] == "mb-rec-123"
    assert body["title"] == "Decades"
    # Two physical sources (flac + mp3) on the local host, not merged.
    sources = body["sources"]
    assert len(sources) == 2
    assert all(s["host_id"] == "local" for s in sources)
    codecs = {s["codec"] for s in sources}
    assert codecs == {"flac", "mp3"}


def test_logical_recording_endpoint_unknown_mb(client):
    """An unknown MB id returns an empty group keyed by the requested id."""
    resp = client.get("/api/v1/federation/logical/mb-does-not-exist")
    assert resp.status_code == 200
    body = resp.json()
    assert body["logical_id_kind"] == "mbid"
    assert body["logical_id_value"] == "mb-does-not-exist"
    assert body["sources"] == []


# ---------------------------------------------------------------------------
# Federated search + offline-host resilience
# ---------------------------------------------------------------------------


def _register_host(client, server_id: str, api_url: str) -> None:
    resp = client.post(
        "/api/v1/federation/hosts",
        json={"server_id": server_id, "display_name": server_id, "api_url": api_url},
    )
    assert resp.status_code == 201


def test_federated_search_merges_local_and_remote(client, app):
    """Federated search returns local hits plus hits from a remote host."""
    _register_host(client, "th-remote-a", "https://remote-a.example/api")

    def remote_handler(url: str, params: Any) -> FakeResponse:
        return FakeResponse(
            200,
            {
                "tracks": [
                    {
                        "track_id": 7,
                        "title": "Decades",
                        "artist": "Joy Division",
                        "musicbrainz_id": "mb-rec-123",
                        "codec": "mp3",
                    }
                ]
            },
        )

    fake = FakeHttpClient({"remote-a.example": remote_handler})
    _override_client(app, fake)
    try:
        resp = client.get("/api/v1/federation/search?q=Decades")
    finally:
        app.dependency_overrides.pop(get_http_client, None)
    assert resp.status_code == 200
    body = resp.json()
    assert body["query"] == "Decades"
    # Only the remote hit (local DB is empty in the default client fixture).
    hits = body["results"]
    assert len(hits) == 1
    assert hits[0]["host_id"] == "th-remote-a"
    assert hits[0]["track_id"] == 7
    assert hits[0]["title"] == "Decades"
    assert body["errors"] == {}


def test_one_host_offline_does_not_affect_others(client, app):
    """If one remote host errors, the other host's results still come back."""
    _register_host(client, "th-online", "https://online.example/api")
    _register_host(client, "th-offline", "https://offline.example/api")

    def online_handler(url: str, params: Any) -> FakeResponse:
        return FakeResponse(
            200,
            {"tracks": [{"track_id": 9, "title": "Age of Consent", "artist": "New Order"}]},
        )

    def offline_handler(url: str, params: Any) -> FakeResponse:
        raise httpx.ConnectError("host down")

    fake = FakeHttpClient(
        {
            "online.example": online_handler,
            "offline.example": offline_handler,
        }
    )
    _override_client(app, fake)
    try:
        resp = client.get("/api/v1/federation/search?q=Consent")
    finally:
        app.dependency_overrides.pop(get_http_client, None)
    assert resp.status_code == 200
    body = resp.json()
    # The online host's hit is present.
    hits = body["results"]
    assert len(hits) == 1
    assert hits[0]["host_id"] == "th-online"
    assert hits[0]["title"] == "Age of Consent"
    # The offline host is recorded in errors but did not break the request.
    assert "th-offline" in body["errors"]
    assert "th-online" not in body["errors"]


def test_federated_search_no_hosts_returns_local_only(client):
    """With no registered hosts, federated search returns only local results."""
    resp = client.get("/api/v1/federation/search?q=anything")
    assert resp.status_code == 200
    body = resp.json()
    assert body["results"] == []
    assert body["errors"] == {}


def test_federated_search_requires_query(client):
    resp = client.get("/api/v1/federation/search")
    assert resp.status_code == 422  # missing required query param


# ---------------------------------------------------------------------------
# Capability advertisement
# ---------------------------------------------------------------------------


def test_federation_capability_enabled(client):
    """The server advertises federation as an enabled capability."""
    resp = client.get("/api/v1/server/capabilities")
    assert resp.status_code == 200
    caps = {c["name"]: c for c in resp.json()["capabilities"]}
    assert caps["federation"]["enabled"] is True
