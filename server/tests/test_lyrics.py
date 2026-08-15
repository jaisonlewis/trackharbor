"""S4 acceptance: lyrics schema, LRC parsing, sidecar I/O, and LRCLIB client."""

from __future__ import annotations

from pathlib import Path

from trackharbor.lyrics.lrclib import _parse_lrc, to_lrc
from trackharbor.lyrics.schema import (
    SCHEMA_VERSION,
    LyricLine,
    Lyrics,
    LyricWord,
    validate_lyrics,
)
from trackharbor.lyrics.sidecar import (
    read_lrc,
    read_lyrics_json,
    write_lrc,
    write_lyrics_json,
)

# --- Schema tests ----------------------------------------------------------


def test_schema_version():
    assert SCHEMA_VERSION == "trackharbor.lyrics/1"


def test_lyrics_to_dict():
    lyrics = Lyrics(
        title="Test Track",
        artist="Test Artist",
        duration_seconds=180.0,
        synced=True,
        lines=[LyricLine(text="Line 1", time=10.0), LyricLine(text="Line 2", time=15.0)],
        source="manual",
    )
    d = lyrics.to_dict()
    assert d["schema"] == SCHEMA_VERSION
    assert d["title"] == "Test Track"
    assert d["synced"] is True
    assert d["sync_mode"] == "line"
    assert len(d["lines"]) == 2
    assert d["lines"][0] == {"text": "Line 1", "time": 10.0}


def test_lyrics_from_dict():
    data = {
        "schema": SCHEMA_VERSION,
        "title": "Test",
        "artist": "Artist",
        "duration_seconds": 100.0,
        "synced": False,
        "lines": [{"text": "Hello"}],
        "source": "manual",
        "provenance": {},
    }
    lyrics = Lyrics.from_dict(data)
    assert lyrics.title == "Test"
    assert lyrics.artist == "Artist"
    assert len(lyrics.lines) == 1
    assert lyrics.lines[0].text == "Hello"


def test_validate_lyrics_valid():
    data = {
        "schema": SCHEMA_VERSION,
        "title": "Test",
        "artist": "Artist",
        "synced": False,
        "lines": [{"text": "Hello"}],
    }
    assert validate_lyrics(data) is True


def test_validate_lyrics_wrong_schema():
    data = {"schema": "other.format/1", "title": "T", "artist": "A", "lines": []}
    assert validate_lyrics(data) is False


def test_validate_lyrics_missing_text():
    data = {"schema": SCHEMA_VERSION, "title": "T", "artist": "A", "lines": [{"time": 1.0}]}
    assert validate_lyrics(data) is False


# --- Word-sync tests (S4) --------------------------------------------------


def test_word_sync_to_dict():
    """Word-synced lyrics serialize with words array per line."""
    lyrics = Lyrics(
        title="Test",
        artist="Artist",
        synced=True,
        sync_mode="word",
        lines=[
            LyricLine(
                text="Hello world",
                time=10.0,
                words=[
                    LyricWord(text="Hello", time=10.0),
                    LyricWord(text="world", time=10.5),
                ],
            ),
        ],
        source="manual",
    )
    d = lyrics.to_dict()
    assert d["sync_mode"] == "word"
    assert d["lines"][0]["words"] == [
        {"text": "Hello", "time": 10.0},
        {"text": "world", "time": 10.5},
    ]


def test_word_sync_from_dict():
    """Word-synced lyrics deserialize correctly."""
    data = {
        "schema": SCHEMA_VERSION,
        "title": "Test",
        "artist": "Artist",
        "synced": True,
        "sync_mode": "word",
        "lines": [
            {
                "text": "Hello world",
                "time": 10.0,
                "words": [
                    {"text": "Hello", "time": 10.0},
                    {"text": "world", "time": 10.5},
                ],
            }
        ],
    }
    lyrics = Lyrics.from_dict(data)
    assert lyrics.sync_mode == "word"
    assert len(lyrics.lines) == 1
    assert len(lyrics.lines[0].words) == 2
    assert lyrics.lines[0].words[0].text == "Hello"
    assert lyrics.lines[0].words[0].time == 10.0


