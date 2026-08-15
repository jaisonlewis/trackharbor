"""LRCLIB REST client for fetching synced lyrics.

LRCLIB is a free, open-source synced lyrics database. Direct HTTP calls.

API docs: https://lrclib.net/docs
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from ..logging import get_logger
from .schema import LyricLine, Lyrics, LyricWord

log = get_logger("trackharbor.lyrics.lrclib")

LRCLIB_URL = "https://lrclib.net/api"
DEFAULT_TIMEOUT = 15.0


@dataclass
class LRCLIBResult:
    """A single LRCLIB search result."""

    track_name: str
    artist_name: str
    album_name: str | None
    duration_seconds: float | None
    synced_lyrics: str | None  # LRC format
    plain_lyrics: str | None
    id: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class LRCLIBError(Exception):
    """Raised when the LRCLIB API call fails."""


def search(
    artist: str,
    title: str,
    *,
    album: str | None = None,
    duration: float | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[LRCLIBResult]:
    """Search LRCLIB for lyrics matching the given criteria."""
    params: dict[str, str | float] = {}
    if artist:
        params["artist_name"] = artist
    if title:
        params["track_name"] = title
    if album:
        params["album_name"] = album
    if duration:
        params["duration"] = duration

    if not params:
        return []

    try:
        resp = httpx.get(f"{LRCLIB_URL}/search", params=params, timeout=timeout)
    except httpx.HTTPError as exc:
        raise LRCLIBError(f"LRCLIB search failed: {exc}") from exc

    if resp.status_code == 404:
        return []
    resp.raise_for_status()

    data: list[dict[str, Any]] = resp.json()
    results: list[LRCLIBResult] = []
    for item in data:
        results.append(
            LRCLIBResult(
                track_name=item.get("trackName", ""),
                artist_name=item.get("artistName", ""),
                album_name=item.get("albumName"),
                duration_seconds=item.get("duration"),
                synced_lyrics=item.get("syncedLyrics"),
                plain_lyrics=item.get("plainLyrics"),
                id=item.get("id"),
                extra=item,
            )
        )
    return results


def get_best_match(
    artist: str,
    title: str,
    *,
    album: str | None = None,
    duration: float | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> Lyrics | None:
    """Search LRCLIB and return the best match as a Lyrics object.

    Prefers synced lyrics over plain. Returns None if no match found.
    If the primary search (artist + title) returns nothing, retries with
    just the title as a fallback (useful for compilations where the tag
    artist doesn't match the LRCLIB entry).
    """
    results = search(artist, title, album=album, duration=duration, timeout=timeout)
    if not results and artist:
        # Fallback: search by title only (ignoring artist) to catch
        # cases where the tag artist differs from LRCLIB's artist.
        results = search("", title, album=album, duration=duration, timeout=timeout)
    if not results:
        return None

    # Prefer synced lyrics.
    best = next((r for r in results if r.synced_lyrics), results[0])

    if best.synced_lyrics:
        lines = _parse_lrc(best.synced_lyrics)
        return Lyrics(
            title=best.track_name,
            artist=best.artist_name,
            duration_seconds=best.duration_seconds,
            synced=True,
            lines=lines,
            source="lrclib",
            provenance={"lrclib_id": best.id} if best.id else {},
        )
    elif best.plain_lyrics:
        lines = [LyricLine(text=line) for line in best.plain_lyrics.split("\n") if line.strip()]
        return Lyrics(
            title=best.track_name,
            artist=best.artist_name,
            duration_seconds=best.duration_seconds,
            synced=False,
            lines=lines,
            source="lrclib",
            provenance={"lrclib_id": best.id} if best.id else {},
        )
    return None


def _parse_lrc(lrc_text: str) -> list[LyricLine]:
    """Parse LRC format into LyricLine objects.

    LRC lines look like: ``[00:12.50]First line``
    Multiple timestamps per line are supported: ``[00:12.50][01:30.00]Line``

    Enhanced LRC (word-level sync) uses inline timestamps:
    ``[00:12.50]<00:12.50>First <00:12.80>line``
    These are parsed into LyricWord objects with per-word timestamps.
    """
    import re

    lines: list[LyricLine] = []
    time_re = re.compile(r"\[(\d+):(\d{2})(?:\.(\d{1,3}))?\]")
    meta_re = re.compile(r"\[([a-zA-Z]{2,3}):(.+?)\]")

    for raw_line in lrc_text.split("\n"):
        timestamps: list[float] = []
        match = time_re.match(raw_line)
        while match:
            minutes = int(match.group(1))
            seconds = int(match.group(2))
            frac_str = match.group(3) or "0"
            frac = int(frac_str.ljust(3, "0")) / 1000.0
            timestamps.append(minutes * 60 + seconds + frac)
            raw_line = raw_line[match.end() :]
            match = time_re.match(raw_line)

        text = raw_line.strip()
        if not timestamps:
            # Check for metadata lines like [ti:Title], [ar:Artist], etc.
            meta_match = meta_re.match(text)
            if meta_match:
                lines.append(LyricLine(text=meta_match.group(2).strip()))
            elif text:
                lines.append(LyricLine(text=text))
        else:
            # Check for word-level timestamps in the text.
            words = _parse_word_timestamps(text)
            if words:
                full_text = "".join(w.text for w in words)
                for ts in timestamps:
                    lines.append(LyricLine(text=full_text, time=ts, words=words))
            else:
                for ts in timestamps:
                    lines.append(LyricLine(text=text, time=ts))

    lines.sort(key=lambda ln: ln.time if ln.time is not None else 0.0)
    return lines


def _parse_word_timestamps(text: str) -> list[LyricWord]:
    """Parse inline word-level timestamps from enhanced LRC format.

    Enhanced LRC uses <mm:ss.xxx> or <ss.xxx> inline timestamps:
    ``<00:12.50>First <00:12.80>line``

    Returns a list of LyricWord objects with timestamps, or empty list
    if no word-level timestamps are found.
    """
    import re

    word_time_re = re.compile(r"<(?:(\d+):(\d{2})(?:\.(\d{1,3}))?|(\d+(?:\.\d{1,3})?))>")
    words: list[LyricWord] = []

    pos = 0
    match = word_time_re.search(text, pos)
    if not match:
        return []

    while match:
        # Parse the timestamp.
        if match.group(4) is not None:
            # Simple format: <ss.xxx>
            time_val = float(match.group(4))
        else:
            # Full format: <mm:ss.xxx>
            minutes = int(match.group(1))
            seconds = int(match.group(2))
            frac_str = match.group(3) or "0"
            frac = int(frac_str.ljust(3, "0")) / 1000.0
            time_val = minutes * 60 + seconds + frac

        # Find the next timestamp or end of string.
        next_match = word_time_re.search(text, match.end())
        word_text = text[match.end() : next_match.start()] if next_match else text[match.end() :]

        words.append(LyricWord(text=word_text, time=time_val))
        match = next_match

    return words


def to_lrc(lyrics: Lyrics) -> str:
    """Convert a Lyrics object to LRC format text.

    When word-level timestamps are available (sync_mode="word"), outputs
    enhanced LRC format with inline <mm:ss.xxx> word timestamps.
    """
    lines: list[str] = []
    if lyrics.title:
        lines.append(f"[ti:{lyrics.title}]")
    if lyrics.artist:
        lines.append(f"[ar:{lyrics.artist}]")
    if lyrics.duration_seconds:
        lines.append(f"[length:{int(lyrics.duration_seconds)}]")
    lines.append("")

    for line in lyrics.lines:
        if line.time is not None and lyrics.synced:
            minutes = int(line.time // 60)
            seconds = line.time % 60
            prefix = f"[{minutes:02d}:{seconds:05.2f}]"

            if line.words and lyrics.sync_mode == "word":
                # Enhanced LRC with word-level timestamps.
                parts = []
                for word in line.words:
                    if word.time is not None:
                        w_min = int(word.time // 60)
                        w_sec = word.time % 60
                        parts.append(f"<{w_min:02d}:{w_sec:05.2f}>{word.text}")
                    else:
                        parts.append(word.text)
                lines.append(prefix + "".join(parts))
            else:
                lines.append(f"{prefix}{line.text}")
        else:
            lines.append(line.text)

    return "\n".join(lines)
