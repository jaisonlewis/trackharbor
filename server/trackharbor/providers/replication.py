"""Replication backend interface (§18.2, §12).

A replication backend transfers files between TrackHarbor hosts for
intentional replication. Backends may use rsync, SFTP, S3, or other
file-transfer mechanisms. The backend handles conflict detection and
manifest-based incremental sync.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ReplicationManifest:
    """A manifest of files to replicate between hosts."""

    source_host_id: str
    target_host_id: str
    files: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = ""
    manifest_id: str = ""


@dataclass
class ReplicationResult:
    """The result of a replication operation."""

    success: bool
    files_transferred: int = 0
    files_skipped: int = 0
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class ReplicationBackend(ABC):
    """Interface for file replication backends."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Backend identifier (e.g. 'rsync', 'sftp', 's3')."""

    @abstractmethod
    def build_manifest(
        self,
        source_host_id: str,
        target_host_id: str,
        music_root: Path,
    ) -> ReplicationManifest:
        """Build a replication manifest from the source library."""

    @abstractmethod
    def transfer(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> ReplicationResult:
        """Transfer files according to the manifest."""

    @abstractmethod
    def detect_conflicts(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> list[dict[str, Any]]:
        """Detect conflicts between the manifest and the target library."""
