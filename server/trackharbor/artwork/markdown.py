"""Markdown enrichment: ARTIST.md and ALBUM.md sidecars.

Generates and writes artist and album Markdown sidecars in the canonical
library layout. These are human-readable notes that accompany the music.

Plan S3 canonical layout:
    Music/
    └── Artist/
        ├── ARTIST.md
        └── YYYY - Album/
            ├── ALBUM.md
            ├── metadata.json
            └── cover.jpg
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..ingest.canonical import canonical_album_dir, canonical_artist_sidecar_path


@dataclass
class ArtistMarkdown:
    """Content for an ARTIST.md sidecar."""

    name: str
    musicbrainz_id: str | None = None
    biography: str | None = None
    extra: dict[str, Any] | None = None

    def render(self) -> str:
        """Render the Markdown content."""
        lines: list[str] = [f"# {self.name}", ""]
        if self.musicbrainz_id:
            lines.append(f"**MusicBrainz ID:** `{self.musicbrainz_id}`")
            lines.append("")
        if self.biography:
            lines.append(self.biography)
            lines.append("")
        if self.extra:
            for key, value in self.extra.items():
                lines.append(f"**{key.replace('_', ' ').title()}:** {value}")
            lines.append("")
        return "\n".join(lines)


@dataclass
class AlbumMarkdown:
    """Content for an ALBUM.md sidecar."""

    title: str
    artist: str
    year: int | None = None
    musicbrainz_id: str | None = None
    description: str | None = None
    extra: dict[str, Any] | None = None

    def render(self) -> str:
        """Render the Markdown content."""
        lines: list[str] = [f"# {self.title}", ""]
        if self.artist:
            lines.append(f"**Artist:** {self.artist}")
        if self.year:
            lines.append(f"**Year:** {self.year}")
        if self.musicbrainz_id:
            lines.append(f"**MusicBrainz ID:** `{self.musicbrainz_id}`")
        lines.append("")
        if self.description:
            lines.append(self.description)
            lines.append("")
        if self.extra:
            for key, value in self.extra.items():
                lines.append(f"**{key.replace('_', ' ').title()}:** {value}")
            lines.append("")
        return "\n".join(lines)


def write_artist_md(music_root: Path, artist: str, content: ArtistMarkdown) -> str:
    """Write ARTIST.md in the _artists directory. Returns the relative path."""
    rel = canonical_artist_sidecar_path(artist)
    path = music_root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.render(), encoding="utf-8")
    return rel


def write_album_md(
    music_root: Path,
    artist: str,
    album: str,
    year: int | None,
    content: AlbumMarkdown,
) -> str:
    """Write ALBUM.md in the album directory. Returns the relative path."""
    album_dir = music_root / canonical_album_dir(album, year)
    album_dir.mkdir(parents=True, exist_ok=True)
    path = album_dir / "ALBUM.md"
    path.write_text(content.render(), encoding="utf-8")
    return path.relative_to(music_root).as_posix()


def read_artist_md(music_root: Path, artist: str) -> str | None:
    """Read ARTIST.md if it exists."""
    path = music_root / canonical_artist_sidecar_path(artist)
    if path.exists():
        return path.read_text(encoding="utf-8")
    return None


def read_album_md(
    music_root: Path,
    artist: str,
    album: str,
    year: int | None,
) -> str | None:
    """Read ALBUM.md if it exists."""
    path = music_root / canonical_album_dir(album, year) / "ALBUM.md"
    if path.exists():
        return path.read_text(encoding="utf-8")
    return None
