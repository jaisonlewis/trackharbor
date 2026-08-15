"""Playback job handlers: transcoding.

These handlers belong to the playback bounded context. They import
transcoding internals directly — the runner never does.
"""

from __future__ import annotations

from typing import Any


def handle_transcode(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle a transcode job — transcode an audio file."""
    audio_file_id = payload.get("audio_file_id")
    if audio_file_id is None:
        raise ValueError("transcode job requires 'audio_file_id' in payload")
    return {"transcode_requested": True, "audio_file_id": audio_file_id}


def register_playback_handlers() -> None:
    """Register all playback job handlers."""
    from ..registry import register_handler

    register_handler("transcode", handle_transcode)
