"""Tests for sidecar state backup (S9/S12)."""

from __future__ import annotations

import tarfile
from pathlib import Path

import pytest

from trackharbor.analysis.backup import export_sidecars, restore_sidecars


@pytest.fixture()
def library_with_sidecars(tmp_path: Path) -> Path:
    """Create a library with audio + sidecar files."""
    lib = tmp_path / "library"
    artist_dir = lib / "Artist"
    album_dir = artist_dir / "2024 - Album"
    album_dir.mkdir(parents=True)

    # Audio file (should NOT be in sidecar backup).
    (album_dir / "01 - Track.flac").write_bytes(b"audio data")

    # Sidecars (should be in backup).
    (album_dir / "01 - Track.lyrics.json").write_text('{"lines":[]}')
    (album_dir / "01 - Track.lrc").write_text("[00:00.00]lyrics")
    (album_dir / "metadata.json").write_text('{"album":"Test"}')
    (album_dir / "cover.jpg").write_bytes(b"cover image")
    (album_dir / "ALBUM.md").write_text("# Album")
    (artist_dir / "ARTIST.md").write_text("# Artist")

    # Hidden sidecar directory.
    th_dir = album_dir / ".trackharbor"
    th_dir.mkdir()
    (th_dir / "history.json").write_text('{"changes":[]}')

    return lib


class TestSidecarBackup:
    """Tests for sidecar export and restore."""

    def test_export_sidecars_creates_tarball(self, library_with_sidecars: Path, tmp_path: Path) -> None:
        output = tmp_path / "sidecars.tar.gz"
        result = export_sidecars(library_with_sidecars, output)
        assert output.is_file()
        assert result == output.resolve()

    def test_export_excludes_audio_files(self, library_with_sidecars: Path, tmp_path: Path) -> None:
        output = tmp_path / "sidecars.tar.gz"
        export_sidecars(library_with_sidecars, output)
        with tarfile.open(output, "r:gz") as tar:
            names = tar.getnames()
            # Audio files should NOT be in the tarball.
            assert not any(n.endswith(".flac") for n in names)

    def test_export_includes_all_sidecars(self, library_with_sidecars: Path, tmp_path: Path) -> None:
        output = tmp_path / "sidecars.tar.gz"
        export_sidecars(library_with_sidecars, output)
        with tarfile.open(output, "r:gz") as tar:
            names = tar.getnames()
            assert any(".lyrics.json" in n for n in names)
            assert any(".lrc" in n for n in names)
            assert any("metadata.json" in n for n in names)
            assert any("cover.jpg" in n for n in names)
            assert any("ALBUM.md" in n for n in names)
            assert any("ARTIST.md" in n for n in names)
            assert any("history.json" in n for n in names)

    def test_restore_sidecars(self, library_with_sidecars: Path, tmp_path: Path) -> None:
        # Export.
        backup = tmp_path / "sidecars.tar.gz"
        export_sidecars(library_with_sidecars, backup)

        # Restore to a new location.
        target = tmp_path / "restored"
        target.mkdir()
        count = restore_sidecars(backup, target)
        assert count > 0

        # Verify sidecars were restored.
        assert (target / "Artist" / "2024 - Album" / "01 - Track.lyrics.json").is_file()
        assert (target / "Artist" / "2024 - Album" / "metadata.json").is_file()
        assert (target / "Artist" / "2024 - Album" / "cover.jpg").is_file()
        assert (target / "Artist" / "ARTIST.md").is_file()

        # Audio should NOT be restored.
        assert not (target / "Artist" / "2024 - Album" / "01 - Track.flac").exists()

    def test_export_nonexistent_root(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            export_sidecars(tmp_path / "nonexistent", tmp_path / "out.tar.gz")

    def test_restore_nonexistent_backup(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            restore_sidecars(tmp_path / "nonexistent.tar.gz", tmp_path / "target")
