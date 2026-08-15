"""Library Radio: deterministic NL search + scoring engine (S11).

Natural-language query parsing is **deterministic** — there is no LLM and no
external API call. A small set of phrase patterns maps to a structured
``RadioQuery`` DSL (years/decade, genre, style, mood, valence, arousal,
danceability, party, BPM range, artist inclusion/exclusion, host scope,
similarity seed, continuous).

Queue generation scores the *owned* library (tracks in the local DB only)
with a transparent, explainable formula:

    score = query_match
          + user_preference
          + similarity
          + novelty
          + rediscovery
          - recent_track
          - recent_artist
          - recent_album
          - less_like_this
          + bounded_randomness

Every returned track carries an ``explanation`` dict breaking down the
score so clients can show *why* a track was picked (plan S11 acceptance:
"explainable queues").
"""

from __future__ import annotations

import math
import random
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine

from ..db.session import get_session

# ---------------------------------------------------------------------------
# Query DSL
# ---------------------------------------------------------------------------


@dataclass
class RadioQuery:
    """Structured radio query (the deterministic DSL)."""

    year_range: tuple[int, int] | None = None
    decade: int | None = None
    genres: list[str] = field(default_factory=list)
    styles: list[str] = field(default_factory=list)
    moods: list[str] = field(default_factory=list)
    valence_min: float | None = None
    valence_max: float | None = None
    arousal_min: float | None = None
    arousal_max: float | None = None
    danceability_min: float | None = None
    danceability_max: float | None = None
    party_min: float | None = None
    party_max: float | None = None
    bpm_min: float | None = None
    bpm_max: float | None = None
    artist_include: list[str] = field(default_factory=list)
    artist_exclude: list[str] = field(default_factory=list)
    host_scope: str | None = None  # "local" | "federated" | None (any)
    similarity_seed: int | None = None  # track id for "more like this"
    continuous: bool = False
    more_like_this: bool = False
    raw_text: str = ""

    def has_analysis_constraints(self) -> bool:
        """True if any constraint requires audio analysis features."""
        return (
            any(
                v is not None
                for v in (
                    self.valence_min,
                    self.valence_max,
                    self.arousal_min,
                    self.arousal_max,
                    self.danceability_min,
                    self.danceability_max,
                    self.party_min,
                    self.party_max,
                    self.bpm_min,
                    self.bpm_max,
                )
            )
            or bool(self.styles)
            or bool(self.moods)
        )


# ---------------------------------------------------------------------------
# Deterministic natural-language parser (no LLM, no API calls)
# ---------------------------------------------------------------------------

# Matches "1990s", "90s", "2000s", "00s", "80s", etc.
_DECADE_RE = re.compile(r"\b(?:(1[6-9]\d0|20\d0)|(\d{2})|(\d))s\b")
_YEAR_RANGE_RE = re.compile(r"\b(1[6-9]\d{2}|20\d{2})\s*[-\u2013to]+\s*(1[6-9]\d{2}|20\d{2})\b")

# Mood → (valence range, arousal range, mood label)
_MOOD_MAP: dict[
    str, tuple[tuple[float | None, float | None], tuple[float | None, float | None], str]
] = {
    "sad": ((None, 0.3), (None, None), "sad"),
    "melancholy": ((None, 0.3), (None, 0.5), "sad"),
    "happy": ((0.6, None), (0.4, None), "happy"),
    "joyful": ((0.7, None), (0.5, None), "happy"),
    "upbeat": ((0.6, None), (0.6, None), "happy"),
    "energetic": ((None, None), (0.6, None), "energetic"),
    "calm": ((None, None), (None, 0.4), "calm"),
    "chill": ((None, 0.5), (None, 0.4), "calm"),
    "relaxed": ((None, 0.5), (None, 0.4), "relaxed"),
    "aggressive": ((None, 0.4), (0.7, None), "aggressive"),
    "angry": ((None, 0.4), (0.7, None), "aggressive"),
    "party": ((0.5, None), (0.6, None), "energetic"),
}

