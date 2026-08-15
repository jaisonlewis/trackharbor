"""ffprobe media inspection wrapper.

Calls ``ffprobe`` as a subprocess to extract container/codec metadata and
embedded tag information from audio files. ffprobe is the canonical media
inspection tool (plan section 2.1, ADR-0002).

This module is read-only: it never modifies files.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


class FFprobeError(Exception):
    """Raised when ffprobe fails or returns unexpected output."""


def inspect_file(path: Path) -> dict[str, Any]:
    """Run ffprobe on ``path`` and return parsed metadata.

    Returns a dict with keys:
      - ``codec``: audio codec name (e.g. "flac", "mp3")
      - ``sample_rate``: Hz
      - ``bit_rate``: bits per second
      - ``channels``: number of audio channels
      - ``bit_depth``: bits per sample (if reported)
      - ``duration``: seconds (float)
      - ``tags``: dict of tag key -> value (artist, album, title, etc.)
      - ``has_embedded_artwork``: bool — whether a video stream (cover art) exists
      - ``format``: container format name
      - ``file_size``: bytes
    """
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=True)
    except FileNotFoundError as exc:
        raise FFprobeError("ffprobe not found on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise FFprobeError(f"ffprobe timed out on {path}") from exc
    except subprocess.CalledProcessError as exc:
        raise FFprobeError(f"ffprobe failed on {path}: {exc.stderr}") from exc

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise FFprobeError(f"ffprobe returned invalid JSON for {path}") from exc

    return _parse_ffprobe_output(data, path)


def _parse_ffprobe_output(data: dict[str, Any], path: Path) -> dict[str, Any]:
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    # Embedded artwork appears as a video stream (mjpeg, png, bmp, etc.).
    artwork_stream = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and s.get("disposition", {}).get("attached_pic", 0) == 1
        ),
        None,
    )

    tags = {}
    if audio_stream and audio_stream.get("tags"):
        tags.update(_normalise_tags(audio_stream["tags"]))
    if fmt.get("tags"):
        tags.update(_normalise_tags(fmt["tags"]))

    return {
        "codec": audio_stream.get("codec_name") if audio_stream else None,
        "sample_rate": _safe_int(audio_stream.get("sample_rate")) if audio_stream else None,
        "bit_rate": _safe_int(audio_stream.get("bit_rate") or fmt.get("bit_rate"))
        if audio_stream
        else _safe_int(fmt.get("bit_rate")),
        "channels": audio_stream.get("channels") if audio_stream else None,
        "bit_depth": _safe_int(
            audio_stream.get("bits_per_raw_sample") or audio_stream.get("bits_per_sample")
        )
        if audio_stream
        else None,
        "duration": _safe_float(
            fmt.get("duration") or (audio_stream.get("duration") if audio_stream else None)
        ),
        "tags": tags,
        "has_embedded_artwork": artwork_stream is not None,
        "format": fmt.get("format_name"),
        "file_size": _safe_int(fmt.get("size")) or path.stat().st_size,
    }


_TAG_NORMALISATIONS = {
    "artist": "artist",
    "album_artist": "album_artist",
    "albumartist": "album_artist",
    "album": "album",
    "title": "title",
    "track": "track",
    "tracknumber": "track",
    "date": "date",
    "year": "date",
    "genre": "genre",
    "disc": "disc",
    "discnumber": "disc",
    "composer": "composer",
    "isrc": "isrc",
    "label": "label",
    "publisher": "label",
    "country": "country",
    "language": "language",
    "comment": "comment",
    "lyricist": "lyricist",
    "musicbrainz_artistid": "musicbrainz_artistid",
    "musicbrainz_albumid": "musicbrainz_albumid",
    "musicbrainz_trackid": "musicbrainz_trackid",
    "musicbrainz_recordingid": "musicbrainz_trackid",
}


def _normalise_tags(raw: dict[str, Any]) -> dict[str, str]:
    """Normalise ffprobe tag keys to lowercase canonical names."""
    out: dict[str, str] = {}
    for key, value in raw.items():
        norm = _TAG_NORMALISATIONS.get(key.lower(), key.lower())
        if isinstance(value, list):
            value = value[0] if value else ""
        out[norm] = str(value).strip()
    return out


def _safe_int(v: Any) -> int | None:
    try:
        return int(v) if v is not None else None
    except (ValueError, TypeError):
        return None


def _safe_float(v: Any) -> float | None:
    try:
        return float(v) if v is not None else None
    except (ValueError, TypeError):
        return None
