r"""One-time migration: move files from Artist/Album/ to Album/ structure.

Also updates canonical_path in the database for all audio_files.

Usage:
    cd server
    .\.venv\Scripts\python.exe _migrate_to_album_dirs.py
"""
from __future__ import annotations

import contextlib
import shutil
from pathlib import Path

from trackharbor.config import Settings
from trackharbor.db.models.catalog import AudioFile
from trackharbor.db.session import create_engine, get_session


def main() -> None:
    settings = Settings()
    if not settings.music_root:
        print("ERROR: music_root not configured")
        return

    music_root = Path(settings.music_root)
    engine = create_engine(settings.database_url)

    moved_files = 0
    moved_dirs = 0
    updated_db = 0
    errors: list[str] = []

    with get_session(engine) as session:
        audio_files = session.query(AudioFile).all()
        print(f"Processing {len(audio_files)} audio files...")

        for af in audio_files:
            old_canonical = af.canonical_path or af.relative_path
            old_path = music_root / old_canonical

            # Skip if already in album-only structure (no artist dir).
            if "/" not in old_canonical:
                continue

            # Parse old path: Artist/Album/file.ext
            parts = Path(old_canonical).parts
            if len(parts) < 3:
                continue  # Already flat or unexpected structure

            # The album dir is parts[1], file is parts[2:]
            old_album_dir = parts[1]
            filename = "/".join(parts[2:])

            # New canonical path: Album/file.ext
            new_canonical = f"{old_album_dir}/{filename}"
            new_path = music_root / new_canonical

            # Move the file.
            if old_path.exists():
                new_path.parent.mkdir(parents=True, exist_ok=True)
                if new_path.exists():
                    # Already moved — just remove old if different.
                    if old_path.resolve() != new_path.resolve():
                        with contextlib.suppress(OSError):
                            old_path.unlink()
                else:
                    try:
                        shutil.move(str(old_path), str(new_path))
                        moved_files += 1
                    except OSError as exc:
                        errors.append(f"move {old_canonical}: {exc}")
                        continue

            # Update DB.
            af.canonical_path = new_canonical
            updated_db += 1

        # Move sidecar files (cover.jpg, ALBUM.md, metadata.json, lyrics, lrc).
        print("Moving album directories (sidecars, covers, etc.)...")
        for entry in music_root.iterdir():
            if not entry.is_dir() or entry.name.startswith(".") or entry.name == "_artists":
                continue
            # Check if this is an artist directory (contains album subdirs).
            subdirs = [d for d in entry.iterdir() if d.is_dir()]
            if not subdirs:
                continue

            for album_subdir in subdirs:
                new_album_path = music_root / album_subdir.name
                if new_album_path.exists():
                    # Merge contents.
                    for item in album_subdir.iterdir():
                        dst = new_album_path / item.name
                        if not dst.exists():
                            try:
                                shutil.move(str(item), str(dst))
                            except OSError as exc:
                                errors.append(f"merge {item}: {exc}")
                    with contextlib.suppress(OSError):
                        album_subdir.rmdir()
                else:
                    try:
                        shutil.move(str(album_subdir), str(new_album_path))
                        moved_dirs += 1
                    except OSError as exc:
                        errors.append(f"move dir {album_subdir}: {exc}")

            # Try to remove the now-empty artist directory.
            with contextlib.suppress(OSError):
                entry.rmdir()

        # Also update relative_path for files that were in artist dirs.
        for af in audio_files:
            rel = af.relative_path
            if "/" in rel and not af.relative_path.startswith("_"):
                parts = Path(rel).parts
                if len(parts) >= 3:
                    af.relative_path = f"{parts[1]}/" + "/".join(parts[2:])

        session.commit()

    print("\nMigration complete:")
    print(f"  Files moved: {moved_files}")
    print(f"  Album dirs moved: {moved_dirs}")
    print(f"  DB rows updated: {updated_db}")
    if errors:
        print(f"  Errors ({len(errors)}):")
        for e in errors[:20]:
            print(f"    {e}")


if __name__ == "__main__":
    main()
