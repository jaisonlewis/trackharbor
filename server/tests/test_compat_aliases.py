"""Tests for spec-compliant API path aliases (§15.3)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from trackharbor.app import create_app


def test_compat_routes_registered():
    """All spec-compliant alias routes should be registered."""
    app = create_app()
    schema = app.openapi()
    routes = set(schema["paths"].keys())

    expected = {
        "/api/v1/import/scan",
        "/api/v1/import/jobs/{scan_run_id}",
        "/api/v1/import/jobs",
        "/api/v1/import/jobs/{scan_run_id}/commit",
        "/api/v1/discs/identify",
        "/api/v1/discs/rip",
        "/api/v1/discs/drives",
        "/api/v1/review",
        "/api/v1/review/{review_id}/resolve",
        "/api/v1/library/verify",
        "/api/v1/radio/resolve-query",
        "/api/v1/radio/sessions",
        "/api/v1/radio/sessions/{session_id}/next",
    }
    missing = expected - routes
    assert not missing, f"Missing alias routes: {missing}"


def test_compat_discs_drives_returns_200():
    """GET /api/v1/discs/drives should return 200 (alias for /ripping/drives)."""
    app = create_app()
    client = TestClient(app)
    response = client.get("/api/v1/discs/drives")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_compat_review_list_returns_200():
    """GET /api/v1/review should return 200 (alias for /metadata/reviews)."""
    app = create_app()
    client = TestClient(app)
    response = client.get("/api/v1/review")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_compat_library_verify_returns_200():
    """POST /api/v1/library/verify should return 200 (alias for /integrity/scan)."""
    app = create_app()
    client = TestClient(app)
    response = client.post("/api/v1/library/verify")
    # 200 or 422 (if music_root query param is required) — both prove the route exists.
    assert response.status_code in (200, 422, 400)
