"""Artwork API endpoints (S3).

GET    /api/v1/artwork/discover/{audio_file_id}  — discover local artwork
POST   /api/v1/artwork/fetch/{album_id}          — fetch from Cover Art Archive
GET    /api/v1/artwork/album/{album_id}/cover    — serve the album cover image
POST   /api/v1/artwork/album/{album_id}/select   — select a discovered image as cover
POST   /api/v1/artwork/album/{album_id}/upload   — upload user artwork as cover
GET    /api/v1/artwork/artist/{artist_id}/md     — get ARTIST.md
POST   /api/v1/artwork/artist/{artist_id}/md     — write ARTIST.md
GET    /api/v1/artwork/album/{album_id}/md       — get ALBUM.md
POST   /api/v1/artwork/album/{album_id}/md       — write ALBUM.md
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.engine import Engine

from ..artwork.local import discover_artwork, find_candidate_images
from ..artwork.markdown import (
    AlbumMarkdown,
    ArtistMarkdown,
    read_album_md,
    read_artist_md,
    write_album_md,
    write_artist_md,
)
from ..config import get_settings
from ..db.session import get_session
from .deps import get_engine_dependency

router = APIRouter(prefix="/api/v1/artwork", tags=["artwork"])


# --- Models ----------------------------------------------------------------


class ArtworkInfo(BaseModel):
    """Discovered artwork info."""

    relative_path: str
    filename: str
    is_cover: bool
    is_square: bool = False
    width: int | None = None
    height: int | None = None
    thumbnail_url: str | None = None


class DiscoverArtworkResponse(BaseModel):
    """Response from artwork discovery."""

    audio_file_id: int
    album_id: int | None = None
    album_dir: str | None = None
    artworks: list[ArtworkInfo] = Field(default_factory=list)
    current_cover: str | None = None


class FetchArtworkRequest(BaseModel):
    """Request to fetch artwork from Cover Art Archive."""

    musicbrainz_release_id: str | None = None
    overwrite: bool = Field(default=False, description="Overwrite existing local artwork")


class FetchArtworkResponse(BaseModel):
    """Response from artwork fetch."""

    album_id: int
    fetched: bool
    url: str | None = None
    saved_path: str | None = None
    error: str | None = None


class SelectArtworkRequest(BaseModel):
    """Request to select a discovered image as the album cover."""

    relative_path: str = Field(..., description="Relative path of the image to use as cover")


class SelectArtworkResponse(BaseModel):
    """Response from artwork selection."""

    album_id: int
    selected: bool
    cover_path: str | None = None
    error: str | None = None


class UploadArtworkResponse(BaseModel):
    """Response from artwork upload."""

    album_id: int
    uploaded: bool
    cover_path: str | None = None
    error: str | None = None


class ArtistMDRequest(BaseModel):
    """Request to write ARTIST.md."""

    name: str
    musicbrainz_id: str | None = None
    biography: str | None = None
    extra: dict[str, Any] | None = None


class ArtistMDResponse(BaseModel):
    """ARTIST.md content."""

    content: str | None = None
    path: str | None = None


class AlbumMDRequest(BaseModel):
    """Request to write ALBUM.md."""

    title: str
    artist: str
    year: int | None = None
    musicbrainz_id: str | None = None
    description: str | None = None
    extra: dict[str, Any] | None = None


class AlbumMDResponse(BaseModel):
    """ALBUM.md content."""

    content: str | None = None
    path: str | None = None


# --- Helpers ----------------------------------------------------------------


def _get_album_dir(engine: Engine, album_id: int, music_root: Path) -> Path | None:
    """Find the canonical album directory for an album by looking at its tracks' audio files."""
    from ..db.models.catalog import AudioFile, Track

    with get_session(engine) as session:
        # Get the first audio file for any track in this album.
        row = session.scalars(
            select(AudioFile)
            .join(Track, AudioFile.track_id == Track.id)
            .where(Track.album_id == album_id)
            .limit(1)
        ).first()
        if row is None:
            return None
        rel = row.canonical_path or row.relative_path
        file_path = music_root / rel
        return file_path.parent


def _get_image_dimensions(path: Path) -> tuple[int | None, int | None]:
    """Get image dimensions using PIL if available, else (None, None)."""
    try:
        from PIL import Image

        with Image.open(path) as img:
            return img.width, img.height
    except Exception:
        return None, None


def _serve_thumbnail(path: Path, size: int) -> Response | None:
    """Generate and return a JPEG thumbnail of ``size`` px, or None on failure."""
    try:
        from io import BytesIO

        from PIL import Image

        with Image.open(path) as img:
            img.thumbnail((size, size))
            buf = BytesIO()
            img.save(buf, format="JPEG", quality=85)
            return Response(content=buf.getvalue(), media_type="image/jpeg")
    except Exception:
        return None