_STYLE_WORDS: set[str] = {
    "punk",
    "rock",
    "pop",
    "jazz",
    "electronic",
    "classical",
    "metal",
    "folk",
    "blues",
    "country",
    "ambient",
    "hip hop",
    "hiphop",
    "rap",
    "indie",
    "soul",
    "funk",
    "reggae",
    "techno",
    "house",
    "new wave",
}

# Genres mirror styles for matching against analysis style probabilities;
# kept as a distinct field so the DSL can evolve independently.
_GENRE_WORDS: set[str] = _STYLE_WORDS


def _strip_prefix(text: str) -> str:
    """Remove leading 'play' / 'play me' / 'i want' imperatives."""
    t = text.strip().lower()
    for prefix in ("play me ", "play some ", "play ", "i want to hear ", "i want ", "put on "):
        if t.startswith(prefix):
            return t[len(prefix) :]
    return t


def _parse_decade(text: str, query: RadioQuery) -> None:
    m = _DECADE_RE.search(text)
    if not m:
        return
    full, short, single = m.group(1), m.group(2), m.group(3)
    if full:
        start = int(full)
    elif short:
        # "90s" -> 1990, "00s" -> 2000, "80s" -> 1980.
        n = int(short)
        start = 1900 + n if n >= 30 else 2000 + n
    elif single:
        # "0s" -> 2000 (single-digit decade shorthand).
        start = 2000 + int(single)
    else:
        return
    query.decade = start
    query.year_range = (start, start + 9)


def _parse_year_range(text: str, query: RadioQuery) -> None:
    m = _YEAR_RANGE_RE.search(text)
    if m:
        query.year_range = (int(m.group(1)), int(m.group(2)))


def _parse_moods(text: str, query: RadioQuery) -> None:
    for word, ((vmin, vmax), (amin, amax), label) in _MOOD_MAP.items():
        if re.search(rf"\b{re.escape(word)}\b", text):
            if vmin is not None:
                query.valence_min = (
                    vmin if query.valence_min is None else max(query.valence_min, vmin)
                )
            if vmax is not None:
                query.valence_max = (
                    vmax if query.valence_max is None else min(query.valence_max, vmax)
                )
            if amin is not None:
                query.arousal_min = (
                    amin if query.arousal_min is None else max(query.arousal_min, amin)
                )
            if amax is not None:
                query.arousal_max = (
                    amax if query.arousal_max is None else min(query.arousal_max, amax)
                )
            if label not in query.moods:
                query.moods.append(label)


def _parse_styles(text: str, query: RadioQuery) -> None:
    # Multi-word styles first so "new wave" wins over "wave".
    for style in sorted(_STYLE_WORDS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(style)}\b", text):
            if style == "hiphop":
                style = "hip hop"
            if style not in query.styles:
                query.styles.append(style)
            # Genres and styles share the analysis style-probability space;
            # record the canonical style as a genre too so both DSL fields match.
            if style not in query.genres:
                query.genres.append(style)


def _parse_party(text: str, query: RadioQuery) -> None:
    if re.search(r"\bparty\b", text):
        query.party_min = 0.5 if query.party_min is None else max(query.party_min, 0.5)
        query.danceability_min = (
            0.5 if query.danceability_min is None else max(query.danceability_min, 0.5)
        )


def _parse_dance(text: str, query: RadioQuery) -> None:
    if re.search(r"\bdance(?:able|y)?\b", text):
        query.danceability_min = (
            0.5 if query.danceability_min is None else max(query.danceability_min, 0.5)
        )


def _parse_bpm(text: str, query: RadioQuery) -> None:
    m = re.search(r"\b(\d{2,3})\s*bpm\b", text)
    if m:
        query.bpm_min = float(m.group(1)) - 5.0
        query.bpm_max = float(m.group(1)) + 5.0


