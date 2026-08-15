"""Parallel auto-import pipeline.

Scans an external directory in parallel (ThreadPoolExecutor), and for each
file: hashes it, inspects it with ffprobe, copies it to the library root
at its canonical path, and indexes it into the library DB.

Files become available in the library as they are processed — the user can
browse and play music while the scan continues.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from ..db.session import get_session
from ..ingest.canonical import (
    canonical_album_dir,
    canonical_artist_sidecar_path,
    canonical_relative_path,
)
from ..ingest.commit import _safe_copy, _write_journal_entry
from ..ingest.ffprobe import FFprobeError, inspect_file
from ..ingest.hashing import sha256_file
from ..ingest.manifest import _extract_metadata
from ..ingest.scanner import is_supported_audio
from ..logging import get_logger

log = get_logger("trackharbor.ingest.auto_import")


def _copy_local_folder_artwork(src_path: Path, dst_cover: Path) -> bool:
    """Check the source folder for existing artwork files and copy to cover.jpg.

    Looks for cover.jpg, folder.jpg, album.jpg, front.jpg, etc. in the same
    directory as the source audio file. Per plan rule 0.1.2, local artwork is
    preserved and takes priority over downloaded artwork.
    Returns True if a cover was copied, False otherwise.
    """
    from ..artwork.local import ARTWORK_EXTENSIONS, ARTWORK_FILENAMES

    if dst_cover.exists():
        return False

    src_dir = src_path.parent
    if not src_dir.is_dir():
        return False

    # Search for artwork files in priority order.
    priority_stems = ["cover", "folder", "front", "album", "albumart", "cover_front"]
    for stem in priority_stems:
        for ext in ARTWORK_EXTENSIONS:
            candidate = src_dir / f"{stem}.{ext}"
            if candidate.exists() and candidate.is_file():
                try:
                    import shutil

                    dst_cover.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(str(candidate), str(dst_cover))
                    log.info(
                        "auto_import.local_artwork_copied",
                        src=str(candidate),
                        dst=str(dst_cover),
                    )
                    return True
                except OSError as exc:
                    log.warning(
                        "auto_import.local_artwork_copy_error",
                        src=str(candidate),
                        error=str(exc),
                    )
                    return False

    # Also check any other recognised artwork filename not in the priority list.
    for path in sorted(src_dir.iterdir()):
        if not path.is_file():
            continue
        file_stem = path.stem.lower()
        file_ext = path.suffix.lower().lstrip(".")
        if file_ext in ARTWORK_EXTENSIONS and file_stem in ARTWORK_FILENAMES:
            try:
                import shutil

                dst_cover.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(path), str(dst_cover))
                log.info(
                    "auto_import.local_artwork_copied",
                    src=str(path),
                    dst=str(dst_cover),
                )
                return True
            except OSError as exc:
                log.warning(
                    "auto_import.local_artwork_copy_error",
                    src=str(path),
                    error=str(exc),
                )
                return False

    return False


def _extract_embedded_artwork(src_path: Path, dst_cover: Path) -> bool:
    """Extract embedded artwork from an audio file to cover.jpg.

    Uses ffmpeg to extract the first attached picture stream. Returns
    True if artwork was extracted, False otherwise.
    """
    if dst_cover.exists():
        return False  # Don't overwrite existing artwork.
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-v", "quiet",
            "-i", str(src_path),
            "-map", "0:v:0",
            "-an",
            "-vcodec", "copy",
            "-f", "image2",
            str(dst_cover),
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=15)
        return result.returncode == 0 and dst_cover.exists()
    except (subprocess.TimeoutExpired, OSError):
        return False


def _write_lyrics_sidecars(
    library_root: Path,
    canonical_audio_path: str,
    tags: dict[str, Any],
    meta: dict[str, Any],
) -> list[str]:
    """Write .lyrics.json, .lyricsfile.yaml and .lrc sidecars if lyrics tags are present.

    Returns a list of sidecar relative paths that were written.
    """
    written: list[str] = []
    base = canonical_audio_path.rsplit(".", 1)[0]
    lyrics_json_path = library_root / f"{base}.lyrics.json"
    lyricsfile_path = library_root / f"{base}.lyricsfile.yaml"
    lrc_path = library_root / f"{base}.lrc"

    # Check for lyrics in tags (common tag keys: lyrics, unsyncedlyrics, lyrics-xxx).
    raw_lyrics = tags.get("lyrics") or tags.get("unsyncedlyrics") or tags.get("lyrics-eng") or ""

    if not raw_lyrics:
        return written

    lyric_lines = raw_lyrics.strip().split("\n")

    # Write canonical .lyrics.json (schema: trackharbor.lyrics/1).
    if not lyrics_json_path.exists():
        lyrics_data = {
            "schema": "trackharbor.lyrics/1",
            "language": meta.get("language") or "und",
            "sync": "plain",
            "source": {"origin": "embedded", "tag": "lyrics"},
            "locked_by_user": False,
            "lines": [{"text": line} for line in lyric_lines],
        }
        lyrics_json_path.parent.mkdir(parents=True, exist_ok=True)
        lyrics_json_path.write_text(
            json.dumps(lyrics_data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(f"{base}.lyrics.json")

    # Write .lyricsfile.yaml (Lyricsfile 1.0 — preferred rich master per §5.1).
    if not lyricsfile_path.exists():
        import yaml

        lyricsfile_data = {
            "version": "1.0",
            "metadata": {
                "title": meta.get("title", ""),
                "artist": meta.get("artist", ""),
                "language": meta.get("language") or "und",
            },
            "plain": raw_lyrics.strip() + "\n",
        }
        lyricsfile_path.parent.mkdir(parents=True, exist_ok=True)
        lyricsfile_path.write_text(
            yaml.safe_dump(
                lyricsfile_data,
                sort_keys=False,
                allow_unicode=True,
                default_flow_style=False,
                width=100,
            ),
            encoding="utf-8",
        )
        written.append(f"{base}.lyricsfile.yaml")

    # Write .lrc (plain lyrics with placeholder timestamps).
    if not lrc_path.exists():
        lrc_lines = []
        for i, line in enumerate(lyric_lines):
            # Plain lyrics: use [00:00.00] placeholder timestamps.
            mm = i // 60
            ss = i % 60
            lrc_lines.append(f"[{mm:02d}:{ss:02d}.00]{line}")
        lrc_path.parent.mkdir(parents=True, exist_ok=True)
        lrc_path.write_text("\n".join(lrc_lines) + "\n", encoding="utf-8")
        written.append(f"{base}.lrc")

    return written


def _fetch_lyrics_from_lrclib(
    library_root: Path,
    canonical_audio_path: str,
    meta: dict[str, Any],
    duration: float | None,
) -> list[str]:
    """Fetch lyrics from LRCLIB and write sidecars.

    Called when no embedded lyrics were found in the file tags. Searches
    LRCLIB for a best match and, if found, writes ``.lyrics.json``,
    ``.lyricsfile.yaml`` and ``.lrc`` sidecars using the fetched lyrics.

    Returns a list of sidecar relative paths that were written.
    """
    from ..lyrics import lrclib

    written: list[str] = []
    artist = meta.get("artist") or ""
    title = meta.get("title") or ""
    if not artist or not title:
        return written

    album = meta.get("album")
    try:
        lyrics = lrclib.get_best_match(artist, title, album=album, duration=duration)
    except Exception as exc:
        log.warning(
            "auto_import.lrclib_fetch_error",
            path=canonical_audio_path,
            error=str(exc),
        )
        return written

    if lyrics is None:
        return written

    base = canonical_audio_path.rsplit(".", 1)[0]
    lyrics_json_path = library_root / f"{base}.lyrics.json"
    lyricsfile_path = library_root / f"{base}.lyricsfile.yaml"
    lrc_path = library_root / f"{base}.lrc"

    # Write canonical .lyrics.json (schema: trackharbor.lyrics/1, source: lrclib).
    if not lyrics_json_path.exists():
        lyrics_json_path.parent.mkdir(parents=True, exist_ok=True)
        lyrics_json_path.write_text(
            json.dumps(lyrics.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(f"{base}.lyrics.json")

    # Write .lyricsfile.yaml (Lyricsfile 1.0 — preferred rich master per §5.1).
    if not lyricsfile_path.exists():
        import yaml

        lyricsfile_data = {
            "version": "1.0",
            "metadata": {
                "title": lyrics.title or title,
                "artist": lyrics.artist or artist,
                "language": meta.get("language") or "und",
            },
            "plain": "\n".join(line.text for line in lyrics.lines) + "\n",
        }
        lyricsfile_path.parent.mkdir(parents=True, exist_ok=True)
        lyricsfile_path.write_text(
            yaml.safe_dump(
                lyricsfile_data,
                sort_keys=False,
                allow_unicode=True,
                default_flow_style=False,
                width=100,
            ),
            encoding="utf-8",
        )
        written.append(f"{base}.lyricsfile.yaml")

    # Write .lrc (synced or plain, depending on the LRCLIB match).
    if not lrc_path.exists():
        lrc_path.parent.mkdir(parents=True, exist_ok=True)
        lrc_path.write_text(lrclib.to_lrc(lyrics), encoding="utf-8")
        written.append(f"{base}.lrc")

    return written


def _fetch_artwork_from_coverart(
    library_root: Path,
    meta: dict[str, Any],
    tags: dict[str, Any],
    cover_path: Path,
) -> bool:
    """Fetch artwork from the Cover Art Archive and save as cover.jpg.

    Checks the file tags for a MusicBrainz release ID; if absent, searches
    MusicBrainz by artist/title/album. Uses the release ID to fetch the
    front cover URL from the Cover Art Archive, then downloads it.

    Returns True if artwork was fetched and saved, False otherwise.
    """
    from ..artwork import coverart
    from ..metadata import musicbrainz

    # 1. Check tags for a MusicBrainz release ID (common tag key variants).
    mb_release_id = (
        tags.get("musicbrainz_release_id")
        or tags.get("musicbrainz_albumid")
        or tags.get("musicbrainz album id")
    )

    # 2. If no MB release ID in tags, search MusicBrainz best-effort.
    if not mb_release_id:
        artist = meta.get("artist") or ""
        title = meta.get("title") or ""
        album = meta.get("album")
        if not artist or not title:
            return False
        try:
            results = musicbrainz.search_recordings(title, artist=artist, release=album)
            if results:
                mb_release_id = results[0].release_id
        except Exception as exc:
            log.warning("auto_import.musicbrainz_search_error", error=str(exc))
            return False

    if not mb_release_id:
        return False

    # 3. Get the front cover URL from the Cover Art Archive.
    try:
        cover_url = coverart.get_front_cover_url(mb_release_id)
    except Exception as exc:
        log.warning("auto_import.coverart_fetch_error", error=str(exc))
        return False

    if not cover_url:
        return False

    # 4. Download the image and save as cover.jpg.
    try:
        resp = httpx.get(cover_url, follow_redirects=True, timeout=15.0)
        resp.raise_for_status()
        cover_path.parent.mkdir(parents=True, exist_ok=True)
        cover_path.write_bytes(resp.content)
        return True
    except Exception as exc:
        log.warning("auto_import.coverart_download_error", error=str(exc))
        return False


def _write_artist_md(library_root: Path, artist_name: str) -> str | None:
    """Write an ARTIST.md stub if it doesn't exist.

    Artist bios are stored under ``_artists/`` since albums are no longer
    nested under artist directories.

    Returns the relative path of the written file, or None if skipped.
    """
    rel = canonical_artist_sidecar_path(artist_name)
    md_path = library_root / rel
    if md_path.exists():
        return None
    content = f"# {artist_name}\n\nArtist information page for TrackHarbor.\n\n"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(content, encoding="utf-8")
    return rel


def _write_album_md(
    library_root: Path,
    artist_name: str,
    album_title: str,
    year: int | None,
) -> str | None:
    """Write an ALBUM.md stub if it doesn't exist.

    Returns the relative path of the written file, or None if skipped.
    """
    album_dir = canonical_album_dir(album_title, year)
    md_path = library_root / album_dir / "ALBUM.md"
    if md_path.exists():
        return None
    year_str = f" ({year})" if year else ""
    content = f"# {album_title}{year_str}\n\nAlbum information page for TrackHarbor.\n\n"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(content, encoding="utf-8")
    return f"{album_dir}/ALBUM.md"


def _process_single_file(
    src_path: Path,
    source_root: Path,
    library_root: Path,
) -> dict[str, Any]:
    """Process a single file: hash, ffprobe, copy to library.

    Returns a manifest entry dict (same shape as build_manifest entries).
    """
    rel = src_path.relative_to(source_root).as_posix()
    file_hash = sha256_file(src_path)
    file_size = src_path.stat().st_size

    probe: dict[str, Any] = {}
    errors: list[str] = []
    try:
        probe = inspect_file(src_path)
    except FFprobeError as exc:
        errors.append(str(exc))

    # Build a ScannedFile-like object for _extract_metadata.
    from ..ingest.scanner import ScannedFile

    scanned = ScannedFile(
        relative_path=rel,
        absolute_path=str(src_path),
        file_hash=file_hash,
        file_size=file_size,
        codec=probe.get("codec"),
        sample_rate=probe.get("sample_rate"),
        bit_rate=probe.get("bit_rate"),
        channels=probe.get("channels"),
        bit_depth=probe.get("bit_depth"),
        duration=probe.get("duration"),
        tags=probe.get("tags", {}),
        has_embedded_artwork=probe.get("has_embedded_artwork", False),
        format=probe.get("format"),
        errors=errors,
    )
    meta = _extract_metadata(scanned)
    ext = src_path.suffix.lstrip(".")
    canonical = canonical_relative_path(
        artist=meta["artist"],
        album=meta["album"],
        year=meta["year"],
        track_number=meta["track_number"],
        title=meta["title"],
        extension=ext,
    )

    # Copy to library root.
    dst_path = library_root / canonical
    copied = False
    skip_reason = None
    try:
        if dst_path.resolve() == src_path.resolve():
            skip_reason = "already in library"
        elif dst_path.exists():
            skip_reason = "destination exists"
        else:
            _safe_copy(src_path, dst_path)
            copied = True
    except Exception as exc:
        errors.append(f"copy failed: {exc}")

    return {
        "relative_path": rel,
        "canonical_path": canonical,
        "needs_move": canonical != rel,
        "file_hash": file_hash,
        "file_size": file_size,
        "codec": probe.get("codec"),
        "sample_rate": probe.get("sample_rate"),
        "bit_rate": probe.get("bit_rate"),
        "channels": probe.get("channels"),
        "bit_depth": probe.get("bit_depth"),
        "duration": probe.get("duration"),
        "tags": probe.get("tags", {}),
        "has_embedded_artwork": probe.get("has_embedded_artwork", False),
        "metadata": meta,
        "errors": errors,
        "copied": copied,
        "skip_reason": skip_reason,
        "src_path": str(src_path),
    }


def _index_single_file(engine: Engine, entry: dict[str, Any]) -> int | None:
    """Index a single file entry into the library DB. Returns audio_file_id or None."""
    from ..db.models.catalog import Album, Artist, AudioFile, Track

    meta = entry.get("metadata", {})
    artist_name = meta.get("artist") or "Unknown Artist"
    album_title = meta.get("album") or "Unknown Album"
    year = meta.get("year")
    genre = meta.get("genre")
    album_artist = meta.get("album_artist")
    total_tracks = meta.get("total_tracks")
    total_discs = meta.get("total_discs")
    track_title = meta.get("title") or entry.get("relative_path", "Unknown")
    track_number = meta.get("track_number")
    disc_number = meta.get("disc_number", 1)

    with get_session(engine) as session:
        # Per-track artist (the performer of this specific track).
        artist = session.query(Artist).filter_by(name=artist_name).first()
        if artist is None:
            artist = Artist(name=artist_name)
            session.add(artist)
            session.flush()

        # Album grouping: use album_artist when present (e.g. "Various Artists"
        # for compilations like Billboard Top 100) so that multi-artist
        # compilations are grouped as a single album, not split per track
        # artist. Falls back to the per-track artist for normal albums.
        grouping_artist_name = album_artist or artist_name
        grouping_artist = session.query(Artist).filter_by(name=grouping_artist_name).first()
        if grouping_artist is None:
            grouping_artist = Artist(name=grouping_artist_name)
            session.add(grouping_artist)
            session.flush()

        album = session.query(Album).filter_by(
            artist_id=grouping_artist.id, title=album_title
        ).first()
        if album is None:
            album = Album(
                artist_id=grouping_artist.id,
                title=album_title,
                year=year,
                genre=genre,
                album_artist=album_artist or artist_name,
                total_tracks=total_tracks,
                total_discs=total_discs,
            )
            session.add(album)
            session.flush()
        else:
            if album.year is None and year is not None:
                album.year = year
            if album.genre is None and genre is not None:
                album.genre = genre
            if album.album_artist is None and album_artist:
                album.album_artist = album_artist

        track = session.query(Track).filter_by(album_id=album.id, title=track_title).first()
        if track is None:
            track = Track(
                album_id=album.id,
                title=track_title,
                track_number=track_number,
                disc_number=disc_number,
                duration_seconds=entry.get("duration"),
                genre=genre,
            )
            session.add(track)
            session.flush()
        elif track.genre is None and genre is not None:
            track.genre = genre

        canonical_path = entry.get("canonical_path") or entry.get("relative_path")
        audio_file = session.query(AudioFile).filter_by(canonical_path=canonical_path).first()
        if audio_file is None:
            audio_file = AudioFile(
                track_id=track.id,
                relative_path=entry.get("relative_path", canonical_path),
                canonical_path=canonical_path,
                file_hash=entry["file_hash"],
                file_size=entry.get("file_size", 0),
                codec=entry.get("codec"),
                sample_rate=entry.get("sample_rate"),
                bit_rate=entry.get("bit_rate"),
                channels=entry.get("channels"),
                bit_depth=entry.get("bit_depth"),
                tags=meta,
                has_embedded_artwork=entry.get("has_embedded_artwork", False),
            )
            session.add(audio_file)
            session.flush()
            session.commit()
            return audio_file.id
        else:
            audio_file.track_id = track.id
            audio_file.file_hash = entry["file_hash"]
            audio_file.file_size = entry.get("file_size", 0)
            audio_file.codec = entry.get("codec")
            audio_file.sample_rate = entry.get("sample_rate")
            audio_file.bit_rate = entry.get("bit_rate")
            audio_file.channels = entry.get("channels")
            audio_file.bit_depth = entry.get("bit_depth")
            audio_file.tags = meta
            audio_file.has_embedded_artwork = entry.get("has_embedded_artwork", False)
            session.commit()
            return audio_file.id


def _run_auto_analysis(engine: Engine, audio_file_id: int) -> None:
    """Run audio analysis on a freshly imported file.

    Per plan S10/Phase 8: BPM, key, loudness, mood probabilities, valence,
    arousal, danceability, party score, and style probabilities are extracted
    automatically during import so the data is immediately available for
    Library Radio, mood search, and discovery.

    Uses the FFmpegAnalysisProvider (deterministic, offline, no ML models
    required). The provider is optional per the plan — if ffmpeg is not
    available, analysis silently degrades to defaults without failing import.
    """
    from ..analysis.analysis_provider import analyze_track
    from ..analysis.ffmpeg_provider import FFmpegAnalysisProvider

    provider = FFmpegAnalysisProvider()
    analyze_track(engine, audio_file_id, provider)


def _write_album_sidecar(library_root: Path, entry: dict[str, Any]) -> None:
    """Write or update the metadata.json sidecar for a file's album.

    Merges with an existing sidecar if present (adds/replaces the track
    entry for this file). This ensures the sidecar always contains the
    full track list for the album, so rebuild_from_sidecars works.
    """
    meta = entry["metadata"]
    album_dir = canonical_album_dir(meta["album"], meta["year"])
    album_path = library_root / album_dir
    sidecar = album_path / "metadata.json"

    # Load existing sidecar or create new one.
    sidecar_data: dict[str, Any]
    if sidecar.exists():
        try:
            sidecar_data = json.loads(sidecar.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            sidecar_data = {}
    else:
        sidecar_data = {}

    # Ensure top-level fields.
    sidecar_data["schema"] = "trackharbor.album_metadata/1"
    sidecar_data["artist"] = meta["artist"]
    sidecar_data["album"] = meta["album"]
    sidecar_data["year"] = meta["year"]
    if meta.get("genre"):
        sidecar_data["genre"] = meta["genre"]
    if meta.get("album_artist"):
        sidecar_data["album_artist"] = meta["album_artist"]
    if meta.get("total_tracks"):
        sidecar_data["total_tracks"] = meta["total_tracks"]
    if meta.get("total_discs"):
        sidecar_data["total_discs"] = meta["total_discs"]

    # Ensure tracks list exists.
    tracks: list[dict[str, Any]] = sidecar_data.get("tracks", [])

    # Find and replace existing track with same canonical_path, or append.
    canonical = entry["canonical_path"]
    track_entry = {
        "canonical_path": canonical,
        "file_hash": entry["file_hash"],
        "codec": entry.get("codec"),
        "duration": entry.get("duration"),
        "title": meta["title"],
        "track_number": meta.get("track_number"),
        "genre": meta.get("genre"),
        "track_artist": meta.get("track_artist"),
        "composer": meta.get("composer"),
        "isrc": meta.get("isrc"),
    }
    found = False
    for i, t in enumerate(tracks):
        if t.get("canonical_path") == canonical:
            tracks[i] = track_entry
            found = True
            break
    if not found:
        tracks.append(track_entry)
    sidecar_data["tracks"] = tracks

    album_path.mkdir(parents=True, exist_ok=True)
    with sidecar.open("w", encoding="utf-8") as f:
        json.dump(sidecar_data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def run_auto_import(
    scan_run_id: int,
    source_root: Path,
    library_root: Path,
    db_url: str,
    *,
    progress_callback: Callable[[int, int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> None:
    """Run a parallel auto-import scan.

    Walks ``source_root``, processes files in parallel (ThreadPoolExecutor),
    copies each to ``library_root`` at its canonical path, and indexes it
    into the library DB. Files become available as they are processed.

    Parameters:
        scan_run_id: The DB scan run ID for progress tracking.
        source_root: External directory to scan.
        library_root: TrackHarbor-managed library directory.
        db_url: SQLAlchemy DB URL for the background engine.
        progress_callback: Called with (files_scanned, files_imported,
            files_skipped, current_path) after each file.
        cancel_check: Called before each file; returns True to abort.
    """
    from ..db.models.catalog import ImportManifest, ScanRun

    max_workers = min(os.cpu_count() or 4, 8)
    bg_engine = create_engine(db_url)
    journal = library_root / ".trackharbor" / "commit_journal.jsonl"

    try:
        # Phase 1: discover all audio files (fast walk).
        all_files = sorted(
            p for p in source_root.rglob("*")
            if p.is_file() and is_supported_audio(p)
        )
        total = len(all_files)
        log.info("auto_import.start", scan_run_id=scan_run_id, total_files=total, workers=max_workers)

        # Update scan run with total.
        with get_session(bg_engine) as session:
            row = session.get(ScanRun, scan_run_id)
            if row is None or row.state == "cancelled":
                return
            row.file_count = total
            session.commit()

        # Phase 2: process files in parallel.
        files_scanned = 0
        files_imported = 0
        files_skipped = 0
        all_entries: list[dict[str, Any]] = []
        lock = threading.Lock()

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(_process_single_file, p, source_root, library_root): p
                for p in all_files
            }

            for future in as_completed(futures):
                if cancel_check and cancel_check():
                    log.info("auto_import.cancelled", scan_run_id=scan_run_id, scanned=files_scanned)
                    # Cancel remaining futures.
                    for f in futures:
                        f.cancel()
                    break

                src_path = futures[future]
                rel = src_path.relative_to(source_root).as_posix()
                try:
                    entry = future.result()
                except Exception as exc:
                    log.warning("auto_import.file_error", path=rel, error=str(exc))
                    entry = {
                        "relative_path": rel,
                        "canonical_path": rel,
                        "file_hash": "",
                        "file_size": 0,
                        "metadata": {},
                        "errors": [str(exc)],
                        "copied": False,
                        "skip_reason": "error",
                    }

                with lock:
                    files_scanned += 1
                    all_entries.append(entry)

                    if entry.get("copied"):
                        files_imported += 1
                        # Journal the copy.
                        journal_entry = {
                            "ts": datetime.now(UTC).isoformat(),
                            "action": "auto_import",
                            "source": entry["relative_path"],
                            "destination": entry["canonical_path"],
                            "file_hash": entry["file_hash"],
                            "status": "done",
                        }
                        _write_journal_entry(journal, journal_entry)
                    elif entry.get("skip_reason"):
                        files_skipped += 1

                    current = rel

                # Index the file into the DB (single-threaded to avoid SQLite locking).
                audio_file_id: int | None = None
                if entry.get("copied") or not entry.get("skip_reason"):
                    try:
                        audio_file_id = _index_single_file(bg_engine, entry)
                    except Exception as exc:
                        log.warning("auto_import.index_error", path=rel, error=str(exc))

                    # Enrichment: artwork, lyrics, markdown, sidecars.
                    if entry.get("copied") and entry.get("metadata"):
                        meta = entry["metadata"]
                        canonical = entry["canonical_path"]
                        album_dir = canonical_album_dir(meta["album"], meta["year"])
                        cover_path = library_root / album_dir / "cover.jpg"

                        # 1. Extract embedded artwork to cover.jpg.
                        artwork_ok = False
                        if entry.get("has_embedded_artwork"):
                            try:
                                artwork_ok = _extract_embedded_artwork(
                                    Path(entry["src_path"]), cover_path
                                )
                            except Exception as exc:
                                log.warning("auto_import.artwork_error", path=rel, error=str(exc))

                        # 1a. Check source folder for existing artwork (cover.jpg,
                        #     folder.jpg, album.jpg, etc.) and copy it.
                        #     Per plan rule 0.1.2: local artwork is preserved and
                        #     takes priority over downloaded artwork.
                        if not artwork_ok and not cover_path.exists():
                            try:
                                artwork_ok = _copy_local_folder_artwork(
                                    Path(entry["src_path"]), cover_path
                                )
                            except Exception as exc:
                                log.warning(
                                    "auto_import.local_artwork_error", path=rel, error=str(exc)
                                )

                        # 1b. Fetch artwork from Cover Art Archive if no local or embedded artwork.
                        if not artwork_ok and not cover_path.exists():
                            try:
                                _fetch_artwork_from_coverart(
                                    library_root, meta, entry.get("tags", {}), cover_path
                                )
                            except Exception as exc:
                                log.warning("auto_import.coverart_error", path=rel, error=str(exc))

                        # 2. Write lyrics sidecars (.lyrics.json + .lrc).
                        lyrics_written: list[str] = []
                        try:
                            lyrics_written = _write_lyrics_sidecars(
                                library_root, canonical, entry.get("tags", {}), meta
                            )
                        except Exception as exc:
                            log.warning("auto_import.lyrics_error", path=rel, error=str(exc))

                        # 2b. Fetch lyrics from LRCLIB if no embedded lyrics.
                        if not lyrics_written:
                            try:
                                _fetch_lyrics_from_lrclib(
                                    library_root, canonical, meta, entry.get("duration")
                                )
                            except Exception as exc:
                                log.warning("auto_import.lrclib_error", path=rel, error=str(exc))

                        # 3. Write ARTIST.md stub.
                        try:
                            _write_artist_md(library_root, meta["artist"])
                        except Exception as exc:
                            log.warning("auto_import.artist_md_error", path=rel, error=str(exc))

                        # 4. Write ALBUM.md stub.
                        try:
                            _write_album_md(library_root, meta["artist"], meta["album"], meta["year"])
                        except Exception as exc:
                            log.warning("auto_import.album_md_error", path=rel, error=str(exc))

                        # 5. Write/merge metadata.json sidecar.
                        try:
                            _write_album_sidecar(library_root, entry)
                        except Exception as exc:
                            log.warning("auto_import.sidecar_error", path=rel, error=str(exc))

                        # 6. Audio analysis: BPM, key, loudness, mood, valence,
                        #    arousal, danceability, party score, styles.
                        #    Per plan S10/Phase 8 — analysis runs automatically
                        #    on import so mood/style data is available immediately
                        #    for radio, search, and discovery.
                        if audio_file_id is not None:
                            try:
                                _run_auto_analysis(bg_engine, audio_file_id)
                            except Exception as exc:
                                log.warning(
                                    "auto_import.analysis_error",
                                    path=rel,
                                    error=str(exc),
                                )

                if progress_callback:
                    progress_callback(files_scanned, files_imported, files_skipped, current)

        # Phase 3: finalize — store manifest, update scan run.
        with get_session(bg_engine) as session:
            row = session.get(ScanRun, scan_run_id)
            if row is None:
                return
            if row.state == "cancelled":
                return

            manifest = {
                "music_root": str(source_root),
                "file_count": len(all_entries),
                "summary": {
                    "file_count": files_scanned,
                    "imported": files_imported,
                    "skipped": files_skipped,
                    "error_count": sum(1 for e in all_entries if e.get("errors")),
                },
                "files": all_entries,
            }

            row.state = "completed"
            row.file_count = files_scanned
            row.files_scanned = files_scanned
            row.files_imported = files_imported
            row.files_skipped = files_skipped
            row.current_path = None
            row.summary = manifest["summary"]
            row.finished_at = datetime.now(UTC)

            manifest_row = ImportManifest(scan_run_id=scan_run_id, manifest=manifest)
            session.add(manifest_row)
            session.commit()

        log.info(
            "auto_import.complete",
            scan_run_id=scan_run_id,
            scanned=files_scanned,
            imported=files_imported,
            skipped=files_skipped,
        )
    except Exception as exc:
        log.error("auto_import.failed", scan_run_id=scan_run_id, error=str(exc))
        with get_session(bg_engine) as session:
            row = session.get(ScanRun, scan_run_id)
            if row is not None and row.state != "cancelled":
                row.state = "failed"
                row.error = str(exc)
                row.finished_at = datetime.now(UTC)
                session.commit()
    finally:
        bg_engine.dispose()
