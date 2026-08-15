"""Local artwork discovery and preservation.

Discovers artwork files (cover.jpg, folder.png, etc.) alongside audio
files in the library. Preserves local artwork by copying it to the
canonical album directory during commit.

Plan rule 0.1.2: local artwork is preserved, never overwritten by
downloaded artwork without explicit user approval.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..logging import get_logger

log = get_logger("trackharbor.artwork.local")

# Recognised artwork filenames (lowercase).
ARTWORK_FILENAMES: frozenset[str] = frozenset(
    {
        "cover",
        "folder",
        "album",
        "albumart",
        "front",
        "back",
        "albumartsmall",
        "cover_front",
        "cover_back",
    }
)

# Recognised artwork extensions.
ARTWORK_EXTENSIONS: frozenset[str] = frozenset(
    {
        "jpg",
        "jpeg",
        "png",
        "webp",
        "bmp",
        "tiff",
        "gif",
    }
)


@dataclass
class LocalArtwork:
    """A discovered local artwork file."""

    relative_path: str
    absolute_path: str
    filename: str
    is_cover: bool  # True if it's a front cover candidate


def is_artwork_file(path: Path) -> bool:
    """Return True if ``path`` looks like an artwork file."""
    stem = path.stem.lower()
    ext = path.suffix.lower().lstrip(".")
    return ext in ARTWORK_EXTENSIONS and stem in ARTWORK_FILENAMES


def discover_artwork(album_dir: Path, music_root: Path) -> list[LocalArtwork]:
    """Discover artwork files in an album directory.

    Looks for files like cover.jpg, folder.png, etc. in the given
    directory (not recursive).
    """
    artworks: list[LocalArtwork] = []
    if not album_dir.is_dir():
        return artworks

    for path in sorted(album_dir.iterdir()):
        if not path.is_file() or not is_artwork_file(path):
            continue
        rel = path.relative_to(music_root).as_posix()
        artworks.append(
            LocalArtwork(
                relative_path=rel,
                absolute_path=str(path),
                filename=path.name,
                is_cover=path.stem.lower() in ("cover", "folder", "front", "album"),
            )
        )

    log.debug("artwork.discovered", dir=str(album_dir), count=len(artworks))
    return artworks


# Image extensions for candidate discovery (broader than ARTWORK_EXTENSIONS).
ALL_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {"jpg", "jpeg", "png", "webp", "bmp", "tiff", "tif", "gif"}
)


def find_candidate_images(
    album_dir: Path,
    music_root: Path,
    *,
    exclude: list[LocalArtwork] | None = None,
) -> list[LocalArtwork]:
    """Find arbitrary image files in the album directory that could be album art.

    Unlike :func:`discover_artwork`, this finds ALL image files in the
    directory, not just those with recognised artwork filenames. This lets
    the user pick any image (e.g. a square image downloaded separately) as
    the album cover.

    Images already in ``exclude`` (from :func:`discover_artwork`) are skipped.
    """
    excluded_paths = {a.relative_path for a in (exclude or [])}
    candidates: list[LocalArtwork] = []
    if not album_dir.is_dir():
        return candidates

    for path in sorted(album_dir.iterdir()):
        if not path.is_file():
            continue
        ext = path.suffix.lower().lstrip(".")
        if ext not in ALL_IMAGE_EXTENSIONS:
            continue
        rel = path.relative_to(music_root).as_posix()
        if rel in excluded_paths:
            continue
        candidates.append(
            LocalArtwork(
                relative_path=rel,
                absolute_path=str(path),
                filename=path.name,
                is_cover=False,
            )
        )

    log.debug("artwork.candidates", dir=str(album_dir), count=len(candidates))
    return candidates


def canonical_artwork_filename(artwork: LocalArtwork) -> str:
    """Return the canonical filename for this artwork in the album dir."""
    return "cover.jpg" if artwork.is_cover else f"artwork_{artwork.filename}"
