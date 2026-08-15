"""S10 acceptance: audio analysis provider, storage, re-analysis coexistence,
user overrides, and graceful degradation when the provider is disabled."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine

from trackharbor.analysis.analysis_provider import (
    AudioAnalysisProvider,
    DummyAnalysisProvider,
    TrackAnalysis,
    analyze_track,
    apply_override,
    get_latest_analysis,
)
from trackharbor.db.base import Base
from trackharbor.db.session import get_session


@pytest.fixture
def db_with_track():
    """A DB with one artist/album/track/audio file."""
    from trackharbor.db.models import Album, Artist, AudioFile, Track

    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)

    with get_session(engine) as session:
        artist = Artist(name="Test Artist")
        session.add(artist)
        session.flush()
        album = Album(artist_id=artist.id, title="Test Album", year=2020)
        session.add(album)
        session.flush()
        track = Track(album_id=album.id, title="Test Track", track_number=1, duration_seconds=200.0)
        session.add(track)
        session.flush()
        af = AudioFile(
            track_id=track.id,
            relative_path="Artist/2020 - Album/01 - Track.flac",
            file_hash="h1",
            file_size=1000,
            codec="flac",
            tags={},
            has_embedded_artwork=False,
        )
        session.add(af)
    return engine


# --- Provider tests --------------------------------------------------------


def test_dummy_provider_is_deterministic(tmp_path: Path):
    provider = DummyAnalysisProvider()
    a = provider.analyze(tmp_path / "song1.flac")
    b = provider.analyze(tmp_path / "song1.flac")
    assert a.bpm == b.bpm
    assert a.key == b.key
    assert a.valence == b.valence
    assert a.model_version == "dummy-1"


def test_dummy_provider_different_files_differ(tmp_path: Path):
    provider = DummyAnalysisProvider()
    a = provider.analyze(tmp_path / "song1.flac")
    b = provider.analyze(tmp_path / "song2.flac")
    # Different seeds should (overwhelmingly likely) produce different bpm.
    assert a.bpm != b.bpm


def test_track_analysis_dataclass_fields():
    ta = TrackAnalysis(
        bpm=120.0,
        key="C",
        loudness=-10.0,
        valence=0.5,
        arousal=0.6,
        danceability=0.7,
        party_score=0.65,
        moods={"happy": 0.8},
        styles={"rock": 0.9},
        embedding=[0.1, 0.2],
        model_version="v1",
        provenance={"provider": "dummy"},
    )
    d = ta.to_dict()
    assert d["bpm"] == 120.0
    assert d["moods"]["happy"] == 0.8
    assert d["embedding"] == [0.1, 0.2]


def test_provider_interface_is_abstract():
    with pytest.raises(TypeError):
        AudioAnalysisProvider()  # type: ignore[abstract]


# --- Storage tests ---------------------------------------------------------


def test_analyze_track_stores_in_db(db_with_track):
    from trackharbor.db.models import AudioFile
    from trackharbor.db.models import TrackAnalysis as Row

    provider = DummyAnalysisProvider()
    with get_session(db_with_track) as session:
        af_id = session.query(AudioFile).first().id

    result = analyze_track(db_with_track, af_id, provider)
    assert result.model_version == "dummy-1"

    with get_session(db_with_track) as session:
        rows = session.query(Row).all()
        assert len(rows) == 1
        row = rows[0]
        assert row.bpm == result.bpm
        assert row.valence == result.valence
        assert row.moods == result.moods
        assert row.model_version == "dummy-1"


def test_reanalysis_same_model_upserts(db_with_track):
    from trackharbor.db.models import AudioFile
    from trackharbor.db.models import TrackAnalysis as Row

    provider = DummyAnalysisProvider()
    with get_session(db_with_track) as session:
        af_id = session.query(AudioFile).first().id

    analyze_track(db_with_track, af_id, provider)
    analyze_track(db_with_track, af_id, provider)

    with get_session(db_with_track) as session:
        rows = session.query(Row).all()
        assert len(rows) == 1, "same model version should upsert, not duplicate"


def test_reanalysis_different_model_coexists(db_with_track):
    """S10 acceptance: re-analysis with a newer model coexists with older."""
    from trackharbor.db.models import AudioFile
    from trackharbor.db.models import TrackAnalysis as Row

    v1 = DummyAnalysisProvider(model_version="dummy-1")
    v2 = DummyAnalysisProvider(model_version="dummy-2")
    with get_session(db_with_track) as session:
        af_id = session.query(AudioFile).first().id

    analyze_track(db_with_track, af_id, v1)
    analyze_track(db_with_track, af_id, v2)

    with get_session(db_with_track) as session:
        rows = session.query(Row).order_by(Row.model_version).all()
        assert len(rows) == 2
        versions = {r.model_version for r in rows}
        assert versions == {"dummy-1", "dummy-2"}


def test_get_latest_analysis_returns_newest(db_with_track):
    from trackharbor.db.models import AudioFile, Track

    v1 = DummyAnalysisProvider(model_version="dummy-1")
    v2 = DummyAnalysisProvider(model_version="dummy-2")
    with get_session(db_with_track) as session:
        af_id = session.query(AudioFile).first().id
        track_id = session.query(Track).first().id

    analyze_track(db_with_track, af_id, v1)
    analyze_track(db_with_track, af_id, v2)

    latest = get_latest_analysis(db_with_track, track_id)
    assert latest is not None
    assert latest["model_version"] == "dummy-2"


def test_get_latest_analysis_none_when_empty(db_with_track):
    from trackharbor.db.models import Track

    with get_session(db_with_track) as session:
        track_id = session.query(Track).first().id
    assert get_latest_analysis(db_with_track, track_id) is None


# --- Override tests --------------------------------------------------------


def test_user_override_applied(db_with_track):
    """S10 acceptance: user can correct/override classifications."""
    from trackharbor.db.models import AudioFile, Track

    provider = DummyAnalysisProvider()
    with get_session(db_with_track) as session:
        af_id = session.query(AudioFile).first().id
        track_id = session.query(Track).first().id

    analyze_track(db_with_track, af_id, provider)
    original = get_latest_analysis(db_with_track, track_id)
    assert original is not None
    original_bpm = original["bpm"]

    merged = apply_override(db_with_track, track_id, {"bpm": 999.0, "styles": {"punk": 1.0}})
    assert merged is not None
    assert merged["bpm"] == 999.0
    assert merged["overridden"] is True
    assert merged["styles"]["punk"] == 1.0
    assert original_bpm != 999.0  # the override actually changed the effective value


def test_override_preserved_across_reanalysis(db_with_track):
    """Overrides survive re-analysis with the same model version."""
    from trackharbor.db.models import AudioFile, Track

    provider = DummyAnalysisProvider()
    with get_session(db_with_track) as session:
        af_id = session.query(AudioFile).first().id
        track_id = session.query(Track).first().id

    analyze_track(db_with_track, af_id, provider)
    apply_override(db_with_track, track_id, {"bpm": 999.0})

    # Re-run with the same model version.
    analyze_track(db_with_track, af_id, provider)
    latest = get_latest_analysis(db_with_track, track_id)
    assert latest is not None
    assert latest["bpm"] == 999.0
    assert latest["overridden"] is True


def test_override_returns_none_when_no_analysis(db_with_track):
    from trackharbor.db.models import Track

    with get_session(db_with_track) as session:
        track_id = session.query(Track).first().id
    assert apply_override(db_with_track, track_id, {"bpm": 120.0}) is None


# --- Gracious degradation --------------------------------------------------


def test_analysis_does_not_touch_musicbrainz_tags(db_with_track):
    """S10 acceptance: analysis never rewrites MusicBrainz genre/tags."""
    from trackharbor.db.models import AudioFile, Track

    provider = DummyAnalysisProvider()
    with get_session(db_with_track) as session:
        af = session.query(AudioFile).first()
        af_id = af.id
        track = session.query(Track).first()
        mb_id_before = track.musicbrainz_id
        tags_before = dict(af.tags)

    analyze_track(db_with_track, af_id, provider)

    with get_session(db_with_track) as session:
        af = session.query(AudioFile).first()
        track = session.query(Track).first()
        assert track.musicbrainz_id == mb_id_before
        assert af.tags == tags_before


def test_analysis_provider_disabled_reports_none(db_with_track):
    """S10 acceptance: server works with the analysis provider disabled."""
    from trackharbor.api.analysis import get_analysis, get_analysis_provider, set_analysis_provider
    from trackharbor.db.models import Track

    set_analysis_provider(None)
    try:
        assert get_analysis_provider() is None
        with get_session(db_with_track) as session:
            track_id = session.query(Track).first().id
        # No analysis rows exist, so GET returns 404 (graceful, not a crash).
        with pytest.raises(Exception) as exc:
            get_analysis(track_id, engine=db_with_track)
        assert "404" in str(exc.value) or "no analysis" in str(exc.value).lower()
    finally:
        # Restore the default provider for other tests.
        set_analysis_provider(DummyAnalysisProvider())
