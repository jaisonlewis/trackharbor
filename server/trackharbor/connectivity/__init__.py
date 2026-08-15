"""S8: Automatic remote connectivity providers.

The server advertises multiple ways for a client to reach it. LAN is
always preferred; tunnels and direct HTTPS provide remote access without
requiring the user to configure router port forwarding. The server
initiates outbound connections for tunnels, so no inbound NAT holes are
needed.

Providers that are not configured report ``is_available() == False``
rather than raising, so a fresh install degrades gracefully to LAN-only.
"""

from __future__ import annotations

import ipaddress
import socket
import subprocess
import threading
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from ..config import get_settings
from ..logging import get_logger

log = get_logger("trackharbor.connectivity")

__all__ = [
    "AutomaticTunnelProvider",
    "CloudflareTunnelProvider",
    "ConnectivityProvider",
    "ConnectivityStatus",
    "DirectHttpsProvider",
    "LanProvider",
    "ProviderStatus",
    "RouteHint",
    "TailscaleProvider",
    "detect_local_ip",
    "get_connectivity_status",
    "get_provider",
    "get_providers",
    "get_route_hints",
    "reset_providers",
    "set_provider_enabled",
]


# --- Route hint / status models --------------------------------------------


class RouteHint(BaseModel):
    """A single route a client can use to reach the server."""

    type: str = Field(..., description="lan|tunnel|direct_https|cloudflare|tailscale")
    host: str | None = Field(default=None, description="host or IP the client connects to")
    port: int | None = Field(default=None, description="port, if applicable")
    url: str | None = Field(default=None, description="full URL, if applicable")
    preferred: bool = Field(default=False, description="whether this is the preferred route")
    encrypted: bool = Field(default=True, description="whether the transport is encrypted")
    same_lan: bool = Field(
        default=False,
        description="whether this route is on the same LAN as the client",
    )


class ProviderStatus(BaseModel):
    """Status of a single connectivity provider."""

    name: str
    description: str
    available: bool
    enabled: bool
    route_info: dict[str, Any] = Field(default_factory=dict)


class ConnectivityStatus(BaseModel):
    """Aggregated connectivity status across all providers."""

    providers: list[ProviderStatus]
    preferred_route: str | None = None
    lan_only: bool = Field(
        default=False,
        description="true when all external providers are disabled",
    )


# --- Provider interface -----------------------------------------------------


class ConnectivityProvider(ABC):
    """Abstract base for a connectivity provider.

    Subclasses implement :attr:`name`, :meth:`is_available`, and
    :meth:`get_route_info`. ``enabled`` is a runtime toggle controlled by
    the ``/api/v1/connectivity/enable|disable`` endpoints so a user can
    lock the server down to LAN-only.
    """

    description: str = ""

    def __init__(self, *, enabled: bool = True) -> None:
        self.enabled = enabled

    @property
    @abstractmethod
    def name(self) -> str:
        """Stable provider identifier (e.g. ``lan``, ``tunnel``)."""

    @abstractmethod
    def is_available(self) -> bool:
        """True when the provider is configured and reachable."""

    @abstractmethod
    def get_route_info(self) -> dict[str, Any]:
        """Return the route descriptor dict (serialized into :class:`RouteHint`)."""

    def get_status(self) -> ProviderStatus:
        """Return the provider's current status (empty route_info when off)."""
        route_info: dict[str, Any] = (
            self.get_route_info() if self.enabled and self.is_available() else {}
        )
        return ProviderStatus(
            name=self.name,
            description=self.description,
            available=self.is_available(),
            enabled=self.enabled,
            route_info=route_info,
        )

    def get_route_hint(self) -> RouteHint | None:
        """Return a :class:`RouteHint` when enabled and available, else None."""
        if not self.enabled or not self.is_available():
            return None
        info = self.get_route_info()
        return RouteHint(
            type=info.get("type", self.name),
            host=info.get("host"),
            port=info.get("port"),
            url=info.get("url"),
            preferred=info.get("preferred", False),
            encrypted=info.get("encrypted", True),
            same_lan=info.get("same_lan", False),
        )


