"""S11: Connectivity agent — separate process for tunnel lifecycle management.

Runs as a standalone process that:
- Monitors tunnel provider health continuously.
- Automatically restarts failed tunnels.
- Fails over to backup providers when retries are exhausted.
- Exposes a minimal HTTP status endpoint for the API server to query.

Usage::

    python -m trackharbor.connectivity.agent
    python -m trackharbor.connectivity.agent --check-interval 15 --status-port 8001

The agent is designed to run alongside the API server in production
deployments. In single-process mode, the API server's lifespan starts
the FailoverMonitor directly (see app.py).
"""

from __future__ import annotations

import argparse
import json
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

from ..config import get_settings
from ..logging import configure_logging, get_logger

log = get_logger("trackharbor.connectivity.agent")

_stop = False
_status: dict[str, Any] = {"state": "starting", "providers": []}


def _signal_handler(signum: int, frame: Any) -> None:
    """Handle SIGINT/SIGTERM gracefully."""
    global _stop
    log.info("agent.signal_received", signal=signum)
    _stop = True


class _StatusHandler(BaseHTTPRequestHandler):
    """HTTP handler for the agent's status endpoint."""

    def do_GET(self) -> None:
        if self.path == "/status":
            body = json.dumps(_status).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        pass  # Suppress default logging.


def _run_status_server(port: int) -> None:
    """Run the minimal HTTP status server in a background thread."""
    server = HTTPServer(("127.0.0.1", port), _StatusHandler)
    server.timeout = 1.0
    while not _stop:
        server.handle_request()
    server.server_close()


def _check_providers() -> list[dict[str, Any]]:
    """Check all connectivity providers and return their status."""
    from . import get_providers

    providers_status = []
    for provider in get_providers():
        status = provider.get_status()
        entry = {
            "name": provider.name,
            "enabled": status.enabled,
            "available": status.available,
            "healthy": True,
        }
        if hasattr(provider, "is_healthy"):
            entry["healthy"] = provider.is_healthy()
        if hasattr(provider, "tunnel_url"):
            entry["tunnel_url"] = provider.tunnel_url
        providers_status.append(entry)
    return providers_status


def _attempt_restart(provider_name: str) -> bool:
    """Attempt to restart a failed provider. Returns True on success."""
    from . import get_providers

    for provider in get_providers():
        if provider.name != provider_name:
            continue
        if hasattr(provider, "restart_tunnel"):
            url = provider.restart_tunnel()
            if url:
                log.info("agent.restart_success", provider=provider_name, url=url)
                return True
        if hasattr(provider, "start_tunnel"):
            url = provider.start_tunnel()
            if url:
                provider.enabled = True
                log.info("agent.start_success", provider=provider_name, url=url)
                return True
    return False


def _failover(failed_name: str) -> str | None:
    """Switch to a backup provider. Returns the backup provider name or None."""
    from . import get_providers

    for provider in get_providers():
        if provider.name == failed_name or provider.name == "lan":
            continue
        if not provider.enabled and hasattr(provider, "start_tunnel"):
            url = provider.start_tunnel()
            if url:
                provider.enabled = True
                log.info("agent.failover_success", failed=failed_name, backup=provider.name, url=url)
                return provider.name
    log.warning("agent.failover_no_backup", failed=failed_name)
    return None


def run_agent(
    check_interval: float = 30.0,
    max_retries: int = 3,
    status_port: int = 8001,
) -> None:
    """Run the connectivity agent loop.

    Args:
        check_interval: seconds between health checks.
        max_retries: restart attempts before failover.
        status_port: port for the HTTP status endpoint.
    """
    global _stop, _status
    _stop = False

    settings = get_settings()
    configure_logging(settings)

    # Start status server in background.
    status_thread = threading.Thread(
        target=_run_status_server, args=(status_port,), daemon=True, name="agent-status"
    )
    status_thread.start()
    log.info("agent.status_server_started", port=status_port)

    retry_counts: dict[str, int] = {}

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    log.info("agent.starting", check_interval=check_interval, max_retries=max_retries)

    while not _stop:
        try:
            providers = _check_providers()

            for provider in providers:
                name = provider["name"]
                if not provider["enabled"]:
                    continue

                if provider["healthy"]:
                    retry_counts.pop(name, None)
                    continue

                # Provider is unhealthy.
                retries = retry_counts.get(name, 0)
                if retries >= max_retries:
                    log.warning("agent.max_retries_exceeded", provider=name, retries=retries)
                    backup = _failover(name)
                    retry_counts.pop(name, None)
                    if backup:
                        _status["failover"] = {"from": name, "to": backup}
                else:
                    retry_counts[name] = retries + 1
                    log.info("agent.restarting", provider=name, attempt=retries + 1)
                    if _attempt_restart(name):
                        retry_counts.pop(name, None)

            _status = {"state": "running", "providers": providers, "timestamp": time.time()}

        except Exception as exc:
            log.error("agent.check_error", error=str(exc))
            _status = {"state": "error", "error": str(exc)}

        # Sleep with periodic stop checks.
        for _ in range(int(check_interval)):
            if _stop:
                break
            time.sleep(1)

    _status = {"state": "stopped", "providers": _status.get("providers", [])}
    log.info("agent.stopped")


def main() -> None:
    """CLI entrypoint for the connectivity agent."""
    parser = argparse.ArgumentParser(description="TrackHarbor connectivity agent")
    parser.add_argument("--check-interval", type=float, default=30.0, help="Seconds between health checks")
    parser.add_argument("--max-retries", type=int, default=3, help="Restart attempts before failover")
    parser.add_argument("--status-port", type=int, default=8001, help="Port for status HTTP endpoint")
    parser.add_argument("--log-level", type=str, default=None, help="Override log level")
    args = parser.parse_args()

    if args.log_level:
        import os
        os.environ["TRACKHARBOR_LOG_LEVEL"] = args.log_level

    run_agent(
        check_interval=args.check_interval,
        max_retries=args.max_retries,
        status_port=args.status_port,
    )


if __name__ == "__main__":
    main()