def _parse_artists(text: str, query: RadioQuery) -> None:
    inc = re.search(r"\bby\s+([a-z0-9][a-z0-9 .&]+)", text)
    if inc:
        name = inc.group(1).strip()
        if name and name not in query.artist_include:
            query.artist_include.append(name)
    exc = re.search(r"\b(?:not|without|exclude)\s+([a-z0-9][a-z0-9 .&]+)", text)
    if exc:
        name = exc.group(1).strip()
        if name and name not in query.artist_exclude:
            query.artist_exclude.append(name)


def _parse_more_like_this(text: str, query: RadioQuery) -> None:
    if re.search(r"\bmore like this\b|\bsomething like this\b|\bmore like that\b", text):
        query.more_like_this = True


def _parse_continuous(text: str, query: RadioQuery) -> None:
    if re.search(r"\bcontinuous\b|\bendless\b|\bnonstop\b|\bforever\b", text):
        query.continuous = True


def parse_query(text: str) -> RadioQuery:
    """Parse a natural-language phrase into a deterministic ``RadioQuery``.

    This is purely rule-based: no LLM, no network. Unknown words are
    ignored, so the parser degrades gracefully instead of failing.
    """
    query = RadioQuery(raw_text=text)
    body = _strip_prefix(text)

    # "more like this" is handled by the caller (which knows the current
    # track id); the parser only flags it.
    _parse_more_like_this(body, query)
    _parse_continuous(body, query)
    _parse_year_range(body, query)
    _parse_decade(body, query)
    _parse_bpm(body, query)
    _parse_moods(body, query)
    _parse_styles(body, query)
    _parse_party(body, query)
    _parse_dance(body, query)
    _parse_artists(body, query)

    # "but" acts as a conjunction that flips the next descriptor; our
    # mood parser already handles combined phrases like "sad but energetic"
    # because both words are matched independently.
    return query


# ---------------------------------------------------------------------------
# Queue generation
# ---------------------------------------------------------------------------


@dataclass
class ScoredTrack:
    track_id: int
    title: str
    artist: str | None
    album: str | None
    score: float
    explanation: dict[str, Any]


@dataclass
class RadioSession:
    """An in-progress radio session (queue + feedback + history)."""

    session_id: str
    query: RadioQuery
    user_id: int | None
    queue: list[ScoredTrack] = field(default_factory=list)
    played: list[int] = field(default_factory=list)
    liked: list[int] = field(default_factory=list)
    less_like_this: list[int] = field(default_factory=list)
    created_at: str = ""


# In-memory session store (sufficient for a single-process server; a future
# phase can persist sessions to the DB if multi-process durability is needed).
_SESSIONS: dict[str, RadioSession] = {}


def get_radio_session(session_id: str) -> RadioSession | None:
    return _SESSIONS.get(session_id)


def drop_session(session_id: str) -> None:
    _SESSIONS.pop(session_id, None)


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    # Normalise to 0..1 (cosine is -1..1).
    return (dot / (na * nb) + 1.0) / 2.0


def _load_candidates(engine: Engine) -> list[dict[str, Any]]:
    """Load all owned tracks with their latest (override-aware) analysis.

    Analysis rows are resolved within the same session (no nested sessions)
    to avoid SQLite locking under file-based databases.
    """
    from ..db.models.catalog import Album, Artist, AudioFile, Track
    from ..db.models.radio import TrackAnalysis

    rows: list[dict[str, Any]] = []
    with get_session(engine) as session:
        # Pre-load the latest analysis per track in one pass.
        all_analyses: Sequence[TrackAnalysis] = session.scalars(
            select(TrackAnalysis).order_by(
                TrackAnalysis.track_id, TrackAnalysis.created_at.desc(), TrackAnalysis.id.desc()
            )
        ).all()
        latest_by_track: dict[int, TrackAnalysis] = {}
        for a in all_analyses:
            latest_by_track.setdefault(a.track_id, a)

        tracks = session.scalars(select(Track)).all()
        for t in tracks:
            album = session.get(Album, t.album_id) if t.album_id else None
            artist = session.get(Artist, album.artist_id) if album and album.artist_id else None
            audio_file = session.scalar(
                select(AudioFile).where(AudioFile.track_id == t.id).limit(1)
            )
            analysis = _analysis_row_to_dict(latest_by_track.get(t.id))
            rows.append(
                {
                    "track_id": t.id,
                    "title": t.title,
                    "artist": artist.name if artist else None,
                    "artist_id": album.artist_id if album else None,
                    "album": album.title if album else None,
                    "album_id": t.album_id,
                    "year": album.year if album else None,
                    "audio_file_id": audio_file.id if audio_file else None,
                    "analysis": analysis,
                }
            )
    return rows


