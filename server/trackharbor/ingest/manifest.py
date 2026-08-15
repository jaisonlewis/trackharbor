"""Import manifest builder.

Takes a :class:`~trackharbor.ingest.scanner.ScanResult` and produces a
structured manifest with proposed canonical paths for each file. The
manifest is the bridge between scanning and committing: the commit
operation reads it to execute moves.

The manifest is also what allows the database to be deleted and rebuilt
from the library plus sidecars (plan S1 acceptance): a ``metadata.json``
sidecar is written per album during commit, containing enough information
to reconstruct the index.
"""

from __future__ import annotations

import contextlib
from pathlib import Path, PurePosixPath
from typing import Any

from .canonical import canonical_relative_path
from .scanner import ScannedFile, ScanResult


def _extract_metadata(file: ScannedFile) -> dict[str, Any]:
    """Extract artist/album/track metadata from ffprobe tags."""
    tags = file.tags
    album_artist = tags.get("album_artist") or None
    artist = tags.get("album_artist") or tags.get("artist") or "Unknown Artist"
    track_artist = tags.get("artist") or None
    album = tags.get("album") or "Unknown Album"
    title = tags.get("title") or Path(file.relative_path).stem
    track_str = tags.get("track", "")
    track_number: int | None = None
    total_tracks: int | None = None
    if track_str:
        # "3" or "3/12"
        parts = track_str.split("/")
        with contextlib.suppress(ValueError):
            track_number = int(parts[0])
        if len(parts) > 1:
            with contextlib.suppress(ValueError):
                total_tracks = int(parts[1])
    disc_str = tags.get("disc", "")
    disc_number: int | None = None
    total_discs: int | None = None
    if disc_str:
        parts = disc_str.split("/")
        with contextlib.suppress(ValueError):
            disc_number = int(parts[0])
        if len(parts) > 1:
            with contextlib.suppress(ValueError):
                total_discs = int(parts[1])
    date_str = tags.get("date", "")
    year: int | None = None
    if date_str:
        with contextlib.suppress(ValueError):
            year = int(date_str.split("-")[0])
    genre = tags.get("genre") or None
    composer = tags.get("composer") or None
    isrc = tags.get("isrc") or None
    label = tags.get("label") or tags.get("publisher") or None
    country = tags.get("country") or None
    language = tags.get("language") or None
    return {
        "artist": artist,
        "album_artist": album_artist,
        "track_artist": track_artist,
        "album": album,
        "title": title,
        "track_number": track_number,
        "total_tracks": total_tracks,
        "disc_number": disc_number,
        "total_discs": total_discs,
        "year": year,
        "genre": genre,
        "composer": composer,
        "isrc": isrc,
        "label": label,
        "country": country,
        "language": language,
    }


def build_manifest(scan: ScanResult) -> dict[str, Any]:
    """Build an import manifest from a scan result.

    Each file entry includes:
      - ``relative_path``: current path relative to music_root
      - ``canonical_path``: proposed canonical path (may equal current)
      - ``file_hash``: SHA-256
      - ``file_size``: bytes
      - ``codec``: audio codec
      - ``duration``: seconds
      - ``tags``: normalised ffprobe tags
      - ``has_embedded_artwork``: bool
      - ``metadata``: extracted artist/album/title/track_number/year
      - ``needs_move``: True if canonical_path != relative_path
    """
    entries: list[dict[str, Any]] = []
    for file in scan.files:
        meta = _extract_metadata(file)
        ext = Path(file.relative_path).suffix.lstrip(".")
        canonical = canonical_relative_path(
            artist=meta["artist"],
            album=meta["album"],
            year=meta["year"],
            track_number=meta["track_number"],
            title=meta["title"],
            extension=ext,
        )
        entries.append(
            {
                "relative_path": file.relative_path,
                "canonical_path": canonical,
                "needs_move": canonical != file.relative_path,
                "file_hash": file.file_hash,
                "file_size": file.file_size,
                "codec": file.codec,
                "sample_rate": file.sample_rate,
                "bit_rate": file.bit_rate,
                "channels": file.channels,
                "bit_depth": file.bit_depth,
                "duration": file.duration,
                "tags": file.tags,
                "has_embedded_artwork": file.has_embedded_artwork,
                "metadata": meta,
                "errors": file.errors,
            }
        )

    # Compilation detection: when multiple files in the same source
    # directory have different per-track artists but the same album title
    # and no explicit album_artist tag, treat them as a compilation.
    # Set artist/album_artist to "Various Artists" so they share one
    # canonical directory and one Album row.
    _detect_compilations(entries)

    return {
        "music_root": scan.music_root,
        "file_count": len(entries),
        "summary": scan.summary,
        "files": entries,
    }


def _detect_compilations(entries: list[dict[str, Any]]) -> None:
    """Detect compilation albums and set their album_artist metadata.

    Groups files by their source directory (parent of ``relative_path``).
    If a group has multiple distinct per-track artists, the same album
    title, and no explicit ``album_artist`` tag, sets ``album_artist``
    in the metadata to ``"Various Artists"`` so they share one Album row
    in the database. The canonical path no longer includes the artist
    directory, so all tracks in the same album naturally land together.
    """
    from collections import defaultdict

    # Group entry indices by (source_dir, album_title).
    groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, entry in enumerate(entries):
        meta = entry["metadata"]
        if meta.get("album_artist"):
            # Already has an explicit album_artist — not a candidate.
            continue
        rel = entry.get("relative_path", "")
        source_dir = str(PurePosixPath(rel).parent) if rel else ""
        album = meta.get("album", "Unknown Album")
        groups[(source_dir, album)].append(i)

    for (_source_dir, _album_title), indices in groups.items():
        if len(indices) < 2:
            continue
        # Check if there are multiple distinct per-track artists.
        track_artists = {
            entries[i]["metadata"].get("track_artist")
            or entries[i]["metadata"].get("artist")
            for i in indices
        }
        track_artists.discard(None)
        if len(track_artists) < 2:
            continue

        # This is a compilation — set album_artist for DB grouping.
        for i in indices:
            meta = entries[i]["metadata"]
            meta["album_artist"] = "Various Artists"
