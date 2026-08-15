"""Transcode profiles for streaming.

Defines quality profiles for transcoding audio via FFmpeg. Derived files
are stored in ``derived_data_root`` (NOT in the canonical library, per
plan rule 0.1.3).

Profiles:
- ``original``: no transcoding, stream the original file
- ``opus_160``: Opus 160kbps — default remote profile (S6 plan default)
- ``opus_128``: Opus 128kbps for remote/mobile
- ``opus_96``: Opus 96kbps for constrained remote
- ``opus_64``: Opus 64kbps for low bandwidth
- ``opus_256``: Opus 256kbps for high-quality remote
- ``mp3_192``: MP3 192kbps for compatibility
- ``aac_m4a_192``: AAC/M4A 192kbps for Apple device compatibility / export
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class TranscodeProfile:
    """A transcode profile defining how to convert audio for streaming."""

    name: str
    codec: str  # FFmpeg codec name (e.g. "libopus", "libmp3lame")
    container: str  # File extension (e.g. "opus", "mp3")
    bitrate: str  # FFmpeg bitrate spec (e.g. "128k")
    content_type: str  # MIME type for the output
    description: str
    # Whether this profile is suitable for file export (not just streaming).
    export: bool = False


# Available transcode profiles.
PROFILES: dict[str, TranscodeProfile] = {
    "opus_160": TranscodeProfile(
        name="opus_160",
        codec="libopus",
        container="opus",
        bitrate="160k",
        content_type="audio/ogg",
        description="Opus 160kbps - default remote profile (S6)",
    ),
    "opus_128": TranscodeProfile(
        name="opus_128",
        codec="libopus",
        container="opus",
        bitrate="128k",
        content_type="audio/ogg",
        description="Opus 128kbps - good quality for remote/mobile",
    ),
    "opus_96": TranscodeProfile(
        name="opus_96",
        codec="libopus",
        container="opus",
        bitrate="96k",
        content_type="audio/ogg",
        description="Opus 96kbps - constrained bandwidth remote",
    ),
    "opus_64": TranscodeProfile(
        name="opus_64",
        codec="libopus",
        container="opus",
        bitrate="64k",
        content_type="audio/ogg",
        description="Opus 64kbps - low bandwidth remote",
    ),
    "opus_256": TranscodeProfile(
        name="opus_256",
        codec="libopus",
        container="opus",
        bitrate="256k",
        content_type="audio/ogg",
        description="Opus 256kbps - high quality remote (optional)",
    ),
    "mp3_192": TranscodeProfile(
        name="mp3_192",
        codec="libmp3lame",
        container="mp3",
        bitrate="192k",
        content_type="audio/mpeg",
        description="MP3 192kbps - broad compatibility",
        export=True,
    ),
    "aac_m4a_192": TranscodeProfile(
        name="aac_m4a_192",
        codec="aac",
        container="m4a",
        bitrate="192k",
        content_type="audio/mp4",
        description="AAC/M4A 192kbps - Apple device compatibility / export",
        export=True,
    ),
}

# Default remote profile per S6 plan: "Remote: Opus 160 kbps".
DEFAULT_REMOTE_PROFILE = "opus_160"


def get_profile(name: str) -> TranscodeProfile | None:
    """Return a transcode profile by name, or None if not found."""
    return PROFILES.get(name)


def list_profiles() -> list[dict[str, Any]]:
    """List all available transcode profiles."""
    return [
        {
            "name": p.name,
            "codec": p.codec,
            "container": p.container,
            "bitrate": p.bitrate,
            "content_type": p.content_type,
            "description": p.description,
        }
        for p in PROFILES.values()
    ]
