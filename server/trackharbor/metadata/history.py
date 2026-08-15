"""``.trackharbor/history.json`` sidecar for provenance and undo history.

Project Document v0.3 §5.1 requires a ``.trackharbor/history.json`` sidecar
beside each committed audio file storing:

- Original tags (snapshot before any correction).
- Applied changes (each correction with source, confidence, timestamp).
- Source/confidence for each change.
- Undo history (which changes were rolled back and when).

This module reads and writes that sidecar. The database ``MetadataRevision``
and ``TagSnapshot`` tables remain the authoritative in-app index; the
sidecar makes the history durable on the filesystem so the library can be
rebuilt even if the database is lost.
"""

from __future__ import annotations

import contextlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "trackharbor.history/1"


def history_dir(audio_file_path: Path, music_root: Path) -> Path:
    """Return the ``.trackharbor`` directory for an audio file's album."""
    album_dir = audio_file_path.parent
    return album_dir / ".trackharbor"


def history_path(audio_file_path: Path, music_root: Path) -> Path:
    """Return the path to ``history.json`` for a single audio file.

    The file lives at ``<album>/.trackharbor/history.json`` and contains
    entries for every track in the album, keyed by canonical filename.
    """
    return history_dir(audio_file_path, music_root) / "history.json"


def _empty_history() -> dict[str, Any]:
    return {"schema": SCHEMA_VERSION, "entries": {}}


def read_history(audio_file_path: Path, music_root: Path) -> dict[str, Any]:
    """Read the album-level history.json. Returns an empty structure if missing."""
    path = history_path(audio_file_path, music_root)
    if not path.exists():
        return _empty_history()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _empty_history()
    if not isinstance(data, dict) or data.get("schema") != SCHEMA_VERSION:
        return _empty_history()
    if "entries" not in data:
        data["entries"] = {}
    return data


def write_history(
    audio_file_path: Path, music_root: Path, data: dict[str, Any]
) -> str:
    """Write the album-level history.json. Returns the relative path."""
    path = history_path(audio_file_path, music_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path.relative_to(music_root).as_posix()


def _entry_key(audio_file_path: Path, music_root: Path) -> str:
    """Return the canonical filename key for a track within history.json."""
    with contextlib.suppress(ValueError):
        audio_file_path.relative_to(music_root)
    return audio_file_path.name


def record_original_tags(
    audio_file_path: Path,
    music_root: Path,
    tags: dict[str, str],
    source: str = "scanner",
) -> str:
    """Record the original tags for a file at import time.

    This is the baseline snapshot that can be restored on undo. If an entry
    already exists, the original tags are not overwritten.
    """
    data = read_history(audio_file_path, music_root)
    key = _entry_key(audio_file_path, music_root)
    entry = data["entries"].setdefault(
        key,
        {
            "original_tags": {},
            "changes": [],
        },
    )
    if not entry.get("original_tags"):
        entry["original_tags"] = dict(tags)
        entry["original_tags_source"] = source
        entry["original_tags_recorded_at"] = datetime.now(UTC).isoformat()
    return write_history(audio_file_path, music_root, data)


def record_change(
    audio_file_path: Path,
    music_root: Path,
    *,
    before: dict[str, Any],
    after: dict[str, Any],
    source: str,
    confidence: float | None = None,
    actor: str = "system",
    reason: str = "",
    snapshot_id: int | None = None,
    reversed: bool = False,
) -> str:
    """Record a metadata change (correction, manual edit, AI suggestion) in history."""
    data = read_history(audio_file_path, music_root)
    key = _entry_key(audio_file_path, music_root)
    entry = data["entries"].setdefault(
        key,
        {"original_tags": {}, "changes": []},
    )
    change: dict[str, Any] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "source": source,
        "actor": actor,
        "before": before,
        "after": after,
    }
    if confidence is not None:
        change["confidence"] = confidence
    if reason:
        change["reason"] = reason
    if snapshot_id is not None:
        change["snapshot_id"] = snapshot_id
    if reversed:
        change["reversed"] = True
        change["reversed_at"] = datetime.now(UTC).isoformat()
    entry["changes"].append(change)
    return write_history(audio_file_path, music_root, data)


def mark_reversed(
    audio_file_path: Path,
    music_root: Path,
    snapshot_id: int,
) -> bool:
    """Mark a change as reversed in the history sidecar. Returns True if found."""
    data = read_history(audio_file_path, music_root)
    key = _entry_key(audio_file_path, music_root)
    entry = data["entries"].get(key)
    if not entry:
        return False
    for change in entry.get("changes", []):
        if change.get("snapshot_id") == snapshot_id and not change.get("reversed"):
            change["reversed"] = True
            change["reversed_at"] = datetime.now(UTC).isoformat()
            write_history(audio_file_path, music_root, data)
            return True
    return False


def get_original_tags(
    audio_file_path: Path, music_root: Path
) -> dict[str, str] | None:
    """Return the original tags recorded at import time, or None."""
    data = read_history(audio_file_path, music_root)
    key = _entry_key(audio_file_path, music_root)
    entry = data["entries"].get(key)
    if not entry:
        return None
    tags = entry.get("original_tags")
    return dict(tags) if tags else None


def get_change_history(
    audio_file_path: Path, music_root: Path
) -> list[dict[str, Any]]:
    """Return the list of recorded changes for a file."""
    data = read_history(audio_file_path, music_root)
    key = _entry_key(audio_file_path, music_root)
    entry = data["entries"].get(key)
    if not entry:
        return []
    return list(entry.get("changes", []))
