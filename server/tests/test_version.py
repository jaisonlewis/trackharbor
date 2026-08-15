"""P0 acceptance: /api/v1/version returns the versioned API version."""

from __future__ import annotations

from trackharbor import API_VERSION_MAJOR, API_VERSION_MINOR, API_VERSION_PATCH


def test_api_version(client):
    resp = client.get("/api/v1/version")
    assert resp.status_code == 200
    body = resp.json()
    assert body["major"] == API_VERSION_MAJOR
    assert body["minor"] == API_VERSION_MINOR
    assert body["patch"] == API_VERSION_PATCH