# --- Helpers ----------------------------------------------------------------


def detect_local_ip() -> str | None:
    """Detect the local LAN IP via a UDP socket probe (no packets are sent).

    Opens a datagram socket and "connects" to a public address so the OS
    picks the interface it would route through. ``getsockname()`` then
    yields the primary LAN IP. Returns None if no usable IP is found.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()
    return ip if ip != "0.0.0.0" else None


def _same_lan(client_ip: str | None, server_ip: str | None) -> bool:
    """Heuristic: client and server share a /24 (IPv4) or /120 (IPv6) prefix.

    This is a conservative same-network guess suitable for typical home
    LANs. A false negative simply causes the client to use a tunnel route,
    which is safe.
    """
    if not client_ip or not server_ip:
        return False
    try:
        client = ipaddress.ip_address(client_ip)
        server = ipaddress.ip_address(server_ip)
    except ValueError:
        return False
    if client.version != server.version:
        return False
    if client.version == 4:
        return int(client) >> 8 == int(server) >> 8
    return int(client) >> 120 == int(server) >> 120


# --- Concrete providers -----------------------------------------------------


class LanProvider(ConnectivityProvider):
    """Local-area network connectivity.

    Always available on a host with a routable LAN IP. Preferred whenever
    the client is on the same network.
    """

    description = "Direct LAN access; preferred when the client is on the same network."

    def __init__(
        self,
        *,
        enabled: bool = True,
        client_ip: str | None = None,
    ) -> None:
        super().__init__(enabled=enabled)
        self.client_ip = client_ip

    @property
    def name(self) -> str:
        return "lan"

    def is_available(self) -> bool:
        return detect_local_ip() is not None

    def get_route_info(self) -> dict[str, Any]:
        settings = get_settings()
        host = detect_local_ip() or settings.host
        return {
            "type": "lan",
            "host": host,
            "port": settings.port,
            "preferred": True,
            "encrypted": False,
            "same_lan": _same_lan(self.client_ip, host),
        }


class AutomaticTunnelProvider(ConnectivityProvider):
    """Outbound tunnel relay for remote access without port forwarding.

    The server dials out to a hosted relay, so no router configuration is
    needed. This provider wraps Cloudflare quick tunnels as a zero-config
    fallback when no other external provider is configured. It manages a
    background cloudflared process and monitors its health.
    """

    description = "Outbound tunnel relay for remote access without port forwarding."

    def __init__(
        self,
        *,
        enabled: bool = False,
        tunnel_url: str | None = None,
        cloudflared_path: str | None = None,
    ) -> None:
        super().__init__(enabled=enabled)
        self.tunnel_url = tunnel_url
        self.cloudflared_path = cloudflared_path or "cloudflared"
        self._process: subprocess.Popen[str] | None = None
        self._local_port: int = 8000

    @property
    def name(self) -> str:
        return "tunnel"

    def is_available(self) -> bool:
        return self.tunnel_url is not None

    def _cloudflared_installed(self) -> bool:
        import shutil

        return shutil.which(self.cloudflared_path) is not None

    def start_tunnel(self, local_port: int = 8000) -> str | None:
        """Start a cloudflared quick tunnel in the background.

        Launches ``cloudflared tunnel --url http://localhost:{port}`` as a
        background process and parses the tunnel URL from its stderr output.
        Returns the tunnel URL or None on failure. The process is kept alive
        and monitored by :meth:`is_healthy`.
        """
        if not self._cloudflared_installed():
            return None
        if self._process is not None and self._process.poll() is None:
            return self.tunnel_url  # already running

        self._local_port = local_port
        try:
            self._process = subprocess.Popen(
                [
                    self.cloudflared_path,
                    "tunnel",
                    "--url",
                    f"http://localhost:{local_port}",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        except (FileNotFoundError, OSError):
            return None

        # Read stderr until we find the tunnel URL (cloudflared prints it
        # within the first few seconds of startup).
        import time

        deadline = time.time() + 15
        while time.time() < deadline:
            if self._process.poll() is not None:
                return None  # process exited early
            import select

            # Check if stderr has data available.
            if self._process.stderr:
                readable, _, _ = select.select([self._process.stderr], [], [], 1.0)
                if readable:
                    line = self._process.stderr.readline()
                    if "https://" in line and "trycloudflare.com" in line:
                        url_start = line.find("https://")
                        url_end = line.find(" ", url_start)
                        if url_end == -1:
                            url_end = len(line)
                        self.tunnel_url = line[url_start:url_end].strip()
                        return self.tunnel_url
        return None

    def stop_tunnel(self) -> None:
        """Terminate the background cloudflared process."""
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None
            self.tunnel_url = None

    def is_healthy(self) -> bool:
        """Check if the tunnel process is still running."""
        return self._process is not None and self._process.poll() is None

    def restart_tunnel(self) -> str | None:
        """Restart the tunnel if it has died."""
        self.stop_tunnel()
        return self.start_tunnel(self._local_port)

    def get_route_info(self) -> dict[str, Any]:
        return {
            "type": "tunnel",
            "url": self.tunnel_url,
            "preferred": False,
            "encrypted": True,
            "same_lan": False,
            "cloudflared_installed": self._cloudflared_installed(),
            "healthy": self.is_healthy(),
        }


class CloudflareTunnelProvider(ConnectivityProvider):
    """Optional Cloudflare Tunnel (cloudflared) provider.

    Provisions an outbound-only Cloudflare Tunnel for remote access without
    router configuration. Uses the cloudflared binary if installed, and can
    also accept a pre-provisioned tunnel URL.

    Plan §11.7: Cloudflare Tunnel is an opt-in path; it should not be a
    mandatory dependency. The server initiates outbound connections only.

    This provider manages a background cloudflared process, monitors its
    health, and can automatically restart it if it dies.
    """

    description = "Cloudflare Tunnel for remote access (optional; requires cloudflared)."

    def __init__(
        self,
        *,
        enabled: bool = False,
        tunnel_url: str | None = None,
        cloudflared_path: str | None = None,
        hostname: str | None = None,
    ) -> None:
        super().__init__(enabled=enabled)
        self.tunnel_url = tunnel_url
        self.cloudflared_path = cloudflared_path or "cloudflared"
        self.hostname = hostname
        self._process: subprocess.Popen[str] | None = None
        self._local_port: int = 8000

    @property
    def name(self) -> str:
        return "cloudflare"

    def is_available(self) -> bool:
        return self.tunnel_url is not None

    def cloudflared_installed(self) -> bool:
        """Check if cloudflared binary is available."""
        import shutil

        return shutil.which(self.cloudflared_path) is not None

    def start_tunnel(self, local_port: int = 8000) -> str | None:
        """Start a Cloudflare Tunnel as a background process.

        For quick tunnels (no hostname): ``cloudflared tunnel --url http://localhost:{port}``
        For named tunnels (hostname provided): ``cloudflared tunnel run --hostname {hostname}``

        Returns the tunnel URL or None on failure. The process is kept alive
        and monitored by :meth:`is_healthy`.
        """
        import select
        import time

        if not self.cloudflared_installed():
            return None
        if self._process is not None and self._process.poll() is None:
            return self.tunnel_url  # already running

        self._local_port = local_port
        cmd: list[str] = [self.cloudflared_path, "tunnel"]
        if self.hostname:
            cmd.extend(["run", "--hostname", self.hostname])
        else:
            cmd.extend(["--url", f"http://localhost:{local_port}"])

        try:
            self._process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        except (FileNotFoundError, OSError):
            return None

        # Read stderr until we find the tunnel URL.
        deadline = time.time() + 15
        while time.time() < deadline:
            if self._process.poll() is not None:
                return None
            if self._process.stderr:
                readable, _, _ = select.select([self._process.stderr], [], [], 1.0)
                if readable:
                    line = self._process.stderr.readline()
                    if "https://" in line and ("trycloudflare.com" in line or self.hostname):
                        url_start = line.find("https://")
                        url_end = line.find(" ", url_start)
                        if url_end == -1:
                            url_end = len(line)
                        self.tunnel_url = line[url_start:url_end].strip()
                        return self.tunnel_url
        # For named tunnels, the URL is the hostname itself.
        if self.hostname:
            self.tunnel_url = f"https://{self.hostname}"
            return self.tunnel_url
        return None

    def provision_tunnel(self, hostname: str | None = None) -> str | None:
        """Provision a Cloudflare Tunnel using cloudflared.

        This creates a quick tunnel (no account required) or a named tunnel
        (requires CF_ACCOUNT_TOKEN). Returns the tunnel URL or None on failure.

        Plan §11.7: cloudflared establishes outbound-only connections.
        """
        if hostname:
            self.hostname = hostname
        return self.start_tunnel()

    def stop_tunnel(self) -> None:
        """Terminate the background cloudflared process."""
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None
            self.tunnel_url = None

    def is_healthy(self) -> bool:
        """Check if the tunnel process is still running."""
        return self._process is not None and self._process.poll() is None

    def restart_tunnel(self) -> str | None:
        """Restart the tunnel if it has died."""
        self.stop_tunnel()
        return self.start_tunnel(self._local_port)

    def get_route_info(self) -> dict[str, Any]:
        return {
            "type": "cloudflare",
            "url": self.tunnel_url,
            "preferred": False,
            "encrypted": True,
            "same_lan": False,
            "cloudflared_installed": self.cloudflared_installed(),
            "healthy": self.is_healthy(),
        }


class TailscaleProvider(ConnectivityProvider):
    """Optional Tailscale mesh VPN provider.

    Detects Tailscale installation and automatically discovers the machine's
    Tailscale hostname/IP via ``tailscale status``. If Tailscale is not
    installed, reports not configured.
    """

    description = "Tailscale mesh VPN for remote access (optional; requires Tailscale)."

    def __init__(
        self,
        *,
        enabled: bool = False,
        hostname: str | None = None,
        tailscale_path: str | None = None,
    ) -> None:
        super().__init__(enabled=enabled)
        self.hostname = hostname
        self.tailscale_path = tailscale_path or "tailscale"

    @property
    def name(self) -> str:
        return "tailscale"

    def tailscale_installed(self) -> bool:
        """Check if the tailscale binary is available."""
        import shutil

        return shutil.which(self.tailscale_path) is not None

    def detect_hostname(self) -> str | None:
        """Auto-detect the Tailscale hostname/IP via ``tailscale status``.

        Returns the Tailscale IP or hostname, or None if Tailscale is not
        running or not installed.
        """
        if not self.tailscale_installed():
            return None
        try:
            result = subprocess.run(
                [self.tailscale_path, "status", "--json"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode != 0:
                return None
            import json

            data = json.loads(result.stdout)
            # Tailscale status JSON has "Self" with "HostName" and "TailscaleIPs".
            self_info = data.get("Self", {})
            ips = self_info.get("TailscaleIPs", [])
            if ips:
                return str(ips[0])
            hostname = self_info.get("HostName")
            return str(hostname) if hostname else None
        except (
            subprocess.TimeoutExpired,
            FileNotFoundError,
            OSError,
            json.JSONDecodeError,
        ):
            return None

    def is_available(self) -> bool:
        if self.hostname is not None:
            return True
        # Auto-detect if tailscale is running.
        detected = self.detect_hostname()
        if detected:
            self.hostname = detected
            return True
        return False

    def get_route_info(self) -> dict[str, Any]:
        settings = get_settings()
        host = self.hostname or self.detect_hostname()
        return {
            "type": "tailscale",
            "host": host,
            "port": settings.port,
            "preferred": False,
            "encrypted": True,
            "same_lan": False,
            "tailscale_installed": self.tailscale_installed(),
        }


class DirectHttpsProvider(ConnectivityProvider):
    """Direct HTTPS connectivity via a public hostname with TLS.

    Reports not configured until a URL is supplied.
    """

    description = "Direct HTTPS access via a public hostname (optional)."

    def __init__(
        self,
        *,
        enabled: bool = False,
        url: str | None = None,
    ) -> None:
        super().__init__(enabled=enabled)
        self.url = url

    @property
    def name(self) -> str:
        return "direct_https"

    def is_available(self) -> bool:
        return self.url is not None

    def get_route_info(self) -> dict[str, Any]:
        return {
            "type": "direct_https",
            "url": self.url,
            "preferred": False,
            "encrypted": True,
            "same_lan": False,
        }


# --- Registry ---------------------------------------------------------------


_PROVIDERS: list[ConnectivityProvider] = []


def _default_providers() -> list[ConnectivityProvider]:
    """Build the default provider set for a fresh install.

    LAN is enabled by default; all external providers start disabled and
    report unavailable until configured.
    """
    return [
        LanProvider(enabled=True),
        AutomaticTunnelProvider(enabled=False),
        CloudflareTunnelProvider(enabled=False),
        TailscaleProvider(enabled=False),
        DirectHttpsProvider(enabled=False),
    ]


def get_providers() -> list[ConnectivityProvider]:
    """Return the process-wide provider list, initializing defaults lazily."""
    global _PROVIDERS
    if not _PROVIDERS:
        _PROVIDERS = _default_providers()
    return _PROVIDERS


def reset_providers() -> None:
    """Reset the provider registry to defaults (used by tests)."""
    global _PROVIDERS
    _PROVIDERS = []


def get_provider(name: str) -> ConnectivityProvider | None:
    """Look up a provider by name, or None if unknown."""
    for provider in get_providers():
        if provider.name == name:
            return provider
    return None


def set_provider_enabled(name: str, enabled: bool) -> ConnectivityProvider:
    """Toggle a provider's enabled flag. Raises KeyError if unknown."""
    provider = get_provider(name)
    if provider is None:
        raise KeyError(name)
    provider.enabled = enabled
    return provider


