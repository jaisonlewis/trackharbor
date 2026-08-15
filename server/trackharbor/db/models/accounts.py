"""Account models: users, devices, pairing, invitations, library permissions."""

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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..base import Base, utcnow


class User(Base):
    """A TrackHarbor user account.

    Roles (plan S7): admin, household, child, library_manager, guest.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="household")
    # Credential hash; never the plaintext. Populated in S7.
    credential_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    devices: Mapped[list[Device]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Device(Base):
    """A paired client device with its own revocable credentials."""

    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    platform: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Per-device token hash; populated in S7.
    token_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    revoked: Mapped[bool] = mapped_column(default=False)
    paired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="devices")

    __table_args__ = (Index("ix_devices_user_id", "user_id"),)


class PairingCode(Base):
    """A short-lived pairing code for device pairing (plan S7).

    An admin generates a pairing code, which a new device uses to pair
    with the server. Codes expire after a configurable TTL and can only
    be used once.
    """

    __tablename__ = "pairing_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    # The role the paired device's user will get.
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="household")
    # Whether this code has been used.
    used: Mapped[bool] = mapped_column(default=False)
    # The device that was paired with this code (set after use).
    device_id: Mapped[int | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (Index("ix_pairing_codes_code", "code"),)


class DeviceInvitation(Base):
    """A formal device invitation with QR data (plan §11.5).

    Carries server identity, connection hints and a short-lived one-time
    token. Distinct from PairingCode: an invitation is created by an admin
    for a specific intended user/role and carries richer QR payload.
    """

    __tablename__ = "device_invitations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    creator_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    intended_role: Mapped[str] = mapped_column(String(64), nullable=False, default="household")
    intended_user_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Hashed one-time secret (never store plaintext).
    secret_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    # QR payload: server_id, connection hints, token reference.
    qr_payload: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    redeemed_device_id: Mapped[int | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_device_invitations_secret_hash", "secret_hash"),
        Index("ix_device_invitations_expires", "expires_at"),
    )


class UserLibraryPermission(Base):
    """Per-user library access permissions (plan §11.4, §15.1).

    Controls which libraries each user can access and with what permissions.
    """

    __tablename__ = "user_library_permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    library_id: Mapped[int] = mapped_column(
        ForeignKey("libraries.id", ondelete="CASCADE"), nullable=False
    )
    # Permission: "read", "stream", "download", "manage".
    permission: Mapped[str] = mapped_column(String(32), nullable=False, default="read")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "library_id", "permission", name="uq_user_lib_perm"),
        Index("ix_user_library_permissions_user_id", "user_id"),
    )
