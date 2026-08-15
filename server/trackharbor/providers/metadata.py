"""Metadata provider interface (§18.2).

A metadata provider returns candidate metadata (artist, album, title,
MusicBrainz IDs, etc.) for a given audio file or fingerprint. MusicBrainz
is the primary implementation; other sources (Discogs, Bandcamp, etc.)
can implement this interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class MetadataCandidate:
    """A single metadata match candidate from a provider."""

    source: str  # e.g. "musicbrainz", "discogs"
    confidence: float  # 0.0 to 1.0
    proposed_metadata: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)


class MetadataProvider(ABC):
    """Interface for metadata lookup providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g. 'musicbrainz')."""

    @abstractmethod
    def search_by_tags(
        self,
        artist: str | None,
        title: str | None,
        album: str | None,
        **kwargs: Any,
    ) -> list[MetadataCandidate]:
        """Search for metadata candidates using tag information."""

    @abstractmethod
    def search_by_fingerprint(
        self,
        fingerprint: str,
        duration: float,
        **kwargs: Any,
    ) -> list[MetadataCandidate]:
        """Search for metadata candidates using an audio fingerprint."""

    @abstractmethod
    def lookup_by_id(self, mbid: str) -> MetadataCandidate | None:
        """Look up a specific recording/release by its MusicBrainz ID."""
