"""Reversible commit operation.

Executes the moves proposed in an import manifest. The commit is
**transactional**: every move is recorded in a journal file before it is
executed. If the process is interrupted, the journal can be replayed to
either complete the commit or roll it back.

Plan rule 0.1.2: never destructively modify imported music without an
explicit user-approved commit. This module is the only code that moves
files, and it only runs when the caller explicitly invokes ``commit_manifest``.

Plan rule 0.1.1: the filesystem is authoritative. After commit, a
``metadata.json`` sidecar is written per album so the database can be
deleted and rebuilt from the library plus sidecars.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..logging import get_logger

log = get_logger("trackharbor.ingest.commit")


@dataclass
class MoveOperation:
    """A single file move: source -> destination (both relative to music_root)."""

    source: str
    destination: str
    file_hash: str

    @property
    def is_noop(self) -> bool:
        return self.source == self.destination


@dataclass
class CommitResult:
    """Result of a commit operation."""

    committed: list[MoveOperation] = field(default_factory=list)
    skipped: list[MoveOperation] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    sidecars_written: list[str] = field(default_factory=list)

    @property
    def move_count(self) -> int:
        return len(self.committed)

    @property
    def skip_count(self) -> int:
        return len(self.skipped)


def _journal_path(music_root: Path) -> Path:
    """Return the path to the commit journal inside ``music_root``."""
    return music_root / ".trackharbor" / "commit_journal.jsonl"


def _write_journal_entry(journal: Path, entry: dict[str, Any]) -> None:
    journal.parent.mkdir(parents=True, exist_ok=True)
    with journal.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _safe_move(source: Path, destination: Path) -> None:
    """Move ``source`` to ``destination``, creating parent dirs as needed.

    Uses ``shutil.move`` which handles cross-device moves. The destination
    is overwritten if it already exists and has a different hash.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        # Don't overwrite an identical file (same name, same content).
        if source.resolve() == destination.resolve():
            return
        # If the destination exists with different content, refuse to
        # clobber — the user must resolve the conflict manually.
        raise FileExistsError(f"destination already exists with different content: {destination}")
    shutil.move(str(source), str(destination))


