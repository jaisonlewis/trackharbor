"""S11 acceptance: deterministic NL parsing and explainable library radio
queues built from owned music only."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from trackharbor.db.base import Base
from trackharbor.db.session import get_session
from trackharbor.radio import (
    RadioQuery,
    create_session,
    generate_queue,
    next_tracks,
    parse_query,
    record_feedback,
    regenerate_queue,
)

# ---------------------------------------------------------------------------
# Test library seeding
# ---------------------------------------------------------------------------


def _add_track(
    session,
    artist_name: str,
    album_title: str,
    year: int,
    track_title: str,
    *,
    analysis: dict | None = None,
) -> int:
    from trackharbor.db.models import Album, Artist, AudioFile, Track, TrackAnalysis

    artist = Artist(name=artist_name)
    session.add(artist)
    session.flush()
    album = Album(artist_id=artist.id, title=album_title, year=year)
    session.add(album)
    session.flush()
    track = Track(album_id=album.id, title=track_title, track_number=1, duration_seconds=200.0)
    session.add(track)
    session.flush()
    af = AudioFile(
        track_id=track.id,
        relative_path=f"{artist_name}/{year} - {album_title}/01 - {track_title}.flac",
        file_hash=f"h-{track.id}",
        file_size=1000,
        codec="flac",
        tags={},
        has_embedded_artwork=False,
    )
    session.add(af)
    session.flush()
    if analysis is not None:
        row = TrackAnalysis(
            track_id=track.id,
            audio_file_id=af.id,
            model_version=analysis.get("model_version", "test-1"),
            **{k: v for k, v in analysis.items() if k != "model_version"},
        )
        session.add(row)
    return track.id


@pytest.fixture
def db_library():
    """A seeded library with controlled analyses for deterministic radio."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)

    with get_session(engine) as session:
        # Sad, low-energy track (1995).
        _add_track(
            session,
            "Sad Band",
            "Sad Album",
            1995,
            "Tears",
            analysis={
                "bpm": 70.0,
                "key": "A",
                "loudness": -14.0,
                "valence": 0.1,
                "arousal": 0.2,
                "danceability": 0.2,
                "party_score": 0.15,
                "moods": {"sad": 0.9, "calm": 0.6},
                "styles": {"rock": 0.3},
                "embedding": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            },
        )
        # Happy, energetic party track (1997).
        _add_track(
            session,
            "Party Crew",
            "Party Album",
            1997,
            "Jump",
            analysis={
                "bpm": 128.0,
                "key": "C",
                "loudness": -5.0,
                "valence": 0.9,
                "arousal": 0.9,
                "danceability": 0.9,
                "party_score": 0.95,
                "moods": {"happy": 0.9, "energetic": 0.9},
                "styles": {"electronic": 0.8, "pop": 0.5},
                "embedding": [0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            },
        )
        # 90s punk track (1993) — sad-ish but energetic.
        _add_track(
            session,
            "The Punks",
            "Punk Album",
            1993,
            "Revolt",
            analysis={
                "bpm": 160.0,
                "key": "D",
                "loudness": -7.0,
                "valence": 0.2,
                "arousal": 0.8,
                "danceability": 0.5,
                "party_score": 0.6,
                "moods": {"aggressive": 0.8, "energetic": 0.7},
                "styles": {"punk": 0.95, "rock": 0.6},
                "embedding": [0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            },
        )
        # New wave track (1983).
        _add_track(
            session,
            "New Wavers",
            "Wave Album",
            1983,
            "Synths",
            analysis={
                "bpm": 110.0,
                "key": "E",
                "loudness": -9.0,
                "valence": 0.5,
                "arousal": 0.5,
                "danceability": 0.6,
                "party_score": 0.5,
                "moods": {"happy": 0.4, "calm": 0.3},
                "styles": {"new wave": 0.95, "pop": 0.4},
                "embedding": [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0],
            },
        )
        # Track with no analysis (should be excluded by analysis-based queries).
        _add_track(session, "Unknown", "Mystery", 2001, "No Analysis")
    return engine


# ---------------------------------------------------------------------------
# Parser tests
# ---------------------------------------------------------------------------


def test_parse_90s_punk():
    q = parse_query("play 90s punk")
    assert q.year_range == (1990, 1999)
    assert q.decade == 1990
    assert "punk" in q.styles


def test_parse_sad_music():
    q = parse_query("play sad music")
    assert q.valence_max is not None and q.valence_max <= 0.3
    assert "sad" in q.moods


def test_parse_party_music():
    q = parse_query("play party music")
    assert q.party_min is not None and q.party_min >= 0.5
    assert q.danceability_min is not None and q.danceability_min >= 0.5


def test_parse_new_wave():
    q = parse_query("play new wave")
    assert "new wave" in q.styles


def test_parse_sad_but_energetic():
    q = parse_query("play something sad but energetic")
    assert q.valence_max is not None and q.valence_max <= 0.3
    assert q.arousal_min is not None and q.arousal_min >= 0.6
    assert "sad" in q.moods


def test_parse_more_like_this():
    q = parse_query("play more like this")
    assert q.more_like_this is True


def test_parse_strips_play_prefix():
    q = parse_query("play me 80s rock")
    assert q.year_range == (1980, 1989)
    assert "rock" in q.styles


def test_parse_bpm():
    q = parse_query("play 120 bpm")
    assert q.bpm_min is not None and q.bpm_max is not None
    assert q.bpm_min <= 120.0 <= q.bpm_max


def test_parse_unknown_phrase_is_safe():
    q = parse_query("play flibbertigibbet nonsense")
    assert isinstance(q, RadioQuery)
    assert q.styles == []
    assert q.year_range is None


# ---------------------------------------------------------------------------
# Queue generation tests
# ---------------------------------------------------------------------------


def test_sad_music_returns_low_valence_tracks(db_library):
    q = parse_query("play sad music")
    queue = generate_queue(db_library, q, seed=42)
    assert len(queue) > 0
    # Every returned track must satisfy the hard valence constraint.
    from trackharbor.analysis.analysis_provider import get_latest_analysis

    for s in queue:
        a = get_latest_analysis(db_library, s.track_id)
        assert a is not None
        assert a["valence"] is not None
        assert a["valence"] <= q.valence_max  # type: ignore[operator]
    # The sad track should rank highly.
    titles = [s.title for s in queue]
    assert "Tears" in titles


def test_party_music_returns_high_energy_tracks(db_library):
    q = parse_query("play party music")
    queue = generate_queue(db_library, q, seed=42)
    assert len(queue) > 0
    titles = [s.title for s in queue]
    assert "Jump" in titles
    # The sad track should not pass the party hard constraints.
    from trackharbor.analysis.analysis_provider import get_latest_analysis

    for s in queue:
        a = get_latest_analysis(db_library, s.track_id)
        assert a is not None
        assert a["party_score"] is not None and a["party_score"] >= q.party_min  # type: ignore[operator]


def test_new_wave_returns_new_wave_track(db_library):
    q = parse_query("play new wave")
    queue = generate_queue(db_library, q, seed=42)
    titles = [s.title for s in queue]
    assert "Synths" in titles


def test_90s_punk_filters_by_year_and_style(db_library):
    q = parse_query("play 90s punk")
    queue = generate_queue(db_library, q, seed=42)
    assert len(queue) > 0
    # All returned tracks must be from the 1990s.

    from trackharbor.db.models import Album, Track

    for s in queue:
        with get_session(db_library) as session:
            t = session.get(Track, s.track_id)
            album = session.get(Album, t.album_id)
            assert album.year is not None
            assert 1990 <= album.year <= 1999
    titles = [s.title for s in queue]
    assert "Revolt" in titles


def test_sad_but_energetic(db_library):
    q = parse_query("play something sad but energetic")
    queue = generate_queue(db_library, q, seed=42)
    assert len(queue) > 0
    from trackharbor.analysis.analysis_provider import get_latest_analysis

    for s in queue:
        a = get_latest_analysis(db_library, s.track_id)
        assert a is not None
        assert a["valence"] is not None and a["valence"] <= q.valence_max  # type: ignore[operator]
        assert a["arousal"] is not None and a["arousal"] >= q.arousal_min  # type: ignore[operator]
    titles = [s.title for s in queue]
    # "Revolt" is low-valence (0.2) but high-arousal (0.8) — ideal match.
    assert "Revolt" in titles


def test_queue_only_contains_owned_music(db_library):
    """S11 acceptance: queues come from owned music (the DB) only."""
    q = parse_query("play sad music")
    queue = generate_queue(db_library, q, seed=42)
    from sqlalchemy import select

    from trackharbor.db.models import Track

    valid_ids: set[int] = set()
    with get_session(db_library) as session:
        for t in session.scalars(select(Track)).all():
            valid_ids.add(t.id)
    for s in queue:
        assert s.track_id in valid_ids


def test_queue_is_explainable(db_library):
    """S11 acceptance: every queue entry carries an explanation."""
    q = parse_query("play party music")
    queue = generate_queue(db_library, q, seed=42)
    assert len(queue) > 0
    for s in queue:
        assert "total" in s.explanation
        assert "randomness" in s.explanation


def test_more_like_this_uses_similarity(db_library):
    """S11 acceptance: 'more like this' ranks by similarity to the seed."""
    from sqlalchemy import select

    from trackharbor.db.models import Track

    # Find the track id for "Tears" (embedding [1,0,0,...]).
    with get_session(db_library) as session:
        tears = session.scalars(select(Track).where(Track.title == "Tears")).one()

    q = parse_query("play more like this")
    q.similarity_seed = tears.id
    queue = generate_queue(db_library, q, seed=42)
    assert len(queue) > 0
    # The seed's own embedding is closest to itself; similarity should be
    # highest for the seed track (or tracks sharing its embedding space).
    assert queue[0].track_id == tears.id
    assert queue[0].explanation["similarity"] >= 0.9


# ---------------------------------------------------------------------------
# Session + feedback tests
# ---------------------------------------------------------------------------


def test_create_session_and_next(db_library):
    q = parse_query("play sad music")
    session = create_session(db_library, q, seed=42)
    assert len(session.queue) > 0
    initial = len(session.queue)
    nxt = next_tracks(session, count=1)
    assert len(nxt) == 1
    assert len(session.queue) == initial - 1
    assert nxt[0].track_id in session.played


def test_feedback_less_like_this_reranks(db_library):
    """S11 acceptance: feedback affects ranking."""
    q = parse_query("play sad music")
    session = create_session(db_library, q, seed=42)
    assert len(session.queue) > 0
    top_id = session.queue[0].track_id

    record_feedback(session, top_id, "less_like_this")
    regenerate_queue(db_library, session, seed=42)

    # The down-voted track should no longer be top (penalty applied).
    assert session.queue[0].track_id != top_id
    # And it should still be present but penalised.
    ids = [s.track_id for s in session.queue]
    assert top_id in ids


def test_feedback_like_recorded(db_library):
    q = parse_query("play party music")
    session = create_session(db_library, q, seed=42)
    target = session.queue[0].track_id
    record_feedback(session, target, "like")
    assert target in session.liked
