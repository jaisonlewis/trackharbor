"""Tests for secure password hashing (§16)."""

from __future__ import annotations

from trackharbor.users.passwords import (
    hash_password,
    needs_upgrade,
    upgrade_hash,
    verify_password,
)


def test_hash_and_verify_password():
    """A password hashed with bcrypt should verify correctly."""
    hashed = hash_password("mysecret")
    assert hashed.startswith("$2")
    assert verify_password("mysecret", hashed)
    assert not verify_password("wrong", hashed)


def test_different_hashes_for_same_password():
    """Each hash should be unique due to salt."""
    h1 = hash_password("same")
    h2 = hash_password("same")
    assert h1 != h2
    assert verify_password("same", h1)
    assert verify_password("same", h2)


def test_legacy_sha256_fallback():
    """Legacy SHA-256 hashes should still verify (transparent upgrade)."""
    import hashlib

    legacy = hashlib.sha256(b"oldpass").hexdigest()
    assert verify_password("oldpass", legacy)
    assert not verify_password("wrongpass", legacy)
    assert needs_upgrade(legacy)


def test_needs_upgrade_bcrypt():
    """Bcrypt hashes should not need upgrade."""
    hashed = hash_password("test")
    assert not needs_upgrade(hashed)


def test_needs_upgrade_legacy():
    """SHA-256 hashes should need upgrade."""
    import hashlib

    legacy = hashlib.sha256(b"test").hexdigest()
    assert needs_upgrade(legacy)


def test_upgrade_hash_from_legacy():
    """upgrade_hash should return a bcrypt hash for a matching legacy hash."""
    import hashlib

    legacy = hashlib.sha256(b"mypass").hexdigest()
    new_hash = upgrade_hash("mypass", legacy)
    assert new_hash is not None
    assert new_hash.startswith("$2")
    assert verify_password("mypass", new_hash)


def test_upgrade_hash_wrong_password():
    """upgrade_hash should return None for a non-matching password."""
    import hashlib

    legacy = hashlib.sha256(b"correct").hexdigest()
    new_hash = upgrade_hash("wrong", legacy)
    assert new_hash is None


def test_upgrade_hash_already_bcrypt():
    """upgrade_hash should return None for an already-bcrypt hash."""
    hashed = hash_password("test")
    new_hash = upgrade_hash("test", hashed)
    assert new_hash is None
