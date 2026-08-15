"""Federation coordinator interface (§18.2, §13).

A federation coordinator manages multi-host library federation: host
registration, cross-host search, duplicate grouping, federated playlists,
and federated radio fan-out. The client-side coordinator orchestrates
requests across multiple independent TrackHarbor servers.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class HostProfile:
    """A registered remote TrackHarbor host."""

    host_id: str
    name: str
    base_url: str
    api_version: str = "v1"
    credentials: dict[str, Any] = field(default_factory=dict)
    capabilities: list[str] = field(default_factory=list)
    online: bool = True
    last_seen: str | None = None


@dataclass
class FederatedSearchResult:
    """A search result from a remote host."""

    host_id: str
    artists: list[dict[str, Any]] = field(default_factory=list)
    albums: list[dict[str, Any]] = field(default_factory=list)
    tracks: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


class FederationCoordinator(ABC):
    """Interface for multi-host federation coordination."""

    @abstractmethod
    def register_host(self, profile: HostProfile) -> bool:
        """Register a remote TrackHarbor host."""

    @abstractmethod
    def list_hosts(self) -> list[HostProfile]:
        """List all registered hosts."""

    @abstractmethod
    def search_across_hosts(
        self,
        query: str,
        host_ids: list[str] | None = None,
    ) -> list[FederatedSearchResult]:
        """Search across all or selected hosts."""

    @abstractmethod
    def group_duplicates(
        self,
        host_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Group duplicate tracks across hosts."""

    @abstractmethod
    def create_federated_playlist(
        self,
        name: str,
        entries: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Create a playlist with entries from multiple hosts."""
