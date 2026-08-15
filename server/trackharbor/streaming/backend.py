"""Streaming backend abstraction.

The StreamingBackend interface allows replacing the streaming
implementation (plan ADR-0002). The default backend streams original
files and transcodes via FFmpeg. A Navidrome/OpenSubsonic adapter can
be added later behind the same interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class StreamInfo:
    """Information about a streamable resource."""

    audio_file_id: int
    relative_path: str
    codec: str | None
    duration: float | None
    file_size: int
    # The URL path to stream this file (relative to the server root).
    stream_path: str
    # Whether this is a transcoded stream or the original file.
    transcoded: bool = False
    # The transcode profile name, if transcoded.
    profile: str | None = None
    # Gapless playback metadata (S6): sample rate, channels, for seamless transitions.
    sample_rate: int | None = None
    channels: int | None = None
    # ReplayGain gain offset in dB (S6: ReplayGain/loudness data plumbing).
    replaygain_gain_db: float | None = None


class StreamingBackend(ABC):
    """Abstract streaming backend interface."""

    @abstractmethod
    def get_stream_info(
        self,
        audio_file_id: int,
        *,
        profile: str | None = None,
    ) -> StreamInfo:
        """Return stream info for an audio file, optionally transcoded."""
        ...

    @abstractmethod
    def stream(
        self,
        audio_file_id: int,
        *,
        profile: str | None = None,
    ) -> tuple[Path, str, int]:
        """Return (file_path, content_type, file_size) for streaming.

        If profile is None, returns the original file. If profile is
        specified, returns a transcoded file (creating it if needed).
        """
        ...

    @abstractmethod
    def list_profiles(self) -> list[dict[str, Any]]:
        """List available transcode profiles."""
        ...
