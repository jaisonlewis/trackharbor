"""P0 acceptance: capability negotiation, identity, auth model."""

from __future__ import annotations


def test_capabilities(client):
    resp = client.get("/api/v1/server/capabilities")
    assert resp.status_code == 200
    body = resp.json()
    assert body["server"]["server_id"].startswith("th-")
    assert body["server"]["display_name"]
    assert body["open_subsonic"] is True
    cap_names = {c["name"] for c in body["capabilities"]}
    # P0 surfaces must be advertised.
    assert {"health", "meta.version", "meta.capabilities", "meta.identity"} <= cap_names


def test_identity_stable_across_calls(client):
    r1 = client.get("/api/v1/server/identity").json()
    r2 = client.get("/api/v1/server/identity").json()
    assert r1["server_id"] == r2["server_id"]
    assert r1["server_id"].startswith("th-")


def test_auth_model(client):
    resp = client.get("/api/v1/auth")
    assert resp.status_code == 200
    body = resp.json()
    schemes = {s["scheme"] for s in body["schemes"]}
    assert "bearer" in schemes
    assert "pairing-token" in schemes
    # S7: pairing is now implemented and advertised.
    assert body["pairing_supported"] is True
