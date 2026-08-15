"""Integrity auditing for the canonical library (S9).

Three audits:

* :func:`audit_checksums` — re-hash every audio file and compare against the
  stored ``file_hash``. Detects deliberately altered or corrupted audio.
* :func:`audit_missing_files` — find DB rows whose on-disk file is gone.
* :func:`audit_metadata_history` — find orphaned tag snapshots whose
  ``audio_file`` no longer exists.

All audits are **read-only**: they never modify files or the database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine

from ..db.models.catalog import AudioFile, TagSnapshot
from ..db.session import get_session
from ..ingest.hashing import sha256_file
from ..logging import get_logger

log = get_logger("trackharbor.analysis.integrity")


@dataclass
class ChecksumMismatch:
    """A single file whose on-disk hash differs from the stored hash."""

    audio_file_id: int
    relative_path: str
    stored_hash: str
    actual_hash: str


@dataclass
class MissingFile:
    """A DB row whose file is absent from disk."""

    audio_file_id: int
    relative_path: str


@dataclass
class OrphanedSnapshot:
    """A tag snapshot pointing at a non-existent audio file."""

    snapshot_id: int
    audio_file_id: int


@dataclass
class IntegrityReport:
    """Aggregate result of an integrity scan."""

    scanned: int = 0
    checksum_mismatches: list[ChecksumMismatch] = field(default_factory=list)
    missing_files: list[MissingFile] = field(default_factory=list)
    orphaned_snapshots: list[OrphanedSnapshot] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when no integrity problems were found."""
        return not (self.checksum_mismatches or self.missing_files or self.orphaned_snapshots)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "scanned": self.scanned,
            "checksum_mismatches": [m.__dict__ for m in self.checksum_mismatches],
            "missing_files": [m.__dict__ for m in self.missing_files],
            "orphaned_snapshots": [o.__dict__ for o in self.orphaned_snapshots],
        }


def _resolve_path(relative_path: str, music_root: Path) -> Path:
    """Resolve a stored path to an absolute filesystem path.

    Quarantined files are stored as absolute paths (outside ``music_root``);
    canonical-library files are stored relative to ``music_root``.
    """
    p = Path(relative_path)
    if p.is_absolute():
        return p
    return music_root / p


def audit_checksums(engine: Engine, music_root: Path) -> list[ChecksumMismatch]:
    """Re-hash every audio file and report mismatches.

    Files that are missing on disk are skipped here (they are reported by
    :func:`audit_missing_files`). A mismatch means the file's contents have
    changed since it was indexed — i.e. deliberately altered or corrupted
    audio (S9 acceptance criterion).
    """
    music_root = Path(music_root)
    mismatches: list[ChecksumMismatch] = []
    with get_session(engine) as session:
        rows = session.execute(select(AudioFile).order_by(AudioFile.id)).scalars().all()
        for row in rows:
            path = _resolve_path(row.canonical_path or row.relative_path, music_root)
            if not path.is_file():
                continue
            try:
                actual = sha256_file(path)
            except OSError as exc:
                log.warning("integrity.hash_error", path=str(path), error=str(exc))
                continue
            if actual != row.file_hash:
                mismatches.append(
                    ChecksumMismatch(
                        audio_file_id=row.id,
                        relative_path=row.relative_path,
                        stored_hash=row.file_hash,
                        actual_hash=actual,
                    )
                )
    log.info("integrity.checksums", mismatches=len(mismatches))
    return mismatches


def audit_missing_files(engine: Engine, music_root: Path) -> list[MissingFile]:
    """Find DB rows whose file is absent from disk."""
    music_root = Path(music_root)
    missing: list[MissingFile] = []
    with get_session(engine) as session:
        rows = session.execute(select(AudioFile).order_by(AudioFile.id)).scalars().all()
        for row in rows:
            path = _resolve_path(row.canonical_path or row.relative_path, music_root)
            if not path.is_file():
                missing.append(
                    MissingFile(
                        audio_file_id=row.id,
                        relative_path=row.relative_path,
                    )
                )
    log.info("integrity.missing", missing=len(missing))
    return missing


def audit_metadata_history(engine: Engine) -> list[OrphanedSnapshot]:
    """Find tag snapshots whose audio file no longer exists.

    Plan rule 0.1.2 requires original tags to remain recoverable. An orphaned
    snapshot (its ``audio_file_id`` has no matching row) indicates the
    metadata history is no longer anchored to a real file.
    """
    orphaned: list[OrphanedSnapshot] = []
    with get_session(engine) as session:
        snapshots = session.execute(select(TagSnapshot).order_by(TagSnapshot.id)).scalars().all()
        seen: set[int] = set()
        for snap in snapshots:
            if snap.audio_file_id in seen:
                continue
            seen.add(snap.audio_file_id)
            owner = session.get(AudioFile, snap.audio_file_id)
            if owner is None:
                orphaned.append(
                    OrphanedSnapshot(
                        snapshot_id=snap.id,
                        audio_file_id=snap.audio_file_id,
                    )
                )
    log.info("integrity.metadata_history", orphaned=len(orphaned))
    return orphaned


def run_full_audit(engine: Engine, music_root: Path) -> IntegrityReport:
    """Run all three audits and return a combined :class:`IntegrityReport`."""
    music_root = Path(music_root)
    report = IntegrityReport()
    with get_session(engine) as session:
        report.scanned = session.query(AudioFile).count()
    report.checksum_mismatches = audit_checksums(engine, music_root)
    report.missing_files = audit_missing_files(engine, music_root)
    report.orphaned_snapshots = audit_metadata_history(engine)
    log.info(
        "integrity.report",
        ok=report.ok,
        scanned=report.scanned,
        mismatches=len(report.checksum_mismatches),
        missing=len(report.missing_files),
        orphaned=len(report.orphaned_snapshots),
    )
    return report
