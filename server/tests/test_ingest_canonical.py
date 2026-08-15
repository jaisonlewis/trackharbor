"""S1 acceptance: canonical path generator."""

from __future__ import annotations

from trackharbor.ingest.canonical import (
    canonical_album_dir,
    canonical_album_sidecar_paths,
    canonical_artist_dir,
    canonical_artist_sidecar_path,
    canonical_relative_path,
    canonical_sidecar_paths,
    canonical_track_filename,
    sanitise_name,
)


def test_sanitise_name_removes_unsafe_chars():
    assert sanitise_name("AC/DC") == "AC_DC"
    assert sanitise_name("Artist:Name") == "Artist_Name"
    assert sanitise_name("  spaced  ") == "spaced"
    assert sanitise_name("") == "Unknown"
    assert sanitise_name("   ") == "Unknown"


def test_canonical_artist_dir():
    assert canonical_artist_dir("Joy Division") == "Joy Division"
    assert canonical_artist_dir("") == "Unknown Artist"


def test_canonical_album_dir_with_year():
    assert canonical_album_dir("Closer", 1980) == "1980 - Closer"
    assert canonical_album_dir("Closer", None) == "Closer"
    assert canonical_album_dir("Unknown", 0) == "Unknown"


def test_canonical_track_filename():
    assert canonical_track_filename(4, "Decades", ".flac") == "04 - Decades.flac"
    assert canonical_track_filename(None, "Untitled", "mp3") == "Untitled.mp3"
    assert canonical_track_filename(1, "Track", "flac") == "01 - Track.flac"


def test_canonical_relative_path():
    path = canonical_relative_path(
        artist="Joy Division",
        album="Closer",
        year=1980,
        track_number=4,
        title="Decades",
        extension="flac",
    )
    assert path == "Joy Division/1980 - Closer/04 - Decades.flac"


def test_canonical_sidecar_paths():
    sidecars = canonical_sidecar_paths("Joy Division/1980 - Closer/04 - Decades.flac")
    assert sidecars["lyrics_json"] == "Joy Division/1980 - Closer/04 - Decades.lyrics.json"
    assert sidecars["lrc"] == "Joy Division/1980 - Closer/04 - Decades.lrc"


def test_canonical_album_sidecar_paths():
    sidecars = canonical_album_sidecar_paths("Joy Division", "Closer", 1980)
    assert sidecars["metadata_json"] == "Joy Division/1980 - Closer/metadata.json"
    assert sidecars["cover_jpg"] == "Joy Division/1980 - Closer/cover.jpg"
    assert sidecars["album_md"] == "Joy Division/1980 - Closer/ALBUM.md"


def test_canonical_artist_sidecar_path():
    assert canonical_artist_sidecar_path("Joy Division") == "Joy Division/ARTIST.md"
