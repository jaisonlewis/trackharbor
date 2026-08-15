"""S7 acceptance: user roles, device pairing, and revocation."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from trackharbor.db.base import Base
from trackharbor.db.session import get_session
from trackharbor.users.pairing import (
    generate_pairing_code,
    list_devices,
    pair_device,
    revoke_device,
    validate_device_token,
)


@pytest.fixture
def db_engine():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    return engine


def test_generate_pairing_code(db_engine):
    code = generate_pairing_code(db_engine, role="household", ttl_seconds=300)
    assert len(code) == 6
    assert code.isdigit()


def test_pair_device_success(db_engine):
    code = generate_pairing_code(db_engine, role="household")
    result = pair_device(db_engine, code, "My Phone", platform="android", username="alice")
    assert result.device_id > 0
    assert result.user_id > 0
    assert result.username == "alice"
    assert len(result.device_token) > 0


def test_pair_device_creates_user(db_engine):
    code = generate_pairing_code(db_engine, role="household")
    pair_device(db_engine, code, "My Phone", username="bob")
    from trackharbor.db.models import User

    with get_session(db_engine) as session:
        user = session.query(User).filter_by(username="bob").first()
        assert user is not None
        assert user.role == "household"


def test_pair_device_code_single_use(db_engine):
    """A pairing code can only be used once."""
    code = generate_pairing_code(db_engine)
    pair_device(db_engine, code, "Device 1", username="user1")
    with pytest.raises(ValueError, match="already used"):
        pair_device(db_engine, code, "Device 2", username="user2")


def test_pair_device_invalid_code(db_engine):
    with pytest.raises(ValueError, match="invalid"):
        pair_device(db_engine, "000000", "Device", username="user")


def test_pair_device_expired_code(db_engine):
    from datetime import UTC, datetime, timedelta

    from trackharbor.db.models import PairingCode

    # Insert an already-expired code.
    with get_session(db_engine) as session:
        session.add(
            PairingCode(
                code="999999",
                role="household",
                expires_at=datetime.now(UTC) - timedelta(seconds=1),
            )
        )

    with pytest.raises(ValueError, match="expired"):
        pair_device(db_engine, "999999", "Device", username="user")


def test_revoke_device(db_engine):
    code = generate_pairing_code(db_engine)
    result = pair_device(db_engine, code, "My Phone", username="alice")

    revoke_device(db_engine, result.device_id)

    # Token should no longer be valid.
    assert validate_device_token(db_engine, result.device_id, result.device_token) is False


def test_validate_device_token(db_engine):
    code = generate_pairing_code(db_engine)
    result = pair_device(db_engine, code, "My Phone", username="alice")

    # Valid token.
    assert validate_device_token(db_engine, result.device_id, result.device_token) is True

    # Wrong token.
    assert validate_device_token(db_engine, result.device_id, "wrong_token") is False


def test_list_devices(db_engine):
    code = generate_pairing_code(db_engine)
    pair_device(db_engine, code, "Phone", username="alice")

    devices = list_devices(db_engine)
    assert len(devices) == 1
    assert devices[0]["name"] == "Phone"
    assert devices[0]["revoked"] is False


def test_list_devices_filtered_by_user(db_engine):
    code1 = generate_pairing_code(db_engine)
    result1 = pair_device(db_engine, code1, "Phone", username="alice")
    code2 = generate_pairing_code(db_engine)
    pair_device(db_engine, code2, "Laptop", username="bob")

    alice_devices = list_devices(db_engine, user_id=result1.user_id)
    assert len(alice_devices) == 1
    assert alice_devices[0]["name"] == "Phone"


def test_revoke_nonexistent_device_raises(db_engine):
    with pytest.raises(ValueError, match="not found"):
        revoke_device(db_engine, 999)
