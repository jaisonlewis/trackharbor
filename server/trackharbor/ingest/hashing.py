"""Cryptographic file hashing.

SHA-256 is used for content-addressing audio files. The hash identifies
duplicates (S9) and verifies file integrity. Hashing streams the file in
chunks so large FLAC files don't load fully into memory.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

_CHUNK_SIZE = 1024 * 1024  # 1 MiB


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 digest of ``path``."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(_CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()