def _inject_client_ip(client_ip: str | None) -> None:
    """Set the client IP on the LAN provider for same-LAN detection."""
    for provider in get_providers():
        if isinstance(provider, LanProvider):
            provider.client_ip = client_ip


def get_connectivity_status(client_ip: str | None = None) -> ConnectivityStatus:
    """Aggregate status across all providers.

    LAN is the preferred route whenever it is enabled and available;
    otherwise the first available external provider is preferred. When no
    external provider is enabled, ``lan_only`` is True.
    """
    _inject_client_ip(client_ip)
    statuses: list[ProviderStatus] = []
    preferred: str | None = None
    external_enabled = False
    for provider in get_providers():
        status = provider.get_status()
        statuses.append(status)
        if status.enabled and status.available:
            if provider.name == "lan":
                preferred = "lan"
            else:
                external_enabled = True
                if preferred is None:
                    preferred = provider.name
    return ConnectivityStatus(
        providers=statuses,
        preferred_route=preferred,
        lan_only=not external_enabled,
    )


def get_route_hints(client_ip: str | None = None) -> list[RouteHint]:
    """Return route hints for the pairing response, LAN first.

    Hints are ordered so the client can try them in order: same-LAN routes
    first, then preferred, then the rest.
    """
    _inject_client_ip(client_ip)
    hints: list[RouteHint] = []
    for provider in get_providers():
        hint = provider.get_route_hint()
        if hint is not None:
            hints.append(hint)
    hints.sort(key=lambda h: (not h.same_lan, not h.preferred, h.type))
    return hints


