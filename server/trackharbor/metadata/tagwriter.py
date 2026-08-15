"""Mutagen-based tag writing for audio files (plan §6.4).

Writes standard tags supported by each container, plus MusicBrainz IDs
where appropriate. Follows the plan's tag-writing policy:

- Do not rewrite lossy audio merely to change tags (unless force=True).
- Preserve unknown/private tags in original metadata.
- Provide a read-only audit mode before any filesystem mutation.
- Support per-field locks so manually curated values are not overwritten.

Supported formats:
- FLAC (Vorbis comments)
- MP3 (ID3v2.4)
- M4A/AAC (MP4 atoms)
- OGG/Opus (Vorbis comments)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..logging import get_logger

log = get_logger("trackharbor.metadata.tagwriter")


# Mapping of normalised field names to format-specific tag keys.
_FIELD_MAP_FLAC = {
    "artist": "artist",
    "album": "album",
    "title": "title",
    "track": "tracknumber",
    "date": "date",
    "genre": "genre",
    "album_artist": "albumartist",
    "composer": "composer",
    "disc": "discnumber",
    "isrc": "isrc",
    "label": "label",
    "country": "country",
    "language": "language",
    "comment": "comment",
    "lyricist": "lyricist",
    "musicbrainz_recording_id": "musicbrainz_recordingid",
    "musicbrainz_release_id": "musicbrainz_albumid",
    "musicbrainz_artist_id": "musicbrainz_artistid",
    "musicbrainz_album_artist_id": "musicbrainz_albumartistid",
    "musicbrainz_release_group_id": "musicbrainz_releasegroupid",
}

_FIELD_MAP_ID3 = {
    "artist": "TPE1",
    "album": "TALB",
    "title": "TIT2",
    "track": "TRCK",
    "date": "TDRC",
    "genre": "TCON",
    "album_artist": "TPE2",
    "composer": "TCOM",
    "disc": "TPOS",
    "isrc": "TSRC",
    "label": "TPUB",
    "comment": "COMM",
    "musicbrainz_recording_id": "UFID:http://musicbrainz.org",
    "musicbrainz_release_id": "TXXX:MusicBrainz Album Id",
    "musicbrainz_artist_id": "TXXX:MusicBrainz Artist Id",
    "musicbrainz_album_artist_id": "TXXX:MusicBrainz Album Artist Id",
    "musicbrainz_release_group_id": "TXXX:MusicBrainz Release Group Id",
}

_FIELD_MAP_MP4 = {
    "artist": "\xa9ART",
    "album": "\xa9alb",
    "title": "\xa9nam",
    "track": "trkn",
    "date": "\xa9day",
    "genre": "\xa9gen",
    "album_artist": "aART",
    "composer": "\xa9wrt",
    "disc": "disk",
    "isrc": "----:com.apple.iTunes:ISRC",
    "label": "----:com.apple.iTunes:LABEL",
    "comment": "\xa9cmt",
    "musicbrainz_recording_id": "----:com.apple.iTunes:MusicBrainz Track Id",
    "musicbrainz_release_id": "----:com.apple.iTunes:MusicBrainz Album Id",
    "musicbrainz_artist_id": "----:com.apple.iTunes:MusicBrainz Artist Id",
}


def _get_field_map(file_path: Path) -> dict[str, str]:
    """Return the appropriate field map for the file format."""
    ext = file_path.suffix.lower()
    if ext == ".flac":
        return _FIELD_MAP_FLAC
    elif ext == ".mp3":
        return _FIELD_MAP_ID3
    elif ext in (".m4a", ".aac", ".mp4"):
        return _FIELD_MAP_MP4
    elif ext in (".ogg", ".opus"):
        return _FIELD_MAP_FLAC  # Vorbis comments
    return _FIELD_MAP_FLAC  # Default to Vorbis comments


def write_tags(
    file_path: Path,
    tags: dict[str, Any],
    *,
    locked_fields: set[str] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Write metadata tags to an audio file using Mutagen.

    Plan §6.4 tag-writing policy:
    - Only writes fields present in ``tags``; existing tags are preserved.
    - Fields in ``locked_fields`` are never overwritten.
    - For lossy formats (MP3, AAC, OGG), tags are only written if ``force=True``
      or if the file has no existing tags (plan: don't rewrite lossy audio
      merely to change tags unless explicitly requested).

    Returns a dict with: written_fields, skipped_fields, success.
    """
    import mutagen

    if not file_path.exists():
        return {"written_fields": [], "skipped_fields": [], "success": False, "error": "file not found"}

    locked = locked_fields or set()
    field_map = _get_field_map(file_path)
    ext = file_path.suffix.lower()
    is_lossy = ext in (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".mp4")

    try:
        audio = mutagen.File(file_path)
        if audio is None:
            return {"written_fields": [], "skipped_fields": [], "success": False, "error": "unsupported format"}
    except Exception as exc:
        return {"written_fields": [], "skipped_fields": [], "success": False, "error": str(exc)}

    # Check if file already has tags.
    has_existing = len(audio.tags) > 0 if audio.tags else False

    # Don't rewrite lossy audio merely to change tags (plan §6.4).
    if is_lossy and has_existing and not force:
        log.info("tagwriter.skipped_lossy", path=str(file_path), reason="use force=True to rewrite lossy files")
        return {
            "written_fields": [],
            "skipped_fields": list(tags.keys()),
            "success": False,
            "error": "lossy file already has tags; use force=True to rewrite",
        }

    written: list[str] = []
    skipped: list[str] = []

    for field_name, field_value in tags.items():
        if field_name in locked:
            skipped.append(field_name)
            continue

        tag_key = field_map.get(field_name)
        if tag_key is None:
            skipped.append(field_name)
            continue

        try:
            # Format-specific value handling.
            if ext == ".mp3":
                _write_id3_tag(audio, tag_key, str(field_value))
            elif ext in (".m4a", ".aac", ".mp4"):
                _write_mp4_tag(audio, tag_key, field_name, field_value)
            else:
                # Vorbis comments (FLAC, OGG, Opus).
                audio[tag_key] = str(field_value)

            written.append(field_name)
        except Exception as exc:
            log.warning("tagwriter.field_error", field=field_name, error=str(exc))
            skipped.append(field_name)

    try:
        audio.save()
        log.info("tagwriter.saved", path=str(file_path), written=written, skipped=skipped)
        return {"written_fields": written, "skipped_fields": skipped, "success": True}
    except Exception as exc:
        return {"written_fields": [], "skipped_fields": list(tags.keys()), "success": False, "error": str(exc)}


