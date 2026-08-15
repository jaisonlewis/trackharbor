"""S1 acceptance: import manifest builder and dry-run organisation plan."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from trackharbor.ingest.manifest import build_manifest
from trackharbor.ingest.scanner import scan_directory


def _generate_audio(path: Path, codec: str, tags: dict[str, str]) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "quiet",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-c:a",
        codec,
    ]
    for key, value in tags.items():
        cmd.extend(["-metadata", f"{key}={value}"])
    cmd.append(str(path))
    subprocess.run(cmd, check=True, capture_output=True)


@pytest.fixture
def messy_library(tmp_path: Path) -> Path:
    """A library with non-canonical layout that needs organisation."""
    root = tmp_path / "Music"
    root.mkdir()

    # Files in a flat/messy layout
    _generate_audio(
        root / "track1.flac",
        "flac",
        tags={
            "artist": "Test Artist",
            "album": "Test Album",
            "title": "First",
            "track": "1",
            "date": "2020",
        },
    )
    _generate_audio(
        root / "track2.flac",
        "flac",
        tags={
            "artist": "Test Artist",
            "album": "Test Album",
            "title": "Second",
            "track": "2",
            "date": "2020",
        },
    )
    return root


def test_manifest_builds_canonical_paths(messy_library: Path):
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)

    assert manifest["file_count"] == 2
    files = manifest["files"]
    assert len(files) == 2

    # Both files should have canonical paths in Artist/Year - Album/ format.
    for entry in files:
        assert "Test Artist/2020 - Test Album/" in entry["canonical_path"]
        assert entry["needs_move"] is True  # current paths are flat


def test_manifest_needs_move_false_for_canonical(tmp_path: Path):
    """A file already at its canonical path should not need to move."""
    root = tmp_path / "Music"
    album_dir = root / "Test Artist" / "2020 - Test Album"
    album_dir.mkdir(parents=True)
    _generate_audio(
        album_dir / "01 - First.flac",
        "flac",
        tags={
            "artist": "Test Artist",
            "album": "Test Album",
            "title": "First",
            "track": "1",
            "date": "2020",
        },
    )
    scan = scan_directory(root)
    manifest = build_manifest(scan)
    entry = manifest["files"][0]
    assert entry["needs_move"] is False
    assert entry["relative_path"] == entry["canonical_path"]


def test_manifest_includes_metadata(messy_library: Path):
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)
    for entry in manifest["files"]:
        meta = entry["metadata"]
        assert meta["artist"] == "Test Artist"
        assert meta["album"] == "Test Album"
        assert meta["year"] == 2020
        assert meta["track_number"] is not None


def test_manifest_summary(messy_library: Path):
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)
    assert manifest["summary"]["file_count"] == 2
    assert manifest["summary"]["codecs"]["flac"] == 2