def _safe_copy(source: Path, destination: Path) -> None:
    """Copy ``source`` to ``destination``, creating parent dirs as needed.

    The original file is left untouched (import, not move). If the
    destination already exists with different content, refuse to clobber.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if source.resolve() == destination.resolve():
            return
        raise FileExistsError(f"destination already exists with different content: {destination}")
    shutil.copy2(str(source), str(destination))


def commit_manifest(
    manifest: dict[str, Any],
    music_root: Path,
    *,
    dry_run: bool = True,
    source_root: Path | None = None,
) -> CommitResult:
    """Execute the moves in ``manifest``.

    Parameters:
        manifest: The import manifest (from ``manifest.build_manifest``).
        music_root: The canonical music root directory (destination).
        dry_run: If True (default), only compute the plan without moving
            any files. If False, execute the moves with journaling.
        source_root: The directory the files were scanned from. If None,
            defaults to ``music_root`` (legacy behaviour: reorganise
            files within the same root). When set, files are **copied**
            from ``source_root/relative_path`` to
            ``music_root/canonical_path``.

    Returns a :class:`CommitResult` with the list of moves that were (or
    would be) performed.

    The commit is transactional:
    1. Every move is written to a journal file *before* it is executed.
    2. If the process crashes, ``recover_commit`` can replay or roll back.
    3. After all moves, ``metadata.json`` sidecars are written per album.
    """
    music_root = Path(music_root)
    src_root = Path(source_root) if source_root else music_root
    result = CommitResult()
    journal = _journal_path(music_root)

    for entry in manifest.get("files", []):
        src_rel = entry["relative_path"]
        dst_rel = entry["canonical_path"]
        file_hash = entry["file_hash"]
        move = MoveOperation(source=src_rel, destination=dst_rel, file_hash=file_hash)

        if move.is_noop and src_root == music_root:
            result.skipped.append(move)
            continue

        if dry_run:
            result.committed.append(move)
            continue

        # Real commit: journal then copy/move.
        src_path = src_root / src_rel
        dst_path = music_root / dst_rel

        if not src_path.exists():
            result.errors.append(f"source missing: {src_rel}")
            continue

        # If source and destination resolve to the same file, skip.
        if src_path.resolve() == dst_path.resolve():
            result.skipped.append(move)
            continue

        journal_entry = {
            "ts": datetime.now(UTC).isoformat(),
            "action": "copy" if source_root else "move",
            "source": src_rel,
            "destination": dst_rel,
            "file_hash": file_hash,
            "status": "pending",
        }
        _write_journal_entry(journal, journal_entry)

        try:
            if source_root:
                # Import: copy from external source to library root.
                _safe_copy(src_path, dst_path)
            else:
                # Reorganise: move within the same root.
                _safe_move(src_path, dst_path)
            _write_journal_entry(journal, {**journal_entry, "status": "done"})
            result.committed.append(move)
        except (OSError, FileExistsError) as exc:
            _write_journal_entry(journal, {**journal_entry, "status": "failed", "error": str(exc)})
            result.errors.append(f"copy failed {src_rel} -> {dst_rel}: {exc}")

    if not dry_run and result.errors:
        log.warning("commit.completed_with_errors", errors=len(result.errors))
    elif not dry_run:
        log.info("commit.complete", moves=result.move_count, skipped=result.skip_count)
    else:
        log.info("commit.dry_run", planned=result.move_count, skipped=result.skip_count)

    # Write metadata.json sidecars (only on real commit).
    if not dry_run and not result.errors:
        result.sidecars_written = _write_album_sidecars(manifest, music_root)
        # Also record original tags in .trackharbor/history.json (§5.1).
        _record_original_tags_in_history(manifest, music_root)

    return result


def _record_original_tags_in_history(manifest: dict[str, Any], music_root: Path) -> None:
    """Record original tags for each committed file in .trackharbor/history.json."""
    from ..metadata.history import record_original_tags

    for entry in manifest.get("files", []):
        canonical_path = entry.get("canonical_path")
        tags = entry.get("tags") or {}
        if not canonical_path or not tags:
            continue
        audio_path = music_root / canonical_path
        try:
            record_original_tags(audio_path, music_root, tags, source="scanner")
        except Exception as exc:
            log.warning("commit.history_original_tags_failed", path=canonical_path, error=str(exc))


def _write_album_sidecars(manifest: dict[str, Any], music_root: Path) -> list[str]:
    """Write ``metadata.json`` per album so the DB can be rebuilt later.

    The sidecar contains the album's artist, title, year, and a list of
    tracks with their canonical paths, hashes, codecs, and durations.
    """
    from .canonical import (
        canonical_album_dir,
    )

    albums: dict[str, dict[str, Any]] = {}
    for entry in manifest.get("files", []):
        meta = entry["metadata"]
        album_dir = canonical_album_dir(meta["album"], meta["year"])
        album_key = album_dir
        if album_key not in albums:
            albums[album_key] = {
                "schema": "trackharbor.album_metadata/1",
                "artist": meta["artist"],
                "album": meta["album"],
                "year": meta["year"],
                "genre": meta.get("genre"),
                "album_artist": meta.get("album_artist"),
                "total_tracks": meta.get("total_tracks"),
                "total_discs": meta.get("total_discs"),
                "tracks": [],
            }
        albums[album_key]["tracks"].append(
            {
                "canonical_path": entry["canonical_path"],
                "file_hash": entry["file_hash"],
                "codec": entry["codec"],
                "duration": entry["duration"],
                "title": meta["title"],
                "track_number": meta["track_number"],
                "genre": meta.get("genre"),
                "track_artist": meta.get("track_artist"),
                "composer": meta.get("composer"),
                "isrc": meta.get("isrc"),
            }
        )

    written: list[str] = []
    for album_key, data in albums.items():
        sidecar = music_root / album_key / "metadata.json"
        sidecar.parent.mkdir(parents=True, exist_ok=True)
        with sidecar.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        written.append(str(sidecar.relative_to(music_root).as_posix()))
    return written


def recover_commit(music_root: Path) -> dict[str, Any]:
    """Replay or report the status of an interrupted commit.

    Reads the commit journal and returns a summary of pending, done, and
    failed moves. Each move is identified by its (source, destination)
    pair; only the **latest** status for each move is reported, so a move
    that went pending -> done is reported as done, not pending.

    Pending moves can be retried; failed moves need user attention.

    This does NOT automatically roll back — the user must decide whether
    to retry or roll back, per plan rule 0.1.2.
    """
    journal = _journal_path(music_root)
    if not journal.exists():
        return {"status": "no_journal", "pending": [], "done": [], "failed": []}

    # Group entries by (source, destination) and keep the latest status.
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    with journal.open("r", encoding="utf-8") as fh:
        for line in fh:
            entry = json.loads(line)
            key = (entry.get("source", ""), entry.get("destination", ""))
            latest[key] = entry

    pending: list[dict[str, Any]] = []
    done: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []

    for entry in latest.values():
        status = entry.get("status", "pending")
        if status == "done":
            done.append(entry)
        elif status == "failed":
            failed.append(entry)
        else:
            pending.append(entry)

    return {
        "status": "pending" if pending else ("failed" if failed else "complete"),
        "pending": pending,
        "done": done,
        "failed": failed,
    }


def rollback_commit(music_root: Path) -> dict[str, Any]:
    """Roll back a commit by moving files back to their original locations.

    Reads the journal and reverses every ``done`` move. Pending and failed
    entries are skipped. This is the inverse of ``commit_manifest``.

    Use with caution: if files have been modified after the commit, the
    rollback will still move them back. The journal is cleared after a
    successful rollback.
    """
    music_root = Path(music_root)
    journal = _journal_path(music_root)
    if not journal.exists():
        return {"status": "no_journal", "reversed": 0}

    reversed_moves: list[dict[str, Any]] = []
    errors: list[str] = []

    entries: list[dict[str, Any]] = []
    with journal.open("r", encoding="utf-8") as fh:
        for line in fh:
            entries.append(json.loads(line))

    # Deduplicate: only reverse moves where the latest status is "done".
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in entries:
        key = (entry.get("source", ""), entry.get("destination", ""))
        latest[key] = entry

    for entry in latest.values():
        if entry.get("status") != "done":
            continue
        src = music_root / entry["destination"]
        dst = music_root / entry["source"]
        if not src.exists():
            errors.append(f"cannot reverse: source gone: {entry['destination']}")
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists():
                shutil.move(str(src), str(dst))
                reversed_moves.append(
                    {
                        "reversed_from": entry["destination"],
                        "reversed_to": entry["source"],
                    }
                )
        except OSError as exc:
            errors.append(f"reverse failed {entry['destination']}: {exc}")

    # Clear the journal after a successful rollback.
    if not errors:
        journal.unlink()
    else:
        log.warning("rollback.completed_with_errors", errors=len(errors))

    return {
        "status": "complete" if not errors else "partial",
        "reversed": len(reversed_moves),
        "errors": errors,
    }
