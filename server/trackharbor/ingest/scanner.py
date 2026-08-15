"""Read-only filesystem scanner and audio file discovery.

Walks ``music_root``, finds supported audio files, inspects each with
ffprobe, hashes it, and produces a list of :class:`ScannedFile` records.
The scanner never modifies any file (plan rule 0.1.2).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..logging import get_logger
from .ffprobe import FFprobeError, inspect_file
from .hashing import sha256_file

log = get_logger("trackharbor.ingest.scanner")

# Supported audio extensions (lowercase, no dot).
SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {
        "flac",
        "mp3",
        "aac",
        "m4a",
        "ogg",
        "opus",
        "wav",
        "wv",
        "ape",
        "alac",
    }
)


@dataclass
class ScannedFile:
    """A single discovered audio file with its inspection results."""

    relative_path: str
    absolute_path: str
    file_hash: str
    file_size: int
    codec: str | None
    sample_rate: int | None
    bit_rate: int | None
    channels: int | None
    bit_depth: int | None
    duration: float | None
    tags: dict[str, str]
    has_embedded_artwork: bool
    format: str | None
    errors: list[str] = field(default_factory=list)


@dataclass
class ScanResult:
    """Aggregate result of a scan run."""

    music_root: str
    files: list[ScannedFile] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def summary(self) -> dict[str, Any]:
        codecs: dict[str, int] = {}
        for f in self.files:
            codec = f.codec or "unknown"
            codecs[codec] = codecs.get(codec, 0) + 1
        return {
            "file_count": self.file_count,
            "codecs": codecs,
            "error_count": len(self.errors),
            "with_artwork": sum(1 for f in self.files if f.has_embedded_artwork),
        }


def is_supported_audio(path: Path) -> bool:
    """Return True if ``path`` has a supported audio extension."""
    return path.suffix.lower().lstrip(".") in SUPPORTED_EXTENSIONS


def scan_directory(
    music_root: Path,
    *,
    progress_callback: Callable[[int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> ScanResult:
    """Walk ``music_root`` and inspect every supported audio file.

    This is a **read-only** operation. No files are modified, moved, or
    deleted. Each file is hashed (SHA-256) and inspected via ffprobe.

    Files that fail ffprobe inspection are still included in the result
    with their error recorded; the hash and size are always available.

    Parameters:
        progress_callback: Called with ``(files_scanned, current_path)``
            after each file is processed. Can be used to update a DB
            progress field or log.
        cancel_check: Called before each file; if it returns True, the
            scan aborts early and returns what it has so far.
    """
    music_root = Path(music_root)
    if not music_root.is_dir():
        raise FileNotFoundError(f"music_root is not a directory: {music_root}")

    result = ScanResult(music_root=str(music_root))
    log.info("scan.start", music_root=str(music_root))

    for path in sorted(music_root.rglob("*")):
        if not path.is_file() or not is_supported_audio(path):
            continue
        if cancel_check and cancel_check():
            log.info("scan.cancelled", music_root=str(music_root), files=result.file_count)
            break
        rel = path.relative_to(music_root).as_posix()
        try:
            file_hash = sha256_file(path)
        except OSError as exc:
            err = f"hash failed for {rel}: {exc}"
            result.errors.append(err)
            log.warning("scan.hash_error", path=rel, error=str(exc))
            continue

        file_size = path.stat().st_size
        probe: dict[str, Any] = {}
        errors: list[str] = []
        try:
            probe = inspect_file(path)
        except FFprobeError as exc:
            errors.append(str(exc))
            log.warning("scan.ffprobe_error", path=rel, error=str(exc))

        scanned = ScannedFile(
            relative_path=rel,
            absolute_path=str(path),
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
        result.files.append(scanned)
        log.debug("scan.file", path=rel, codec=scanned.codec, hash=file_hash[:12])
        if progress_callback:
            progress_callback(len(result.files), rel)

    log.info("scan.complete", music_root=str(music_root), files=result.file_count)
    return result