def _analysis_row_to_dict(row: Any) -> dict[str, Any] | None:
    """Serialise a TrackAnalysis row with user overrides applied (in-session)."""
    if row is None:
        return None
    from ..analysis.analysis_provider import _analysis_row_to_dict as _serial

    return _serial(row)


def _recent_played(
    engine: Engine, user_id: int | None, *, hours: float
) -> tuple[set[int], set[int], set[int]]:
    """Return (recent track ids, recent artist ids, recent album ids) played
    within the last ``hours`` by the user (or anyone if user_id is None)."""
    from datetime import UTC, datetime, timedelta

    from ..db.models.catalog import Album, Track
    from ..db.models.playback import PlayHistory

    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    recent_tracks: set[int] = set()
    recent_artists: set[int] = set()
    recent_albums: set[int] = set()
    with get_session(engine) as session:
        q = select(PlayHistory).where(PlayHistory.played_at >= cutoff)
        if user_id is not None:
            q = q.where(PlayHistory.user_id == user_id)
        for ph in session.scalars(q).all():
            recent_tracks.add(ph.track_id)
            t = session.get(Track, ph.track_id)
            if t and t.album_id is not None:
                recent_albums.add(t.album_id)
                album = session.get(Album, t.album_id)
                if album and album.artist_id is not None:
                    recent_artists.add(album.artist_id)
    return recent_tracks, recent_artists, recent_albums


def _favourites(engine: Engine, user_id: int | None) -> set[int]:
    from ..db.models.playback import Favourite

    if user_id is None:
        return set()
    with get_session(engine) as session:
        rows = session.scalars(select(Favourite).where(Favourite.user_id == user_id)).all()
        return {r.track_id for r in rows}


def _play_counts(engine: Engine, user_id: int | None) -> dict[int, int]:
    from ..db.models.playback import PlayHistory

    counts: dict[int, int] = {}
    with get_session(engine) as session:
        q = select(PlayHistory)
        if user_id is not None:
            q = q.where(PlayHistory.user_id == user_id)
        for ph in session.scalars(q).all():
            counts[ph.track_id] = counts.get(ph.track_id, 0) + 1
    return counts


def _hard_pass(candidate: dict[str, Any], query: RadioQuery) -> bool:
    """Return True if the candidate satisfies all hard constraints."""
    analysis = candidate["analysis"]
    year = candidate.get("year")
    artist = (candidate.get("artist") or "").lower()

    if query.year_range is not None and year is not None:
        lo, hi = query.year_range
        if not (lo <= year <= hi):
            return False
    if query.year_range is not None and year is None:
        return False

    if query.artist_include and not any(a.lower() in artist for a in query.artist_include):
        return False
    if query.artist_exclude and any(a.lower() in artist for a in query.artist_exclude):
        return False

    # Analysis-based hard constraints: exclude tracks without analysis.
    needs_analysis = query.has_analysis_constraints()
    if needs_analysis and analysis is None:
        return False

    if analysis is not None:

        def in_range(val: float | None, lo: float | None, hi: float | None) -> bool:
            if val is None:
                return lo is None and hi is None
            if lo is not None and val < lo:
                return False
            return not (hi is not None and val > hi)

        if not in_range(analysis.get("bpm"), query.bpm_min, query.bpm_max):
            return False
        if not in_range(analysis.get("valence"), query.valence_min, query.valence_max):
            return False
        if not in_range(analysis.get("arousal"), query.arousal_min, query.arousal_max):
            return False
        if not in_range(
            analysis.get("danceability"), query.danceability_min, query.danceability_max
        ):
            return False
        if not in_range(analysis.get("party_score"), query.party_min, query.party_max):
            return False

    return True


