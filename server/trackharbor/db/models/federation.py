"""Federation models: server identity, federated hosts, host profiles, track refs, replication manifests."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, utcnow


class ServerIdentity(Base):
    """Stable, self-generated server identity used by pairing and federation."""

    __tablename__ = "server_identity"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    server_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, default="TrackHarbor")
    # Public key material for federation signing (populated in S12).
    public_key: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FederatedHost(Base):
    """A remote TrackHarbor host known to this server (plan S12).

    Federation is client-orchestrated: this table is a *registry of pointers*
    (server id + API URL) to other hosts. The server never stores credentials
    for a remote host and never queries a remote host on behalf of a client.
    The client reads this registry and contacts remote hosts directly.

    ``capabilities`` is a JSON array mirroring the ``ServerCapability`` shape
    advertised by the remote host's ``/api/v1/server/capabilities`` endpoint.
    """

    __tablename__ = "federated_hosts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    server_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, default="TrackHarbor")
    api_url: Mapped[str] = mapped_column(Text, nullable=False)
    api_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    capabilities: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_federated_hosts_server_id", "server_id"),)


class HostProfile(Base):
    """Extended host profile with public identity material (plan §13.1).

    Complements FederatedHost with public-key identity for secure pairing
    verification. A host's public identity protects against accidentally
    pairing a hostname redirected to another machine.
    """

    __tablename__ = "host_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    server_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, default="TrackHarbor")
    # Public key material for identity verification.
    public_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Connection hints: LAN IP, public URL, relay URL, etc.
    connection_hints: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    capabilities: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_host_profiles_server_id", "server_id"),)


class FederatedTrackRef(Base):
    """A cross-host track reference (plan §13.3, §15.1).

    Groups equivalent copies of the same recording across hosts. Physical
    files are never merged; this table is a logical grouping pointer.
    """

    __tablename__ = "federated_track_refs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Logical recording identity: MB recording ID, fingerprint hash, or
    # metadata tuple.
    logical_recording_id: Mapped[str] = mapped_column(String(128), nullable=False)
    server_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # Local track ID on the remote host.
    source_track_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Quality/capability summary: codec, bitrate, sample_rate, etc.
    quality_summary: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_federated_track_refs_logical", "logical_recording_id"),
        Index("ix_federated_track_refs_server", "server_id"),
    )


class ReplicationManifest(Base):
    """A versioned replication manifest (plan §13.7).

    For intentional replicas of the same canonical library across two
    TrackHarbor servers. Tracks content identity, conflict detection and
    audit history.
    """

    __tablename__ = "replication_manifests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Content identity for the replicated library.
    content_identity: Mapped[str] = mapped_column(String(128), nullable=False)
    # Remote host server_id.
    remote_server_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # Manifest version (incremented on each sync).
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # File entries with hashes and timestamps.
    entries: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    # Conflicts detected: list of {path, local_hash, remote_hash, conflict_type}.
    conflicts: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        Index("ix_replication_manifests_content", "content_identity"),
        Index("ix_replication_manifests_remote", "remote_server_id"),
    )
