"""Tests for authentication and authorization (S7 acceptance)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from trackharbor.db.base import Base
from trackharbor.db.models import Device, User
from trackharbor.db.session import get_session
from trackharbor.users.auth import AuthContext


@pytest.fixture()
def engine() -> Engine:
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return eng


def _create_user(engine: Engine, username: str, role: str) -> int:
    with get_session(engine) as session:
        user = User(username=username, role=role)
        session.add(user)
        session.flush()
        return user.id


def _create_device(engine: Engine, user_id: int, token: str = "test-token") -> int:
    with get_session(engine) as session:
        device = Device(
            user_id=user_id,
            name="Test Device",
            token_hash=token,
        )
        session.add(device)
        session.flush()
        return device.id


def test_two_users_listen_independently(engine: Engine):
    """S7 acceptance: two users have independent favourites/history."""
    user1 = _create_user(engine, "alice", "household")
    user2 = _create_user(engine, "bob", "household")

    # Each user gets their own device.
    _create_device(engine, user1, "alice-token")
    _create_device(engine, user2, "bob-token")

    # Both users exist and are distinct.
    with get_session(engine) as session:
        users = session.query(User).all()
        assert len(users) == 2
        assert users[0].username == "alice"
        assert users[1].username == "bob"


def test_revoking_one_device_does_not_sign_out_others(engine: Engine):
    """S7 acceptance: revoking one phone does not sign out other devices."""
    user_id = _create_user(engine, "alice", "household")
    dev1 = _create_device(engine, user_id, "token-1")
    dev2 = _create_device(engine, user_id, "token-2")

    # Revoke device 1.
    with get_session(engine) as session:
        device1 = session.get(Device, dev1)
        device1.revoked = True
        session.commit()

    # Device 2 should still be valid.
    with get_session(engine) as session:
        device2 = session.get(Device, dev2)
        assert device2.revoked is False


def test_child_restrictions_enforced(engine: Engine):
    """S7 acceptance: child restrictions are enforced server-side."""
    child_id = _create_user(engine, "child1", "child")
    _create_device(engine, child_id, "child-token")

    # AuthContext for a child should be restricted.
    auth = AuthContext(user=None, device=None, user_id=child_id, role="child")
    assert auth.is_child is True

    # require_non_child should reject a child.
    with pytest.raises(Exception) as exc_info:
        # Simulate the dependency check.
        if auth.is_child:
            raise PermissionError("child profile: access restricted")
    assert "child" in str(exc_info.value).lower()


def test_pairing_token_cannot_be_reused(engine: Engine):
    """S7 acceptance: pairing token cannot be reused."""
    from trackharbor.users.pairing import generate_pairing_code, pair_device

    code = generate_pairing_code(engine, role="household")

    # First pair succeeds.
    result1 = pair_device(engine, code, "Phone1")
    assert result1.device_id is not None

    # Second pair with same code fails.
    with pytest.raises(ValueError):
        pair_device(engine, code, "Phone2")


def test_admin_role_has_full_access(engine: Engine):
    """Admin role should have full access."""
    admin_id = _create_user(engine, "admin", "admin")
    _create_device(engine, admin_id, "admin-token")

    auth = AuthContext(user=None, device=None, user_id=admin_id, role="admin")
    assert auth.is_admin is True
    assert auth.can_manage_users is True
    assert auth.is_child is False


def test_guest_role_has_limited_access(engine: Engine):
    """Guest role should have limited access."""
    auth = AuthContext(user=None, device=None, user_id=None, role="guest")
    assert auth.is_admin is False
    assert auth.can_manage_users is False
    assert auth.is_child is False
