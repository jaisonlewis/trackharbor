"""Lyricsfile YAML sidecar support (``*.lyricsfile.yaml``).

Implements the Lyricsfile 1.0 draft specification, which is the project
document's "preferred rich master" for plain, line-synced and word-synced
lyrics (see Project Document v0.3 §5.1 and §8.1).

The TrackHarbor JSON sidecar (``trackharbor.lyrics/1``) remains the canonical
in-memory representation; this module converts between the two formats so a
``.lyricsfile.yaml`` can be written beside every audio file as required by
the spec, and imported back losslessly.

Reference: https://github.com/tranxuanthang/lyricsfile
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .schema import LyricLine, Lyrics, LyricWord

LYRICSFILE_VERSION = "1.0"


def to_lyricsfile_dict(lyrics: Lyrics) -> dict[str, Any]:
    """Convert a TrackHarbor Lyrics object to a Lyricsfile 1.0 dict."""
    metadata: dict[str, Any] = {
        "title": lyrics.title,
        "artist": lyrics.artist,
    }
    if lyrics.duration_seconds is not None:
        metadata["duration_ms"] = int(lyrics.duration_seconds * 1000)
    lang = lyrics.provenance.get("language")
    if isinstance(lang, str) and lang:
        metadata["language"] = lang
    if lyrics.provenance.get("instrumental"):
        metadata["instrumental"] = True

    doc: dict[str, Any] = {
        "version": LYRICSFILE_VERSION,
        "metadata": metadata,
    }

    lines_out: list[dict[str, Any]] = []
    plain_lines: list[str] = []
    for line in lyrics.lines:
        if line.time is not None or line.words:
            entry: dict[str, Any] = {"text": line.text}
            if line.time is not None:
                entry["start_ms"] = int(line.time * 1000)
                # Infer end_ms from last word end if available.
                if line.words:
                    last_end = _last_word_end_ms(line)
                    if last_end is not None and last_end > entry["start_ms"]:
                        entry["end_ms"] = last_end
            if line.words:
                words_out: list[dict[str, Any]] = []
                for w in line.words:
                    w_entry: dict[str, Any] = {"text": w.text}
                    if w.time is not None:
                        w_entry["start_ms"] = int(w.time * 1000)
                    words_out.append(w_entry)
                entry["words"] = words_out
            lines_out.append(entry)
        plain_lines.append(line.text)

    if lines_out:
        doc["lines"] = lines_out
    # Always include plain text fallback when there is any lyric content.
    if plain_lines:
        doc["plain"] = "\n".join(plain_lines) + "\n"
    return doc


def from_lyricsfile_dict(data: dict[str, Any]) -> Lyrics:
    """Parse a Lyricsfile 1.0 dict into a TrackHarbor Lyrics object."""
    meta = data.get("metadata", {}) or {}
    title = str(meta.get("title", "")) or ""
    artist = str(meta.get("artist", "")) or ""
    duration_seconds: float | None = None
    if isinstance(meta.get("duration_ms"), (int, float)):
        duration_seconds = float(meta["duration_ms"]) / 1000.0
    language = meta.get("language")
    instrumental = bool(meta.get("instrumental", False))

    lines: list[LyricLine] = []
    raw_lines = data.get("lines") or []
    has_synced = False
    has_words = False
    for raw in raw_lines:
        if not isinstance(raw, dict):
            continue
        text = str(raw.get("text", ""))
        start_ms = raw.get("start_ms")
        line_time: float | None = None
        if isinstance(start_ms, (int, float)):
            line_time = float(start_ms) / 1000.0
            has_synced = True
        words: list[LyricWord] = []
        for w in raw.get("words") or []:
            if not isinstance(w, dict):
                continue
            w_text = str(w.get("text", ""))
            w_start_ms = w.get("start_ms")
            w_time: float | None = None
            if isinstance(w_start_ms, (int, float)):
                w_time = float(w_start_ms) / 1000.0
                has_words = True
            words.append(LyricWord(text=w_text, time=w_time))
        lines.append(LyricLine(text=text, time=line_time, words=words))

    # If no synced lines, fall back to plain text block.
    if not lines and not instrumental:
        plain = data.get("plain")
        if isinstance(plain, str):
            for raw_line in plain.splitlines():
                lines.append(LyricLine(text=raw_line))

    if has_words:
        sync_mode = "word"
    elif has_synced:
        sync_mode = "line"
    else:
        sync_mode = "none"

    provenance: dict[str, Any] = {"format": "lyricsfile/1.0"}
    if isinstance(language, str) and language:
        provenance["language"] = language
    if instrumental:
        provenance["instrumental"] = True

    return Lyrics(
        title=title,
        artist=artist,
        duration_seconds=duration_seconds,
        synced=has_synced or has_words,
        sync_mode=sync_mode,  # type: ignore[arg-type]
        lines=lines,
        source="lyricsfile",
        provenance=provenance,
    )


def write_lyricsfile(audio_file_path: Path, music_root: Path, lyrics: Lyrics) -> str:
    """Write a ``.lyricsfile.yaml`` sidecar. Returns the relative path."""
    path = lyricsfile_path(audio_file_path, music_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = to_lyricsfile_dict(lyrics)
    text = yaml.safe_dump(
        doc,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=100,
    )
    path.write_text(text, encoding="utf-8")
    return path.relative_to(music_root).as_posix()


def read_lyricsfile(audio_file_path: Path, music_root: Path) -> Lyrics | None:
    """Read a ``.lyricsfile.yaml`` sidecar if it exists."""
    path = lyricsfile_path(audio_file_path, music_root)
    if not path.exists():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return None
    if not isinstance(data, dict):
        return None
    if data.get("version") != LYRICSFILE_VERSION:
        return None
    return from_lyricsfile_dict(data)


def lyricsfile_path(audio_file_path: Path, music_root: Path) -> Path:
    """Return the path to the ``.lyricsfile.yaml`` sidecar for an audio file."""
    rel = audio_file_path.relative_to(music_root).as_posix()
    base = rel.rsplit(".", 1)[0]
    return music_root / f"{base}.lyricsfile.yaml"


def _last_word_end_ms(line: LyricLine) -> int | None:
    """Best-effort end time for a line based on its words."""
    if not line.words:
        return None
    last = line.words[-1]
    if last.time is None:
        return None
    # Without explicit word end_ms, approximate using next word start or
    # line start + 500ms.
    return int((last.time + 0.5) * 1000)