# --- Automatic failover (S11) ----------------------------------------------


class FailoverMonitor:
    """Monitors tunnel provider health and automatically restarts/fails over.

    When a tunnel process dies, the monitor:
    1. Attempts to restart the same provider (up to 3 retries).
    2. If restart fails, enables the next available backup provider.
    3. Logs all failover events for diagnostics.

    The monitor runs in a background thread and checks health every
    ``check_interval`` seconds. It is started by the app lifespan and
    stopped on shutdown.
    """

    def __init__(
        self,
        check_interval: float = 30.0,
        max_retries: int = 3,
    ) -> None:
        self.check_interval = check_interval
        self.max_retries = max_retries
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._retry_counts: dict[str, int] = {}

    def start(self) -> None:
        """Start the monitor in a background thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="failover-monitor"
        )
        self._thread.start()
        log.info("failover.monitor_started", interval=self.check_interval)

    def stop(self) -> None:
        """Stop the monitor."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        log.info("failover.monitor_stopped")

    def _run(self) -> None:
        """Main monitor loop."""
        while not self._stop_event.wait(self.check_interval):
            try:
                self._check_all_providers()
            except Exception as exc:
                log.warning("failover.check_error", error=str(exc))

    def _check_all_providers(self) -> None:
        """Check health of all tunnel providers and failover if needed."""
        for provider in get_providers():
            if not provider.enabled:
                continue
            if not hasattr(provider, "is_healthy"):
                continue
            if provider.is_healthy():
                # Reset retry count on healthy provider.
                self._retry_counts.pop(provider.name, None)
                continue

            # Provider is unhealthy — attempt restart.
            name = provider.name
            retries = self._retry_counts.get(name, 0)

            if retries >= self.max_retries:
                log.warning(
                    "failover.max_retries_exceeded",
                    provider=name,
                    retries=retries,
                )
                self._failover_to_backup(name)
                self._retry_counts.pop(name, None)
                continue

            log.info(
                "failover.restarting",
                provider=name,
                attempt=retries + 1,
                max_retries=self.max_retries,
            )
            self._retry_counts[name] = retries + 1

            if hasattr(provider, "restart_tunnel"):
                url = provider.restart_tunnel()
                if url is None:
                    log.warning("failover.restart_failed", provider=name)
                else:
                    log.info("failover.restart_success", provider=name, url=url)
                    self._retry_counts.pop(name, None)

    def _failover_to_backup(self, failed_provider: str) -> None:
        """Enable the next available backup provider."""
        for provider in get_providers():
            if provider.name == failed_provider:
                provider.enabled = False
                continue
            if provider.name == "lan":
                continue
            if not provider.enabled and hasattr(provider, "start_tunnel"):
                log.info(
                    "failover.switching_to_backup",
                    failed=failed_provider,
                    backup=provider.name,
                )
                url = provider.start_tunnel()
                if url:
                    provider.enabled = True
                    log.info("failover.backup_started", provider=provider.name, url=url)
                    return
        log.warning("failover.no_backup_available", failed=failed_provider)


# Singleton monitor instance.
_FAILOVER_MONITOR: FailoverMonitor | None = None


def get_failover_monitor() -> FailoverMonitor:
    """Return the process-wide failover monitor singleton."""
    global _FAILOVER_MONITOR
    if _FAILOVER_MONITOR is None:
        _FAILOVER_MONITOR = FailoverMonitor()
    return _FAILOVER_MONITOR


def reset_failover_monitor() -> None:
    """Stop and reset the failover monitor (for tests)."""
    global _FAILOVER_MONITOR
    if _FAILOVER_MONITOR is not None:
        _FAILOVER_MONITOR.stop()
    _FAILOVER_MONITOR = None
