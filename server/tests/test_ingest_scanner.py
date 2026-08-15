"""S1 acceptance: filesystem scanner and ffprobe inspection.

Generates real test audio files (FLAC, MP3, AAC) using ffmpeg, then scans
them to verify:
- supported audio discovery
- ffprobe media inspection (codec, sample rate, duration, tags)
- cryptographic file hash
- embedded artwork discovery
- no input file changes during scan
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from trackharbor.ingest.ffprobe import inspect_file
from trackharbor.ingest.scanner import is_supported_audio, scan_directory


def _generate_audio(path: Path, codec: str, tags: dict[str, str] | None = None) -> None:
    """Generate a short silent audio file with ffmpeg."""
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
    if tags:
        for key, value in tags.items():
            cmd.extend(["-metadata", f"{key}={value}"])
    cmd.append(str(path))
    subprocess.run(cmd, check=True, capture_output=True)


def _generate_flac_with_artwork(path: Path, tags: dict[str, str]) -> None:
    """Generate a FLAC file with embedded artwork."""
    # First create a tiny cover art image.
    cover = path.parent / "_cover.png"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "quiet",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=10x10:d=0.1",
            "-frames:v",
            "1",
            str(cover),
        ],
        check=True,
        capture_output=True,
    )
    # Generate FLAC with embedded cover.
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "quiet",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-i",
        str(cover),
        "-map",
        "0:a",
        "-map",
        "1:v",
        "-c:a",
        "flac",
        "-disposition:v:0",
        "attached_pic",
    ]
    for key, value in tags.items():
        cmd.extend(["-metadata", f"{key}={value}"])
    cmd.append(str(path))
    subprocess.run(cmd, check=True, capture_output=True)
    cover.unlink()


@pytest.fixture
def test_library(tmp_path: Path) -> Path:
    """Create a test folder with FLAC, MP3, and AAC files."""
    root = tmp_path / "Music"
    root.mkdir()

    # Artist 1 / Album 1 / FLAC
    artist1 = root / "Test Artist"
    artist1.mkdir()
    album1 = artist1 / "2020 - Test Album"
    album1.mkdir()
    _generate_audio(
        album1 / "01 - First Track.flac",
        "flac",
        tags={
            "artist": "Test Artist",
            "album_artist": "Test Artist",
            "album": "Test Album",
            "title": "First Track",
            "track": "1",
            "date": "2020",
        },
    )
    _generate_audio(
        album1 / "02 - Second Track.flac",
        "flac",
        tags={
            "artist": "Test Artist",
            "album_artist": "Test Artist",
            "album": "Test Album",
            "title": "Second Track",
            "track": "2",
            "date": "2020",
        },
    )

    # Artist 2 / Album 2 / MP3 with artwork
    artist2 = root / "Another Artist"
    artist2.mkdir()
    album2 = artist2 / "2021 - Another Album"
    album2.mkdir()
    _generate_flac_with_artwork(
        album2 / "01 - Artwork Track.flac",
        tags={
            "artist": "Another Artist",
            "album_artist": "Another Artist",
            "album": "Another Album",
            "title": "Artwork Track",
            "track": "1",
            "date": "2021",
        },
    )

    # MP3 file
    _generate_audio(
        album2 / "02 - MP3 Track.mp3",
        "libmp3lame",
        tags={
            "artist": "Another Artist",
            "album_artist": "Another Artist",
            "album": "Another Album",
            "title": "MP3 Track",
            "track": "2",
            "date": "2021",
        },
    )

    # AAC file in a flat layout (no folder structure)
    _generate_audio(
        root / "loose.m4a",
        "aac",
        tags={
            "artist": "Loose Artist",
            "album": "Loose Album",
            "title": "Loose Track",
        },
    )

    # Non-audio file (should be ignored)
    (root / "readme.txt").write_text("not audio")

    return root


def test_is_supported_audio():
    assert is_supported_audio(Path("test.flac"))
    assert is_supported_audio(Path("test.FLAC"))
    assert is_supported_audio(Path("test.mp3"))
    assert is_supported_audio(Path("test.m4a"))
    assert is_supported_audio(Path("test.opus"))
    assert not is_supported_audio(Path("test.txt"))
    assert not is_supported_audio(Path("test.jpg"))


def test_ffprobe_inspect_file(tmp_path: Path):
    f = tmp_path / "test.flac"
    _generate_audio(
        f,
        "flac",
        tags={"artist": "Test Artist", "title": "Test Title"},
    )
    info = inspect_file(f)
    assert info["codec"] == "flac"
    assert info["duration"] is not None and info["duration"] > 0
    assert info["tags"]["artist"] == "Test Artist"
    assert info["tags"]["title"] == "Test Title"
    assert info["file_size"] > 0


def test_scan_finds_all_audio(test_library: Path):
    result = scan_directory(test_library)
    # 4 audio files: 2 FLAC + 1 FLAC with artwork + 1 MP3 + 1 AAC = 5
    assert result.file_count == 5
    assert not result.errors


def test_scan_does_not_modify_files(test_library: Path):
    """Plan rule 0.1.2: no input file changes during scan."""
    # Record all file hashes before scan.
    before: dict[str, str] = {}
    for f in test_library.rglob("*"):
        if f.is_file():
            before[f.relative_to(test_library).as_posix()] = f.read_bytes()

    scan_directory(test_library)

    # Verify all files are unchanged.
    for f in test_library.rglob("*"):
        if f.is_file():
            rel = f.relative_to(test_library).as_posix()
            assert rel in before, f"new file appeared: {rel}"
            assert f.read_bytes() == before[rel], f"file changed: {rel}"


def test_scan_detects_embedded_artwork(test_library: Path):
    result = scan_directory(test_library)
    with_art = [f for f in result.files if f.has_embedded_artwork]
    assert len(with_art) == 1
    assert "Artwork Track" in with_art[0].tags.get("title", "")


def test_scan_extracts_metadata(test_library: Path):
    result = scan_directory(test_library)
    by_title = {f.tags.get("title", ""): f for f in result.files}
    assert "First Track" in by_title
    assert by_title["First Track"].tags.get("artist") == "Test Artist"
    assert by_title["First Track"].tags.get("album") == "Test Album"
    assert by_title["First Track"].codec == "flac"


def test_scan_hashes_all_files(test_library: Path):
    result = scan_directory(test_library)
    for f in result.files:
        assert len(f.file_hash) == 64  # SHA-256 hex
        assert f.file_size > 0


def test_scan_summary(test_library: Path):
    result = scan_directory(test_library)
    summary = result.summary
    assert summary["file_count"] == 5
    assert summary["codecs"].get("flac", 0) == 3
    assert summary["codecs"].get("mp3", 0) == 1
    assert summary["with_artwork"] == 1
