"""Duplicate detection and quality ranking (S9).

Groups audio files that are duplicates of one another:

* **Exact duplicates** — identical file contents (same ``file_hash``).
* **Fingerprint duplicates** — same logical recording in different codecs
  or releases (grouped by ``Track`` when available; a future acoustic
  fingerprint column can refine this).

Quality ranking picks a "best" file per group so that lower-quality copies
can be quarantined. Quarantine **moves** a file out of the canonical library
into a sibling ``.trackharbor-quarantine`` directory — it never deletes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from ..db.models.catalog import AudioFile
from ..db.session import get_session
from ..logging import get_logger

log = get_logger("trackharbor.analysis.duplicates")

# Codec quality ranking, highest first. Unknown codecs sort last.
_CODEC_RANK: dict[str, int] = {
    "flac": 100,
    "alac": 95,
    "ape": 90,
    "wv": 85,
    "wav": 80,
    "ogg": 70,
    "opus": 68,
    "mp3": 60,
    "aac": 55,
    "m4a": 55,  # m4a is usually AAC/ALAC container; rank by codec when known
}

# Default quarantine directory name, created as a sibling of music_root so it
# stays outside the canonical library (plan rule 0.1.3).
DEFAULT_QUARANTINE_DIRNAME = ".trackharbor-quarantine"


@dataclass
class DuplicateFile:
    """A single file within a duplicate group."""

    audio_file_id: int
    relative_path: str
    canonical_path: str | None
    file_hash: str
    codec: str | None
    file_size: int
    quality_rank: int
    sample_rate: int | None = None
    bit_depth: int | None = None


@dataclass
class Recommendation:
    """Quality recommendation for a duplicate group.

    Recommends which file to keep (highest quality) and which to demote
    (quarantine). The ``reason`` is a human-readable explanation.
    """

    keep: int
    reason: str
    demote: list[int] = field(default_factory=list)


@dataclass
class DuplicateGroup:
    """A group of duplicate audio files.

    ``kind`` is one of:

    * ``exact``            — identical file contents (same hash).
    * ``same_recording``   — same ``Track`` (different codec / release).
    * ``fingerprint``      — same acoustic fingerprint (future).
    """

    kind: str
    key: str
    files: list[DuplicateFile] = field(default_factory=list)
    best_file_id: int | None = None
    recommendation: Recommendation | None = None

    @property
    def count(self) -> int:
        return len(self.files)


def _codec_rank(codec: str | None) -> int:
    if codec is None:
        return -1
    return _CODEC_RANK.get(codec.lower(), 0)


def rank_quality(files: list[AudioFile]) -> list[AudioFile]:
    """Return ``files`` sorted best-quality first.

    Ranking criteria (in order):

    1. Codec quality (FLAC > ALAC > ... > AAC).
    2. Higher sample rate.
    3. Higher bit depth.
    4. Larger file size.
    5. Lower ``id`` as a stable tiebreaker.
    """
    return sorted(
        files,
        key=lambda f: (
            _codec_rank(f.codec),
            f.sample_rate or 0,
            f.bit_depth or 0,
            f.file_size,
            -f.id,
        ),
        reverse=True,
    )


def _build_reason(best: DuplicateFile) -> str:
    """Build a human-readable reason for why ``best`` is the recommended keep."""
    codec = (best.codec or "unknown").upper()
    parts: list[str] = []

    # Codec + bit-depth/sample-rate (e.g. "FLAC 24/96").
    if best.bit_depth is not None and best.sample_rate is not None:
        parts.append(f"{codec} {best.bit_depth}/{best.sample_rate // 1000}")
    elif best.sample_rate is not None:
        parts.append(f"{codec} {best.sample_rate // 1000}kHz")
    else:
        parts.append(codec)

    # If all files share the same codec, the deciding factor is file size.
    parts.append("is highest quality")
    return " ".join(parts)


def _build_recommendation(ranked: list[AudioFile]) -> Recommendation:
    """Build a quality recommendation from a ranked list (best first)."""
    best = ranked[0]
    best_dup = _to_duplicate_file(best)
    demote = [f.id for f in ranked[1:]]
    return Recommendation(
        keep=best.id,
        reason=_build_reason(best_dup),
        demote=demote,
    )


def _to_duplicate_file(audio: AudioFile) -> DuplicateFile:
    return DuplicateFile(
        audio_file_id=audio.id,
        relative_path=audio.relative_path,
        canonical_path=audio.canonical_path,
        file_hash=audio.file_hash,
        codec=audio.codec,
        file_size=audio.file_size,
        quality_rank=_codec_rank(audio.codec),
        sample_rate=audio.sample_rate,
        bit_depth=audio.bit_depth,
    )


def find_exact_duplicates(engine: Engine) -> list[DuplicateGroup]:
    """Group :class:`AudioFile` rows by ``file_hash``.

    Only groups with two or more files are returned. Files are ranked
    best-quality first and ``best_file_id`` is set to the top-ranked file.
    """
    groups: list[DuplicateGroup] = []
    with get_session(engine) as session:
        rows = (
            session.execute(select(AudioFile).order_by(AudioFile.file_hash, AudioFile.id))
            .scalars()
            .all()
        )
        by_hash: dict[str, list[AudioFile]] = {}
        for row in rows:
            by_hash.setdefault(row.file_hash, []).append(row)
        for file_hash, bucket in by_hash.items():
            if len(bucket) < 2:
                continue
            ranked = rank_quality(bucket)
            group = DuplicateGroup(
                kind="exact",
                key=file_hash,
                files=[_to_duplicate_file(f) for f in ranked],
                best_file_id=ranked[0].id,
                recommendation=_build_recommendation(ranked),
            )
            groups.append(group)
    log.info("duplicates.exact", groups=len(groups))
    return groups


def find_fingerprint_duplicates(engine: Engine) -> list[DuplicateGroup]:
    """Group :class:`AudioFile` rows by their logical ``Track``.

    Files sharing a ``track_id`` are the same recording in different codecs
    or releases. Exact-duplicate hash groups are excluded (those are
    reported by :func:`find_exact_duplicates`). Only groups with two or more
    files are returned.

    A future acoustic-fingerprint column can refine this grouping; for now
    the ``Track`` relationship is the proxy for "same recording".
    """
    groups: list[DuplicateGroup] = []
    with get_session(engine) as session:
        rows = (
            session.execute(
                select(AudioFile)
                .where(AudioFile.track_id.is_not(None))
                .order_by(AudioFile.track_id, AudioFile.id)
            )
            .scalars()
            .all()
        )
        by_track: dict[int, list[AudioFile]] = {}
        for row in rows:
            assert row.track_id is not None  # narrowed by the filter above
            by_track.setdefault(row.track_id, []).append(row)
        for track_id, bucket in by_track.items():
            if len(bucket) < 2:
                continue
            # Skip groups that are pure exact duplicates (single hash).
            hashes = {f.file_hash for f in bucket}
            if len(hashes) == 1:
                continue
            ranked = rank_quality(bucket)
            group = DuplicateGroup(
                kind="same_recording",
                key=str(track_id),
                files=[_to_duplicate_file(f) for f in ranked],
                best_file_id=ranked[0].id,
                recommendation=_build_recommendation(ranked),
            )
            groups.append(group)
    log.info("duplicates.fingerprint", groups=len(groups))
    return groups


def _quarantine_root(music_root: Path) -> Path:
    """Return the quarantine directory (sibling of ``music_root``)."""
    return music_root.parent / DEFAULT_QUARANTINE_DIRNAME


def quarantine_file(
    engine: Engine,
    audio_file_id: int,
    music_root: Path,
    quarantine_root: Path | None = None,
) -> Path:
    """Move an audio file to the quarantine directory; never delete it.

    The file is moved out of the canonical library into ``quarantine_root``
    (default: a ``.trackharbor-quarantine`` sibling of ``music_root``). The
    :class:`AudioFile` row's ``relative_path`` is updated to point at the
    quarantined location so the row remains a truthful index of the
    filesystem. The original path is preserved in ``canonical_path``.

    Returns the absolute path of the quarantined file.

    Raises :class:`FileNotFoundError` if the DB row or the on-disk file is
    missing.
    """
    music_root = Path(music_root)
    qroot = Path(quarantine_root) if quarantine_root else _quarantine_root(music_root)
    qroot.mkdir(parents=True, exist_ok=True)

    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    session: Session = factory()
    try:
        audio = session.get(AudioFile, audio_file_id)
        if audio is None:
            raise FileNotFoundError(f"audio_file {audio_file_id} not found")
        src = music_root / (audio.canonical_path or audio.relative_path)
        if not src.is_file():
            raise FileNotFoundError(f"file not on disk: {src}")
        # Preserve the original canonical path for auditability.
        if audio.canonical_path is None:
            audio.canonical_path = audio.relative_path
        # Place the quarantined file under a per-id subdirectory to avoid
        # collisions when two duplicates share a basename.
        dest_dir = qroot / f"id-{audio_file_id}"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        # Avoid clobbering an existing quarantined file.
        if dest.exists():
            dest = dest.with_name(f"{src.stem}_{audio_file_id}{src.suffix}")
        src.replace(dest)
        # The file is now outside music_root, so store its absolute path.
        # The original canonical location is preserved in ``canonical_path``.
        audio.relative_path = str(dest)
        session.commit()
        log.info("quarantine.moved", audio_file_id=audio_file_id, dest=str(dest))
        return dest
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
