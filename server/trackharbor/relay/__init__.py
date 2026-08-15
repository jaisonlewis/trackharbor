"""S11: Self-hostable rendezvous/control relay for P2P pairing.

**This is a rendezvous and signaling server, NOT a data relay.**

It facilitates WebRTC peer discovery and the initial handshake (SDP
offer/answer exchange, ICE candidate forwarding) between TrackHarbor
hosts. Once the WebRTC connection is established, audio data flows
**directly** between peers — this server never touches audio data.

What this relay does:
    - **Rendezvous**: hosts register their server ID and connection info.
    - **Signaling**: forwards WebRTC SDP offers/answers and ICE candidates
      between two peers who want to establish a direct connection.
    - **Discovery**: helps hosts discover their public IP/port and find
      other online peers.

What this relay does NOT do:
    - It does NOT relay audio data.
    - It does NOT proxy streaming requests.
    - It does NOT store or cache any media content.
    - It does NOT participate in the data path after P2P is established.

The relay is self-hostable — users run it alongside their TrackHarbor
instance or on a separate public server. It is an opt-in component, not
a mandatory dependency (§11.7). The server initiates outbound connections
only.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..logging import get_logger

log = get_logger("trackharbor.relay")

router = APIRouter(prefix="/api/v1/relay", tags=["relay"])


@dataclass
class PeerEntry:
    """A registered peer on the relay."""

    server_id: str
    websocket: WebSocket
    display_name: str = ""
    public_ip: str | None = None
    capabilities: list[str] = field(default_factory=list)
    registered_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)


# In-memory peer registry (single-process relay).
_peers: dict[str, PeerEntry] = {}
_lock = asyncio.Lock()


async def _register_peer(
    server_id: str,
    ws: WebSocket,
    display_name: str = "",
    capabilities: list[str] | None = None,
) -> None:
    """Register a peer in the relay."""
    async with _lock:
        # Close existing connection for this server_id if any.
        old = _peers.get(server_id)
        if old is not None:
            with contextlib.suppress(Exception):
                await old.websocket.close(code=1000, reason="Replaced by new connection")
        _peers[server_id] = PeerEntry(
            server_id=server_id,
            websocket=ws,
            display_name=display_name,
            public_ip=ws.client.host if ws.client else None,
            capabilities=capabilities or [],
        )
    log.info("relay.peer_registered", server_id=server_id, display_name=display_name)


async def _unregister_peer(server_id: str) -> None:
    """Remove a peer from the relay."""
    async with _lock:
        _peers.pop(server_id, None)
    log.info("relay.peer_unregistered", server_id=server_id)


async def _update_heartbeat(server_id: str) -> None:
    """Update the last-seen timestamp for a peer."""
    async with _lock:
        peer = _peers.get(server_id)
        if peer is not None:
            peer.last_seen = time.time()


async def _forward_signaling(
    target_id: str,
    message: dict[str, Any],
) -> bool:
    """Forward a signaling message to a target peer.

    Returns True if the message was delivered, False if the target is
    not online.
    """
    async with _lock:
        peer = _peers.get(target_id)
    if peer is None:
        return False
    try:
        await peer.websocket.send_text(json.dumps(message))
        return True
    except Exception as exc:
        log.warning("relay.forward_failed", target=target_id, error=str(exc))
        return False


@router.websocket("/ws")
async def relay_websocket(ws: WebSocket) -> None:
    """WebSocket endpoint for relay signaling.

    Message protocol (JSON):

    Client → Relay:
    - {"type": "register", "server_id": "...", "display_name": "...", "capabilities": [...]}
    - {"type": "heartbeat"}
    - {"type": "offer", "target_id": "...", "sdp": "..."}
    - {"type": "answer", "target_id": "...", "sdp": "..."}
    - {"type": "ice_candidate", "target_id": "...", "candidate": "..."}
    - {"type": "discover", "query": "..."}  # search for peers

    Relay → Client:
    - {"type": "registered", "peers_online": N}
    - {"type": "offer", "from_id": "...", "sdp": "..."}
    - {"type": "answer", "from_id": "...", "sdp": "..."}
    - {"type": "ice_candidate", "from_id": "...", "candidate": "..."}
    - {"type": "peer_discovered", "peers": [...]}
    - {"type": "error", "message": "..."}
    - {"type": "peer_offline", "server_id": "..."}
    """
    await ws.accept()
    server_id: str | None = None

    try:
        while True:
            data = await ws.receive_text()
            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({"type": "error", "message": "invalid JSON"}))
                continue

            msg_type = msg.get("type", "")

            if msg_type == "register":
                server_id = msg.get("server_id", "")
                if not server_id:
                    await ws.send_text(json.dumps({"type": "error", "message": "server_id required"}))
                    continue
                await _register_peer(
                    server_id,
                    ws,
                    display_name=msg.get("display_name", ""),
                    capabilities=msg.get("capabilities"),
                )
                async with _lock:
                    online = len(_peers)
                await ws.send_text(json.dumps({"type": "registered", "peers_online": online}))

            elif msg_type == "heartbeat":
                if server_id:
                    await _update_heartbeat(server_id)

            elif msg_type == "offer":
                target = msg.get("target_id", "")
                delivered = await _forward_signaling(
                    target,
                    {
                        "type": "offer",
                        "from_id": server_id,
                        "sdp": msg.get("sdp", ""),
                    },
                )
                if not delivered:
                    await ws.send_text(
                        json.dumps({"type": "peer_offline", "server_id": target})
                    )

            elif msg_type == "answer":
                target = msg.get("target_id", "")
                delivered = await _forward_signaling(
                    target,
                    {
                        "type": "answer",
                        "from_id": server_id,
                        "sdp": msg.get("sdp", ""),
                    },
                )
                if not delivered:
                    await ws.send_text(
                        json.dumps({"type": "peer_offline", "server_id": target})
                    )

            elif msg_type == "ice_candidate":
                target = msg.get("target_id", "")
                delivered = await _forward_signaling(
                    target,
                    {
                        "type": "ice_candidate",
                        "from_id": server_id,
                        "candidate": msg.get("candidate", ""),
                    },
                )
                if not delivered:
                    await ws.send_text(
                        json.dumps({"type": "peer_offline", "server_id": target})
                    )

            elif msg_type == "discover":
                # Return list of online peers (excluding self).
                async with _lock:
                    peers_list = [
                        {
                            "server_id": p.server_id,
                            "display_name": p.display_name,
                            "capabilities": p.capabilities,
                        }
                        for p in _peers.values()
                        if p.server_id != server_id
                    ]
                await ws.send_text(
                    json.dumps({"type": "peer_discovered", "peers": peers_list})
                )

            else:
                await ws.send_text(
                    json.dumps({"type": "error", "message": f"unknown type: {msg_type}"})
                )

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        log.warning("relay.websocket_error", error=str(exc))
    finally:
        if server_id:
            await _unregister_peer(server_id)


# --- REST endpoints for relay status ---


@router.get("/status")
async def relay_status() -> dict[str, Any]:
    """Return relay status: online peer count and list."""
    async with _lock:
        peers = [
            {
                "server_id": p.server_id,
                "display_name": p.display_name,
                "capabilities": p.capabilities,
                "last_seen": p.last_seen,
            }
            for p in _peers.values()
        ]
    return {"peers_online": len(peers), "peers": peers}


@router.get("/peers")
async def list_peers() -> list[dict[str, Any]]:
    """List all online peers on the relay."""
    async with _lock:
        return [
            {
                "server_id": p.server_id,
                "display_name": p.display_name,
                "capabilities": p.capabilities,
                "registered_at": p.registered_at,
                "last_seen": p.last_seen,
            }
            for p in _peers.values()
        ]