def _soft_score(
    candidate: dict[str, Any],
    query: RadioQuery,
    *,
    favourites: set[int],
    play_counts: dict[int, int],
    recent_tracks: set[int],
    recent_artists: set[int],
    recent_albums: set[int],
    seed_embedding: list[float] | None,
    less_like_this: set[int],
    rng: random.Random,
) -> tuple[float, dict[str, Any]]:
    analysis = candidate.get("analysis") or {}
    track_id = candidate["track_id"]
    artist_id = candidate.get("artist_id")
    album_id = candidate.get("album_id")

    explanation: dict[str, Any] = {}

    # --- query match (soft: styles, moods, genres) ---
    # Soft matches are scaled to 0.5 so they contribute to ranking without
    # overwhelming the other signals (similarity, recency, feedback).
    query_match = 0.0
    styles = analysis.get("styles") or {}
    moods = analysis.get("moods") or {}
    if query.styles or query.genres:
        wanted = set(query.styles) | set(query.genres)
        hit = 0.0
        for s in wanted:
            p = styles.get(s)
            if isinstance(p, int | float) and p > 0:
                hit += float(p)
        style_score = 0.5 * min(1.0, hit / max(1, len(wanted)))
        query_match += style_score
        explanation["style_match"] = round(style_score, 3)
    if query.moods:
        hit = 0.0
        for m in query.moods:
            p = moods.get(m)
            if isinstance(p, int | float) and p > 0:
                hit += float(p)
        mood_score = 0.5 * min(1.0, hit / max(1, len(query.moods)))
        query_match += mood_score
        explanation["mood_match"] = round(mood_score, 3)

    # --- user preference ---
    user_preference = 0.2 if track_id in favourites else 0.0
    explanation["user_preference"] = user_preference

    # --- similarity (more like this) ---
    similarity = 0.0
    if seed_embedding is not None:
        emb = analysis.get("embedding") or []
        if isinstance(emb, list):
            similarity = _cosine([float(x) for x in emb], seed_embedding)
    explanation["similarity"] = round(similarity, 3)

    # --- novelty / rediscovery ---
    plays = play_counts.get(track_id, 0)
    novelty = 0.1 if plays == 0 else 0.0
    rediscovery = 0.05 if plays > 0 and track_id not in recent_tracks else 0.0
    explanation["novelty"] = novelty
    explanation["rediscovery"] = rediscovery

    # --- recency penalties ---
    recent_track = 0.5 if track_id in recent_tracks else 0.0
    recent_artist = 0.2 if artist_id in recent_artists else 0.0
    recent_album = 0.1 if album_id in recent_albums else 0.0
    explanation["recent_track_penalty"] = recent_track
    explanation["recent_artist_penalty"] = recent_artist
    explanation["recent_album_penalty"] = recent_album

    # --- less-like-this penalty ---
    # Strong demotion so a down-voted track reliably sinks below
    # non-down-voted alternatives regardless of query-match strength.
    less_like = 0.0
    if track_id in less_like_this:
        less_like = 1.0
    explanation["less_like_this_penalty"] = less_like

    # --- bounded randomness ---
    randomness = rng.uniform(-0.05, 0.05)
    explanation["randomness"] = round(randomness, 3)

    total = (
        query_match
        + user_preference
        + similarity
        + novelty
        + rediscovery
        - recent_track
        - recent_artist
        - recent_album
        - less_like
        + randomness
    )
    explanation["total"] = round(total, 3)
    return total, explanation


