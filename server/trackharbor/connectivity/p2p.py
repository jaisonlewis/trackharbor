"""S11: Direct P2P/NAT traversal support.

Provides STUN client functionality for public IP/port discovery and
WebRTC signaling helpers for establishing direct P2P connections
between TrackHarbor hosts.

The STUN client uses the standard RFC 5389 protocol to discover the
host's public IP and port as seen by a STUN server. This information
is used to construct ICE candidates for WebRTC peer connections.

The WebRTC signaling helpers format SDP offers/answers and ICE
candidates for relay through the rendezvous server.

Plan §11.7: P2P is an opt-in path. The server always prefers LAN,
then tunnels, then direct P2P as a last resort for remote access.
"""

from __future__ import annotations

import os
import socket
import struct
from dataclasses import dataclass
from typing import Any

from ..logging import get_logger

log = get_logger("trackharbor.connectivity.p2p")

# STUN magic cookie and binding request type (RFC 5389).
_STUN_MAGIC_COOKIE = 0x2112A442
_STUN_BINDING_REQUEST = 0x0001
_STUN_BINDING_RESPONSE = 0x0101
_STUN_ATTR_MAPPED_ADDRESS = 0x0001
_STUN_ATTR_XOR_MAPPED_ADDRESS = 0x0020

# Default public STUN servers (Google's public STUN).
DEFAULT_STUN_SERVERS = [
    ("stun.l.google.com", 19302),
    ("stun1.l.google.com", 19302),
    ("stun2.l.google.com", 19302),
]


@dataclass
class StunResult:
    """Result of a STUN binding request."""

    public_ip: str
    public_port: int
    server: str


def stun_binding_request(
    server: tuple[str, int] | None = None,
    timeout: float = 5.0,
) -> StunResult | None:
    """Perform a STUN binding request to discover public IP and port.

    Sends a STUN Binding Request to the specified server (or a default
    public STUN server) and parses the XOR-MAPPED-ADDRESS attribute to
    determine the host's public IP and port as seen by the STUN server.

    Returns None if all STUN servers are unreachable.
    """
    servers = [server] if server else DEFAULT_STUN_SERVERS

    for srv_host, srv_port in servers:
        try:
            result = _stun_query(srv_host, srv_port, timeout)
            if result:
                return StunResult(
                    public_ip=result[0],
                    public_port=result[1],
                    server=f"{srv_host}:{srv_port}",
                )
        except Exception as exc:
            log.debug("stun.failed", server=f"{srv_host}:{srv_port}", error=str(exc))
            continue

    log.warning("stun.all_servers_failed")
    return None


def _stun_query(host: str, port: int, timeout: float) -> tuple[str, int] | None:
    """Send a single STUN binding request and parse the response."""
    # Build STUN Binding Request.
    transaction_id = os.urandom(12)
    # Header: type(2) + length(2) + magic(4) + transaction_id(12) = 20 bytes.
    header = struct.pack(
        ">HHI",
        _STUN_BINDING_REQUEST,
        0,  # message length (after header)
        _STUN_MAGIC_COOKIE,
    ) + transaction_id

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(header, (host, port))
        data, _ = sock.recvfrom(2048)
    finally:
        sock.close()

    if len(data) < 20:
        return None

    msg_type, _msg_length, magic = struct.unpack(">HHI", data[:8])
    if msg_type != _STUN_BINDING_RESPONSE or magic != _STUN_MAGIC_COOKIE:
        return None

    # Parse attributes.
    offset = 20  # Skip header.
    while offset + 4 <= len(data):
        attr_type, attr_length = struct.unpack(">HH", data[offset : offset + 4])
        attr_value = data[offset + 4 : offset + 4 + attr_length]

        if attr_type == _STUN_ATTR_XOR_MAPPED_ADDRESS:
            return _parse_xor_mapped_address(attr_value, transaction_id)

        # Advance to next attribute (4-byte aligned).
        padded_length = (attr_length + 3) & ~3
        offset += 4 + padded_length

    return None


def _parse_xor_mapped_address(value: bytes, transaction_id: bytes) -> tuple[str, int] | None:
    """Parse XOR-MAPPED-ADDRESS attribute (RFC 5389 §15.2)."""
    if len(value) < 8:
        return None

    _reserved, family = struct.unpack(">BB", value[:2])
    if family != 0x01:  # IPv4 only for now.
        return None

    xor_port = struct.unpack(">H", value[2:4])[0]
    port = xor_port ^ (_STUN_MAGIC_COOKIE >> 16)

    xor_ip = struct.unpack(">I", value[4:8])[0]
    ip_int = xor_ip ^ _STUN_MAGIC_COOKIE
    ip = socket.inet_ntoa(struct.pack(">I", ip_int))

    return (ip, port)


# --- WebRTC signaling helpers ---


@dataclass
class IceCandidate:
    """A single ICE candidate for WebRTC connection establishment."""

    candidate: str
    sdp_mid: str | None = None
    sdp_mline_index: int | None = None
    component: str = "rtp"
    protocol: str = "udp"
    priority: int = 0
    foundation: str = ""


def build_ice_candidate(
    ip: str,
    port: int,
    protocol: str = "udp",
    priority: int = 16777295,
    foundation: str = "stun1",
) -> IceCandidate:
    """Build an ICE candidate from a STUN-discovered IP and port."""
    candidate_str = (
        f"candidate:{foundation} 1 {protocol} {priority} {ip} {port} typ srflx"
    )
    return IceCandidate(
        candidate=candidate_str,
        protocol=protocol,
        priority=priority,
        foundation=foundation,
    )


def format_signaling_message(
    msg_type: str,
    from_id: str,
    sdp: str | None = None,
    candidate: str | None = None,
    target_id: str | None = None,
) -> dict[str, Any]:
    """Format a WebRTC signaling message for relay transport."""
    msg: dict[str, Any] = {"type": msg_type, "from_id": from_id}
    if target_id:
        msg["target_id"] = target_id
    if sdp:
        msg["sdp"] = sdp
    if candidate:
        msg["candidate"] = candidate
    return msg


def discover_public_endpoint(timeout: float = 5.0) -> dict[str, Any] | None:
    """Discover the host's public endpoint via STUN.

    Returns a dict with public_ip, public_port, and a ready-to-use
    ICE candidate string, or None if STUN fails.
    """
    result = stun_binding_request(timeout=timeout)
    if result is None:
        return None

    candidate = build_ice_candidate(result.public_ip, result.public_port)

    return {
        "public_ip": result.public_ip,
        "public_port": result.public_port,
        "stun_server": result.server,
        "ice_candidate": candidate.candidate,
    }
