"""Connectivity models: sessions and provider state."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, utcnow


class ConnectivitySession(Base):
    """An active connectivity session (plan §11.6, §15.1).

    Tracks the path type (local/direct/relay) for a connected device,
    including health and last-seen information.
    """

    __tablename__ = "connectivity_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[int | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="lan")
    # "local", "direct_remote", "relay".
    path_type: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    health: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        Index("ix_connectivity_sessions_device_id", "device_id"),
        Index("ix_connectivity_sessions_last_seen", "last_seen_at"),
    )


class ConnectivityProviderModel(Base):
    """Persistent connectivity provider state (§15.1).

    Stores provider configuration and runtime state in the database so
    that tunnel settings survive server restarts. The in-code
    ``ConnectivityProvider`` classes read/write this model for persistence.

    Secret handling:
        The ``config`` JSON column must NOT contain plaintext secrets.
        Provider secrets (API tokens, tunnel tokens, SSH keys) are stored
        in the ``secret_refs`` column as *references* to a secret manager
        (environment variable names, file paths, or vault keys) — never
        the secret value itself. The ``sanitize_config()`` helper strips
        any key matching the secret patterns before persistence.
    """

    __tablename__ = "connectivity_providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(default=False)
    # Provider-specific non-secret configuration (e.g. hostname, port).
    # Secrets must NOT be stored here — use ``secret_refs`` instead.
    config: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    # References to secrets (env var names, file paths, vault keys).
    # Never stores actual secret values.
    secret_refs: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    # Last known tunnel URL or connection endpoint.
    endpoint_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Last health check result.
    last_healthy: Mapped[bool | None] = mapped_column(default=None)
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    __table_args__ = (
        UniqueConstraint("provider_name", name="uq_connectivity_providers_name"),
    )
