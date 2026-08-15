"""Audio analysis provider interface and storage (S10).

Music Intelligence: extract acoustic and perceptual features (BPM, key,
loudness, valence, arousal, danceability, mood/style probabilities, party
score, audio embedding) from audio files and store them *separately* from
the authoritative MusicBrainz tags.

Design rules (plan S10):
- Analysis is never authoritative metadata. It lives in its own table and
  never rewrites MusicBrainz genre/style tags automatically.
- Re-analysis with a newer model version coexists with older results: the
  ``(track_id, model_version)`` pair is unique, so multiple model versions
  can be retained and compared.
- Users can correct/override classifications; overrides are stored
  alongside the analysis and take precedence for downstream consumers
  (radio, search).
- The server works with the analysis provider disabled: when no provider
  is configured, endpoints report ``analysis: disabled`` and degrade
  gracefully instead of raising.
"""

from __future__ import annotations

import hashlib
import random
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine

from ..db.session import get_session


@dataclass
class TrackAnalysis:
    """Acoustic + perceptual analysis result for one audio file.

    All continuous scores are normalised to ``[0.0, 1.0]`` unless noted.
    ``moods`` and ``styles`` are probability dicts mapping a label to a
    score in ``[0.0, 1.0]``. ``embedding`` is an opaque float vector whose
    semantics are defined by ``model_version``; it is used for similarity
    scoring in the radio engine (S11).
    """

    bpm: float | None = None
    key: str | None = None
    loudness: float | None = None  # LUFS, typically negative
    valence: float | None = None  # 0..1 (musical positivity)
    arousal: float | None = None  # 0..1 (energy/intensity)
    danceability: float | None = None  # 0..1
    party_score: float | None = None  # 0..1 (danceability + energy composite)
    moods: dict[str, float] = field(default_factory=dict)
    styles: dict[str, float] = field(default_factory=dict)
    embedding: list[float] = field(default_factory=list)
    model_version: str = ""
    provenance: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AudioAnalysisProvider(ABC):
    """Interface for audio analysis backends.

    Implementations may wrap a local model, an external service, or a
    deterministic stub. The provider must be side-effect free beyond
    reading the audio file: it must not write to the database or the
    canonical library.
    """

    @property
    @abstractmethod
    def model_version(self) -> str:
        """Stable identifier for the model that produced analyses."""

    @abstractmethod
    def analyze(self, audio_file_path: Path) -> TrackAnalysis:
        """Analyse a single audio file and return its features."""


class DummyAnalysisProvider(AudioAnalysisProvider):
    """Deterministic stub provider for tests and offline development.

    Produces stable, reproducible values derived from the file hash so the
    same file always yields the same analysis. No external dependencies.
    """

    def __init__(self, model_version: str = "dummy-1") -> None:
        self._model_version = model_version

    @property
    def model_version(self) -> str:
        return self._model_version

    def analyze(self, audio_file_path: Path) -> TrackAnalysis:
        # Derive a deterministic seed from the file path so results are
        # reproducible without reading potentially huge audio bytes.
        digest = hashlib.sha256(str(audio_file_path).encode("utf-8")).digest()
        seed = int.from_bytes(digest[:8], "little")
        rng = random.Random(seed)

        bpm = round(rng.uniform(60.0, 180.0), 1)
        keys = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        key = rng.choice(keys)
        loudness = round(rng.uniform(-20.0, -3.0), 1)
        valence = round(rng.uniform(0.0, 1.0), 3)
        arousal = round(rng.uniform(0.0, 1.0), 3)
        danceability = round(rng.uniform(0.0, 1.0), 3)
        party_score = round(min(1.0, 0.5 * danceability + 0.5 * arousal), 3)

        mood_labels = ["happy", "sad", "calm", "energetic", "aggressive", "relaxed"]
        moods = {m: round(rng.uniform(0.0, 1.0), 3) for m in mood_labels}
        style_labels = ["rock", "pop", "jazz", "electronic", "classical", "punk", "new wave"]
        styles = {s: round(rng.uniform(0.0, 1.0), 3) for s in style_labels}

        embedding = [round(rng.uniform(-1.0, 1.0), 4) for _ in range(8)]

        return TrackAnalysis(
            bpm=bpm,
            key=key,
            loudness=loudness,
            valence=valence,
            arousal=arousal,
            danceability=danceability,
            party_score=party_score,
            moods=moods,
            styles=styles,
            embedding=embedding,
            model_version=self._model_version,
            provenance={"provider": "dummy", "seed": seed},
        )


