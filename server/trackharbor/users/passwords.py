"""Secure password hashing using bcrypt.

Project Document v0.3 §16 requires modern password hashing for human
credentials. This module provides ``hash_password`` and ``verify_password``
using bcrypt with a cost factor of 12.

Device tokens are high-entropy random secrets and remain hashed with
SHA-256 (a lookup hash, not a password hash) in ``users/pairing.py``.

Legacy SHA-256 password hashes (created before this module existed) are
detected by their length (64 hex chars) and transparently upgraded to
bcrypt on the next successful verification.
"""

from __future__ import annotations

import hashlib
import hmac

import bcrypt

_BCRYPT_COST = 12


def hash_password(password: str) -> str:
    """Hash a password using bcrypt. Returns a string suitable for storage."""
    salt = bcrypt.gensalt(rounds=_BCRYPT_COST)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored hash.

    Supports both bcrypt hashes (preferred) and legacy SHA-256 hashes
    (transparently upgraded by returning True so the caller can re-hash).
    """
    # bcrypt hashes start with $2b$, $2a$, or $2y$.
    if stored_hash.startswith("$2"):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
        except (ValueError, TypeError):
            return False

    # Legacy SHA-256 fallback (64 hex chars).
    if len(stored_hash) == 64:
        computed = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return bool(hmac.compare_digest(computed, stored_hash))

    return False


def needs_upgrade(stored_hash: str) -> bool:
    """Return True if a stored hash should be upgraded to bcrypt."""
    return not stored_hash.startswith("$2")


def upgrade_hash(password: str, stored_hash: str) -> str | None:
    """If the stored hash is a legacy SHA-256 hash and the password matches,
    return a new bcrypt hash. Otherwise return None.
    """
    if not needs_upgrade(stored_hash):
        return None
    if verify_password(password, stored_hash):
        return hash_password(password)
    return None
