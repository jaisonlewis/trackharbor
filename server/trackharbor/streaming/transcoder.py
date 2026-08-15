"""FFmpeg-based transcoder for streaming.

Transcodes audio files using FFmpeg subprocess. Derived files are cached
in ``derived_data_root`` (NOT in the canonical library, per plan rule
0.1.3). The cache is keyed by the source file's SHA-256 hash and the
profile name, so re-transcoding only happens when the source changes.

Includes LRU cache eviction (S6: cache LRU cleanup) to prevent the
transcode cache from growing without bound. When a DB engine is
provided, cache entries are tracked via the :class:`TranscodeCacheEntry`
model with ``last_accessed_at`` for precise LRU eviction. A filesystem
fallback (based on OS access times) is used when no engine is available.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import subprocess
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine

from ..db.base import utcnow
from ..db.session import get_session
from ..logging import get_logger
from .profiles import TranscodeProfile

log = get_logger("trackharbor.streaming.transcoder")

# Default cache size limit: 2 GB. Override via TRANSCODE_CACHE_MAX_BYTES env.
DEFAULT_CACHE_MAX_BYTES = 2 * 1024 * 1024 * 1024


def transcode(
    source: Path,
    dest: Path,
    profile: TranscodeProfile,
    *,
    replaygain_db: float | None = None,
) -> bool:
    """Transcode ``source`` to ``dest`` using the given profile.

    Returns True on success, False on failure. Creates parent dirs for
    ``dest`` as needed.

    When ``replaygain_db`` is provided, the FFmpeg ``volume`` audio filter
    is inserted to apply loudness normalisation (S6). The gain is applied
    *before* encoding so transcoded streams are pre-normalised — clients
    that also apply ReplayGain via Web Audio API should use ``off`` mode
    for transcoded profiles to avoid double gain.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)

    cmd: list[str] = [
        "ffmpeg",
        "-y",
        "-v",
        "quiet",
        "-i",
        str(source),
    ]

    # S6: Apply ReplayGain loudness normalisation in the transcode pipeline.
    # FFmpeg volume filter expects dB: volume={db}dB.
    if replaygain_db is not None:
        cmd.extend(["-af", f"volume={replaygain_db:.2f}dB"])

    cmd.extend([
        "-c:a",
        profile.codec,
        "-b:a",
        profile.bitrate,
        str(dest),
    ])
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=300)
    except subprocess.CalledProcessError as exc:
        log.error(
            "transcode.failed",
            source=str(source),
            error=exc.stderr.decode() if exc.stderr else str(exc),
        )
        return False
    except subprocess.TimeoutExpired:
        log.error("transcode.timeout", source=str(source))
        return False

    log.info(
        "transcode.complete",
        source=str(source),
        dest=str(dest),
        profile=profile.name,
        replaygain_db=replaygain_db,
    )
    return True


def get_cache_path(
    derived_root: Path,
    file_hash: str,
    profile_name: str,
    container: str,
) -> Path:
    """Return the cache path for a transcoded file.

    Cache layout: ``derived_root/transcode/{hash[:2]}/{hash}/{profile}.{ext}``
    """
    return derived_root / "transcode" / file_hash[:2] / file_hash / f"{profile_name}.{container}"


def _compute_cache_key(file_hash: str, profile_name: str) -> str:
    """Compute the DB cache key: sha256(file_hash + profile)."""
    return hashlib.sha256(f"{file_hash}:{profile_name}".encode()).hexdigest()