def analyze_track(
    engine: Engine,
    audio_file_id: int,
    provider: AudioAnalysisProvider,
) -> TrackAnalysis:
    """Run analysis for an audio file and persist the result.

    The result is stored keyed by ``(track_id, model_version)``: re-running
    analysis with the same model version upserts the row, while a different
    model version creates a new coexisting row (plan S10 acceptance).
    The authoritative MusicBrainz tags are never touched.
    """
    from ..db.models.catalog import AudioFile
    from ..db.models.radio import TrackAnalysis as TrackAnalysisRow

    with get_session(engine) as session:
        af = session.get(AudioFile, audio_file_id)
        if af is None:
            raise ValueError(f"audio_file {audio_file_id} not found")
        if af.track_id is None:
            raise ValueError(f"audio_file {audio_file_id} has no associated track")

        # Resolve the on-disk path relative to the configured music root.
        from ..config import get_settings

        settings = get_settings()
        rel = af.canonical_path or af.relative_path
        audio_path = Path(settings.music_root) / rel if settings.music_root else Path(rel)

        result = provider.analyze(audio_path)

        # Upsert by (track_id, model_version).
        existing = (
            session.query(TrackAnalysisRow)
            .filter_by(track_id=af.track_id, model_version=result.model_version)
            .one_or_none()
        )
        if existing is not None:
            row = existing
        else:
            row = TrackAnalysisRow(track_id=af.track_id, audio_file_id=audio_file_id)
            session.add(row)

        row.audio_file_id = audio_file_id
        row.bpm = result.bpm
        row.key = result.key
        row.loudness = result.loudness
        row.valence = result.valence
        row.arousal = result.arousal
        row.danceability = result.danceability
        row.party_score = result.party_score
        row.moods = result.moods
        row.styles = result.styles
        row.embedding = result.embedding
        row.model_version = result.model_version
        row.provenance = result.provenance
        # User override fields are preserved across re-analysis.
        session.flush()
        return result


def get_latest_analysis(engine: Engine, track_id: int) -> dict[str, Any] | None:
    """Return the most recent analysis for a track, merged with any user override.

    Returns ``None`` when no analysis exists. The returned dict includes an
    ``overridden`` flag and the effective (override-aware) feature values so
    downstream consumers (radio, search) honour user corrections.
    """
    from ..db.models.radio import TrackAnalysis as TrackAnalysisRow

    with get_session(engine) as session:
        row = (
            session.query(TrackAnalysisRow)
            .filter_by(track_id=track_id)
            .order_by(TrackAnalysisRow.created_at.desc(), TrackAnalysisRow.id.desc())
            .first()
        )
        if row is None:
            return None
        return _analysis_row_to_dict(row)


def _analysis_row_to_dict(row: Any) -> dict[str, Any]:
    """Serialise a TrackAnalysis row, applying user overrides where present."""
    override = row.override or {}
    base: dict[str, Any] = {
        "id": row.id,
        "track_id": row.track_id,
        "audio_file_id": row.audio_file_id,
        "bpm": row.bpm,
        "key": row.key,
        "loudness": row.loudness,
        "valence": row.valence,
        "arousal": row.arousal,
        "danceability": row.danceability,
        "party_score": row.party_score,
        "moods": row.moods or {},
        "styles": row.styles or {},
        "embedding": row.embedding or [],
        "model_version": row.model_version,
        "provenance": row.provenance or {},
        "override": override,
        "overridden": bool(override),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    # Apply scalar overrides on top of the model output.
    for field_name in (
        "bpm",
        "key",
        "loudness",
        "valence",
        "arousal",
        "danceability",
        "party_score",
    ):
        if field_name in override:
            base[field_name] = override[field_name]
    if "moods" in override and isinstance(override["moods"], dict):
        base["moods"] = {**(base["moods"] or {}), **override["moods"]}
    if "styles" in override and isinstance(override["styles"], dict):
        base["styles"] = {**(base["styles"] or {}), **override["styles"]}
    return base


def apply_override(
    engine: Engine,
    track_id: int,
    overrides: dict[str, Any],
) -> dict[str, Any] | None:
    """Apply user corrections to the latest analysis for a track.

    Overrides are stored on the analysis row (not on authoritative tags) and
    are preserved across re-analysis with the same model version. Returns the
    merged analysis dict, or ``None`` if no analysis exists for the track.
    """
    from ..db.models.radio import TrackAnalysis as TrackAnalysisRow

    with get_session(engine) as session:
        row = (
            session.query(TrackAnalysisRow)
            .filter_by(track_id=track_id)
            .order_by(TrackAnalysisRow.created_at.desc(), TrackAnalysisRow.id.desc())
            .first()
        )
        if row is None:
            return None
        current: dict[str, Any] = dict(row.override or {})
        merged = {**current, **overrides}
        row.override = merged
        session.flush()
        return _analysis_row_to_dict(row)
