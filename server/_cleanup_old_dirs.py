r"""Cleanup: move remaining sidecar files from Artist/Album/ to Album/ and remove empty artist dirs.

The initial migration moved audio files but left behind sidecar files
(cover.jpg, ALBUM.md, metadata.json, lyrics, lrc) in the old Artist/Album/
structure. This script merges those into the flat Album/ structure.

Usage:
    cd server
    $env:TRACKHARBOR_MUSIC_ROOT = "data\music"
    .\.venv\Scripts\python.exe _cleanup_old_dirs.py
"""
from __future__ import annotations

import contextlib
import shutil
from pathlib import Path

from trackharbor.config import get_settings


def main() -> None:
    settings = get_settings()
    if not settings.music_root:
        print("ERROR: music_root not configured")
        return

    music_root = Path(settings.music_root)
    moved = 0
    removed_dirs = 0
    errors: list[str] = []

    for entry in sorted(music_root.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name.startswith(".") or entry.name == "_artists":
            continue
        # Skip album directories (start with year or are already flat).
        # Check if this is an artist dir (contains subdirectories).
        subdirs = [d for d in entry.iterdir() if d.is_dir()]
        if not subdirs:
            continue

        # This is an artist directory with album subdirs.
        for album_subdir in subdirs:
            new_album_path = music_root / album_subdir.name

            if new_album_path.exists():
                # Merge: move all files from old to new.
                for item in album_subdir.iterdir():
                    dst = new_album_path / item.name
                    if dst.exists():
                        # Skip if already exists (newer copy wins, but
                        # don't overwrite — the flat copy is canonical).
                        continue
                    try:
                        shutil.move(str(item), str(dst))
                        moved += 1
                    except OSError as exc:
                        errors.append(f"move {item} -> {dst}: {exc}")
            else:
                # Move the whole album dir to the root.
                try:
                    shutil.move(str(album_subdir), str(new_album_path))
                    moved += 1
                except OSError as exc:
                    errors.append(f"move dir {album_subdir}: {exc}")

            # Remove the now-empty album subdir.
            with contextlib.suppress(OSError):
                album_subdir.rmdir()

        # Move ARTIST.md to _artists/ if it exists.
        artist_md = entry / "ARTIST.md"
        if artist_md.exists():
            artists_dir = music_root / "_artists" / entry.name
            artists_dir.mkdir(parents=True, exist_ok=True)
            dst = artists_dir / "ARTIST.md"
            if not dst.exists():
                try:
                    shutil.move(str(artist_md), str(dst))
                    moved += 1
                except OSError as exc:
                    errors.append(f"move ARTIST.md: {exc}")

        # Remove the now-empty artist directory.
        try:
            entry.rmdir()
            removed_dirs += 1
        except OSError:
            pass  # Not empty

    print("Cleanup complete:")
    print(f"  Files/dirs moved: {moved}")
    print(f"  Artist dirs removed: {removed_dirs}")
    if errors:
        print(f"  Errors ({len(errors)}):")
        for e in errors[:20]:
            print(f"    {e}")


if __name__ == "__main__":
    main()
