"""Radio job handlers: audio analysis.

These handlers belong to the radio bounded context. They import
analysis internals directly — the runner never does.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def handle_analysis(payload: dict[str, Any]) -> dict[str, Any]:
    """Handle an analysis job — run audio analysis on a track."""
    from sqlalchemy.orm import Session

    from ...analysis.analysis_provider import DummyAnalysisProvider, analyze_track
    from ...config import get_settings
    from ...db.models.catalog import AudioFile
    from ...db.session import make_engine

    audio_file_id = payload.get("audio_file_id")
    if audio_file_id is None:
        raise ValueError("analysis job requires 'audio_file_id' in payload")
    settings = get_settings()
    engine = make_engine(settings=settings)
    provider = DummyAnalysisProvider()
    with Session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is None:
            raise ValueError(f"audio_file {audio_file_id} not found")
        music_root = Path(settings.music_root or ".")
        audio_path = music_root / (af.canonical_path or af.relative_path)
        analyze_track(engine, audio_file_id, provider)
        return {"analyzed": True, "path": str(audio_path)}


def register_radio_handlers() -> None:
    """Register all radio job handlers."""
    from ..registry import register_handler

    register_handler("analysis", handle_analysis)
