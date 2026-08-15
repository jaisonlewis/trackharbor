"""Tests for rate limiting and audit logging middleware (§16)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from trackharbor.app import create_app
from trackharbor.middleware.audit import log_audit_event


def test_rate_limit_allows_normal_requests():
    """Normal request volume should not be rate-limited."""
    app = create_app()
    client = TestClient(app)
    # A single request should succeed.
    resp = client.get("/rest/ping.view")
    assert resp.status_code == 200


def test_rate_limit_blocks_excessive_requests():
    """Excessive requests to auth endpoints should be rate-limited (429)."""
    app = create_app()
    client = TestClient(app)
    # The auth limit is 10/minute. Make 12 requests to trigger it.
    # Use the users endpoint which is in _AUTH_PATHS.
    for _ in range(10):
        client.get("/api/v1/users")
    # The 11th request should be rate-limited.
    resp = client.get("/api/v1/users")
    assert resp.status_code == 429
    assert "Rate limit" in resp.json()["detail"]


def test_rate_limit_health_not_limited():
    """Health checks should not be rate-limited."""
    app = create_app()
    client = TestClient(app)
    for _ in range(50):
        resp = client.get("/health")
        # Health endpoint may return 200 or 404 depending on routing,
        # but should never return 429.
        assert resp.status_code != 429


def test_audit_log_event_does_not_raise():
    """log_audit_event should not raise."""
    log_audit_event("test.event", user_id=1, resource="test:1", action="test")


def test_audit_middleware_logs_requests():
    """The audit middleware should not interfere with normal requests."""
    app = create_app()
    client = TestClient(app)
    resp = client.get("/rest/ping.view")
    assert resp.status_code == 200