def test_sync_mode_inferred_word():
    """sync_mode is inferred as 'word' when lines have word timestamps."""
    data = {
        "schema": SCHEMA_VERSION,
        "title": "Test",
        "artist": "Artist",
        "synced": True,
        "lines": [
            {
                "text": "Hello",
                "time": 10.0,
                "words": [{"text": "Hello", "time": 10.0}],
            }
        ],
    }
    lyrics = Lyrics.from_dict(data)
    assert lyrics.sync_mode == "word"


def test_sync_mode_inferred_line():
    """sync_mode is inferred as 'line' when synced but no word timestamps."""
    data = {
        "schema": SCHEMA_VERSION,
        "title": "Test",
        "artist": "Artist",
        "synced": True,
        "lines": [{"text": "Hello", "time": 10.0}],
    }
    lyrics = Lyrics.from_dict(data)
    assert lyrics.sync_mode == "line"


def test_validate_word_sync_valid():
    data = {
        "schema": SCHEMA_VERSION,
        "title": "Test",
        "artist": "Artist",
        "synced": True,
        "sync_mode": "word",
        "lines": [
            {
                "text": "Hello world",
                "time": 10.0,
                "words": [{"text": "Hello", "time": 10.0}],
            }
        ],
    }
    assert validate_lyrics(data) is True


def test_validate_word_sync_missing_word_text():
    data = {
        "schema": SCHEMA_VERSION,
        "title": "Test",
        "artist": "Artist",
        "synced": True,
        "lines": [
            {
                "text": "Hello",
                "time": 10.0,
                "words": [{"time": 10.0}],  # missing "text"
            }
        ],
    }
    assert validate_lyrics(data) is False


def test_word_sync_lrc_export_uses_line_time():
    """LRC export uses line-level timestamps and word-level timestamps for word-synced lyrics."""
    lyrics = Lyrics(
        title="Test",
        artist="Artist",
        synced=True,
        sync_mode="word",
        lines=[
            LyricLine(
                text="Hello world",
                time=10.0,
                words=[
                    LyricWord(text="Hello", time=10.0),
                    LyricWord(text="world", time=10.5),
                ],
            ),
        ],
    )
    lrc = to_lrc(lyrics)
    # Line-level timestamp prefix is present.
    assert "[00:10.00]" in lrc
    # Word-level timestamps are included in enhanced LRC format.
    assert "<00:10.00>Hello" in lrc
    assert "<00:10.50>world" in lrc
    # The full text is reconstructable from the word parts.
    assert "Hello" in lrc and "world" in lrc


# --- LRC parsing tests -----------------------------------------------------


def test_parse_lrc_basic():
    lrc = "[00:12.50]First line\n[00:16.00]Second line"
    lines = _parse_lrc(lrc)
    assert len(lines) == 2
    assert lines[0].text == "First line"
    assert lines[0].time == 12.5
    assert lines[1].text == "Second line"
    assert lines[1].time == 16.0


def test_parse_lrc_multiple_timestamps():
    lrc = "[00:12.50][01:30.00]Repeated line"
    lines = _parse_lrc(lrc)
    assert len(lines) == 2
    assert all(line.text == "Repeated line" for line in lines)
    assert lines[0].time == 12.5
    assert lines[1].time == 90.0


def test_parse_lrc_metadata_lines():
    lrc = "[ti:Title]\n[ar:Artist]\n[00:10.00]Sung line"
    lines = _parse_lrc(lrc)
    # Metadata lines should be parsed as unsynced lines.
    assert any(line.text == "Title" for line in lines)
    assert any(line.text == "Sung line" and line.time == 10.0 for line in lines)


def test_parse_enhanced_lrc_word_sync():
    """Enhanced LRC with word-level timestamps is parsed into LyricWord objects."""
    lrc = "[00:10.00]<00:10.00>Hello <00:10.50>world"
    lines = _parse_lrc(lrc)
    assert len(lines) == 1
    line = lines[0]
    assert line.time == 10.0
    assert line.text == "Hello world"
    assert len(line.words) == 2
    assert line.words[0].text == "Hello "
    assert line.words[0].time == 10.0
    assert line.words[1].text == "world"
    assert line.words[1].time == 10.5


def test_to_lrc_format():
    lyrics = Lyrics(
        title="Test",
        artist="Artist",
        duration_seconds=120.0,
        synced=True,
        lines=[LyricLine(text="Hello", time=10.0), LyricLine(text="World", time=15.0)],
    )
    lrc = to_lrc(lyrics)
    assert "[ti:Test]" in lrc
    assert "[ar:Artist]" in lrc
    assert "[00:10.00]Hello" in lrc
    assert "[00:15.00]World" in lrc


