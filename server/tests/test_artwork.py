"""S3 acceptance: artwork discovery, Markdown enrichment, and Cover Art Archive."""

from __future__ import annotations

from pathlib import Path

from trackharbor.artwork.local import (
    discover_artwork,
    is_artwork_file,
)
from trackharbor.artwork.markdown import (
    AlbumMarkdown,
    ArtistMarkdown,
    read_album_md,
    read_artist_md,
    write_album_md,
    write_artist_md,
)

# --- Local artwork discovery tests -----------------------------------------


def test_is_artwork_file():
    assert is_artwork_file(Path("cover.jpg"))
    assert is_artwork_file(Path("Cover.PNG"))
    assert is_artwork_file(Path("folder.jpeg"))
    assert is_artwork_file(Path("front.webp"))
    assert not is_artwork_file(Path("track.flac"))
    assert not is_artwork_file(Path("cover.txt"))
    assert not is_artwork_file(Path("image.jpg"))  # not a recognised stem


def test_discover_artwork_finds_cover(tmp_path: Path):
    music_root = tmp_path / "Music"
    album_dir = music_root / "Artist" / "2020 - Album"
    album_dir.mkdir(parents=True)
    (album_dir / "cover.jpg").write_bytes(b"fake jpg")
    (album_dir / "01 - Track.flac").write_bytes(b"fake flac")
    (album_dir / "back.jpg").write_bytes(b"fake back")

    artworks = discover_artwork(album_dir, music_root)
    assert len(artworks) == 2
    covers = [a for a in artworks if a.is_cover]
    assert len(covers) == 1
    assert covers[0].filename == "cover.jpg"


def test_discover_artwork_empty_dir(tmp_path: Path):
    music_root = tmp_path / "Music"
    album_dir = music_root / "Artist" / "2020 - Album"
    album_dir.mkdir(parents=True)
    artworks = discover_artwork(album_dir, music_root)
    assert artworks == []


# --- Markdown enrichment tests ---------------------------------------------


def test_artist_markdown_render():
    md = ArtistMarkdown(name="Joy Division", musicbrainz_id="mb-123", biography="Post-punk band.")
    rendered = md.render()
    assert "# Joy Division" in rendered
    assert "mb-123" in rendered
    assert "Post-punk band." in rendered


def test_album_markdown_render():
    md = AlbumMarkdown(title="Closer", artist="Joy Division", year=1980, musicbrainz_id="mb-rel-1")
    rendered = md.render()
    assert "# Closer" in rendered
    assert "Joy Division" in rendered
    assert "1980" in rendered
    assert "mb-rel-1" in rendered


def test_write_and_read_artist_md(tmp_path: Path):
    music_root = tmp_path / "Music"
    content = ArtistMarkdown(name="Test Artist", biography="A test artist.")
    path = write_artist_md(music_root, "Test Artist", content)
    assert path == "Test Artist/ARTIST.md"
    assert (music_root / path).exists()

    read = read_artist_md(music_root, "Test Artist")
    assert read is not None
    assert "# Test Artist" in read
    assert "A test artist." in read


def test_write_and_read_album_md(tmp_path: Path):
    music_root = tmp_path / "Music"
    content = AlbumMarkdown(
        title="Test Album", artist="Test Artist", year=2020, description="Great album."
    )
    path = write_album_md(music_root, "Test Artist", "Test Album", 2020, content)
    assert path == "Test Artist/2020 - Test Album/ALBUM.md"
    assert (music_root / path).exists()

    read = read_album_md(music_root, "Test Artist", "Test Album", 2020)
    assert read is not None
    assert "# Test Album" in read
    assert "Great album." in read


def test_read_artist_md_nonexistent(tmp_path: Path):
    music_root = tmp_path / "Music"
    assert read_artist_md(music_root, "Nobody") is None


def test_read_album_md_nonexistent(tmp_path: Path):
    music_root = tmp_path / "Music"
    assert read_album_md(music_root, "Nobody", "Nothing", 2000) is None


# --- Cover Art Archive client tests (mocked) -------------------------------


def test_coverart_client_parses_response(monkeypatch):
    """Test that the Cover Art Archive client parses JSON correctly."""
    from trackharbor.artwork.coverart import get_release_coverart

    mock_response = type(
        "Resp",
        (),
        {
            "status_code": 200,
            "json": lambda self: {
                "images": [
                    {
                        "image": "https://example.com/front.jpg",
                        "types": ["front"],
                        "mime": "image/jpeg",
                        "size": 50000,
                    }
                ]
            },
            "raise_for_status": lambda self: None,
        },
    )()

    def mock_get(*args, **kwargs):
        return mock_response

    import trackharbor.artwork.coverart as ca

    monkeypatch.setattr(ca.httpx, "get", mock_get)
    images = get_release_coverart("mb-release-1")
    assert len(images) == 1
    assert images[0].image_type == "front"
    assert images[0].url == "https://example.com/front.jpg"


def test_coverart_client_404_returns_empty(monkeypatch):
    """404 from Cover Art Archive should return an empty list."""
    from trackharbor.artwork.coverart import get_release_coverart

    mock_response = type(
        "Resp",
        (),
        {
            "status_code": 404,
            "json": lambda self: {},
            "raise_for_status": lambda self: None,
        },
    )()

    monkeypatch.setattr("trackharbor.artwork.coverart.httpx.get", lambda *a, **kw: mock_response)
    images = get_release_coverart("nonexistent")
    assert images == []