def get_or_transcode(
    source: Path,
    file_hash: str,
    profile: TranscodeProfile,
    derived_root: Path,
    *,
    engine: Engine | None = None,
    audio_file_id: int | None = None,
    replaygain_db: float | None = None,
) -> Path | None:
    """Return the path to a transcoded file, transcoding if needed.

    If the cached transcoded file already exists and the source hasn't
    changed (same hash), returns the cached file. Otherwise transcodes
    and caches the result.

    When ``replaygain_db`` is provided, the FFmpeg volume filter is
    applied during transcoding for loudness normalisation (S6). The
    cache key includes the ReplayGain value so different gain levels
    produce separate cache entries.

    When ``engine`` and ``audio_file_id`` are provided, cache entries are
    tracked in the :class:`TranscodeCacheEntry` DB table with
    ``last_accessed_at`` for precise LRU eviction. Otherwise, falls back
    to filesystem access-time-based tracking.

    After transcoding, runs LRU eviction if the cache exceeds its size
    limit (S6: cache LRU cleanup). The eviction check runs *before*
    adding the new entry so the new file is never immediately evicted.

    Returns None if transcoding fails.
    """
    # Include replaygain in cache key so different gain values don't collide.
    rg_suffix = f":rg{replaygain_db:.2f}" if replaygain_db is not None else ""
    cache_path = get_cache_path(derived_root, file_hash, profile.name, profile.container)
    cache_key = _compute_cache_key(file_hash, profile.name) + rg_suffix

    if cache_path.exists() and replaygain_db is None:
        # Cache hit (no ReplayGain variant — original cache key is fine).
        if engine is not None and audio_file_id is not None:
            _touch_cache_entry(engine, cache_key)
        else:
            _touch(cache_path)
        log.debug("transcode.cache_hit", hash=file_hash[:12], profile=profile.name)
        return cache_path

    # For ReplayGain-aware transcoding, use a separate cache path to avoid
    # overwriting the non-normalised cache entry.
    if replaygain_db is not None:
        rg_path = get_cache_path(
            derived_root, file_hash, f"{profile.name}_rg{replaygain_db:.2f}", profile.container
        )
        if rg_path.exists():
            if engine is not None and audio_file_id is not None:
                _touch_cache_entry(engine, cache_key)
            else:
                _touch(rg_path)
            log.debug(
                "transcode.cache_hit",
                hash=file_hash[:12],
                profile=profile.name,
                replaygain_db=replaygain_db,
            )
            return rg_path
        if transcode(source, rg_path, profile, replaygain_db=replaygain_db):
            file_size = rg_path.stat().st_size
            if engine is not None and audio_file_id is not None:
                cleanup_cache_db(engine)
                _add_cache_entry(
                    engine, audio_file_id, f"{profile.name}_rg", cache_key, str(rg_path), file_size
                )
            else:
                cleanup_cache(derived_root)
            return rg_path
        return None

    if transcode(source, cache_path, profile):
        file_size = cache_path.stat().st_size
        if engine is not None and audio_file_id is not None:
            # Evict LRU entries before adding the new one.
            cleanup_cache_db(engine)
            _add_cache_entry(
                engine, audio_file_id, profile.name, cache_key, str(cache_path), file_size
            )
        else:
            # Filesystem fallback: evict after adding.
            cleanup_cache(derived_root)
        return cache_path
    return None


def cleanup_cache(derived_root: Path) -> int:
    """Run LRU eviction on the transcode cache (S6).

    Removes least-recently-used transcoded files until the total cache
    size is under the configured limit. Returns the number of files removed.
    """
    max_bytes = int(os.environ.get("TRANSCODE_CACHE_MAX_BYTES", DEFAULT_CACHE_MAX_BYTES))
    transcode_dir = derived_root / "transcode"

    if not transcode_dir.exists():
        return 0

    # Collect all cached files with their sizes and access times.
    files: list[tuple[Path, int, float]] = []
    for root, _, filenames in os.walk(transcode_dir):
        for fname in filenames:
            fpath = Path(root) / fname
            try:
                stat = fpath.stat()
                files.append((fpath, stat.st_size, stat.st_atime))
            except OSError:
                continue

    total_size = sum(f[1] for f in files)
    if total_size <= max_bytes:
        return 0

    # Sort by access time (oldest first = LRU).
    files.sort(key=lambda f: f[2])

    removed = 0
    for fpath, fsize, _ in files:
        if total_size <= max_bytes:
            break
        try:
            fpath.unlink()
            total_size -= fsize
            removed += 1
            log.debug("transcode.cache_evicted", file=str(fpath))
        except OSError:
            continue

    if removed:
        log.info("transcode.cache_cleanup", removed=removed, total_size=total_size)

    # Clean up empty directories.
    for root, dirs, _ in os.walk(transcode_dir, topdown=False):
        for d in dirs:
            dirpath = Path(root) / d
            try:
                if not any(dirpath.iterdir()):
                    dirpath.rmdir()
            except OSError:
                continue

    return removed


