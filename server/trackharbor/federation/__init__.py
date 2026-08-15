"""Federation support (plan S12).

Federation in TrackHarbor is **client-orchestrated**: each server exposes its
own identity, capabilities, and library data, and the client is responsible
for merging results from multiple hosts. A server never requires credentials
for another server — it only stores *pointers* (host id + API URL) to other
hosts so the client can query them directly.

This module provides the portable logical-recording identity helpers and the
dataclasses used by the federation API endpoints in
:mod:`trackharbor.api.federation`.

Key concepts:

- :class:`LogicalRecordingId` — a portable identifier for a recording that is
  stable across hosts. Prefer the MusicBrainz recording id; fall back to an
  acoustic fingerprint; finally fall back to a normalised (artist, album,
  title, duration) tuple.
- :class:`SourceSummary` — a per-host description of one physical source for a
  logical recording (quality, codec, availability). The client uses these to
  pick which host to stream from without ever merging physical files.
- :class:`FederatedPlaylistEntry` — a playlist entry that points at a track on
  a specific host (host_id + playlist_id + track_id), so a federated playlist
  can reference recordings living on different hosts.
- :class:`HostInfo` — a known host's identity + availability, as stored in the
  local ``federated_hosts`` registry.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

__all__ = [
    "FederatedPlaylistEntry",
    "HostInfo",
    "LogicalRecordingGroup",
    "LogicalRecordingId",
    "SourceSummary",
    "TrackLike",
    "compute_logical_id",
    "group_logical_recordings",
    "normalise_metadata",
]


class TrackLike(Protocol):
    """Structural type for anything that looks like a track record.

    Both the SQLAlchemy ``Track`` model and plain dicts returned by remote
    hosts satisfy this via duck typing — :func:`compute_logical_id` only
    reads attributes/keys, never persists anything.
    """

    musicbrainz_id: str | None
    fingerprint: str | None
    duration_seconds: float | None
    title: str | None
    artist: str | None
    album: str | None


@dataclass(frozen=True)
class LogicalRecordingId:
    """A portable, host-independent identifier for a recording.

    The ``kind`` field records which fallback was used so consumers can treat
    high-confidence ids (``mbid``) differently from heuristic ones
    (``metadata``). Two ids are equal iff their ``kind`` and ``value`` match.
    """

    kind: str
    """One of ``"mbid"``, ``"fingerprint"``, ``"metadata"``."""

    value: str
    """The canonical identifier string for this kind."""

    def as_key(self) -> str:
        """Return a single string usable as a dict/set key."""
        return f"{self.kind}:{self.value}"


@dataclass
class SourceSummary:
    """A per-host description of one physical source for a logical recording.

    The client uses these to choose which host to stream a recording from
    (e.g. prefer the FLAC source on host A over the MP3 on host B) without
    ever copying or merging the underlying files.
    """

    host_id: str
    track_id: int | str
    quality: str | None = None
    """Human-readable quality label, e.g. ``"lossless"``, ``"high"``, ``"lossy"``."""

    codec: str | None = None
    """Audio codec, e.g. ``"flac"``, ``"mp3"``."""

    available: bool = True
    """Whether the source is currently streamable from this host."""


@dataclass
class FederatedPlaylistEntry:
    """A playlist entry that references a track on a specific host.

    Because the physical files are never merged, a federated playlist stores
    *pointers*: which host owns the track, which playlist on that host, and
    which track id within that host. The client resolves these lazily when
    playing.
    """

    host_id: str
    playlist_id: int | str
    track_id: int | str
    position: int = 0


@dataclass
class HostInfo:
    """A known federated host's identity and availability.

    Stored in the local ``federated_hosts`` registry. ``availability`` is a
    client-observed flag; the server does not actively poll remote hosts (it
    has no credentials for them and must not require any).
    """

    server_id: str
    display_name: str
    api_url: str
    api_version: str | None = None
    capabilities: list[dict[str, Any]] = field(default_factory=list)
    availability: str = "unknown"
    """One of ``"online"``, ``"offline"``, ``"unknown"``."""


@dataclass
class LogicalRecordingGroup:
    """A logical recording grouped across hosts by :func:`group_logical_recordings`.

    Physical files are never merged: each host contributes one or more
    :class:`SourceSummary` entries describing the sources it holds.
    """

    logical_id: LogicalRecordingId
    sources: list[SourceSummary] = field(default_factory=list)
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    duration_seconds: float | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_WHITESPACE_RE = re.compile(r"\s+")


def normalise_metadata(value: str | None) -> str:
    """Normalise a metadata string for fuzzy matching.

    Lowercases, collapses whitespace, and strips punctuation/leading-trailing
    whitespace. Returns ``""`` for ``None``.
    """
    if value is None:
        return ""
    cleaned = _WHITESPACE_RE.sub(" ", value).strip().casefold()
    # Drop common punctuation that varies between taggers.
    cleaned = re.sub(r"[^\w\s]", "", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned


def _coerce_str(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v)
    return s if s else None


def _get(track: Any, name: str) -> Any:
    """Read a field from a track-like object (attribute or dict key)."""
    if isinstance(track, dict):
        return track.get(name)
    return getattr(track, name, None)


def compute_logical_id(track: Any) -> LogicalRecordingId | None:
    """Compute a portable :class:`LogicalRecordingId` from a track-like object.

    Resolution order (first non-empty wins):

    1. MusicBrainz recording id (``musicbrainz_id``) — highest confidence.
    2. Acoustic fingerprint (``fingerprint``) — host-independent audio id.
    3. Normalised (artist, album, title, duration) tuple — heuristic fallback.

    Returns ``None`` if none of the above can be derived.
    """
    mbid = _coerce_str(_get(track, "musicbrainz_id"))
    if mbid:
        return LogicalRecordingId(kind="mbid", value=mbid)

    fingerprint = _coerce_str(_get(track, "fingerprint"))
    if fingerprint:
        return LogicalRecordingId(kind="fingerprint", value=fingerprint)

    artist = normalise_metadata(_coerce_str(_get(track, "artist")))
    album = normalise_metadata(_coerce_str(_get(track, "album")))
    title = normalise_metadata(_coerce_str(_get(track, "title")))
    duration = _get(track, "duration_seconds")
    if title:
        duration_str = ""
        if duration is not None:
            try:
                # Round to the nearest second so minor encoding differences
                # don't split the same recording into two logical ids.
                duration_str = str(round(float(duration)))
            except (TypeError, ValueError):
                duration_str = ""
        raw = "|".join([artist, album, title, duration_str])
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()
        return LogicalRecordingId(kind="metadata", value=digest)

    return None


def group_logical_recordings(tracks_from_multiple_hosts: list[Any]) -> list[LogicalRecordingGroup]:
    """Group track-like objects from multiple hosts by logical recording id.

    Each input element is expected to be a dict (as returned by remote hosts)
    or a track-like object with the fields read by :func:`compute_logical_id`.
    Recognised optional fields used to enrich the group:

    - ``host_id`` — the host that owns this source (defaults to ``"local"``).
    - ``track_id`` — the track id on that host.
    - ``quality`` / ``codec`` / ``available`` — source-quality summary fields.
    - ``title`` / ``artist`` / ``album`` / ``duration_seconds`` — metadata.

    Tracks whose logical id cannot be computed are skipped. Physical files are
    never merged: each track contributes its own :class:`SourceSummary`.
    """
    groups: dict[str, LogicalRecordingGroup] = {}
    for track in tracks_from_multiple_hosts:
        logical_id = compute_logical_id(track)
        if logical_id is None:
            continue
        key = logical_id.as_key()
        group = groups.get(key)
        if group is None:
            group = LogicalRecordingGroup(
                logical_id=logical_id,
                title=_coerce_str(_get(track, "title")),
                artist=_coerce_str(_get(track, "artist")),
                album=_coerce_str(_get(track, "album")),
                duration_seconds=(
                    float(_get(track, "duration_seconds"))
                    if _get(track, "duration_seconds") is not None
                    else None
                ),
            )
            groups[key] = group
        host_id = _coerce_str(_get(track, "host_id")) or "local"
        track_id = _get(track, "track_id")
        if track_id is None:
            track_id = _get(track, "id")
        available_val = _get(track, "available")
        group.sources.append(
            SourceSummary(
                host_id=host_id,
                track_id=track_id if track_id is not None else "",
                quality=_coerce_str(_get(track, "quality")),
                codec=_coerce_str(_get(track, "codec")),
                available=bool(available_val) if available_val is not None else True,
            )
        )
    return list(groups.values())
