"""TrackHarbor lyrics JSON schema (``trackharbor.lyrics/1``).

The canonical lyrics format is a TrackHarbor-owned JSON sidecar, NOT
Lyricsfile (ADR-0003). The schema supports plain, line-synced, and
word-synced lyrics.

Schema version: ``trackharbor.lyrics/1``

Sync modes:
- ``none``: plain lyrics, no timestamps.
- ``line``: line-level timestamps (``LyricLine.time``).
- ``word``: word-level timestamps (``LyricWord.time`` within each line).

Example (word-synced):
```json
{
  "schema": "trackharbor.lyrics/1",
  "title": "Decades",
  "artist": "Joy Division",
  "duration_seconds": 350.5,
  "synced": true,
  "sync_mode": "word",
  "lines": [
    {
      "time": 12.5,
      "text": "First line",
      "words": [
        {"time": 12.5, "text": "First"},
        {"time": 12.8, "text": "line"}
      ]
    }
  ],
  "source": "lrclib",
  "provenance": {"lrclib_id": 12345}
}
```
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

SCHEMA_VERSION = "trackharbor.lyrics/1"

SyncMode = Literal["none", "line", "word"]


@dataclass
class LyricWord:
    """A single word with an optional sync timestamp for word-level karaoke."""

    text: str
    time: float | None = None  # seconds from start; None if unsynced

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"text": self.text}
        if self.time is not None:
            d["time"] = self.time
        return d


@dataclass
class LyricLine:
    """A single lyric line with optional line-level and word-level sync.

    The ``voice`` field supports overlapping vocal lines (S10): duets,
    backing vocals, and call-and-response. Lines with the same timestamp
    but different ``voice`` values are rendered simultaneously. Common
    values: ``"lead"``, ``"backing"``, ``"duet"``, ``"response"``.
    """

    text: str
    time: float | None = None  # line-level timestamp; None for unsynced
    words: list[LyricWord] = field(default_factory=list)  # word-level timestamps
    voice: str = "lead"  # vocal track identifier for overlapping lines

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"text": self.text}
        if self.time is not None:
            d["time"] = self.time
        if self.words:
            d["words"] = [w.to_dict() for w in self.words]
        if self.voice != "lead":
            d["voice"] = self.voice
        return d


@dataclass
class Lyrics:
    """A complete lyrics document."""

    title: str
    artist: str
    duration_seconds: float | None = None
    synced: bool = False
    sync_mode: SyncMode = "none"  # "none", "line", or "word"
    lines: list[LyricLine] = field(default_factory=list)
    source: str = "unknown"  # "lrclib", "manual", "lyricsfile_import", etc.
    provenance: dict[str, Any] = field(default_factory=dict)
    # If True, user has manually edited these lyrics and automated fetch
    # (LRCLIB, etc.) must NOT overwrite them. Plan S4 acceptance:
    # "User-edited lyrics are never silently overwritten."
    locked_by_user: bool = False

    def to_dict(self) -> dict[str, Any]:
        # Infer sync_mode if not explicitly set.
        mode = self.sync_mode
        if mode == "none" and self.synced:
            mode = "word" if any(line.words for line in self.lines) else "line"
        return {
            "schema": SCHEMA_VERSION,
            "title": self.title,
            "artist": self.artist,
            "duration_seconds": self.duration_seconds,
            "synced": self.synced,
            "sync_mode": mode,
            "lines": [line.to_dict() for line in self.lines],
            "source": self.source,
            "provenance": self.provenance,
            "locked_by_user": self.locked_by_user,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Lyrics:
        """Parse a lyrics JSON document."""
        lines: list[LyricLine] = []
        for line in data.get("lines", []):
            words = [
                LyricWord(
                    text=w["text"],
                    time=w.get("time"),
                )
                for w in line.get("words", [])
            ]
            lines.append(
                LyricLine(
                    text=line["text"],
                    time=line.get("time"),
                    words=words,
                    voice=line.get("voice", "lead"),
                )
            )
        # Determine sync_mode: explicit field, or infer from data.
        raw_mode = data.get("sync_mode")
        sync_mode: Literal["none", "line", "word"]
        if raw_mode in ("none", "line", "word"):
            sync_mode = raw_mode
        elif data.get("synced", False):
            # Check if any line has word-level timestamps.
            has_words = any(line.words for line in lines)
            sync_mode = "word" if has_words else "line"
        else:
            sync_mode = "none"
        return cls(
            title=data.get("title", ""),
            artist=data.get("artist", ""),
            duration_seconds=data.get("duration_seconds"),
            synced=data.get("synced", False),
            sync_mode=sync_mode,
            lines=lines,
            source=data.get("source", "unknown"),
            provenance=data.get("provenance", {}),
            locked_by_user=data.get("locked_by_user", False),
        )


def validate_lyrics(data: dict[str, Any]) -> bool:
    """Validate that a dict conforms to the trackharbor.lyrics/1 schema."""
    if data.get("schema") != SCHEMA_VERSION:
        return False
    if "title" not in data or "artist" not in data:
        return False
    if "lines" not in data or not isinstance(data["lines"], list):
        return False
    for line in data["lines"]:
        if "text" not in line:
            return False
        if "words" in line and not isinstance(line["words"], list):
            return False
        if "words" in line:
            for word in line["words"]:
                if "text" not in word:
                    return False
    return True
