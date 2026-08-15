"""Lyrics sidecar file I/O.

Reads and writes ``*.lyrics.json``, ``*.lyricsfile.yaml`` and ``*.lrc``
sidecar files in the canonical library layout. The JSON sidecar is the
TrackHarbor canonical in-memory representation; the Lyricsfile YAML sidecar
is the project document's "preferred rich master" (§5.1, §8.1); the LRC
file is for compatibility with external players.

All three formats are written together so the library is portable and
self-describing.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..ingest.canonical import canonical_sidecar_paths
from .schema import Lyrics, validate_lyrics


def lyrics_json_path(audio_file_path: Path, music_root: Path) -> Path:
    """Return the path to the .lyrics.json sidecar for an audio file."""
    rel = audio_file_path.relative_to(music_root).as_posix()
    sidecars = canonical_sidecar_paths(rel)
    return music_root / sidecars["lyrics_json"]


def lyricsfile_path(audio_file_path: Path, music_root: Path) -> Path:
    """Return the path to the .lyricsfile.yaml sidecar for an audio file."""
    rel = audio_file_path.relative_to(music_root).as_posix()
    sidecars = canonical_sidecar_paths(rel)
    return music_root / sidecars["lyricsfile_yaml"]


def lrc_path(audio_file_path: Path, music_root: Path) -> Path:
    """Return the path to the .lrc sidecar for an audio file."""
    rel = audio_file_path.relative_to(music_root).as_posix()
    sidecars = canonical_sidecar_paths(rel)
    return music_root / sidecars["lrc"]


def write_lyrics_json(audio_file_path: Path, music_root: Path, lyrics: Lyrics) -> str:
    """Write a .lyrics.json sidecar. Returns the relative path."""
    path = lyrics_json_path(audio_file_path, music_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(lyrics.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path.relative_to(music_root).as_posix()


def write_lyricsfile(audio_file_path: Path, music_root: Path, lyrics: Lyrics) -> str:
    """Write a .lyricsfile.yaml sidecar. Returns the relative path."""
    from .lyricsfile import write_lyricsfile as _write

    return _write(audio_file_path, music_root, lyrics)


def write_lrc(audio_file_path: Path, music_root: Path, lyrics: Lyrics) -> str:
    """Write a .lrc sidecar. Returns the relative path."""
    from .lrclib import to_lrc

    path = lrc_path(audio_file_path, music_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_lrc(lyrics), encoding="utf-8")
    return path.relative_to(music_root).as_posix()


def write_all_sidecars(
    audio_file_path: Path, music_root: Path, lyrics: Lyrics
) -> list[str]:
    """Write all three lyrics sidecars (JSON, YAML, LRC). Returns relative paths."""
    paths: list[str] = []
    paths.append(write_lyrics_json(audio_file_path, music_root, lyrics))
    paths.append(write_lyricsfile(audio_file_path, music_root, lyrics))
    paths.append(write_lrc(audio_file_path, music_root, lyrics))
    return paths


def read_lyrics_json(audio_file_path: Path, music_root: Path) -> Lyrics | None:
    """Read a .lyrics.json sidecar if it exists."""
    path = lyrics_json_path(audio_file_path, music_root)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not validate_lyrics(data):
        return None
    return Lyrics.from_dict(data)


def read_lyricsfile(audio_file_path: Path, music_root: Path) -> Lyrics | None:
    """Read a .lyricsfile.yaml sidecar if it exists."""
    from .lyricsfile import read_lyricsfile as _read

    return _read(audio_file_path, music_root)


def read_lrc(audio_file_path: Path, music_root: Path) -> Lyrics | None:
    """Read a .lrc sidecar if it exists and parse it."""
    from .lrclib import _parse_lrc

    path = lrc_path(audio_file_path, music_root)
    if not path.exists():
        return None
    lrc_text = path.read_text(encoding="utf-8")
    lines = _parse_lrc(lrc_text)
    synced = any(line.time is not None for line in lines)
    return Lyrics(
        title=audio_file_path.stem,
        artist="",
        synced=synced,
        lines=lines,
        source="lrc_file",
    )


def read_any_lyrics(audio_file_path: Path, music_root: Path) -> Lyrics | None:
    """Read lyrics from any available sidecar.

    Preference order: JSON (canonical) > Lyricsfile YAML (rich master) > LRC.
    """
    lyrics = read_lyrics_json(audio_file_path, music_root)
    if lyrics is not None:
        return lyrics
    lyrics = read_lyricsfile(audio_file_path, music_root)
    if lyrics is not None:
        return lyrics
    return read_lrc(audio_file_path, music_root)
