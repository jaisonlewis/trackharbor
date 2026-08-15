"""Ripper backend interface (§18.2, §7).

A ripper backend wraps a mature CD-ripping engine (Cyanrip, cdparanoia,
EAC, etc.) behind a uniform adapter. The adapter handles drive detection,
disc identification, ripping, verification, and output organisation.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class RipState(StrEnum):
    """State machine for a rip job (§7)."""

    DISC_DETECTED = "disc_detected"
    IDENTIFYING = "identifying"
    AWAITING_RELEASE_SELECTION = "awaiting_release_selection"
    RIPPING = "ripping"
    VERIFYING = "verifying"
    ENRICHING = "enriching"
    COMMITTING = "committing"
    INDEXED = "indexed"
    # Failure states.
    READ_ERROR = "read_error"
    NO_MATCH = "no_match"
    VERIFY_WARNING = "verify_warning"
    USER_CANCELLED = "user_cancelled"


@dataclass
class DiscInfo:
    """Information about an optical drive and its disc."""

    device: str
    name: str
    has_disc: bool


@dataclass
class TocTrack:
    """A single track entry from the disc table of contents."""

    number: int
    start_sector: int
    end_sector: int
    frames: int


@dataclass
class DiscToc:
    """The table of contents of an audio CD."""

    disc_id: str  # MusicBrainz Disc ID
    first_track: int
    last_track: int
    leadout_sector: int
    tracks: list[TocTrack] = field(default_factory=list)


@dataclass
class RipResult:
    """The result of a completed rip job."""

    success: bool
    output_files: list[str] = field(default_factory=list)
    log_path: str | None = None
    cue_path: str | None = None
    accuraterip: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


class RipperBackend(ABC):
    """Interface for CD-ripping backends."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Backend identifier (e.g. 'cyanrip', 'cdparanoia')."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the ripping tool is installed and usable."""

    @abstractmethod
    def detect_drives(self) -> list[DiscInfo]:
        """Detect optical drives on this host."""

    @abstractmethod
    def read_toc(self, device: str) -> DiscToc | None:
        """Read the table of contents of the disc in ``device``."""

    @abstractmethod
    def rip(
        self,
        device: str,
        output_dir: Path,
        *,
        musicbrainz_release_id: str | None = None,
        codec: str = "flac",
        **kwargs: Any,
    ) -> RipResult:
        """Rip the disc in ``device`` to ``output_dir``."""
