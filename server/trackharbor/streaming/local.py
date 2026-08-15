"""Local streaming backend: original file streaming + FFmpeg transcoding.

The default StreamingBackend implementation. Streams original files for
LAN playback and transcodes via FFmpeg for remote profiles. Derived
files are stored in ``derived_data_root`` (plan rule 0.1.3).
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

from ..config import get_settings
from ..db.session import get_session
from ..logging import get_logger
from .backend import StreamInfo, StreamingBackend
from .profiles import get_profile, list_profiles
from .transcoder import get_or_transcode

log = get_logger("trackharbor.streaming.local")


class LocalStreamingBackend(StreamingBackend):
    """Default streaming backend using local files and FFmpeg."""

    def __init__(self, engine: Any) -> None:
        self._engine = engine

    def get_stream_info(
        self,
        audio_file_id: int,
        *,
        profile: str | None = None,
    ) -> StreamInfo:
        from ..db.models.catalog import AudioFile
        from ..db.models.radio import TrackAnalysis

        with get_session(self._engine) as session:
            af = session.get(AudioFile, audio_file_id)
            if af is None:
                raise FileNotFoundError(f"audio_file {audio_file_id} not found")

            transcoded = profile is not None and profile != "original"
            stream_path = f"/api/v1/stream/{audio_file_id}"
            if transcoded:
                stream_path += f"?profile={profile}"

            # Duration from ffprobe metadata stored on AudioFile.
            duration = None
            if af.tags:
                duration_val = af.tags.get("duration")
                if duration_val is not None:
                    with contextlib.suppress(ValueError, TypeError):
                        duration = float(duration_val)

            # Gapless metadata from ffprobe (S6).
            sample_rate = None
            channels = None
            if af.tags:
                sr_val = af.tags.get("sample_rate")
                if sr_val is not None:
                    with contextlib.suppress(ValueError, TypeError):
                        sample_rate = int(sr_val)
                ch_val = af.tags.get("channels")
                if ch_val is not None:
                    with contextlib.suppress(ValueError, TypeError):
                        channels = int(ch_val)

            # ReplayGain from audio analysis (S6).
            replaygain_db = None
            if af.track_id is not None:
                analysis = (
                    session.query(TrackAnalysis)
                    .filter(TrackAnalysis.track_id == af.track_id)
                    .order_by(TrackAnalysis.id.desc())
                    .first()
                )
                if analysis is not None and analysis.loudness is not None:
                    # EBU R128: -14 LUFS = 0 dB gain.
                    replaygain_db = -14.0 - analysis.loudness

            return StreamInfo(
                audio_file_id=audio_file_id,
                relative_path=af.relative_path,
                codec=af.codec,
                duration=duration,
                file_size=af.file_size,
                stream_path=stream_path,
                transcoded=transcoded,
                profile=profile,
                sample_rate=sample_rate,
                channels=channels,
                replaygain_gain_db=replaygain_db,
            )

    def stream(
        self,
        audio_file_id: int,
        *,
        profile: str | None = None,
        apply_replaygain: bool = False,
    ) -> tuple[Path, str, int]:
        from ..db.models.catalog import AudioFile
        from ..db.models.radio import TrackAnalysis

        settings = get_settings()
        if settings.music_root is None:
            raise RuntimeError("music_root not configured")

        with get_session(self._engine) as session:
            af = session.get(AudioFile, audio_file_id)
            if af is None:
                raise FileNotFoundError(f"audio_file {audio_file_id} not found")

            # Use canonical_path (where the file lives in the library) and
            # fall back to relative_path for legacy entries.
            rel = af.canonical_path or af.relative_path
            source_path = Path(settings.music_root) / rel

            if profile is None or profile == "original":
                # Stream the original file.
                if not source_path.is_file():
                    raise FileNotFoundError(f"audio file not on disk: {source_path}")
                content_type = _codec_to_content_type(af.codec)
                return source_path, content_type, af.file_size

            # Transcode.
            transcode_profile = get_profile(profile)
            if transcode_profile is None:
                raise ValueError(f"unknown profile: {profile}")

            # S6: Apply ReplayGain in the transcode pipeline when requested.
            # This pre-normalises transcoded streams so remote clients don't
            # need a Web Audio API gain node.
            rg_db: float | None = None
            if apply_replaygain and af.track_id is not None:
                analysis = (
                    session.query(TrackAnalysis)
                    .filter(TrackAnalysis.track_id == af.track_id)
                    .order_by(TrackAnalysis.id.desc())
                    .first()
                )
                if analysis is not None and analysis.loudness is not None:
                    rg_db = -14.0 - analysis.loudness

            derived_root = Path(settings.derived_data_root)
            transcoded = get_or_transcode(
                source_path,
                af.file_hash,
                transcode_profile,
                derived_root,
                engine=self._engine,
                audio_file_id=audio_file_id,
                replaygain_db=rg_db,
            )
            if transcoded is None:
                raise RuntimeError("transcoding failed")

            if not transcoded.is_file():
                raise FileNotFoundError(f"transcoded file not found: {transcoded}")

            return transcoded, transcode_profile.content_type, transcoded.stat().st_size

    def list_profiles(self) -> list[dict[str, Any]]:
        return list_profiles()


def _codec_to_content_type(codec: str | None) -> str:
    """Map an audio codec to a MIME content type."""
    mapping = {
        "flac": "audio/flac",
        "mp3": "audio/mpeg",
        "aac": "audio/aac",
        "m4a": "audio/mp4",
        "alac": "audio/mp4",
        "ogg": "audio/ogg",
        "opus": "audio/ogg",
        "wav": "audio/wav",
        "wv": "audio/wavpack",
        "ape": "audio/x-ape",
    }
    return mapping.get(codec or "", "application/octet-stream")