# --- Sidecar I/O tests -----------------------------------------------------


def test_write_and_read_lyrics_json(tmp_path: Path):
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "2020 - Album" / "01 - Track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    lyrics = Lyrics(
        title="Track",
        artist="Artist",
        synced=True,
        lines=[LyricLine(text="Line", time=10.0)],
        source="manual",
    )
    rel = write_lyrics_json(audio_path, music_root, lyrics)
    assert rel == "Artist/2020 - Album/01 - Track.lyrics.json"

    read = read_lyrics_json(audio_path, music_root)
    assert read is not None
    assert read.title == "Track"
    assert read.lines[0].text == "Line"


def test_write_and_read_lrc(tmp_path: Path):
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "2020 - Album" / "01 - Track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    lyrics = Lyrics(
        title="Track",
        artist="Artist",
        synced=True,
        lines=[LyricLine(text="Hello", time=10.0)],
    )
    write_lrc(audio_path, music_root, lyrics)

    read = read_lrc(audio_path, music_root)
    assert read is not None
    assert any(line.text == "Hello" for line in read.lines)


def test_read_lyrics_json_nonexistent(tmp_path: Path):
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")
    assert read_lyrics_json(audio_path, music_root) is None


def test_locked_by_user_protection(tmp_path: Path):
    """S4 acceptance: user-edited lyrics are never silently overwritten."""
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    # Write manual lyrics (locked_by_user=True).
    manual = Lyrics(
        title="Track",
        artist="Artist",
        synced=False,
        lines=[LyricLine(text="My manual lyrics")],
        source="manual",
        locked_by_user=True,
    )
    write_lyrics_json(audio_path, music_root, manual)

    # Read back — locked_by_user should be True.
    read = read_lyrics_json(audio_path, music_root)
    assert read is not None
    assert read.locked_by_user is True

    # Simulate what the fetch endpoint does: check locked before overwriting.
    existing = read_lyrics_json(audio_path, music_root)
    should_overwrite = not (existing is not None and existing.locked_by_user)
    assert should_overwrite is False, "fetch should not overwrite locked lyrics"


def test_lyrics_round_trip_locked_field(tmp_path: Path):
    """locked_by_user field survives JSON round-trip."""
    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    lyrics = Lyrics(
        title="Track",
        artist="Artist",
        lines=[LyricLine(text="Line")],
        source="manual",
        locked_by_user=True,
    )
    write_lyrics_json(audio_path, music_root, lyrics)
    read = read_lyrics_json(audio_path, music_root)
    assert read is not None
    assert read.locked_by_user is True

    # Non-locked lyrics should also round-trip correctly.
    lyrics2 = Lyrics(
        title="Track",
        artist="Artist",
        lines=[LyricLine(text="Line")],
        source="lrclib",
        locked_by_user=False,
    )
    write_lyrics_json(audio_path, music_root, lyrics2)
    read2 = read_lyrics_json(audio_path, music_root)
    assert read2 is not None
    assert read2.locked_by_user is False


# --- LRCLIB client tests (mocked) ------------------------------------------


def test_lrclib_get_best_match_synced(monkeypatch):
    """Test that LRCLIB client returns synced lyrics when available."""
    from trackharbor.lyrics.lrclib import LRCLIBResult, get_best_match

    mock_results = [
        LRCLIBResult(
            track_name="Test Track",
            artist_name="Test Artist",
            album_name="Test Album",
            duration_seconds=180.0,
            synced_lyrics="[00:10.00]Hello\n[00:15.00]World",
            plain_lyrics=None,
            id=12345,
        ),
    ]

    def mock_search(*args, **kwargs):
        return mock_results

    monkeypatch.setattr("trackharbor.lyrics.lrclib.search", mock_search)
    lyrics = get_best_match("Test Artist", "Test Track")
    assert lyrics is not None
    assert lyrics.synced is True
    assert len(lyrics.lines) == 2
    assert lyrics.source == "lrclib"
    assert lyrics.provenance["lrclib_id"] == 12345


def test_lrclib_get_best_match_no_results(monkeypatch):
    """Test that LRCLIB returns None when no results found."""
    from trackharbor.lyrics.lrclib import get_best_match

    monkeypatch.setattr("trackharbor.lyrics.lrclib.search", lambda *a, **kw: [])
    lyrics = get_best_match("Nobody", "Nothing")
    assert lyrics is None


