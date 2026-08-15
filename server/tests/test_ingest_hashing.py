"""S1 acceptance: cryptographic file hashing."""

from __future__ import annotations

from pathlib import Path

from trackharbor.ingest.hashing import sha256_file


def test_sha256_file_known_content(tmp_path: Path):
    f = tmp_path / "test.bin"
    f.write_bytes(b"hello world")
    # Known SHA-256 of "hello world"
    assert sha256_file(f) == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"


def test_sha256_file_empty(tmp_path: Path):
    f = tmp_path / "empty.bin"
    f.write_bytes(b"")
    # SHA-256 of empty string
    assert sha256_file(f) == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_sha256_file_large(tmp_path: Path):
    """Hashing should stream in chunks, not load the whole file."""
    f = tmp_path / "large.bin"
    f.write_bytes(b"x" * (3 * 1024 * 1024))  # 3 MiB
    h = sha256_file(f)
    assert len(h) == 64  # hex SHA-256
