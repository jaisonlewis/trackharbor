"""Tests for S11 relay server and P2P/NAT traversal."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from trackharbor.app import create_app
from trackharbor.connectivity.p2p import (
    build_ice_candidate,
    discover_public_endpoint,
    format_signaling_message,
    stun_binding_request,
)


# --- Relay server REST endpoints ---


class TestRelayStatus:
    """Tests for the relay server REST endpoints."""

    @pytest.fixture()
    def client(self) -> TestClient:
        app = create_app()
        return TestClient(app)

    def test_relay_status_returns_empty(self, client: TestClient) -> None:
        resp = client.get("/api/v1/relay/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "peers_online" in data
        assert "peers" in data
        assert isinstance(data["peers"], list)

    def test_relay_peers_list(self, client: TestClient) -> None:
        resp = client.get("/api/v1/relay/peers")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)


# --- STUN / P2P ---


class TestStunClient:
    """Tests for the STUN client and P2P helpers."""

    def test_stun_binding_request_returns_none_on_failure(self) -> None:
        """STUN should return None when no servers are reachable."""
        with patch("trackharbor.connectivity.p2p.DEFAULT_STUN_SERVERS", [("127.0.0.1", 1)]):
            result = stun_binding_request(timeout=0.5)
            assert result is None

    def test_build_ice_candidate(self) -> None:
        candidate = build_ice_candidate("203.0.113.5", 50000)
        assert "203.0.113.5" in candidate.candidate
        assert "50000" in candidate.candidate
        assert "srflx" in candidate.candidate

    def test_format_signaling_message(self) -> None:
        msg = format_signaling_message(
            "offer",
            from_id="host-a",
            target_id="host-b",
            sdp="v=0\r\n...",
        )
        assert msg["type"] == "offer"
        assert msg["from_id"] == "host-a"
        assert msg["target_id"] == "host-b"
        assert msg["sdp"] == "v=0\r\n..."

    def test_discover_public_endpoint_returns_none_on_failure(self) -> None:
        with patch("trackharbor.connectivity.p2p.DEFAULT_STUN_SERVERS", [("127.0.0.1", 1)]):
            result = discover_public_endpoint(timeout=0.5)
            assert result is None


# --- Failover monitor ---


class TestFailoverMonitor:
    """Tests for the tunnel failover monitor."""

    def test_failover_monitor_start_stop(self) -> None:
        from trackharbor.connectivity import (
            FailoverMonitor,
            get_failover_monitor,
            reset_failover_monitor,
        )

        monitor = FailoverMonitor(check_interval=0.1)
        monitor.start()
        assert monitor._thread is not None
        assert monitor._thread.is_alive()
        monitor.stop()
        assert monitor._thread is None

        # Test singleton.
        m1 = get_failover_monitor()
        m2 = get_failover_monitor()
        assert m1 is m2
        reset_failover_monitor()

    def test_failover_monitor_check_no_crash(self) -> None:
        """The monitor should not crash when no providers are enabled."""
        from trackharbor.connectivity import FailoverMonitor

        monitor = FailoverMonitor(check_interval=999)
        # _check_all_providers should complete without error.
        monitor._check_all_providers()