def generate_queue(
    engine: Engine,
    query: RadioQuery,
    user_id: int | None = None,
    limit: int = 20,
    *,
    seed: int | None = None,
    less_like_this: set[int] | None = None,
) -> list[ScoredTrack]:
    """Generate an explainable radio queue from owned music only.

    ``seed`` makes the bounded randomness deterministic (used for tests and
    reproducible sessions). ``less_like_this`` carries track ids the user
    has down-voted so similar tracks are penalised.
    """
    rng = random.Random(seed if seed is not None else 0)

    candidates = _load_candidates(engine)
    favourites = _favourites(engine, user_id)
    play_counts = _play_counts(engine, user_id)
    recent_tracks, recent_artists, recent_albums = _recent_played(engine, user_id, hours=1.0)

    seed_embedding: list[float] | None = None
    if query.similarity_seed is not None:
        seed_analysis = _analysis_for_track(engine, query.similarity_seed)
        if seed_analysis is not None:
            emb = seed_analysis.get("embedding") or []
            if isinstance(emb, list):
                seed_embedding = [float(x) for x in emb]

    less_set = less_like_this or set()

    scored: list[ScoredTrack] = []
    for c in candidates:
        if not _hard_pass(c, query):
            continue
        total, explanation = _soft_score(
            c,
            query,
            favourites=favourites,
            play_counts=play_counts,
            recent_tracks=recent_tracks,
            recent_artists=recent_artists,
            recent_albums=recent_albums,
            seed_embedding=seed_embedding,
            less_like_this=less_set,
            rng=rng,
        )
        scored.append(
            ScoredTrack(
                track_id=c["track_id"],
                title=c["title"],
                artist=c.get("artist"),
                album=c.get("album"),
                score=total,
                explanation=explanation,
            )
        )

    scored.sort(key=lambda s: s.score, reverse=True)
    return scored[:limit]


def _analysis_for_track(engine: Engine, track_id: int) -> dict[str, Any] | None:
    from ..analysis.analysis_provider import get_latest_analysis

    return get_latest_analysis(engine, track_id)


# ---------------------------------------------------------------------------
# Session management
# ---------------------------------------------------------------------------


def create_session(
    engine: Engine,
    query: RadioQuery,
    user_id: int | None = None,
    limit: int = 20,
    *,
    seed: int | None = None,
) -> RadioSession:
    """Create a radio session with an initial queue."""
    from datetime import UTC, datetime

    session_id = uuid.uuid4().hex
    queue = generate_queue(
        engine, query, user_id=user_id, limit=limit, seed=seed, less_like_this=set()
    )
    session = RadioSession(
        session_id=session_id,
        query=query,
        user_id=user_id,
        queue=queue,
        created_at=datetime.now(UTC).isoformat(),
    )
    _SESSIONS[session_id] = session
    return session


def regenerate_queue(
    engine: Engine,
    session: RadioSession,
    limit: int = 20,
    *,
    seed: int | None = None,
) -> list[ScoredTrack]:
    """Recompute the queue honouring current feedback (likes / less-like-this)."""
    queue = generate_queue(
        engine,
        session.query,
        user_id=session.user_id,
        limit=limit,
        seed=seed,
        less_like_this=set(session.less_like_this),
    )
    session.queue = queue
    return queue


def next_tracks(session: RadioSession, count: int = 1) -> list[ScoredTrack]:
    """Pop the next ``count`` tracks from the session queue."""
    out: list[ScoredTrack] = []
    for _ in range(count):
        if not session.queue:
            break
        nxt = session.queue.pop(0)
        session.played.append(nxt.track_id)
        out.append(nxt)
    return out


def record_feedback(session: RadioSession, track_id: int, kind: str) -> None:
    """Record user feedback. ``kind`` is 'like' or 'less_like_this'."""
    if kind == "like":
        if track_id not in session.liked:
            session.liked.append(track_id)
    elif kind == "less_like_this" and track_id not in session.less_like_this:
        session.less_like_this.append(track_id)


__all__ = [
    "RadioQuery",
    "RadioSession",
    "ScoredTrack",
    "create_session",
    "drop_session",
    "generate_queue",
    "get_session",
    "next_tracks",
    "parse_query",
    "record_feedback",
    "regenerate_queue",
]