def _touch(path: Path) -> None:
    """Update the access time of a file for LRU tracking."""
    with contextlib.suppress(OSError):
        os.utime(path, None)


# --- DB-based LRU tracking (TranscodeCacheEntry) ---------------------------


def _touch_cache_entry(engine: Engine, cache_key: str) -> None:
    """Update ``last_accessed_at`` on a cache hit (DB-based LRU)."""
    from ..db.models.playback import TranscodeCacheEntry

    with get_session(engine) as session:
        entry = session.execute(
            select(TranscodeCacheEntry).where(
                TranscodeCacheEntry.cache_key == cache_key
            )
        ).scalar_one_or_none()
        if entry is not None:
            entry.last_accessed_at = utcnow()
            session.commit()


def _add_cache_entry(
    engine: Engine,
    audio_file_id: int,
    profile_name: str,
    cache_key: str,
    file_path: str,
    file_size: int,
) -> None:
    """Insert (or upsert) a TranscodeCacheEntry row for a new cache file."""
    from ..db.models.playback import TranscodeCacheEntry

    with get_session(engine) as session:
        existing = session.execute(
            select(TranscodeCacheEntry).where(
                TranscodeCacheEntry.cache_key == cache_key
            )
        ).scalar_one_or_none()
        if existing is not None:
            # Update in-place if the row already exists.
            existing.file_path = file_path
            existing.file_size = file_size
            existing.profile = profile_name
            existing.last_accessed_at = utcnow()
        else:
            entry = TranscodeCacheEntry(
                audio_file_id=audio_file_id,
                profile=profile_name,
                cache_key=cache_key,
                file_path=file_path,
                file_size=file_size,
            )
            session.add(entry)
        session.commit()


def cleanup_cache_db(engine: Engine, max_bytes: int | None = None) -> int:
    """Run DB-based LRU eviction on the transcode cache (S6).

    Queries :class:`TranscodeCacheEntry` rows ordered by
    ``last_accessed_at`` (oldest first) and removes entries until the
    total cached size is under ``max_bytes``. Deletes both the on-disk
    file and the DB row. Returns the number of entries removed.
    """
    from ..db.models.playback import TranscodeCacheEntry

    if max_bytes is None:
        max_bytes = int(os.environ.get("TRANSCODE_CACHE_MAX_BYTES", DEFAULT_CACHE_MAX_BYTES))

    with get_session(engine) as session:
        entries = (
            session.execute(
                select(TranscodeCacheEntry).order_by(
                    TranscodeCacheEntry.last_accessed_at.asc()
                )
            )
            .scalars()
            .all()
        )

        total_size = sum(e.file_size for e in entries)
        if total_size <= max_bytes:
            return 0

        removed = 0
        for entry in entries:
            if total_size <= max_bytes:
                break
            # Delete the on-disk file.
            with contextlib.suppress(OSError):
                Path(entry.file_path).unlink(missing_ok=True)
            total_size -= entry.file_size
            session.delete(entry)
            removed += 1
            log.debug(
                "transcode.cache_evicted",
                cache_key=entry.cache_key[:12],
                file=entry.file_path,
            )

        if removed:
            session.commit()
            log.info("transcode.cache_cleanup_db", removed=removed, total_size=total_size)

        return removed
