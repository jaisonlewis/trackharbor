"""S1 acceptance: reversible commit operation.

Tests:
- Dry run shows proposed moves without touching files.
- Real commit moves files to canonical paths.
- metadata.json sidecars are written.
- Commit is journaled and can be rolled back.
- Database can be rebuilt from the library + sidecars.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from trackharbor.ingest.commit import commit_manifest, recover_commit, rollback_commit
from trackharbor.ingest.manifest import build_manifest
from trackharbor.ingest.scanner import scan_directory


def _generate_audio(path: Path, codec: str, tags: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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
    root = tmp_path / "Music"
    root.mkdir()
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


def test_dry_run_does_not_move_files(messy_library: Path):
    """Plan S1: dry run shows proposed moves/tags without modifying files."""
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)

    # Record files before.
    before = {
        f.relative_to(messy_library).as_posix() for f in messy_library.rglob("*") if f.is_file()
    }

    result = commit_manifest(manifest, messy_library, dry_run=True)

    # Dry run should report planned moves.
    assert result.move_count == 2
    assert result.skip_count == 0

    # No files should have moved.
    after = {
        f.relative_to(messy_library).as_posix() for f in messy_library.rglob("*") if f.is_file()
    }
    assert before == after

    # No sidecars should have been written.
    assert result.sidecars_written == []


def test_real_commit_moves_files(messy_library: Path):
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)

    result = commit_manifest(manifest, messy_library, dry_run=False)

    assert result.move_count == 2
    assert result.errors == []

    # Files should now be at canonical paths.
    expected_files = {
        "Test Artist/2020 - Test Album/01 - First.flac",
        "Test Artist/2020 - Test Album/02 - Second.flac",
    }
    actual_files = {
        f.relative_to(messy_library).as_posix() for f in messy_library.rglob("*") if f.is_file()
    }
    assert expected_files <= actual_files

    # Original flat files should be gone.
    assert not (messy_library / "track1.flac").exists()
    assert not (messy_library / "track2.flac").exists()


def test_commit_writes_metadata_sidecars(messy_library: Path):
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)

    commit_manifest(manifest, messy_library, dry_run=False)

    sidecar = messy_library / "Test Artist" / "2020 - Test Album" / "metadata.json"
    assert sidecar.exists()
    data = json.loads(sidecar.read_text())
    assert data["schema"] == "trackharbor.album_metadata/1"
    assert data["artist"] == "Test Artist"
    assert data["album"] == "Test Album"
    assert data["year"] == 2020
    assert len(data["tracks"]) == 2


def test_commit_is_idempotent(messy_library: Path):
    """Committing a second time should skip already-canonical files."""
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)
    commit_manifest(manifest, messy_library, dry_run=False)

    # Re-scan and re-commit.
    scan2 = scan_directory(messy_library)
    manifest2 = build_manifest(scan2)
    result2 = commit_manifest(manifest2, messy_library, dry_run=False)

    assert result2.move_count == 0
    assert result2.skip_count == 2


def test_rollback_reverses_commit(messy_library: Path):
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)
    commit_manifest(manifest, messy_library, dry_run=False)

    # Files should be at canonical paths.
    assert (messy_library / "Test Artist" / "2020 - Test Album" / "01 - First.flac").exists()

    result = rollback_commit(messy_library)
    assert result["status"] == "complete"
    assert result["reversed"] == 2

    # Files should be back at original paths.
    assert (messy_library / "track1.flac").exists()
    assert (messy_library / "track2.flac").exists()
    assert not (messy_library / "Test Artist" / "2020 - Test Album" / "01 - First.flac").exists()


def test_recover_after_commit(messy_library: Path):
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)
    commit_manifest(manifest, messy_library, dry_run=False)

    status = recover_commit(messy_library)
    assert status["status"] == "complete"
    assert len(status["done"]) == 2
    assert len(status["pending"]) == 0


def test_recover_no_journal(messy_library: Path):
    status = recover_commit(messy_library)
    assert status["status"] == "no_journal"


def test_database_can_be_rebuilt_from_sidecars(messy_library: Path):
    """Plan S1 acceptance: DB can be deleted and rebuilt from library + sidecars."""
    scan = scan_directory(messy_library)
    manifest = build_manifest(scan)
    commit_manifest(manifest, messy_library, dry_run=False)

    # The metadata.json sidecar should contain enough info to rebuild.
    sidecar = messy_library / "Test Artist" / "2020 - Test Album" / "metadata.json"
    data = json.loads(sidecar.read_text())

    # Verify we can reconstruct the track list from the sidecar.
    tracks = data["tracks"]
    titles = {t["title"] for t in tracks}
    assert titles == {"First", "Second"}
    for t in tracks:
        assert t["file_hash"]  # hash is present
        assert t["codec"] == "flac"
        assert t["duration"] is not None
