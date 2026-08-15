"""Tests for Phase 12 replication: manifest, conflicts, backends, source selection."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from trackharbor.providers.replication import ReplicationManifest
from trackharbor.replication.backends import (
    LocalCopyBackend,
    RsyncBackend,
    S3Backend,
    SftpBackend,
    SourceCandidate,
    build_manifest,
    detect_conflicts,
    select_best_source,
    select_sources_for_files,
)


@pytest.fixture()
def sample_library(tmp_path: Path) -> Path:
    """Create a sample canonical library with audio + sidecars."""
    lib = tmp_path / "library"
    artist_dir = lib / "Test Artist"
    album_dir = artist_dir / "2024 - Test Album"
    album_dir.mkdir(parents=True)

    # Audio file.
    audio = album_dir / "01 - Test Track.flac"
    audio.write_bytes(b"fake audio data")

    # Sidecars.
    (album_dir / "01 - Test Track.lyrics.json").write_text('{"lines":[]}')
    (album_dir / "01 - Test Track.lrc").write_text("[00:00.00]Test lyrics")
    (album_dir / "metadata.json").write_text('{"album":"Test"}')
    (album_dir / "cover.jpg").write_bytes(b"fake cover")
    (album_dir / "ALBUM.md").write_text("# Test Album")
    (artist_dir / "ARTIST.md").write_text("# Test Artist")

    # Hidden sidecar directory.
    th_dir = album_dir / ".trackharbor"
    th_dir.mkdir()
    (th_dir / "history.json").write_text('{"changes":[]}')

    return lib


@pytest.fixture()
def target_library(tmp_path: Path) -> Path:
    """Create an empty target library root."""
    target = tmp_path / "target"
    target.mkdir()
    return target


# --- Manifest generation ---


class TestManifestGeneration:
    """Tests for manifest generation."""

    def test_build_manifest_includes_audio(self, sample_library: Path) -> None:
        manifest = build_manifest("host-a", "host-b", sample_library)
        paths = [f["path"] for f in manifest.files]
        assert any("01 - Test Track.flac" in p for p in paths)

    def test_build_manifest_includes_sidecars(self, sample_library: Path) -> None:
        manifest = build_manifest("host-a", "host-b", sample_library)
        paths = [f["path"] for f in manifest.files]
        assert any(".lyrics.json" in p for p in paths)
        assert any(".lrc" in p for p in paths)
        assert any("metadata.json" in p for p in paths)
        assert any("cover.jpg" in p for p in paths)
        assert any("ALBUM.md" in p for p in paths)
        assert any("ARTIST.md" in p for p in paths)

    def test_build_manifest_includes_history(self, sample_library: Path) -> None:
        manifest = build_manifest("host-a", "host-b", sample_library)
        paths = [f["path"] for f in manifest.files]
        assert any("history.json" in p for p in paths)

    def test_manifest_entries_have_hash(self, sample_library: Path) -> None:
        manifest = build_manifest("host-a", "host-b", sample_library)
        for entry in manifest.files:
            assert len(entry["sha256"]) == 64
            assert entry["size"] > 0
            assert entry["mtime"] > 0

    def test_manifest_has_id(self, sample_library: Path) -> None:
        manifest = build_manifest("host-a", "host-b", sample_library)
        assert len(manifest.manifest_id) > 0
        assert manifest.source_host_id == "host-a"
        assert manifest.target_host_id == "host-b"

    def test_manifest_is_deterministic_in_content(self, sample_library: Path) -> None:
        m1 = build_manifest("host-a", "host-b", sample_library)
        m2 = build_manifest("host-a", "host-b", sample_library)
        # File content should be the same (hashes match).
        assert len(m1.files) == len(m2.files)
        for f1, f2 in zip(m1.files, m2.files):
            assert f1["sha256"] == f2["sha256"]
            assert f1["path"] == f2["path"]

    def test_build_manifest_nonexistent_root(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            build_manifest("a", "b", tmp_path / "nonexistent")


# --- Conflict detection ---


class TestConflictDetection:
    """Tests for conflict detection."""

    def test_no_conflicts_on_identical_target(self, sample_library: Path, target_library: Path) -> None:
        # Copy all files to target.
        import shutil

        for item in sample_library.iterdir():
            if item.is_dir():
                shutil.copytree(item, target_library / item.name)
            else:
                shutil.copy2(item, target_library / item.name)

        manifest = build_manifest("a", "b", sample_library)
        conflicts = detect_conflicts(manifest, target_library)
        assert conflicts == []

    def test_missing_files_detected(self, sample_library: Path, target_library: Path) -> None:
        manifest = build_manifest("a", "b", sample_library)
        conflicts = detect_conflicts(manifest, target_library)
        missing = [c for c in conflicts if c["conflict_type"] == "missing"]
        assert len(missing) > 0

    def test_modified_file_detected(self, sample_library: Path, target_library: Path) -> None:
        import shutil

        # Copy one file but modify it.
        audio_src = sample_library / "Test Artist" / "2024 - Test Album" / "01 - Test Track.flac"
        audio_dst = target_library / "Test Artist" / "2024 - Test Album" / "01 - Test Track.flac"
        audio_dst.parent.mkdir(parents=True)
        shutil.copy2(audio_src, audio_dst)
        audio_dst.write_bytes(b"modified audio data")

        manifest = build_manifest("a", "b", sample_library)
        conflicts = detect_conflicts(manifest, target_library)
        modified = [c for c in conflicts if c["conflict_type"] == "modified"]
        assert len(modified) == 1
        assert modified[0]["path"].endswith("01 - Test Track.flac")

    def test_extra_files_detected(self, sample_library: Path, target_library: Path) -> None:
        # Add an extra file to target.
        extra = target_library / "extra.flac"
        extra.write_bytes(b"extra file")

        manifest = build_manifest("a", "b", sample_library)
        conflicts = detect_conflicts(manifest, target_library)
        extra_conflicts = [c for c in conflicts if c["conflict_type"] == "extra"]
        assert len(extra_conflicts) >= 1


# --- Source selection ---


class TestSourceSelection:
    """Tests for nearest/best-copy source selection."""

    def test_select_best_source_lowest_latency(self) -> None:
        candidates = [
            SourceCandidate(host_id="a", latency_ms=100, bandwidth_mbps=10),
            SourceCandidate(host_id="b", latency_ms=50, bandwidth_mbps=10),
            SourceCandidate(host_id="c", latency_ms=200, bandwidth_mbps=10),
        ]
        best = select_best_source(candidates)
        assert best is not None
        assert best.host_id == "b"

    def test_select_best_source_priority_overrides(self) -> None:
        candidates = [
            SourceCandidate(host_id="a", latency_ms=10, priority=5),
            SourceCandidate(host_id="b", latency_ms=100, priority=1),
        ]
        best = select_best_source(candidates)
        assert best is not None
        assert best.host_id == "b"

    def test_select_best_source_skips_unavailable(self) -> None:
        candidates = [
            SourceCandidate(host_id="a", latency_ms=10, available=False),
            SourceCandidate(host_id="b", latency_ms=100, available=True),
        ]
        best = select_best_source(candidates)
        assert best is not None
        assert best.host_id == "b"

    def test_select_best_source_no_available(self) -> None:
        candidates = [
            SourceCandidate(host_id="a", available=False),
            SourceCandidate(host_id="b", available=False),
        ]
        best = select_best_source(candidates)
        assert best is None

    def test_select_best_source_bandwidth_tiebreaker(self) -> None:
        candidates = [
            SourceCandidate(host_id="a", latency_ms=50, bandwidth_mbps=5),
            SourceCandidate(host_id="b", latency_ms=50, bandwidth_mbps=20),
        ]
        best = select_best_source(candidates)
        assert best is not None
        assert best.host_id == "b"

    def test_select_sources_for_files(self) -> None:
        sources = {
            "track1.flac": [
                SourceCandidate(host_id="a", latency_ms=10),
                SourceCandidate(host_id="b", latency_ms=50),
            ],
            "track2.flac": [
                SourceCandidate(host_id="c", latency_ms=20),
            ],
        }
        result = select_sources_for_files(["track1.flac", "track2.flac", "track3.flac"], sources)
        assert result["track1.flac"] is not None
        assert result["track1.flac"].host_id == "a"
        assert result["track2.flac"] is not None
        assert result["track2.flac"].host_id == "c"
        assert result["track3.flac"] is None


# --- Backends ---


class TestLocalCopyBackend:
    """Tests for the local copy backend."""

    def test_name(self) -> None:
        assert LocalCopyBackend().name == "local-copy"

    def test_build_manifest(self, sample_library: Path) -> None:
        backend = LocalCopyBackend()
        manifest = backend.build_manifest("a", "b", sample_library)
        assert len(manifest.files) > 0

    def test_transfer_copies_files(self, sample_library: Path, target_library: Path) -> None:
        backend = LocalCopyBackend()
        manifest = backend.build_manifest("a", "b", sample_library)
        manifest._source_root = sample_library  # type: ignore[attr-defined]
        result = backend.transfer(manifest, target_library)
        assert result.success
        assert result.files_transferred > 0

        # Verify files were copied.
        copied_audio = target_library / "Test Artist" / "2024 - Test Album" / "01 - Test Track.flac"
        assert copied_audio.is_file()

    def test_transfer_skips_identical(self, sample_library: Path, target_library: Path) -> None:
        import shutil

        # Pre-copy all files.
        shutil.copytree(sample_library, target_library, dirs_exist_ok=True)

        backend = LocalCopyBackend()
        manifest = backend.build_manifest("a", "b", sample_library)
        manifest._source_root = sample_library  # type: ignore[attr-defined]
        result = backend.transfer(manifest, target_library)
        assert result.files_skipped > 0
        assert result.files_transferred == 0


class TestRsyncBackend:
    """Tests for the rsync backend."""

    def test_name(self) -> None:
        assert RsyncBackend().name == "rsync"


class TestSftpBackend:
    """Tests for the SFTP backend."""

    def test_name(self) -> None:
        assert SftpBackend(remote_host="example.com").name == "sftp"


class TestS3Backend:
    """Tests for the S3 backend."""

    def test_name(self) -> None:
        assert S3Backend(bucket="test").name == "s3"