# --- Lyricsfile YAML tests -------------------------------------------------


def test_lyricsfile_round_trip_plain(tmp_path: Path):
    """Plain lyrics round-trip through Lyricsfile YAML."""
    from trackharbor.lyrics.lyricsfile import (
        from_lyricsfile_dict,
        to_lyricsfile_dict,
    )

    lyrics = Lyrics(
        title="Test Track",
        artist="Test Artist",
        duration_seconds=180.0,
        synced=False,
        lines=[LyricLine(text="Line 1"), LyricLine(text="Line 2")],
        source="manual",
    )
    doc = to_lyricsfile_dict(lyrics)
    assert doc["version"] == "1.0"
    assert doc["metadata"]["title"] == "Test Track"
    assert doc["metadata"]["duration_ms"] == 180000
    assert "plain" in doc

    parsed = from_lyricsfile_dict(doc)
    assert parsed.title == "Test Track"
    assert parsed.artist == "Test Artist"
    assert parsed.duration_seconds == 180.0
    assert len(parsed.lines) == 2
    assert parsed.lines[0].text == "Line 1"


def test_lyricsfile_round_trip_word_synced(tmp_path: Path):
    """Word-synced lyrics round-trip through Lyricsfile YAML."""
    from trackharbor.lyrics.lyricsfile import (
        from_lyricsfile_dict,
        to_lyricsfile_dict,
    )

    lyrics = Lyrics(
        title="Song",
        artist="Artist",
        duration_seconds=60.0,
        synced=True,
        sync_mode="word",
        lines=[
            LyricLine(
                text="Hello world",
                time=1.2,
                words=[
                    LyricWord(text="Hello ", time=1.2),
                    LyricWord(text="world", time=1.9),
                ],
            ),
        ],
        source="manual",
    )
    doc = to_lyricsfile_dict(lyrics)
    assert "lines" in doc
    assert doc["lines"][0]["start_ms"] == 1200
    assert len(doc["lines"][0]["words"]) == 2
    assert doc["lines"][0]["words"][0]["start_ms"] == 1200

    parsed = from_lyricsfile_dict(doc)
    assert parsed.synced is True
    assert parsed.sync_mode == "word"
    assert parsed.lines[0].time == 1.2
    assert len(parsed.lines[0].words) == 2
    assert parsed.lines[0].words[0].time == 1.2


def test_lyricsfile_write_and_read(tmp_path: Path):
    """Write and read a .lyricsfile.yaml sidecar."""
    from trackharbor.lyrics.lyricsfile import read_lyricsfile, write_lyricsfile

    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    lyrics = Lyrics(
        title="Track",
        artist="Artist",
        lines=[LyricLine(text="Line")],
        source="manual",
    )
    rel = write_lyricsfile(audio_path, music_root, lyrics)
    assert rel.endswith(".lyricsfile.yaml")

    read = read_lyricsfile(audio_path, music_root)
    assert read is not None
    assert read.title == "Track"
    assert read.source == "lyricsfile"


def test_write_all_sidecars(tmp_path: Path):
    """write_all_sidecars writes JSON, YAML, and LRC."""
    from trackharbor.lyrics.sidecar import (
        read_any_lyrics,
        read_lyrics_json,
        read_lyricsfile,
        write_all_sidecars,
    )

    music_root = tmp_path / "Music"
    audio_path = music_root / "Artist" / "Album" / "track.flac"
    audio_path.parent.mkdir(parents=True)
    audio_path.write_bytes(b"fake")

    lyrics = Lyrics(
        title="Track",
        artist="Artist",
        synced=True,
        lines=[LyricLine(text="Line 1", time=10.0)],
        source="manual",
    )
    paths = write_all_sidecars(audio_path, music_root, lyrics)
    assert len(paths) == 3
    assert any(p.endswith(".lyrics.json") for p in paths)
    assert any(p.endswith(".lyricsfile.yaml") for p in paths)
    assert any(p.endswith(".lrc") for p in paths)

    # All formats should be readable.
    assert read_lyrics_json(audio_path, music_root) is not None
    assert read_lyricsfile(audio_path, music_root) is not None
    # read_any_lyrics should prefer JSON.
    any_lyrics = read_any_lyrics(audio_path, music_root)
    assert any_lyrics is not None
    assert any_lyrics.title == "Track"
