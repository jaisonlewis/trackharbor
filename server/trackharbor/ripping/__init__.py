"""CD ripping subsystem (plan phase S5).

Responsibilities:
  - Optical drive detection (Windows ctypes / Linux /dev/cdrom).
  - Disc TOC reading.
  - MusicBrainz Disc ID computation (SHA1-based per the MusicBrainz spec).
  - MusicBrainz release candidate lookup by disc ID.
  - cyanrip subprocess wrapper producing FLAC by default.
  - Drive offset support, AccurateRip result capture, CUE/log storage,
    checksums, multi-disc release handling, and a job state machine
    (pending -> ripping -> encoding -> done | error | paused).

The implementation degrades gracefully when no optical drive or cyanrip
is present: ``detect_drives`` returns an empty list, ``read_toc`` raises
``NoDiscError``, and ``start_rip`` reports ``"cyanrip not available"``.

MusicBrainz Disc ID spec:
  https://musicbrainz.org/doc/Disc_ID_Calculation
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ..logging import get_logger

log = get_logger("trackharbor.ripping")

MUSICBRAINZ_API_URL = "https://musicbrainz.org/ws/2"
DEFAULT_TIMEOUT = 15.0
USER_AGENT = "TrackHarbor/0.1.0 (https://github.com/trackharbor/trackharbor)"

# cyanrip default output codec is FLAC.
DEFAULT_CODEC = "flac"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class RippingError(Exception):
    """Base error for the ripping subsystem."""


class NoDiscError(RippingError):
    """Raised when no disc is present in the drive."""


class CyanripNotAvailableError(RippingError):
    """Raised when the cyanrip binary is not installed."""


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TocEntry:
    """A single track entry in a disc TOC."""

    track_number: int
    start_sector: int  # LBA sectors (150-based, CD-DA frame units)
    length_sectors: int  # number of sectors for this track
    is_audio: bool = True


@dataclass(frozen=True)
class DiscToc:
    """The table of contents of an audio CD."""

    tracks: list[TocEntry]
    leadout_sector: int  # start sector of the lead-out area

    @property
    def track_count(self) -> int:
        return len(self.tracks)

    @property
    def sectors(self) -> list[int]:
        """Start sectors padded with the lead-out (for disc ID computation)."""
        return [t.start_sector for t in self.tracks] + [self.leadout_sector]


@dataclass(frozen=True)
class OpticalDrive:
    """A detected optical drive."""

    device: str  # OS device path, e.g. "D:\\" or "/dev/cdrom"
    name: str  # human-readable label
    has_disc: bool = False


@dataclass(frozen=True)
class ReleaseCandidate:
    """A MusicBrainz release candidate for a disc ID."""

    release_id: str
    title: str
    artist: str
    date: str | None = None
    disc_count: int = 1
    medium_number: int | None = None
    barcode: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AccurateRipResult:
    """AccurateRip verification summary for a ripped track."""

    track_number: int
    confidence: int | None = None
    accurate: bool = False
    crc: str | None = None


@dataclass
class RipResult:
    """The outcome of a completed rip job.

    ``files`` maps a logical name (e.g. ``"01"``) to the absolute path of
    the ripped FLAC file. ``checksums`` maps the same key to a SHA-256
    digest. ``cue_path`` and ``log_path`` point at the CUE sheet and
    cyanrip log produced alongside the audio.
    """

    files: dict[str, Path] = field(default_factory=dict)
    checksums: dict[str, str] = field(default_factory=dict)
    cue_path: Path | None = None
    log_path: Path | None = None
    accuraterip: list[AccurateRipResult] = field(default_factory=list)
    output_dir: Path | None = None


# ---------------------------------------------------------------------------
# Job state machine
# ---------------------------------------------------------------------------

# Valid states: pending -> ripping -> encoding -> done | error | paused
VALID_STATES: frozenset[str] = frozenset(
    {"pending", "ripping", "encoding", "done", "error", "paused"}
)
# Allowed transitions (from -> set of to states).
_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"ripping", "error", "paused"}),
    "ripping": frozenset({"encoding", "error", "paused"}),
    "encoding": frozenset({"done", "error", "paused"}),
    "paused": frozenset({"ripping", "encoding", "error"}),
    "done": frozenset(),
    "error": frozenset({"pending", "ripping"}),  # retry
}


@dataclass
class RipJob:
    """In-memory rip job with a state machine.

    Mirrors the persistent ``RipJob`` row in the database. The state
    machine enforces the lifecycle:

        pending -> ripping -> encoding -> done
                              |-> error (retryable)
                              |-> paused (resumable)
    """

    id: int | None = None
    device: str = ""
    disc_id: str | None = None
    musicbrainz_release_id: str | None = None
    state: str = "pending"
    output_path: str | None = None
    checksums: dict[str, str] = field(default_factory=dict)
    error: str | None = None
    created_at: str | None = None
    updated_at: str | None = None

    def transition(self, new_state: str) -> None:
        """Move to ``new_state`` if the transition is allowed."""
        if new_state not in VALID_STATES:
            raise RippingError(f"invalid rip job state: {new_state}")
        if new_state == self.state:
            return
        allowed = _TRANSITIONS.get(self.state, frozenset())
        if new_state not in allowed:
            raise RippingError(f"invalid state transition: {self.state} -> {new_state}")
        self.state = new_state


# ---------------------------------------------------------------------------
# Drive detection
# ---------------------------------------------------------------------------


def detect_drives() -> list[OpticalDrive]:
    """List optical drives available on this host.

    On Windows this uses the Win32 ``GetLogicalDriveStrings`` API via
    ctypes and filters for ``DRIVE_CDROM``. On Linux it scans ``/dev``
    for common CD device names. On other platforms (or when detection
    fails) an empty list is returned — callers must degrade gracefully.
    """
    system = platform.system()
    try:
        if system == "Windows":
            return _detect_drives_windows()
        if system == "Linux":
            return _detect_drives_linux()
    except Exception as exc:  # pragma: no cover - environment dependent
        log.warning("ripping.drive_detect_failed", system=system, error=str(exc))
    return []


def _detect_drives_windows() -> list[OpticalDrive]:
    """Detect CD-ROM drives on Windows using ctypes."""
    import ctypes

    DRIVE_CDROM = 5
    buf = ctypes.create_unicode_buffer(512)
    len_returned = ctypes.windll.kernel32.GetLogicalDriveStringsW(
        ctypes.sizeof(buf) // ctypes.sizeof(ctypes.c_wchar), buf
    )
    if len_returned == 0:
        return []
    # The buffer contains null-terminated drive strings ending with a
    # double null. ``buf.value`` gives the first string; we split the
    # full buffer content on nulls to get all entries.
    raw: bytes = bytes(buf)
    decoded = raw[: len_returned * 2].decode("utf-16-le", errors="ignore")
    drives: list[OpticalDrive] = []
    for entry in decoded.split("\0"):
        entry = entry.strip()
        if not entry:
            continue
        drive_type = ctypes.windll.kernel32.GetDriveTypeW(entry)
        if drive_type == DRIVE_CDROM:
            drives.append(
                OpticalDrive(
                    device=entry,
                    name=f"CD-ROM {entry}",
                    has_disc=_windows_drive_has_disc(entry),
                )
            )
    return drives


def _windows_drive_has_disc(device: str) -> bool:
    """Best-effort check whether a disc is present in a Windows drive.

    Uses ``GetVolumeInformationW`` which fails when no media is present.
    """
    try:
        import ctypes

        buf = ctypes.create_unicode_buffer(261)
        ret = ctypes.windll.kernel32.GetVolumeInformationW(
            device,
            None,
            0,
            None,
            None,
            None,
            buf,
            ctypes.sizeof(buf) // ctypes.sizeof(ctypes.c_wchar),
        )
        return bool(ret)
    except Exception:  # pragma: no cover - environment dependent
        return False


def _detect_drives_linux() -> list[OpticalDrive]:
    """Detect CD-ROM drives on Linux by scanning /dev for known names."""
    candidates = [
        "/dev/cdrom",
        "/dev/cdrom0",
        "/dev/cdrom1",
        "/dev/dvd",
        "/dev/dvd0",
        "/dev/sr0",
        "/dev/sr1",
    ]
    drives: list[OpticalDrive] = []
    seen: set[str] = set()
    for path in candidates:
        p = Path(path)
        # Resolve symlinks (e.g. /dev/cdrom -> /dev/sr0) to avoid duplicates.
        try:
            resolved = str(p.resolve(strict=True))
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if p.exists():
            drives.append(
                OpticalDrive(
                    device=path,
                    name=f"CD-ROM {path}",
                    has_disc=False,
                )
            )
    return drives


# ---------------------------------------------------------------------------
# TOC reading
# ---------------------------------------------------------------------------


def read_toc(device: str) -> DiscToc:
    """Read the TOC of the disc in ``device``.

    Without a real CD drive (or on platforms without a usable ioctl
    interface) this raises :class:`NoDiscError`. The disc ID computation
    and tests use a mock TOC directly, so this function only needs to
    work when a drive and disc are actually present.
    """
    system = platform.system()
    if system == "Linux":
        return _read_toc_linux(device)
    if system == "Windows":
        return _read_toc_windows(device)
    raise NoDiscError(f"TOC reading not supported on {system}")


def _read_toc_linux(device: str) -> DiscToc:
    """Read the TOC via the CDROMREADTOCHDR/CDROMREADTOCENTRY ioctls."""
    import fcntl

    # CD-ROM ioctl numbers (linux/cdrom.h).
    CDROMREADTOCHDR = 0x5305
    CDROMREADTOCENTRY = 0x5306
    CDROM_LEADOUT = 0xAA
    CDROM_MSF = 0x02

    try:
        fd = os_open(device)
    except OSError as exc:
        raise NoDiscError(f"cannot open device {device}: {exc}") from exc
    try:
        # cdrom_tochdr: one byte for first track, one for last.
        hdr = bytearray(4)
        if fcntl.ioctl(fd, CDROMREADTOCHDR, hdr) < 0:  # type: ignore[attr-defined]
            raise NoDiscError("CDROMREADTOCHDR failed")
        first, last = hdr[0], hdr[1]
        tracks: list[TocEntry] = []
        for track_no in range(first, last + 1):
            entry = _read_toc_entry_linux(fd, CDROMREADTOCENTRY, track_no, CDROM_MSF)
            tracks.append(entry)
        # Read lead-out.
        leadout = _read_toc_entry_linux(fd, CDROMREADTOCENTRY, CDROM_LEADOUT, CDROM_MSF)
        leadout_sector = leadout.start_sector
        return DiscToc(tracks=tracks, leadout_sector=leadout_sector)
    finally:
        os_close(fd)


def _read_toc_entry_linux(fd: int, ioctl: int, track: int, format_flag: int) -> TocEntry:
    """Read a single TOC entry via ioctl. Returns an audio TocEntry."""
    import fcntl
    import struct

    # cdrom_tocentry: [u8 track, u8 adr_ctrl, u8 format, u8 unused,
    #                  u8 m, u8 s, u8 f, u8 unused, u32 lba]
    buf = bytearray(13)
    buf[0] = track
    buf[2] = format_flag
    fcntl.ioctl(fd, ioctl, buf)  # type: ignore[attr-defined]
    # LBA is the last 4 bytes (little-endian).
    lba = struct.unpack_from("<i", buf, 9)[0]
    return TocEntry(
        track_number=track if track != 0xAA else 0,
        start_sector=lba,
        length_sectors=0,
        is_audio=True,
    )


def _read_toc_windows(device: str) -> DiscToc:
    """Windows TOC reading is not implemented; degrade gracefully."""
    raise NoDiscError("Windows TOC reading requires a disc present")


def os_open(device: str) -> int:
    """Open a device for ioctl (split out for testability)."""
    import os

    return os.open(device, os.O_RDONLY | os.O_NONBLOCK)  # type: ignore[attr-defined]


def os_close(fd: int) -> None:
    """Close a file descriptor (split out for testability)."""
    import os

    os.close(fd)


# ---------------------------------------------------------------------------
# MusicBrainz Disc ID computation
# ---------------------------------------------------------------------------


def compute_disc_id(toc: DiscToc) -> str:
    """Compute the MusicBrainz Disc ID for a TOC.

    The MusicBrainz Disc ID is a Base64-encoded SHA-1 digest of a
    specific binary layout:

        byte  0      : first track number (1)
        byte  1      : last track number (N)
        bytes 2..N*8 : for each track, 4-byte big-endian offset
                       (sectors + 150) and 4-byte big-endian length
        bytes ...    : 4-byte big-endian lead-out offset (sectors + 150)

    See https://musicbrainz.org/doc/Disc_ID_Calculation
    """
    if not toc.tracks:
        raise RippingError("cannot compute disc ID for an empty TOC")

    first = toc.tracks[0].track_number
    last = toc.tracks[-1].track_number
    if last - first + 1 != len(toc.tracks):
        # Tracks must be contiguous; normalise to 1..N for the layout.
        first, last = 1, len(toc.tracks)

    parts = bytearray()
    parts.append(first & 0xFF)
    parts.append(last & 0xFF)

    # Track offsets and lengths.
    for i, track in enumerate(toc.tracks):
        offset = track.start_sector + 150
        # Length is the difference to the next track's start (or lead-out).
        if i + 1 < len(toc.tracks):
            length = toc.tracks[i + 1].start_sector - track.start_sector
        else:
            length = toc.leadout_sector - track.start_sector
        parts += offset.to_bytes(4, "big")
        parts += length.to_bytes(4, "big")

    # Lead-out offset.
    leadout_offset = toc.leadout_sector + 150
    parts += leadout_offset.to_bytes(4, "big")

    digest = hashlib.sha1(bytes(parts)).digest()
    # MusicBrainz uses a modified Base64: no padding.
    encoded = base64.b64encode(digest).decode("ascii").rstrip("=")
    return encoded


# ---------------------------------------------------------------------------
# MusicBrainz disc ID lookup
# ---------------------------------------------------------------------------


def lookup_disc(
    disc_id: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[ReleaseCandidate]:
    """Look up MusicBrainz releases matching a disc ID.

    Returns a list of :class:`ReleaseCandidate` objects. If MusicBrainz
    has no matches (or the network is unavailable) an empty list is
    returned so the caller can present "no match" to the user.
    """
    params = {"discid": disc_id, "fmt": "json", "inc": "artists+release-groups"}
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    try:
        resp = httpx.get(
            f"{MUSICBRAINZ_API_URL}/discid",
            params=params,
            headers=headers,
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        log.warning("ripping.mb_lookup_network_error", error=str(exc))
        return []

    if resp.status_code == 404:
        return []
    if resp.status_code != 200:
        log.warning("ripping.mb_lookup_status", status=resp.status_code)
        return []

    data: dict[str, Any] = resp.json()
    candidates: list[ReleaseCandidate] = []
    for release in data.get("releases", []):
        artist_credit = release.get("artist-credit", [])
        artist_name = artist_credit[0].get("name", "") if artist_credit else ""
        mediums = release.get("media", [])
        disc_count = len(mediums) or 1
        medium_number = None
        for medium in mediums:
            if any(d.get("id") == disc_id for d in medium.get("discs", [])):
                medium_number = medium.get("position")
                break
        candidates.append(
            ReleaseCandidate(
                release_id=release["id"],
                title=release.get("title", ""),
                artist=artist_name,
                date=release.get("date"),
                disc_count=disc_count,
                medium_number=medium_number,
                barcode=release.get("barcode"),
                raw=release,
            )
        )
    return candidates


# ---------------------------------------------------------------------------
# cyanrip wrapper
# ---------------------------------------------------------------------------


def cyanrip_available() -> bool:
    """Return True if the cyanrip binary is on PATH."""
    return shutil.which("cyanrip") is not None


def start_rip(
    device: str,
    release_id: str | None,
    output_dir: Path,
    *,
    drive_offset: int = 0,
    codec: str = DEFAULT_CODEC,
    disc_number: int = 1,
    timeout: float | None = None,
) -> RipResult:
    """Run cyanrip to rip a disc to FLAC (or another codec).

    This wraps the cyanrip CLI. If cyanrip is not installed it raises
    :class:`CyanripNotAvailableError`. The caller is expected to have
    already identified the release via MusicBrainz and pass the
    ``release_id`` so cyanrip can tag the output.

    ``drive_offset`` is the read offset in samples for AccurateRip
    verification. ``disc_number`` supports multi-disc releases.

    The result captures file paths, SHA-256 checksums, the CUE sheet,
    the cyanrip log, and any AccurateRip results cyanrip reported.
    """
    if not cyanrip_available():
        raise CyanripNotAvailableError("cyanrip not available")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    cmd: list[str] = [
        "cyanrip",
        "--device",
        device,
        "--output",
        str(output_dir),
        "--codec",
        codec,
        "--drive-offset",
        str(drive_offset),
        "--disc",
        str(disc_number),
        "--no-eject",
    ]
    if release_id:
        cmd += ["--musicbrainz-release", release_id]

    log.info("ripping.cyanrip_start", device=device, release_id=release_id)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RippingError(f"cyanrip timed out after {timeout}s") from exc

    if proc.returncode != 0:
        stderr = proc.stderr or ""
        raise RippingError(f"cyanrip failed (exit {proc.returncode}): {stderr.strip()}")

    return _collect_rip_result(output_dir, proc.stdout or "", proc.stderr or "")


def _collect_rip_result(output_dir: Path, stdout: str, stderr: str) -> RipResult:
    """Scan ``output_dir`` for ripped files and compute checksums."""
    files: dict[str, Path] = {}
    checksums: dict[str, str] = {}
    cue_path: Path | None = None
    log_path: Path | None = None

    for path in sorted(output_dir.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".flac":
            key = path.stem
            files[key] = path
            checksums[key] = _sha256_file(path)
        elif suffix == ".cue":
            cue_path = path
        elif suffix == ".log":
            log_path = path

    # Persist the cyanrip log if cyanrip did not write one.
    if log_path is None:
        log_path = output_dir / "cyanrip.log"
        log_path.write_text(stdout + "\n" + stderr, encoding="utf-8")

    accuraterip = _parse_accuraterip(stdout + "\n" + stderr, files)

    return RipResult(
        files=files,
        checksums=checksums,
        cue_path=cue_path,
        log_path=log_path,
        accuraterip=accuraterip,
        output_dir=output_dir,
    )


def _sha256_file(path: Path) -> str:
    """Compute the SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_accuraterip(text: str, files: dict[str, Path]) -> list[AccurateRipResult]:
    """Best-effort parse of AccurateRip lines from cyanrip output.

    cyanrip prints lines like ``Track 01: AccurateRip: accurate (confidence 15)``.
    The track number is extracted from the ``Track NN`` prefix; if absent,
    the first file key that parses as an integer is used as a fallback.
    """
    import re

    results: list[AccurateRipResult] = []
    fallback_track: int | None = None
    for key in sorted(files):
        try:
            fallback_track = int(key)
            break
        except ValueError:
            continue

    for line in text.splitlines():
        line_lower = line.lower()
        if "accuraterip" not in line_lower:
            continue
        # Extract track number from "Track NN" prefix.
        track_no: int | None = None
        match = re.search(r"track\s+(\d+)", line_lower)
        if match:
            track_no = int(match.group(1))
        elif fallback_track is not None:
            track_no = fallback_track
        if track_no is None:
            continue
        accurate = "accurate" in line_lower and "inaccurate" not in line_lower
        confidence: int | None = None
        crc: str | None = None
        if "confidence" in line_lower:
            with contextlib.suppress(IndexError, ValueError):
                confidence = int(
                    line_lower.split("confidence")[1].strip(" :()").split()[0].rstrip(")")
                )
        if "crc" in line_lower:
            with contextlib.suppress(IndexError):
                crc = line_lower.split("crc")[1].strip(" :").split()[0]
        results.append(
            AccurateRipResult(
                track_number=track_no,
                confidence=confidence,
                accurate=accurate,
                crc=crc,
            )
        )
    return results


__all__ = [
    "DEFAULT_CODEC",
    "VALID_STATES",
    "AccurateRipResult",
    "CyanripNotAvailableError",
    "DiscToc",
    "NoDiscError",
    "OpticalDrive",
    "ReleaseCandidate",
    "RipJob",
    "RipResult",
    "RippingError",
    "TocEntry",
    "compute_disc_id",
    "cyanrip_available",
    "detect_drives",
    "lookup_disc",
    "read_toc",
    "start_rip",
]