# --- Endpoints -------------------------------------------------------------


@router.get("/discover/{audio_file_id}", response_model=DiscoverArtworkResponse)
def get_discover(
    audio_file_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> DiscoverArtworkResponse:
    """Discover local artwork files alongside an audio file.

    Finds both standard artwork filenames (cover.jpg, folder.png, etc.) and
    arbitrary square images in the album directory that could be album art.
    """
    from ..db.models.catalog import AudioFile, Track

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is None:
            raise HTTPException(status_code=404, detail=f"audio_file {audio_file_id} not found")

        music_root = Path(settings.music_root)
        rel = af.canonical_path or af.relative_path
        file_path = music_root / rel
        album_dir = file_path.parent

        # Find album_id from the track.
        album_id = None
        if af.track_id:
            track = session.get(Track, af.track_id)
            if track:
                album_id = track.album_id

        # Standard artwork filenames.
        standard = discover_artwork(album_dir, music_root)
        # Arbitrary candidate images (square images, etc.).
        candidates = find_candidate_images(album_dir, music_root, exclude=standard)

        # Merge: standard first, then candidates.
        all_artworks: list[ArtworkInfo] = []
        seen_paths: set[str] = set()
        for a in standard + candidates:
            if a.relative_path in seen_paths:
                continue
            seen_paths.add(a.relative_path)
            w, h = _get_image_dimensions(music_root / a.relative_path)
            all_artworks.append(
                ArtworkInfo(
                    relative_path=a.relative_path,
                    filename=a.filename,
                    is_cover=a.is_cover,
                    is_square=(w is not None and h is not None and w == h),
                    width=w,
                    height=h,
                )
            )

        # Check for current cover.jpg.
        cover_path = album_dir / "cover.jpg"
        current_cover = None
        if cover_path.exists():
            current_cover = cover_path.relative_to(music_root).as_posix()

        return DiscoverArtworkResponse(
            audio_file_id=audio_file_id,
            album_id=album_id,
            album_dir=album_dir.relative_to(music_root).as_posix()
            if album_dir != music_root
            else None,
            artworks=all_artworks,
            current_cover=current_cover,
        )


@router.post("/fetch/{album_id}", response_model=FetchArtworkResponse)
def post_fetch(
    album_id: int,
    request: FetchArtworkRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> FetchArtworkResponse:
    """Fetch album artwork from the Cover Art Archive and save it to the album dir."""
    from ..artwork.coverart import CoverArtError, get_front_cover_url
    from ..db.models.catalog import Album

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    music_root = Path(settings.music_root)

    with get_session(engine) as session:
        album = session.get(Album, album_id)
        if album is None:
            raise HTTPException(status_code=404, detail=f"album {album_id} not found")

        # Get the MusicBrainz release ID from the request or album.
        mb_id = request.musicbrainz_release_id or album.musicbrainz_id
        if not mb_id:
            return FetchArtworkResponse(
                album_id=album_id, fetched=False, error="no MusicBrainz release ID"
            )

        try:
            url = get_front_cover_url(mb_id)
        except CoverArtError as exc:
            return FetchArtworkResponse(album_id=album_id, fetched=False, error=str(exc))

        if url is None:
            return FetchArtworkResponse(album_id=album_id, fetched=False, error="no artwork found")

        # Find the album directory.
        album_dir = _get_album_dir(engine, album_id, music_root)
        if album_dir is None:
            return FetchArtworkResponse(
                album_id=album_id, fetched=False, error="album directory not found"
            )

        cover_path = album_dir / "cover.jpg"
        if cover_path.exists() and not request.overwrite:
            return FetchArtworkResponse(
                album_id=album_id,
                fetched=True,
                url=url,
                saved_path=cover_path.relative_to(music_root).as_posix(),
            )

        # Download the image and save as cover.jpg.
        try:
            resp = httpx.get(url, follow_redirects=True, timeout=15.0)
            resp.raise_for_status()
            cover_path.parent.mkdir(parents=True, exist_ok=True)
            cover_path.write_bytes(resp.content)
        except Exception as exc:
            return FetchArtworkResponse(
                album_id=album_id, fetched=False, url=url, error=f"download failed: {exc}"
            )

        return FetchArtworkResponse(
            album_id=album_id,
            fetched=True,
            url=url,
            saved_path=cover_path.relative_to(music_root).as_posix(),
        )


@router.get("/album/{album_id}/cover")
def get_album_cover(
    album_id: int,
    size: int | None = Query(default=None, description="Optional thumbnail size in pixels"),
    engine: Engine = Depends(get_engine_dependency),
) -> Response:
    """Serve the album cover image.

    Looks for cover.jpg (or other recognised artwork filenames) in the album
    directory. If ``size`` is provided, generates a thumbnail using PIL.
    Returns a 404 with a JSON body if no artwork is found.
    """
    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    music_root = Path(settings.music_root)
    album_dir = _get_album_dir(engine, album_id, music_root)
    if album_dir is None or not album_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"album {album_id} directory not found")

    # Look for cover.jpg first, then other standard names.
    cover_path = None
    for name in ("cover.jpg", "cover.png", "folder.jpg", "folder.png", "front.jpg", "album.jpg"):
        candidate = album_dir / name
        if candidate.exists():
            cover_path = candidate
            break

    if cover_path is None:
        raise HTTPException(status_code=404, detail="no artwork found for album")

    media_type = "image/jpeg"
    if cover_path.suffix.lower() == ".png":
        media_type = "image/png"
    elif cover_path.suffix.lower() == ".webp":
        media_type = "image/webp"

    if size is not None and size > 0:
        # Generate a thumbnail.
        try:

            thumb = _serve_thumbnail(cover_path, size)
            if thumb is not None:
                return thumb
        except Exception:
            pass  # Fall through to serve the full image.

    return Response(content=cover_path.read_bytes(), media_type=media_type)


@router.get("/image/{file_path:path}")
def get_image_by_path(
    file_path: str,
    size: int | None = Query(default=None, description="Optional thumbnail size in pixels"),
) -> Response:
    """Serve any image file from the canonical library by its relative path.

    Used for displaying discovered candidate artwork images in the UI.
    The path must be relative to ``music_root`` and the file must have an
    image extension.
    """
    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    music_root = Path(settings.music_root)
    full_path = music_root / file_path

    # Security: ensure the path is within music_root.
    try:
        full_path.resolve().relative_to(music_root.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid path") from exc

    if not full_path.exists() or not full_path.is_file():
        raise HTTPException(status_code=404, detail="image not found")

    ext = full_path.suffix.lower().lstrip(".")
    if ext not in ("jpg", "jpeg", "png", "webp", "bmp", "gif", "tiff", "tif"):
        raise HTTPException(status_code=400, detail="not an image file")

    media_type = "image/jpeg"
    if ext == "png":
        media_type = "image/png"
    elif ext == "webp":
        media_type = "image/webp"
    elif ext == "gif":
        media_type = "image/gif"
    elif ext == "bmp":
        media_type = "image/bmp"

    if size is not None and size > 0:
        thumb = _serve_thumbnail(full_path, size)
        if thumb is not None:
            return thumb

    return Response(content=full_path.read_bytes(), media_type=media_type)


@router.post("/album/{album_id}/select", response_model=SelectArtworkResponse)
def post_select_artwork(
    album_id: int,
    request: SelectArtworkRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> SelectArtworkResponse:
    """Select a discovered image file as the album cover.

    Copies the selected image to ``cover.jpg`` in the album directory,
    overwriting any existing cover.
    """
    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    music_root = Path(settings.music_root)
    album_dir = _get_album_dir(engine, album_id, music_root)
    if album_dir is None:
        raise HTTPException(status_code=404, detail=f"album {album_id} directory not found")

    src = music_root / request.relative_path
    # Security: ensure the source path is within music_root.
    try:
        src.resolve().relative_to(music_root.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid path") from exc

    if not src.exists() or not src.is_file():
        raise HTTPException(status_code=404, detail=f"image not found: {request.relative_path}")

    cover_path = album_dir / "cover.jpg"
    # If source is already the cover, no-op.
    if src.resolve() == cover_path.resolve():
        return SelectArtworkResponse(
            album_id=album_id,
            selected=True,
            cover_path=str(cover_path.relative_to(music_root).as_posix()),
        )
    try:
        cover_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(cover_path))
    except OSError as exc:
        return SelectArtworkResponse(album_id=album_id, selected=False, error=str(exc))

    return SelectArtworkResponse(
        album_id=album_id,
        selected=True,
        cover_path=cover_path.relative_to(music_root).as_posix(),
    )


@router.post("/album/{album_id}/upload", response_model=UploadArtworkResponse)
def post_upload_artwork(
    album_id: int,
    file: UploadFile = File(...),
    engine: Engine = Depends(get_engine_dependency),
) -> UploadArtworkResponse:
    """Upload a user-provided image as the album cover.

    Saves the uploaded image as ``cover.jpg`` in the album directory,
    overwriting any existing cover.
    """
    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    music_root = Path(settings.music_root)
    album_dir = _get_album_dir(engine, album_id, music_root)
    if album_dir is None:
        raise HTTPException(status_code=404, detail=f"album {album_id} directory not found")

    # Validate it's an image by content type OR filename extension.
    allowed_types = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/bmp"}
    allowed_exts = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
    filename = file.filename or ""
    file_ext = Path(filename).suffix.lower()
    is_image_type = (file.content_type in allowed_types) if file.content_type else False
    is_image_ext = file_ext in allowed_exts
    if not is_image_type and not is_image_ext:
        raise HTTPException(
            status_code=400,
            detail=f"invalid file type: {file.content_type or 'unknown'} ({filename}). expected an image.",
        )

    cover_path = album_dir / "cover.jpg"
    try:
        cover_path.parent.mkdir(parents=True, exist_ok=True)
        with cover_path.open("wb") as f:
            shutil.copyfileobj(file.file, f)
    except OSError as exc:
        return UploadArtworkResponse(album_id=album_id, uploaded=False, error=str(exc))
    finally:
        file.file.close()

    return UploadArtworkResponse(
        album_id=album_id,
        uploaded=True,
        cover_path=cover_path.relative_to(music_root).as_posix(),
    )


@router.get("/artist/{artist_id}/md", response_model=ArtistMDResponse)
def get_artist_md(
    artist_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> ArtistMDResponse:
    """Get the ARTIST.md content for an artist."""
    from ..db.models.catalog import Artist

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    with get_session(engine) as session:
        artist = session.get(Artist, artist_id)
        if artist is None:
            raise HTTPException(status_code=404, detail=f"artist {artist_id} not found")

        content = read_artist_md(Path(settings.music_root), artist.name)
        if content is None:
            return ArtistMDResponse(content=None)
        return ArtistMDResponse(content=content)


@router.post("/artist/{artist_id}/md", response_model=ArtistMDResponse)
def post_artist_md(
    artist_id: int,
    request: ArtistMDRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> ArtistMDResponse:
    """Write ARTIST.md for an artist."""
    from ..db.models.catalog import Artist

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    with get_session(engine) as session:
        artist = session.get(Artist, artist_id)
        if artist is None:
            raise HTTPException(status_code=404, detail=f"artist {artist_id} not found")

        content = ArtistMarkdown(
            name=request.name or artist.name,
            musicbrainz_id=request.musicbrainz_id or artist.musicbrainz_id,
            biography=request.biography,
            extra=request.extra,
        )
        path = write_artist_md(Path(settings.music_root), artist.name, content)
        return ArtistMDResponse(content=content.render(), path=path)


@router.get("/album/{album_id}/md", response_model=AlbumMDResponse)
def get_album_md(
    album_id: int,
    engine: Engine = Depends(get_engine_dependency),
) -> AlbumMDResponse:
    """Get the ALBUM.md content for an album."""
    from ..db.models.catalog import Album, Artist

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    with get_session(engine) as session:
        album = session.get(Album, album_id)
        if album is None:
            raise HTTPException(status_code=404, detail=f"album {album_id} not found")
        artist = session.get(Artist, album.artist_id) if album.artist_id else None

        content = read_album_md(
            Path(settings.music_root),
            artist.name if artist else "Unknown",
            album.title,
            album.year,
        )
        if content is None:
            return AlbumMDResponse(content=None)
        return AlbumMDResponse(content=content)


@router.post("/album/{album_id}/md", response_model=AlbumMDResponse)
def post_album_md(
    album_id: int,
    request: AlbumMDRequest,
    engine: Engine = Depends(get_engine_dependency),
) -> AlbumMDResponse:
    """Write ALBUM.md for an album."""
    from ..db.models.catalog import Album, Artist

    settings = get_settings()
    if settings.music_root is None:
        raise HTTPException(status_code=400, detail="music_root not configured")

    with get_session(engine) as session:
        album = session.get(Album, album_id)
        if album is None:
            raise HTTPException(status_code=404, detail=f"album {album_id} not found")
        artist = session.get(Artist, album.artist_id) if album.artist_id else None

        content = AlbumMarkdown(
            title=request.title or album.title,
            artist=request.artist or (artist.name if artist else "Unknown"),
            year=request.year or album.year,
            musicbrainz_id=request.musicbrainz_id or album.musicbrainz_id,
            description=request.description,
            extra=request.extra,
        )
        path = write_album_md(
            Path(settings.music_root),
            artist.name if artist else "Unknown",
            album.title,
            album.year,
            content,
        )
        return AlbumMDResponse(content=content.render(), path=path)
