"""P1 acceptance: library browsing, playlists, favourites, and play history."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine

from trackharbor.db.base import Base
from trackharbor.db.session import get_session
from trackharbor.users.auth import AuthContext

# Guest auth context for tests that don't need authentication.
_GUEST = AuthContext(user=None, device=None, user_id=None, role="guest")


@pytest.fixture
def db_with_music():
    """Create a DB with artists, albums, tracks, and audio files."""
    from trackharbor.db.models import Album, Artist, AudioFile, Track

    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)

    with get_session(engine) as session:
        # Artist 1: Joy Division
        jd = Artist(name="Joy Division", musicbrainz_id="mb-jd")
        session.add(jd)
        session.flush()
        closer = Album(artist_id=jd.id, title="Closer", year=1980, musicbrainz_id="mb-closer")
        session.add(closer)
        session.flush()
        t1 = Track(
            album_id=closer.id,
            title="Decades",
            track_number=1,
            disc_number=1,
            duration_seconds=350.0,
            musicbrainz_id="mb-t1",
        )
        t2 = Track(
            album_id=closer.id, title="Atrocity Exhibition", track_number=2, duration_seconds=300.0
        )
        session.add_all([t1, t2])
        session.flush()
        af1 = AudioFile(
            track_id=t1.id,
            relative_path="Joy Division/1980 - Closer/01 - Decades.flac",
            file_hash="hash1",
            file_size=50000,
            codec="flac",
            tags={},
            has_embedded_artwork=False,
        )
        session.add(af1)

        # Artist 2: New Order
        no = Artist(name="New Order")
        session.add(no)
        session.flush()
        pc = Album(artist_id=no.id, title="Power, Corruption & Lies", year=1983)
        session.add(pc)
        session.flush()
        t3 = Track(album_id=pc.id, title="Age of Consent", track_number=1, duration_seconds=300.0)
        session.add(t3)

    return engine


# --- Artist endpoint tests -------------------------------------------------


def test_list_artists(db_with_music):
    from trackharbor.api.library import get_artists

    result = get_artists(limit=50, offset=0, engine=db_with_music)
    assert result["total"] == 2
    names = [a.name for a in result["items"]]
    assert "Joy Division" in names
    assert "New Order" in names


def test_list_artists_pagination(db_with_music):
    from trackharbor.api.library import get_artists

    result = get_artists(limit=1, offset=0, engine=db_with_music)
    assert result["total"] == 2
    assert len(result["items"]) == 1


def test_get_artist_detail(db_with_music):
    from trackharbor.api.library import get_artist
    from trackharbor.db.models import Artist

    with get_session(db_with_music) as session:
        jd = session.query(Artist).filter_by(name="Joy Division").first()
        result = get_artist(jd.id, engine=db_with_music)
    assert result.name == "Joy Division"
    assert result.album_count == 1
    assert result.track_count == 2


def test_get_artist_not_found(db_with_music):
    from trackharbor.api.library import get_artist

    with pytest.raises(Exception, match="404"):
        get_artist(999, engine=db_with_music)


def test_get_artist_albums(db_with_music):
    from trackharbor.api.library import get_artist_albums
    from trackharbor.db.models import Artist

    with get_session(db_with_music) as session:
        jd = session.query(Artist).filter_by(name="Joy Division").first()
        albums = get_artist_albums(jd.id, engine=db_with_music)
    assert len(albums) == 1
    assert albums[0].title == "Closer"
    assert albums[0].year == 1980
    assert albums[0].track_count == 2


# --- Album endpoint tests --------------------------------------------------


def test_list_albums(db_with_music):
    from trackharbor.api.library import get_albums

    result = get_albums(limit=50, offset=0, engine=db_with_music)
    assert result["total"] == 2


def test_get_album_detail(db_with_music):
    from trackharbor.api.library import get_album
    from trackharbor.db.models import Album

    with get_session(db_with_music) as session:
        closer = session.query(Album).filter_by(title="Closer").first()
        result = get_album(closer.id, engine=db_with_music)
    assert result.title == "Closer"
    assert result.artist == "Joy Division"
    assert result.track_count == 2


def test_get_album_tracks(db_with_music):
    from trackharbor.api.library import get_album_tracks
    from trackharbor.db.models import Album

    with get_session(db_with_music) as session:
        closer = session.query(Album).filter_by(title="Closer").first()
        tracks = get_album_tracks(closer.id, engine=db_with_music)
    assert len(tracks) == 2
    assert tracks[0].title == "Decades"


# --- Track endpoint tests --------------------------------------------------


def test_list_tracks(db_with_music):
    from trackharbor.api.library import get_tracks

    result = get_tracks(limit=50, offset=0, engine=db_with_music)
    assert result["total"] == 3


def test_get_track_detail(db_with_music):
    from trackharbor.api.library import get_track
    from trackharbor.db.models import Track

    with get_session(db_with_music) as session:
        t = session.query(Track).filter_by(title="Decades").first()
        result = get_track(t.id, engine=db_with_music)
    assert result.title == "Decades"
    assert result.artist == "Joy Division"
    assert result.album == "Closer"
    assert result.codec == "flac"
    assert result.stream_path is not None


# --- Search tests ----------------------------------------------------------


def test_search_by_artist(db_with_music):
    from trackharbor.api.library import search

    result = search(q="Joy", engine=db_with_music)
    assert len(result.artists) == 1
    assert result.artists[0].name == "Joy Division"


def test_search_by_album(db_with_music):
    from trackharbor.api.library import search

    result = search(q="Closer", engine=db_with_music)
    assert len(result.albums) == 1
    assert result.albums[0].title == "Closer"


def test_search_by_track(db_with_music):
    from trackharbor.api.library import search

    result = search(q="Decades", engine=db_with_music)
    assert len(result.tracks) == 1
    assert result.tracks[0].title == "Decades"


def test_search_no_results(db_with_music):
    from trackharbor.api.library import search

    result = search(q="Nonexistent", engine=db_with_music)
    assert len(result.artists) == 0
    assert len(result.albums) == 0
    assert len(result.tracks) == 0


# --- Playlist tests --------------------------------------------------------


def test_create_and_get_playlist(db_with_music):
    from trackharbor.api.library import PlaylistCreate, get_playlist, post_playlist

    # Create
    created = post_playlist(
        PlaylistCreate(name="My Playlist", description="Test"), auth=_GUEST, engine=db_with_music
    )
    assert created.playlist_id > 0
    assert created.name == "My Playlist"
    # Get
    detail = get_playlist(created.playlist_id, engine=db_with_music)
    assert detail.name == "My Playlist"
    assert detail.track_count == 0


def test_list_playlists(db_with_music):
    from trackharbor.api.library import PlaylistCreate, get_playlists, post_playlist

    post_playlist(PlaylistCreate(name="Playlist 1"), auth=_GUEST, engine=db_with_music)
    post_playlist(PlaylistCreate(name="Playlist 2"), auth=_GUEST, engine=db_with_music)
    playlists = get_playlists(engine=db_with_music)
    assert len(playlists) == 2


def test_add_track_to_playlist(db_with_music):
    from trackharbor.api.library import (
        AddTrackRequest,
        PlaylistCreate,
        add_track_to_playlist,
        get_playlist,
        post_playlist,
    )
    from trackharbor.db.models import Track

    with get_session(db_with_music) as session:
        track = session.query(Track).filter_by(title="Decades").first()
        track_id = track.id

    created = post_playlist(PlaylistCreate(name="Test"), auth=_GUEST, engine=db_with_music)
    add_track_to_playlist(
        created.playlist_id, AddTrackRequest(track_id=track_id), engine=db_with_music
    )
    detail = get_playlist(created.playlist_id, engine=db_with_music)
    assert detail.track_count == 1
    assert detail.tracks[0].title == "Decades"


def test_remove_track_from_playlist(db_with_music):
    from trackharbor.api.library import (
        AddTrackRequest,
        PlaylistCreate,
        add_track_to_playlist,
        get_playlist,
        post_playlist,
        remove_track_from_playlist,
    )
    from trackharbor.db.models import Track

    with get_session(db_with_music) as session:
        track = session.query(Track).filter_by(title="Decades").first()
        track_id = track.id

    created = post_playlist(PlaylistCreate(name="Test"), auth=_GUEST, engine=db_with_music)
    add_track_to_playlist(
        created.playlist_id, AddTrackRequest(track_id=track_id), engine=db_with_music
    )
    remove_track_from_playlist(created.playlist_id, track_id, engine=db_with_music)
    detail = get_playlist(created.playlist_id, engine=db_with_music)
    assert detail.track_count == 0


def test_delete_playlist(db_with_music):
    from trackharbor.api.library import PlaylistCreate, delete_playlist, get_playlist, post_playlist

    created = post_playlist(PlaylistCreate(name="To Delete"), auth=_GUEST, engine=db_with_music)
    delete_playlist(created.playlist_id, auth=_GUEST, engine=db_with_music)
    with pytest.raises(Exception, match="404"):
        get_playlist(created.playlist_id, engine=db_with_music)


# --- Favourites tests ------------------------------------------------------


def test_add_and_list_favourites(db_with_music):
    from trackharbor.api.library import add_favourite, get_favourites
    from trackharbor.db.models import Track

    with get_session(db_with_music) as session:
        track = session.query(Track).filter_by(title="Decades").first()
        track_id = track.id

    add_favourite(track_id, user_id=None, auth=_GUEST, engine=db_with_music)
    favs = get_favourites(user_id=None, auth=_GUEST, engine=db_with_music)
    assert len(favs) == 1
    assert favs[0].title == "Decades"


def test_remove_favourite(db_with_music):
    from trackharbor.api.library import add_favourite, get_favourites, remove_favourite
    from trackharbor.db.models import Track

    with get_session(db_with_music) as session:
        track = session.query(Track).filter_by(title="Decades").first()
        track_id = track.id

    add_favourite(track_id, user_id=None, auth=_GUEST, engine=db_with_music)
    remove_favourite(track_id, user_id=None, auth=_GUEST, engine=db_with_music)
    favs = get_favourites(user_id=None, auth=_GUEST, engine=db_with_music)
    assert len(favs) == 0


# --- Play history tests ----------------------------------------------------


def test_record_and_get_history(db_with_music):
    from trackharbor.api.library import PlayHistoryRequest, get_history, post_history
    from trackharbor.db.models import Track

    with get_session(db_with_music) as session:
        track = session.query(Track).filter_by(title="Decades").first()
        track_id = track.id

    entry = post_history(
        PlayHistoryRequest(track_id=track_id), user_id=None, auth=_GUEST, engine=db_with_music
    )
    assert entry.track_id == track_id
    assert entry.title == "Decades"

    history = get_history(user_id=None, limit=50, auth=_GUEST, engine=db_with_music)
    assert len(history) == 1
    assert history[0].title == "Decades"


# --- Genre tests ----------------------------------------------------------


@pytest.fixture
def db_with_genres():
    """Create a DB with genre-tagged albums and tracks."""
    from trackharbor.db.models import Album, Artist, AudioFile, Track

    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)

    with get_session(engine) as session:
        jd = Artist(name="Joy Division", musicbrainz_id="mb-jd")
        session.add(jd)
        session.flush()
        closer = Album(
            artist_id=jd.id, title="Closer", year=1980, genre="Post-Punk",
            album_artist="Joy Division", musicbrainz_id="mb-closer",
        )
        session.add(closer)
        session.flush()
        t1 = Track(
            album_id=closer.id, title="Decades", track_number=1, disc_number=1,
            duration_seconds=350.0, genre="Post-Punk",
        )
        t2 = Track(
            album_id=closer.id, title="Atrocity Exhibition", track_number=2,
            disc_number=1, duration_seconds=300.0, genre="Post-Punk",
        )
        session.add_all([t1, t2])
        session.flush()
        af1 = AudioFile(
            track_id=t1.id,
            relative_path="Joy Division/1980 - Closer/01 - Decades.flac",
            file_hash="hash1", file_size=50000, codec="flac",
            tags={"genre": "Post-Punk"}, has_embedded_artwork=False,
        )
        session.add(af1)

        no = Artist(name="New Order")
        session.add(no)
        session.flush()
        pc = Album(
            artist_id=no.id, title="Power, Corruption & Lies",
            year=1983, genre="Synthpop", album_artist="New Order",
        )
        session.add(pc)
        session.flush()
        t3 = Track(
            album_id=pc.id, title="Age of Consent", track_number=1,
            disc_number=1, duration_seconds=300.0, genre="Synthpop",
        )
        session.add(t3)

    return engine


def test_list_genres(db_with_genres):
    from trackharbor.api.library import get_genres

    genres = get_genres(engine=db_with_genres)
    assert len(genres) == 2
    names = [g.name for g in genres]
    assert "Post-Punk" in names
    assert "Synthpop" in names

    pp = next(g for g in genres if g.name == "Post-Punk")
    assert pp.album_count == 1
    assert pp.track_count == 2

    sp = next(g for g in genres if g.name == "Synthpop")
    assert sp.album_count == 1
    assert sp.track_count == 1


def test_list_genres_empty(db_with_music):
    from trackharbor.api.library import get_genres

    genres = get_genres(engine=db_with_music)
    assert len(genres) == 0


def test_filter_albums_by_genre(db_with_genres):
    from trackharbor.api.library import get_albums

    result = get_albums(limit=50, offset=0, genre="Post-Punk", engine=db_with_genres)
    assert result["total"] == 1
    assert result["items"][0].title == "Closer"
    assert result["items"][0].genre == "Post-Punk"

    result = get_albums(limit=50, offset=0, genre="Synthpop", engine=db_with_genres)
    assert result["total"] == 1
    assert result["items"][0].title == "Power, Corruption & Lies"


def test_filter_albums_by_genre_case_insensitive(db_with_genres):
    from trackharbor.api.library import get_albums

    result = get_albums(limit=50, offset=0, genre="post-punk", engine=db_with_genres)
    assert result["total"] == 1


def test_filter_tracks_by_genre(db_with_genres):
    from trackharbor.api.library import get_tracks

    result = get_tracks(limit=50, offset=0, genre="Post-Punk", engine=db_with_genres)
    assert result["total"] == 2
    titles = [t.title for t in result["items"]]
    assert "Decades" in titles
    assert "Atrocity Exhibition" in titles

    result = get_tracks(limit=50, offset=0, genre="Synthpop", engine=db_with_genres)
    assert result["total"] == 1
    assert result["items"][0].title == "Age of Consent"


def test_album_detail_includes_genre(db_with_genres):
    from trackharbor.api.library import get_album
    from trackharbor.db.models import Album

    with get_session(db_with_genres) as session:
        closer = session.query(Album).filter_by(title="Closer").first()
        result = get_album(closer.id, engine=db_with_genres)
    assert result.genre == "Post-Punk"


def test_track_detail_includes_genre(db_with_genres):
    from trackharbor.api.library import get_track
    from trackharbor.db.models import Track

    with get_session(db_with_genres) as session:
        track = session.query(Track).filter_by(title="Decades").first()
        result = get_track(track.id, engine=db_with_genres)
    assert result.genre == "Post-Punk"


# --- Album artist + year + disc_number tests ------------------------------


def test_album_detail_includes_album_artist(db_with_genres):
    from trackharbor.api.library import get_album
    from trackharbor.db.models import Album

    with get_session(db_with_genres) as session:
        closer = session.query(Album).filter_by(title="Closer").first()
        result = get_album(closer.id, engine=db_with_genres)
    assert result.album_artist is not None


def test_filter_albums_by_year(db_with_genres):
    from trackharbor.api.library import get_albums

    result = get_albums(limit=50, offset=0, year=1980, engine=db_with_genres)
    assert result["total"] == 1
    assert result["items"][0].title == "Closer"

    result = get_albums(limit=50, offset=0, year=1983, engine=db_with_genres)
    assert result["total"] == 1
    assert result["items"][0].title == "Power, Corruption & Lies"

    result = get_albums(limit=50, offset=0, year=1999, engine=db_with_genres)
    assert result["total"] == 0


def test_search_with_genre_filter(db_with_genres):
    from trackharbor.api.library import search

    result = search(q="Closer", genre="Post-Punk", engine=db_with_genres)
    assert len(result.albums) == 1
    assert result.albums[0].title == "Closer"

    result = search(q="Closer", genre="Synthpop", engine=db_with_genres)
    assert len(result.albums) == 0


def test_search_with_year_filter(db_with_genres):
    from trackharbor.api.library import search

    result = search(q="Closer", year=1980, engine=db_with_genres)
    assert len(result.albums) == 1

    result = search(q="Closer", year=1983, engine=db_with_genres)
    assert len(result.albums) == 0


def test_track_summary_includes_disc_number(db_with_genres):
    from trackharbor.api.library import get_album_tracks
    from trackharbor.db.models import Album

    with get_session(db_with_genres) as session:
        closer = session.query(Album).filter_by(title="Closer").first()
        tracks = get_album_tracks(closer.id, engine=db_with_genres)
    assert all(t.disc_number is not None for t in tracks)


def test_search_track_results_include_artist_and_album(db_with_genres):
    from trackharbor.api.library import search

    result = search(q="Decades", engine=db_with_genres)
    assert len(result.tracks) == 1
    track = result.tracks[0]
    assert track.title == "Decades"
    assert track.artist == "Joy Division"
    assert track.album == "Closer"


def test_album_detail_includes_total_tracks_and_discs(db_with_genres):
    from trackharbor.api.library import get_album
    from trackharbor.db.models import Album

    with get_session(db_with_genres) as session:
        closer = session.query(Album).filter_by(title="Closer").first()
        closer.total_tracks = 8
        closer.total_discs = 1
        session.commit()
        result = get_album(closer.id, engine=db_with_genres)
    assert result.total_tracks == 8
    assert result.total_discs == 1
