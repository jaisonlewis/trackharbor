"""Device pairing: code generation, validation, and revocation.

Plan S7: QR pairing with expiry and revocation. An admin generates a
short-lived pairing code. A new device uses the code to pair, creating
a user (if needed) and a device record with credentials.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from ..db.session import get_session
from ..logging import get_logger

log = get_logger("trackharbor.users.pairing")

# Default pairing code TTL: 10 minutes.
DEFAULT_TTL_SECONDS = 600
# Pairing code length (numeric, for QR display).
CODE_LENGTH = 6


@dataclass
class PairingResult:
    """Result of a successful pairing operation."""

    device_id: int
    user_id: int
    username: str
    device_token: str  # one-time visible token; hash is stored


def generate_pairing_code(
    engine: Any,
    role: str = "household",
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> str:
    """Generate a new pairing code.

    Returns the numeric code string. The code expires after ``ttl_seconds``.
    """
    from ..db.models.accounts import PairingCode

    code = "".join(secrets.choice("0123456789") for _ in range(CODE_LENGTH))
    expires_at = datetime.now(UTC) + timedelta(seconds=ttl_seconds)

    with get_session(engine) as session:
        row = PairingCode(
            code=code,
            role=role,
            expires_at=expires_at,
        )
        session.add(row)
        log.info("pairing.code_generated", role=role, ttl=ttl_seconds)
    return code


def pair_device(
    engine: Any,
    code: str,
    device_name: str,
    *,
    platform: str | None = None,
    username: str | None = None,
) -> PairingResult:
    """Pair a device using a pairing code.

    Validates the code, creates a user (if username is new) and a device
    record with a generated token. Returns the device token (visible once).

    Raises ValueError if the code is invalid, expired, or already used.
    """
    from ..db.models.accounts import Device, PairingCode, User

    with get_session(engine) as session:
        row = session.query(PairingCode).filter_by(code=code).first()
        if row is None:
            raise ValueError("invalid pairing code")
        if row.used:
            raise ValueError("pairing code already used")
        # Handle both timezone-aware and naive datetimes from SQLite.
        expires = row.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if datetime.now(UTC) > expires:
            raise ValueError("pairing code expired")

        # Create or find the user.
        if username is None:
            username = f"device_user_{secrets.token_hex(4)}"

        user = session.query(User).filter_by(username=username).first()
        if user is None:
            user = User(
                username=username,
                role=row.role,
                credential_hash=None,
            )
            session.add(user)
            session.flush()

        # Generate a device token.
        device_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(device_token.encode()).hexdigest()

        device = Device(
            user_id=user.id,
            name=device_name,
            platform=platform,
            token_hash=token_hash,
            revoked=False,
        )
        session.add(device)
        session.flush()

        # Mark the code as used.
        row.used = True
        row.device_id = device.id

        log.info(
            "pairing.success",
            device_id=device.id,
            user_id=user.id,
            username=username,
        )
        # Audit log for security event (§16).
        from ..middleware.audit import log_audit_event

        log_audit_event(
            "device.paired",
            user_id=user.id,
            resource=f"device:{device.id}",
            detail=f"device_name={device_name}",
        )
        return PairingResult(
            device_id=device.id,
            user_id=user.id,
            username=username,
            device_token=device_token,
        )


def revoke_device(engine: Any, device_id: int) -> bool:
    """Revoke a paired device's credentials.

    The device record is kept for audit but marked as revoked. The
    device's token will no longer be accepted.
    """
    from ..db.models.accounts import Device

    with get_session(engine) as session:
        device = session.get(Device, device_id)
        if device is None:
            raise ValueError(f"device {device_id} not found")
        device.revoked = True
        log.info("device.revoked", device_id=device_id)
        # Audit log for security event (§16).
        from ..middleware.audit import log_audit_event

        log_audit_event(
            "device.revoked",
            user_id=device.user_id,
            resource=f"device:{device_id}",
            action="revoke",
        )
        return True


def list_devices(engine: Any, user_id: int | None = None) -> list[dict[str, Any]]:
    """List devices, optionally filtered by user."""
    from ..db.models.accounts import Device

    with get_session(engine) as session:
        query = session.query(Device)
        if user_id is not None:
            query = query.filter_by(user_id=user_id)
        devices = query.order_by(Device.paired_at.desc()).all()
        return [
            {
                "device_id": d.id,
                "user_id": d.user_id,
                "name": d.name,
                "platform": d.platform,
                "revoked": d.revoked,
                "paired_at": d.paired_at.isoformat(),
                "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
            }
            for d in devices
        ]


def validate_device_token(engine: Any, device_id: int, token: str) -> bool:
    """Validate a device's token.

    Returns True if the token is valid and the device is not revoked.
    """
    from ..db.models.accounts import Device

    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with get_session(engine) as session:
        device = session.get(Device, device_id)
        if device is None or device.revoked:
            return False
        return device.token_hash == token_hash
