"""P0 acceptance: error envelope shape on 404 and validation errors."""

from __future__ import annotations


def test_job_not_found_returns_envelope(client):
    resp = client.get("/api/v1/jobs/999999")
    assert resp.status_code == 404
    body = resp.json()
    assert "error" in body
    assert body["error"]["code"] == "trackharbor.http_404"
    assert body["error"]["message"]
    assert "details" in body
    assert "request_id" in body


def test_request_id_echoed(client):
    resp = client.get("/api/v1/jobs/999999", headers={"X-Request-Id": "req-test-1"})
    body = resp.json()
    assert body["request_id"] == "req-test-1"
