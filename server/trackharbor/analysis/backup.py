"""Database and configuration backup/export (S9).

Provides export and restore of the SQLite database, the server
configuration, and sidecar state so that "Database/config can be
restored" (S9 acceptance) and the library is fully self-describing.

* :func:`export_database` — checkpoint and copy the live SQLite database
  file to a backup path.
* :func:`export_config` — serialise the current :class:`Settings` to JSON.
* :func:`restore_database` — restore a SQLite database from a backup file.
* :func:`export_sidecars` — collect all sidecar files (lyrics, artwork,
  metadata, history, markdown) into a tarball for portable backup.
* :func:`restore_sidecars` — extract a sidecar backup tarball into a
  target library root.
"""

from __future__ import annotations

import json
import os
import shutil
import tarfile
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from ..config import Settings, get_settings
from ..logging import get_logger

log = get_logger("trackharbor.analysis.backup")


def _sqlite_path_from_url(database_url: str) -> Path | None:
    """Return the on-disk path for a ``sqlite:///`` URL, or ``None``."""
    if not database_url.startswith("sqlite:///"):
        return None
    raw = database_url.replace("sqlite:///", "", 1)
    if raw == ":memory:":
        return None
    return Path(raw)


def export_database(engine: Engine, output_path: Path) -> Path:
    """Dump the SQLite database to ``output_path``.

    For a file-backed SQLite source this checkpoints any WAL data and copies
    the database file to ``output_path``. The source engine is **not**
    disposed (it may be the shared application engine). Returns the absolute
    output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    src_url = str(engine.url)
    src_path = _sqlite_path_from_url(src_url)
    if src_path is None or not src_path.is_file():
        raise ValueError("export_database only supports SQLite file-backed databases")

    # Checkpoint WAL (if enabled) so pending writes are flushed to the main
    # database file before copying. This does not dispose the engine.
    with engine.connect() as conn:
        conn.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
        conn.commit()

    shutil.copy2(src_path, output_path)
    log.info("backup.database", output=str(output_path))
    return output_path.resolve()


def export_config(output_path: Path, settings: Settings | None = None) -> Path:
    """Serialise the current settings to a JSON file at ``output_path``."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    s = settings or get_settings()
    data: dict[str, Any] = {}
    for field_name in s.model_fields:
        value = getattr(s, field_name)
        if isinstance(value, Path):
            data[field_name] = str(value)
        else:
            data[field_name] = value
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    log.info("backup.config", output=str(output_path))
    return output_path.resolve()


def restore_database(backup_path: Path, target_database_url: str) -> Path:
    """Restore a SQLite database from ``backup_path`` to ``target_database_url``.

    The target database file is overwritten with the backup contents. Returns
    the absolute path of the restored database file.
    """
    backup_path = Path(backup_path)
    if not backup_path.is_file():
        raise FileNotFoundError(f"backup file not found: {backup_path}")
    target_path = _sqlite_path_from_url(target_database_url)
    if target_path is None:
        raise ValueError("restore_database only supports SQLite file-backed targets")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    # Overwrite the target with the backup file.
    shutil.copy2(backup_path, target_path)
    log.info("restore.database", target=str(target_path), backup=str(backup_path))
    return target_path.resolve()


# --- Sidecar state backup (S9/S12) -----------------------------------------


# Sidecar file patterns to include in backups.
_SIDECAR_SUFFIXES = (
    ".lyrics.json",
    ".lyricsfile.yaml",
    ".lrc",
)
_SIDECAR_FILENAMES = {
    "metadata.json",
    "history.json",
    "ALBUM.md",
    "ARTIST.md",
    "cover.jpg",
    "cover.png",
}
# Hidden sidecar directory name.
_SIDECAR_DIR = ".trackharbor"


def _is_sidecar(path: Path) -> bool:
    """Return True if a file is a sidecar that should be backed up."""
    name = path.name
    if name in _SIDECAR_FILENAMES:
        return True
    for suffix in _SIDECAR_SUFFIXES:
        if name.endswith(suffix):
            return True
    # Include .trackharbor/ directory contents.
    return _SIDECAR_DIR in path.parts


def export_sidecars(
    music_root: Path,
    output_path: Path,
) -> Path:
    """Collect all sidecar files from the library into a tarball.

    Walks the canonical library root and creates a gzipped tar archive
    containing every sidecar file (lyrics, artwork, metadata, history,
    markdown). Audio files are NOT included — only the sidecar state.

    This enables:
    - Portable backup of library metadata without duplicating audio.
    - Replication of sidecar state to a remote host.
    - Database rebuild from filesystem (plan rule 0.1.1).

    Returns the absolute path of the created tarball.
    """
    music_root = Path(music_root)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not music_root.is_dir():
        raise FileNotFoundError(f"music_root not found: {music_root}")

    sidecar_count = 0
    with tarfile.open(output_path, "w:gz") as tar:
        for root, _dirs, filenames in os.walk(music_root):
            root_path = Path(root)
            for filename in filenames:
                filepath = root_path / filename
                if _is_sidecar(filepath):
                    arcname = filepath.relative_to(music_root).as_posix()
                    tar.add(filepath, arcname=arcname)
                    sidecar_count += 1

    log.info("backup.sidecars", output=str(output_path), files=sidecar_count)
    return output_path.resolve()


def restore_sidecars(
    backup_path: Path,
    target_root: Path,
) -> int:
    """Extract a sidecar backup tarball into a target library root.

    Extracts all sidecar files from the tarball into the target root,
    preserving the directory structure. Existing sidecar files are
    overwritten.

    Returns the number of files restored.
    """
    backup_path = Path(backup_path)
    target_root = Path(target_root)

    if not backup_path.is_file():
        raise FileNotFoundError(f"sidecar backup not found: {backup_path}")

    target_root.mkdir(parents=True, exist_ok=True)

    count = 0
    with tarfile.open(backup_path, "r:gz") as tar:
        for member in tar.getmembers():
            if member.isdir():
                continue
            # Extract to target root, preserving relative path.
            target_path = target_root / member.name
            target_path.parent.mkdir(parents=True, exist_ok=True)
            src = tar.extractfile(member)
            if src is not None:
                with target_path.open("wb") as dst:
                    dst.write(src.read())
                count += 1
                src.close()

    log.info("restore.sidecars", target=str(target_root), files=count)
    return count


def export_all(
    engine: Engine,
    music_root: Path,
    output_dir: Path,
    settings: Settings | None = None,
) -> dict[str, str]:
    """Export database, config, and sidecars to a directory.

    Creates three files in ``output_dir``:
    - ``database.sqlite`` — the SQLite database backup.
    - ``config.json`` — the server configuration.
    - ``sidecars.tar.gz`` — all sidecar files.

    Returns a dict mapping component names to their output paths.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    db_path = export_database(engine, output_dir / "database.sqlite")
    config_path = export_config(output_dir / "config.json", settings)
    sidecar_path = export_sidecars(music_root, output_dir / "sidecars.tar.gz")

    log.info("backup.all", directory=str(output_dir))
    return {
        "database": str(db_path),
        "config": str(config_path),
        "sidecars": str(sidecar_path),
    }
