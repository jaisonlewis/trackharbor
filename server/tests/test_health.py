"""S0 acceptance: /health returns healthy on a fresh database."""

from __future__ import annotations


def test_health_healthy(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["database"] == "ok"
    assert body["version"]
    assert body["api_version"]["major"] == 0


def test_health_has_uptime(client):
    resp = client.get("/health")
    body = resp.json()
    assert body["uptime_seconds"] is not None
    assert body["uptime_seconds"] >= 0


def test_root_lists_endpoints(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "TrackHarbor Server"
    assert body["health"] == "/health"
    assert body["docs"] == "/api/docs"
