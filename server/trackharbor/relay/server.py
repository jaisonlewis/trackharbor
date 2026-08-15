"""S11: Standalone rendezvous/control relay server entrypoint.

**This is a signaling/rendezvous server, NOT a data relay.**

It runs the relay router (WebRTC signaling, peer discovery) as a
standalone uvicorn application, separate from the main TrackHarbor API
server. This is for users who want to run the relay on a public server
while keeping their TrackHarbor instance behind NAT.

The relay only handles:
    - Peer registration and discovery
    - WebRTC SDP offer/answer forwarding
    - ICE candidate exchange

It does NOT relay audio data. Audio flows directly between peers once
WebRTC is established.

Usage::

    python -m trackharbor.relay.server
    python -m trackharbor.relay.server --host 0.0.0.0 --port 8080

Docker::

    docker build -f packaging/docker/relay.Dockerfile -t trackharbor-relay .
    docker run -p 8080:8080 trackharbor-relay
"""

from __future__ import annotations

import argparse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import router as relay_router


def create_relay_app() -> FastAPI:
    """Create a standalone FastAPI app with only the relay router."""
    app = FastAPI(
        title="TrackHarbor Relay Server",
        description=(
            "Self-hostable relay/rendezvous server for TrackHarbor P2P signaling. "
            "Facilitates WebRTC peer connections between TrackHarbor hosts. "
            "Does NOT relay audio data — only signaling."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS — allow any TrackHarbor instance to connect.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(relay_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "trackharbor-relay"}

    return app


def main() -> None:
    """CLI entrypoint for the standalone relay server."""
    parser = argparse.ArgumentParser(description="TrackHarbor standalone relay server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8080, help="Port (default: 8080)")
    parser.add_argument("--workers", type=int, default=1, help="Number of uvicorn workers")
    args = parser.parse_args()

    import uvicorn

    app = create_relay_app()
    uvicorn.run(app, host=args.host, port=args.port, workers=args.workers)


if __name__ == "__main__":
    main()