def _write_id3_tag(audio: Any, tag_key: str, value: str) -> None:
    """Write a tag to an MP3 (ID3v2) file."""
    from mutagen.id3 import ID3

    if not isinstance(audio.tags, ID3):
        audio.add_tags()

    if tag_key == "TRCK":
        from mutagen.id3 import TRCK
        audio.tags.add(TRCK(encoding=3, text=value))  # type: ignore[no-untyped-call]
    elif tag_key == "TPOS":
        from mutagen.id3 import TPOS
        audio.tags.add(TPOS(encoding=3, text=value))  # type: ignore[no-untyped-call]
    elif tag_key == "TDRC":
        from mutagen.id3 import TDRC
        audio.tags.add(TDRC(encoding=3, text=value))  # type: ignore[no-untyped-call]
    elif tag_key.startswith("TXXX:"):
        from mutagen.id3 import TXXX
        desc = tag_key[5:]
        audio.tags.add(TXXX(encoding=3, desc=desc, text=value))  # type: ignore[no-untyped-call]
    elif tag_key.startswith("UFID:"):
        from mutagen.id3 import UFID
        owner = tag_key[5:]
        audio.tags.add(UFID(owner=owner, data=value.encode("utf-8")))  # type: ignore[no-untyped-call]
    elif tag_key == "COMM":
        from mutagen.id3 import COMM
        audio.tags.add(COMM(encoding=3, lang="eng", desc="", text=value))  # type: ignore[no-untyped-call]
    else:
        # Generic text frame.
        from mutagen.id3 import TextFrame
        audio.tags.add(TextFrame(encoding=3, text=value) if not hasattr(audio.tags, tag_key) else type(audio.tags[tag_key])(encoding=3, text=value))  # type: ignore[no-untyped-call]


def _write_mp4_tag(audio: Any, tag_key: str, field_name: str, value: Any) -> None:
    """Write a tag to an MP4/M4A file."""
    if tag_key == "trkn" or tag_key == "disk":
        # Track/disc numbers are tuples (n, total) in MP4.
        try:
            n = int(value)
            audio[tag_key] = [(n, 0)]
        except (ValueError, TypeError):
            audio[tag_key] = [(0, 0)]
    elif tag_key.startswith("----:"):
        # Freeform atom (MusicBrainz IDs, ISRC, etc.).
        audio[tag_key] = str(value).encode("utf-8")
    else:
        audio[tag_key] = str(value)


def read_tags(file_path: Path) -> dict[str, Any]:
    """Read all tags from an audio file using Mutagen.

    Returns a dict of normalised field names to values.
    """
    import mutagen

    if not file_path.exists():
        return {}

    try:
        audio = mutagen.File(file_path)
        if audio is None:
            return {}
    except Exception:
        return {}

    # Reverse the field map for the format.
    field_map = _get_field_map(file_path)
    reverse_map = {v: k for k, v in field_map.items()}

    result: dict[str, Any] = {}
    if audio.tags:
        for key, value in audio.tags.items():
            normalised = reverse_map.get(key)
            if normalised:
                # Extract text from mutagen's value objects.
                if isinstance(value, list) and value:
                    if isinstance(value[0], (str, int)):
                        result[normalised] = str(value[0])
                    elif hasattr(value[0], "text"):
                        result[normalised] = str(value[0].text[0]) if value[0].text else ""
                elif isinstance(value, (str, int)):
                    result[normalised] = str(value)
                elif hasattr(value, "text"):
                    result[normalised] = str(value.text[0]) if value.text else ""

    return result


def audit_tags(file_path: Path, proposed_tags: dict[str, Any]) -> dict[str, Any]:
    """Read-only audit: show what would change without modifying the file.

    Plan §6.4: provide a read-only audit mode before any filesystem mutation.
    """
    current = read_tags(file_path)
    changes: dict[str, dict[str, Any]] = {}
    for field, new_value in proposed_tags.items():
        old_value = current.get(field)
        if old_value != str(new_value):
            changes[field] = {"old": old_value, "new": str(new_value)}
    return {
        "current_tags": current,
        "proposed_changes": changes,
        "fields_unchanged": [f for f in proposed_tags if f not in changes],
    }
