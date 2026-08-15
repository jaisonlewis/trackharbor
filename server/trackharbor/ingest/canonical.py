"""Canonical path generator.

Produces the canonical library layout from plan section S1:

    Music/
    ├── YYYY - Album/
    │   ├── ALBUM.md
    │   ├── metadata.json
    │   ├── cover.jpg
    │   ├── 01 - Track.flac
    │   ├── 01 - Track.lyrics.json
    │   └── 01 - Track.lrc
    └── YYYY - Another Album/
        └── ...

Albums are stored directly under the music root — no artist directory
level. This is because an artist can appear on compilations alongside
other artists, and grouping by artist directory would split compilations
across directories. Artist information is tracked in the database, not
the filesystem.

The generator is pure: it takes metadata and returns a path string. It
never touches the filesystem.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

# Characters that are unsafe in filenames across operating systems.
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Leading/trailing dots and spaces are problematic on Windows.
_TRIM = re.compile(r"^[\s.]+|[\s.]+$")


def sanitise_name(name: str, fallback: str = "Unknown") -> str:
    """Sanitise a metadata value for use as a directory or file name."""
    if not name or not name.strip():
        return fallback
    cleaned = _UNSAFE_CHARS.sub("_", name.strip())
    cleaned = _TRIM.sub("", cleaned)
    # Collapse multiple underscores/spaces.
    cleaned = re.sub(r"_{2,}", "_", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned or fallback


def _track_number_prefix(track_number: int | None, total_digits: int = 2) -> str:
    if track_number is None or track_number < 0:
        return ""
    return f"{track_number:0{total_digits}d}"


def canonical_artist_dir(artist: str) -> str:
    """Return the artist directory name: ``Sanitised Artist``.

    .. deprecated:: Albums are no longer stored under artist directories.
        This function is kept for backward compatibility and migration
        purposes only.
    """
    return sanitise_name(artist, fallback="Unknown Artist")


def canonical_album_dir(album: str, year: int | None) -> str:
    """Return the album directory name: ``YYYY - Sanitised Album``."""
    album_name = sanitise_name(album, fallback="Unknown Album")
    if year is not None and year > 0:
        return f"{year} - {album_name}"
    return album_name


def canonical_track_filename(
    track_number: int | None,
    title: str,
    extension: str,
) -> str:
    """Return the track filename: ``NN - Sanitised Title.ext``.

    The extension should include the leading dot (e.g. ``.flac``) or be
    without it (e.g. ``flac``); both are handled.
    """
    ext = extension.lstrip(".")
    title_clean = sanitise_name(title, fallback="Untitled")
    prefix = _track_number_prefix(track_number)
    if prefix:
        return f"{prefix} - {title_clean}.{ext}"
    return f"{title_clean}.{ext}"


def canonical_relative_path(
    artist: str,
    album: str,
    year: int | None,
    track_number: int | None,
    title: str,
    extension: str,
) -> str:
    """Return the full canonical relative path for a track.

    Example: ``1980 - Closer/04 - Decades.flac``

    The ``artist`` parameter is accepted for API compatibility but is
    no longer used in the path — albums are stored directly under the
    music root.
    """
    album_dir = canonical_album_dir(album, year)
    filename = canonical_track_filename(track_number, title, extension)
    return str(PurePosixPath(album_dir, filename))


def canonical_sidecar_paths(
    canonical_audio_path: str,
) -> dict[str, str]:
    """Return the sidecar paths that accompany a canonical audio file.

    Returns a dict with keys: ``lyrics_json``, ``lyricsfile_yaml``, ``lrc``.
    The ``metadata.json``, ``cover.jpg``, and ``ALBUM.md`` paths are
    album-level and handled by :func:`canonical_album_sidecar_paths`.
    """
    base = canonical_audio_path.rsplit(".", 1)[0]
    return {
        "lyrics_json": f"{base}.lyrics.json",
        "lyricsfile_yaml": f"{base}.lyricsfile.yaml",
        "lrc": f"{base}.lrc",
    }


def canonical_album_sidecar_paths(
    artist: str,
    album: str,
    year: int | None,
) -> dict[str, str]:
    """Return album-level sidecar paths (metadata.json, cover.jpg, ALBUM.md).

    The ``artist`` parameter is accepted for API compatibility but is
    no longer used in the path.
    """
    album_dir = canonical_album_dir(album, year)
    base = str(PurePosixPath(album_dir))
    return {
        "metadata_json": f"{base}/metadata.json",
        "cover_jpg": f"{base}/cover.jpg",
        "album_md": f"{base}/ALBUM.md",
    }


def canonical_artist_sidecar_path(artist: str) -> str:
    """Return the artist-level sidecar path (ARTIST.md).

    Artist bios are stored in a top-level ``_artists/`` directory since
    albums are no longer nested under artist directories.
    """
    artist_dir = canonical_artist_dir(artist)
    return f"_artists/{artist_dir}/ARTIST.md"
